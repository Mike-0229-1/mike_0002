"""The 確認視窗: the window in which the student makes an agent, on a port of its own (docs/adr/0010).

start() opens it next to the stage, and VCStage shows it in a frame on top of everything. The rules for the agents
are in shell/project_agents.py: the main program gives its functions to start(). This file must not import mcp:
the window opens also when the tool port cannot start.

The address is url + "#do=create", or url + "#do=send&file=agent_k3f9" to go on with half done work. The window tells
VCStage only "agent-window:done", "agent-window:close" and "agent-window:chat" (shell/static/agent-window/window.js).
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Callable

import anyio.to_thread
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.datastructures import Headers

from .agent_files import MY_TOOLS, Settings, file_name_problem, problems
from .local_port import LocalPort
from .my_tools_page import Guard, read_object
from .this_computer import from_this_computer

STATIC = Path(__file__).resolve().parent / "static"


@dataclass(frozen=True)
class AgentWork:
    """What the window can ask for. Each function blocks, gives a dict, and does not raise for an expected failure."""
    plan: Callable[..., dict]     # plan(do, file=None): what to show the student. It changes nothing
    make: Callable[..., dict]     # make(fields, space_id=None): 建立
    resume: Callable[..., dict]   # resume(file): 繼續, and 再試一次 when the Agent 設定 is already written
    work: Callable[[], dict]      # {"running": ..., "last": ...}: the window shows it after F5


class AlreadyOpen(Exception):
    """Another VCStage has this project folder open, and only that one changes agents."""


class WindowPort(LocalPort):
    """The running window. It holds the lock of the project folder until stop()."""

    def __init__(self, stage_port: int, agents: AgentWork, lock: IO):
        self._lock = lock
        super().__init__(Guard(make_app(agents), stage_port, is_allowed, refusal))
        self.url = f"http://127.0.0.1:{self.number}/"

    def stop(self) -> None:
        super().stop()
        self._lock.close()


def start(root: Path, stage_port: int, agents: AgentWork) -> WindowPort:
    """Open the window of this project. Only the VCStage on stage_port can show it.
    Raises AlreadyOpen when another VCStage has the same folder open."""
    folder = root / ".vcstage"
    folder.mkdir(exist_ok=True)
    lock = take_lock(folder / "agent.lock")
    port = None
    try:
        port = WindowPort(stage_port, agents, lock)
        port.run()
        return port
    except BaseException:
        if port is not None:
            port.stop()
        lock.close()
        raise


def take_lock(path: Path) -> IO:
    """The open lock file. The system frees the lock when this process ends, also after a crash.
    tool_port.py has the same function, but it imports mcp."""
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
        raise AlreadyOpen("同一個資料夾已經開著另一個 VCStage。請在先開的那一個操作。") from error
    except BaseException:
        lock.close()
        raise
    return lock


def make_app(agents: AgentWork) -> FastAPI:
    answers: dict[str, dict | None] = {}   # the request of the window: its answer, or None while the work runs
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.mount("/static", StaticFiles(directory=STATIC))

    @app.get("/")
    def outside():
        """The window without any agent: its script asks for the rest."""
        return FileResponse(STATIC / "agent-window" / "index.html")

    @app.post("/window/plan")
    async def plan(request: Request):
        """What the window shows. A POST, because it can ask the platform: another web site must not start that."""
        given = await read_object(request)
        file = given.get("file")
        if file is not None and not is_file_name(file):
            return no_such_file()
        return await anyio.to_thread.run_sync(agents.plan, text(given.get("do")), file)

    @app.post("/window/answer")
    async def answer(request: Request):
        """The button that the student pressed: {"choice": "make", "fields", "space_id"} or {"choice": "resume", "file"}.
        request: a name that the window chose, to find the answer again when it did not arrive.
        The work goes on when the student closes the window."""
        given = await read_object(request)
        name = text(given.get("request"))
        if not name:
            return await do_what_it_asks(given)
        answers[name] = None
        try:
            answers[name] = await do_what_it_asks(given)
        except BaseException:   # an error of VCStage: nothing runs any more
            answers.pop(name, None)
            raise
        return answers[name]

    async def do_what_it_asks(given: dict) -> dict:
        if given.get("choice") == "make":
            return await make(agents, given)
        if given.get("choice") == "resume":
            if not is_file_name(given.get("file")):
                return no_such_file()
            return await anyio.to_thread.run_sync(agents.resume, given["file"])
        return failure("not_ready_yet", "這個還沒做好。什麼都沒有改。")

    @app.get("/window/work")
    def work(request: str | None = None):
        """What runs now, and the last result. With a request, also {"answer": ...} of only this one. The answer is
        None while it runs. The whole "request" is None when VCStage did not get it."""
        if request is None:
            return agents.work()
        mine = {"answer": answers[request]} if request in answers else None
        return {**agents.work(), "request": mine}

    return app


async def make(agents: AgentWork, given: dict) -> dict:
    fields = given.get("fields") if isinstance(given.get("fields"), dict) else {}
    settings = Settings(text(fields.get("name")), text(fields.get("purpose")), text(fields.get("personality")),
                        text(fields.get("tools")) or MY_TOOLS)
    wrong = problems(settings)
    if wrong:
        return failure("fields_wrong", "有些地方要改。請看每一格下面的說明。") | {"fields": wrong}
    space_id = given.get("space_id")
    if space_id is not None and type(space_id) is not int:   # a bool is an int too
        return failure("space_gone", "找不到這個 Space。請再選一次。")
    return await anyio.to_thread.run_sync(agents.make, vars(settings).copy(), space_id)


def text(value) -> str:
    return value if isinstance(value, str) else ""


def is_file_name(file) -> bool:
    """The file becomes a part of a path, so it must be only a name."""
    return isinstance(file, str) and file_name_problem(file) is None


def no_such_file() -> dict:
    return failure("no_such_file", "agents/ 裡沒有這個檔案。")


def failure(code: str, message: str) -> dict:
    return {"ok": False, "code": code, "message": message, "details": None, "retry": False, "file": None}


def is_allowed(scope) -> bool:
    """docs/design/make-agent.md, section 4.2. The Host must also have the number of this port."""
    headers = Headers(scope=scope)
    number = scope["server"][1]
    if headers.get("host", "").lower() not in (f"127.0.0.1:{number}", f"localhost:{number}"):
        return False
    reads = scope["method"] in ("GET", "HEAD")
    if reads and scope["path"] == "/":   # the frame in VCStage opens it from another origin
        return True
    # A browser sends Origin with each POST. from_this_computer() then checks that it is the window itself.
    return from_this_computer(scope) and (reads or "origin" in headers)


def refusal() -> JSONResponse:
    return JSONResponse(failure("forbidden", "只有這台電腦上 VCStage 的「建立 agent」視窗可以這樣做。"), status_code=403)
