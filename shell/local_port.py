"""A web server of its own inside VCStage, only for this computer: the tool port and the 我的工具 page use it.

This file must not import mcp: the page must open also when the tool port cannot start.
"""

from __future__ import annotations

import socket
import threading
import time

import uvicorn

HOST = "127.0.0.1"   # never the --host of the stage
START_SECONDS = 10


class LocalPort:
    """It holds a free port of this computer from the start of its life until stop()."""

    def __init__(self, app):
        self._socket = socket.create_server((HOST, 0))   # 0: the computer picks a free port
        self.number = self._socket.getsockname()[1]
        self._server = uvicorn.Server(uvicorn.Config(app, log_level="warning", access_log=False,
                                                     ws="none", timeout_graceful_shutdown=1))
        self._thread = threading.Thread(target=self._server.run, args=([self._socket],), daemon=True)

    def run(self) -> None:
        """Start to answer, in a thread of its own."""
        self._thread.start()
        end = time.monotonic() + START_SECONDS
        while not self._server.started:
            if not self._thread.is_alive() or time.monotonic() > end:
                raise RuntimeError("連接埠沒有回應。")
            time.sleep(0.02)

    def stop(self) -> None:
        self._server.should_exit = True
        if self._thread.ident is not None:
            self._thread.join(5)
        self._socket.close()
