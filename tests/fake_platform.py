"""A platform on a real local socket, for the tests that close a connection (docs/design/page-question.md, 3.2).

A fake client cannot show that a connection really closes, so here the real MitacClient talks to it over HTTP.
"""

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from shell import mitac

SILENT = "silent"       # the agent thinks: the platform sends not even a header
HALF = "half"           # the platform sends the first text, and then nothing
COMPLETE = "complete"   # the platform sends the whole answer


class FakePlatform:
    def __init__(self):
        self.reply = COMPLETE
        self.reply_after = 0.0                   # seconds before the platform answers the question
        self.may_create = threading.Event()      # clear it to hold the answer of the create call
        self.may_create.set()
        self.creating = threading.Event()        # set when a create call arrives
        self.app_gone = False                    # True: the App of the question is deleted
        self.may_list = threading.Event()        # clear it to hold the App list
        self.may_list.set()
        self.listing = threading.Event()         # set when a call for the App list arrives
        self.asked = threading.Event()           # set when a question arrived, and its first text left
        self.closed = threading.Event()          # set when VCStage closes the connection of a question
        self.deleted = threading.Event()         # set when a delete call arrives
        self.calls: list[str] = []
        self.sessions: set[str] = set()
        self._server = ThreadingHTTPServer(("127.0.0.1", 0), self._handler())
        self._server.daemon_threads = True
        threading.Thread(target=self._server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()

    def client(self) -> mitac.MitacClient:
        client = mitac.MitacClient(f"http://127.0.0.1:{self._server.server_address[1]}")
        client.token, client.user_id = "token", "7"
        return client

    def stop(self) -> None:
        self.may_create.set()
        self.may_list.set()
        self._server.shutdown()
        self._server.server_close()

    def _handler(platform):
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                platform.calls.append("apps")
                platform.listing.set()
                platform.may_list.wait(10)
                self.send_json({"apps": [{"id": 81, "name": "quiz_teacher"}]})

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if self.path.endswith("/run_sse"):
                    self.answer_question()
                else:
                    self.create(body["session_id"])

            def create(self, session_id):
                platform.calls.append("create")
                platform.creating.set()
                platform.may_create.wait(10)
                if platform.app_gone:
                    self.send_error(404)
                    return
                platform.sessions.add(session_id)
                self.send_json({"id": session_id})

            def send_json(self, body):
                data = json.dumps(body).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def answer_question(self):
                platform.calls.append("run")
                reply = platform.reply
                time.sleep(platform.reply_after)
                if reply != SILENT:
                    event = {"author": "a", "partial": True, "content": {"parts": [{"text": "配司康"}]}}
                    self.send_response(200)
                    self.send_header("Content-Type", "text/event-stream")
                    self.end_headers()
                    self.wfile.write(f"data: {json.dumps(event)}\n\n".encode())
                platform.asked.set()
                if reply == COMPLETE:
                    return
                self.connection.settimeout(10)
                try:
                    ended = self.rfile.read(1) == b""
                except TimeoutError:
                    ended = False
                except ConnectionError:
                    ended = True
                if ended:
                    platform.closed.set()

            def do_DELETE(self):
                platform.calls.append("delete")
                platform.sessions.discard(self.path.rsplit("/", 1)[1])
                self.send_response(204)
                self.end_headers()
                platform.deleted.set()

            def log_message(self, *args):
                pass

        return Handler
