"""The tool port: the HTTP door to 我的工具, only for programs on this computer (docs/adr/0006).

start() opens it next to the stage and writes the connection note, .vcstage/connection.key.
VansPod reads the port and the code from the note. The code must not get into a log, an error or an answer.
"""

from __future__ import annotations

import hmac
import json
import os
import re
import secrets
import socket
import threading
import time
from pathlib import Path
from typing import IO

import anyio.to_thread
import uvicorn
from mcp.server.transport_security import TransportSecuritySettings
from starlette.datastructures import Headers
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from . import my_tools, my_tools_mcp

HOST = "127.0.0.1"   # never the --host of the stage
START_SECONDS = 10


class AlreadyOpen(Exception):
    """Another VCStage has this project folder open, and it gives the tools."""


class ToolPort:
    """A running tool port. It holds the lock of the project folder until stop()."""

    def __init__(self, root: Path, lock: IO):
        self.code = secrets.token_urlsafe(32)
        self._lock = lock
        self._socket = socket.create_server((HOST, 0))   # 0: the computer picks a free port
        self.number = self._socket.getsockname()[1]
        app = my_tools_mcp.make_server(root).streamable_http_app(
            stateless_http=True, json_response=True, custom_starlette_routes=[check_route(root)],
            # Guard has the rules for Host and Origin, so they are the same for each path
            transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False))
        self._server = uvicorn.Server(uvicorn.Config(Guard(app, self.code), log_level="warning", access_log=False,
                                                     ws="none", timeout_graceful_shutdown=1))
        self._thread = threading.Thread(target=self._server.run, args=([self._socket],), daemon=True)

    def run(self) -> None:
        """Start to answer, in a thread of its own."""
        self._thread.start()
        end = time.monotonic() + START_SECONDS
        while not self._server.started:
            if not self._thread.is_alive() or time.monotonic() > end:
                raise RuntimeError("工具連接埠沒有回應。")
            time.sleep(0.02)

    def stop(self) -> None:
        self._server.should_exit = True
        if self._thread.ident is not None:
            self._thread.join(5)
        self._socket.close()
        self._lock.close()


def start(root: Path) -> ToolPort:
    """Open the tool port of this project and write a new connection note. Raises AlreadyOpen for a second start."""
    folder = root / ".vcstage"
    folder.mkdir(exist_ok=True)
    lock = take_lock(folder / "tools.lock")
    port = None
    try:
        port = ToolPort(root, lock)
        port.run()
        (folder / "connection.key").write_text(json.dumps({"port": port.number, "code": port.code}), encoding="utf-8")
        return port
    except BaseException:
        if port is not None:
            port.stop()
        lock.close()
        raise


def check_route(root: Path) -> Route:
    """POST /check: VansPod asks if a call can run, before it asks the student. It is not an MCP tool."""
    async def check(request: Request) -> JSONResponse:
        try:
            given = json.loads(await request.body())
        except (ValueError, RecursionError):
            given = None
        if not isinstance(given, dict):
            return JSONResponse(my_tools.invalid_request())
        return JSONResponse(await anyio.to_thread.run_sync(
            my_tools.check_my_tool, given.get("tool_name"), given.get("values"), root))

    return Route("/check", check, methods=["POST"])


def take_lock(path: Path) -> IO:
    """The open lock file. The system frees the lock when this process ends, also after a crash."""
    lock = path.open("a+b")
    try:
        if os.name == "nt":
            import msvcrt
            lock.seek(0)   # each process must lock the same byte
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except (PermissionError, BlockingIOError) as error:
        lock.close()
        raise AlreadyOpen("同一個資料夾已經開著另一個 VCStage，由先開的那一個提供「我的工具」。") from error
    except BaseException:
        lock.close()
        raise
    return lock


def host_names_this_computer(host: str) -> bool:
    """True when this Host header is 127.0.0.1 or localhost, with or without a port.

    It checks only this header. That alone does not prove that a request comes from this computer. The tool port also
    listens only on 127.0.0.1 and asks for the code.
    """
    return re.fullmatch(r"(127\.0\.0\.1|localhost)(:\d+)?", host, re.I) is not None


class Guard:
    """ASGI middleware: each request must come from a program on this computer that knows the code."""

    def __init__(self, app, code: str):
        self._app = app
        self._code = code.encode()

    async def __call__(self, scope, receive, send) -> None:
        refused = None if scope["type"] == "lifespan" else self._refuse(Headers(scope=scope))
        await (refused or self._app)(scope, receive, send)

    def _refuse(self, headers: Headers) -> JSONResponse | None:
        # A web page always sends Origin with a POST. A Host with another name is a DNS rebinding attack.
        if "origin" in headers or not host_names_this_computer(headers.get("host", "")):
            return refusal(403, "forbidden", "只有這台電腦上的程式可以使用「我的工具」，網站不可以。")
        if not hmac.compare_digest(headers.get("x-vcstage-code", "").encode(), self._code):
            return refusal(401, "wrong_code", "連線代碼不對。請重新讀取 .vcstage/connection.key。")
        return None


def refusal(status: int, error: str, message: str) -> JSONResponse:
    return JSONResponse({"ok": False, "error": error, "message": message}, status_code=status)
