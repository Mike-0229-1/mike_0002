"""The 確認視窗: its own port, who can use it, and what it asks project_agents (docs/adr/0010).

The functions of project_agents are fakes here: they only write down what the window asked."""

import re
import socket
import subprocess
import sys
import threading

import pytest
import requests
from fastapi.testclient import TestClient

from shell import agent_window, local_port, my_tools_page, server

STAGE_PORT = 8790
STAGE = "http://127.0.0.1:8790"
FIELDS = {"name": "海盜店長", "purpose": "和客人聊天", "personality": "你是一位海盜。", "tools": "我的工具"}
MADE = {"ok": True, "file": "agent_k3f9", "name": "海盜店長", "space_id": 12, "agent_id": 104, "app_id": 76, "notes": []}


class FakeAgents:
    def __init__(self):
        self.asked = []
        self.running, self.last = None, None
        self.go_on = threading.Event()   # 建立 waits for it
        self.go_on.set()
        self.started = threading.Event()

    def plan(self, do, file=None):
        self.asked.append(("plan", do, file))
        return {"ok": True, "do": do, "space_id": None, "spaces": [{"id": 12, "name": "第 3 組"}]}

    def make(self, fields, space_id=None):
        self.asked.append(("make", fields, space_id))
        self.running = {"do": "create", "file": None, "name": fields["name"]}
        self.started.set()
        self.go_on.wait(10)
        self.running, self.last = None, {**MADE, "do": "create"}
        return MADE

    def resume(self, file):
        self.asked.append(("resume", file))
        return {**MADE, "file": file}

    def work(self):
        return {"running": self.running, "last": self.last}


@pytest.fixture
def agents():
    fake = FakeAgents()
    yield fake
    fake.go_on.set()


def as_work(fake):
    return agent_window.AgentWork(plan=fake.plan, make=fake.make, resume=fake.resume, work=fake.work)


@pytest.fixture
def window(tmp_path, agents):
    port = agent_window.start(tmp_path, STAGE_PORT, as_work(agents))
    yield port
    port.stop()


def post(window, path, body):
    """A request as the window itself sends it."""
    return requests.post(window.url + path, json=body, timeout=15,
                         headers={"Origin": window.url.rstrip("/"), "Sec-Fetch-Site": "same-origin"})


def answer(window, **body) -> dict:
    response = post(window, "window/answer", body)
    assert response.status_code == 200, response.text
    return response.json()


# --- what the window asks
def test_the_plan_says_what_to_show(window, agents):
    plan = post(window, "window/plan", {"do": "create"}).json()
    assert plan["spaces"] == [{"id": 12, "name": "第 3 組"}]
    post(window, "window/plan", {"do": "send", "file": "agent_k3f9"})
    assert agents.asked == [("plan", "create", None), ("plan", "send", "agent_k3f9")]


def test_make_gets_the_words_and_the_space(window, agents):
    assert answer(window, choice="make", fields=FIELDS, space_id=12) == MADE
    assert agents.asked == [("make", FIELDS, 12)]


def test_make_without_a_choice_of_space(window, agents):
    assert answer(window, choice="make", fields=FIELDS, space_id=None)["ok"] is True
    assert agents.asked == [("make", FIELDS, None)]


@pytest.mark.parametrize("space_id", ["12", True, {}])
def test_a_space_that_is_not_a_number_makes_nothing(window, agents, space_id):
    assert answer(window, choice="make", fields=FIELDS, space_id=space_id)["ok"] is False
    assert agents.asked == []


@pytest.mark.parametrize("key, value, says", [
    ("name", "  ", "還沒有寫名字。"),
    ("name", "海" * 31, "名字最多 30 個字，現在有 31 個字。"),
    ("purpose", "", "還沒有寫用途。"),
    ("personality", None, "還沒有寫個性。"),
    ("personality", "你好，{name}。", "第 1 行的 {name} 會讓 agent 不能回答。請拿掉大括號。"),
    ("tools", "日曆", "工具只能寫「我的工具」或「vans-mcp 全部」。"),
])
def test_a_wrong_field_has_its_own_text_and_makes_nothing(window, agents, key, value, says):
    result = answer(window, choice="make", fields={**FIELDS, key: value})
    assert (result["ok"], result["code"], result["fields"]) == (False, "fields_wrong", {key: says})
    assert agents.asked == []


def test_each_missing_field_has_a_text(window, agents):
    assert set(answer(window, choice="make")["fields"]) == {"name", "purpose", "personality"}
    assert agents.asked == []


def test_resume_goes_on_with_the_file(window, agents):
    assert answer(window, choice="resume", file="agent_k3f9")["file"] == "agent_k3f9"
    assert agents.asked == [("resume", "agent_k3f9")]


@pytest.mark.parametrize("file", ["../agent_k3f9", "agents/agent_k3f9", "agent_k3f9.md", "", None, 7])
def test_a_file_that_is_not_a_name_is_not_used(window, agents, file):
    assert answer(window, choice="resume", file=file)["code"] == "no_such_file"
    if file is not None:   # 建立 has no file
        assert post(window, "window/plan", {"do": "send", "file": file}).json()["code"] == "no_such_file"
    assert agents.asked == []


@pytest.mark.parametrize("choice", ["delete", None])
def test_another_choice_changes_nothing(window, agents, choice):
    assert answer(window, choice=choice, file="agent_k3f9")["code"] == "not_ready_yet"
    assert agents.asked == []


def test_the_work_can_be_seen_while_it_runs_and_after(window, agents):
    def look():
        return requests.get(window.url + "window/work", headers={"Sec-Fetch-Site": "same-origin"}, timeout=10).json()

    assert look() == {"running": None, "last": None}
    agents.go_on.clear()
    student = threading.Thread(target=answer, args=(window,), kwargs={"choice": "make", "fields": FIELDS})
    student.start()
    assert agents.started.wait(10)
    assert look()["running"]["name"] == "海盜店長"
    agents.go_on.set()
    student.join(10)
    assert look() == {"running": None, "last": {**MADE, "do": "create"}}


# --- an answer that did not reach the window
def look_for(window, request) -> dict:
    return requests.get(window.url + "window/work", params={"request": request}, timeout=10,
                        headers={"Sec-Fetch-Site": "same-origin"}).json()["request"]


def test_the_window_finds_the_answer_of_its_own_request(window, agents):
    assert look_for(window, "one") is None   # it did not arrive, so the window can send it
    agents.go_on.clear()
    student = threading.Thread(target=answer, args=(window,),
                               kwargs={"choice": "make", "fields": FIELDS, "request": "one"})
    student.start()
    assert agents.started.wait(10)
    assert look_for(window, "one") == {"answer": None}   # it runs
    agents.go_on.set()
    student.join(10)
    assert look_for(window, "one") == {"answer": MADE}
    assert look_for(window, "two") is None   # the result of other work is not the answer of this request


def test_each_answer_belongs_to_its_request(window):
    answer(window, choice="make", fields=FIELDS, request="one")
    wrong = answer(window, choice="make", fields={**FIELDS, "name": ""}, request="two")
    answer(window, choice="resume", file="agent_other", request="three")
    assert look_for(window, "one") == {"answer": MADE}
    assert look_for(window, "two") == {"answer": wrong} and wrong["code"] == "fields_wrong"
    assert look_for(window, "three")["answer"]["file"] == "agent_other"


def test_a_request_that_vcstage_could_not_finish_does_not_run_for_ever(window, agents, monkeypatch):
    def broken(*_):
        raise RuntimeError("a bug")
    monkeypatch.setattr(agents, "resume", broken)
    client = TestClient(agent_window.make_app(as_work(agents)), raise_server_exceptions=False)
    assert client.post("/window/answer", json={"choice": "resume", "file": "agent_k3f9", "request": "one"}).status_code == 500
    assert client.get("/window/work", params={"request": "one"}).json()["request"] is None


# --- the outside of the window
def test_only_vcstage_can_show_the_window(window):
    response = requests.get(window.url, timeout=10)
    assert response.status_code == 200
    policy = [rule.strip() for rule in response.headers["Content-Security-Policy"].split(";")]
    assert "frame-ancestors http://127.0.0.1:8790 http://localhost:8790" in policy
    assert "script-src 'self'" in policy and "default-src 'none'" in policy


def test_the_window_has_the_same_policy_as_the_my_tools_page(window, tmp_path):
    page = my_tools_page.start(tmp_path, STAGE_PORT)
    try:
        names = ("Content-Security-Policy", "X-Content-Type-Options", "Cache-Control")
        ours, theirs = (requests.get(url, timeout=10).headers for url in (window.url, page.url))
        assert [ours[name] for name in names] == [theirs[name] for name in names]
    finally:
        page.stop()


def test_the_window_can_get_each_file_that_the_outside_names(window):
    names = re.findall(r'(?:src|href)="/([^"]+)"', requests.get(window.url, timeout=10).text)
    assert any(name.endswith(".js") for name in names) and any(name.endswith(".css") for name in names)
    for name in names:
        assert requests.get(window.url + name, timeout=10).status_code == 200, name


def test_the_window_never_makes_html_from_a_text():
    for script in (agent_window.STATIC / "agent-window").glob("*.js"):
        assert not re.search(r"\.(inner|outer)HTML|insertAdjacentHTML|document\.write", script.read_text(encoding="utf-8"))


# --- who can use it: each rule refuses a request, and accepts a similar one
WINDOW = "http://127.0.0.1:50123"   # the address of the window in these tests


@pytest.fixture
def ask(agents):
    """ask(method, path, ...) gives the HTTP status."""
    app = agent_window.Guard(agent_window.make_app(as_work(agents)), STAGE_PORT,
                             agent_window.is_allowed, agent_window.refusal)

    def ask_window(method="GET", path="/window/work", host="127.0.0.1:50123", source="127.0.0.1", **headers):
        sent = {"host": host} | {name.replace("_", "-"): value for name, value in headers.items()}
        body = {"choice": "resume", "file": "agent_k3f9", "do": "create"} if method == "POST" else None
        return TestClient(app, base_url=WINDOW, client=(source, 50000)).request(
            method, path, headers=sent, json=body).status_code

    return ask_window


@pytest.mark.parametrize("path", ["/", "/window/work"])
def test_the_host_is_this_computer_with_this_port(ask, path):
    assert ask(path=path, host="127.0.0.1:50123") == 200
    assert ask(path=path, host="localhost:50123") == 200
    assert ask(path=path, host="127.0.0.1:50124") == 403
    assert ask(path=path, host="localhost") == 403
    assert ask(path=path, host="stage.example.com:50123") == 403


def test_the_source_address_is_this_computer(ask):
    assert ask(source="127.0.0.1") == 200
    assert ask(source="192.168.1.35") == 403


@pytest.mark.parametrize("path", ["/window/plan", "/window/answer"])
def test_a_post_needs_the_origin_of_the_window(ask, agents, path):
    assert ask("POST", path, origin=WINDOW) == 200
    assert len(agents.asked) == 1
    for origin in (STAGE, "http://localhost:50123", "https://example.com", "null"):
        assert ask("POST", path, origin=origin) == 403
    assert ask("POST", path) == 403
    assert len(agents.asked) == 1


def test_a_code_does_not_replace_the_origin(ask, agents):
    assert ask("POST", "/window/answer", x_vcstage_code="code") == 403
    assert agents.asked == []
    assert ask("POST", "/window/answer", x_vcstage_code="code", origin=WINDOW) == 200


def test_the_frame_in_vcstage_can_open_the_outside_but_not_the_work(ask):
    assert ask(path="/", sec_fetch_site="same-site") == 200
    assert ask(sec_fetch_site="same-site") == 403
    assert ask(sec_fetch_site="same-origin") == 200


def test_a_forwarded_request_is_refused(ask):
    assert ask(x_requested_with="VCStage") == 200
    assert ask(x_forwarded_for="127.0.0.1") == 403


@pytest.mark.parametrize("path", ["/command/send", "/command/status", "/window/other"])
def test_an_entry_that_is_not_there_is_404(ask, path):
    assert ask("POST", path, origin=WINDOW) == 404


def test_a_refusal_has_the_form_of_the_other_failures(window):
    response = requests.post(window.url + "window/answer", headers={"Origin": STAGE}, json={}, timeout=10)
    assert response.status_code == 403
    assert (response.json()["ok"], response.json()["code"]) == (False, "forbidden")
    assert "建立 agent" in response.json()["message"]


# --- the port
def test_the_port_is_only_on_127_0_0_1(window):
    assert local_port.HOST == "127.0.0.1"
    socket.create_connection(("127.0.0.1", window.number), timeout=5).close()
    with pytest.raises(OSError):   # a port on 0.0.0.0 also answers on this address
        socket.create_connection(("127.0.0.2", window.number), timeout=5).close()


def test_the_second_vcstage_of_the_same_folder_has_no_window(window, tmp_path, agents):
    with pytest.raises(agent_window.AlreadyOpen, match="先開的"):
        agent_window.start(tmp_path, STAGE_PORT, as_work(agents))
    assert requests.get(window.url, timeout=10).status_code == 200


def test_another_folder_and_a_later_start_have_their_window(tmp_path, agents, window, tmp_path_factory):
    other = tmp_path_factory.mktemp("other")
    for _ in range(2):
        port = agent_window.start(other, STAGE_PORT, as_work(agents))
        assert requests.get(port.url, timeout=10).status_code == 200
        port.stop()


def test_the_window_does_not_import_mcp():
    code = "import sys; from shell import agent_window; sys.exit('mcp' in sys.modules)"
    assert subprocess.run([sys.executable, "-c", code], cwd=server.ROOT, timeout=60).returncode == 0
