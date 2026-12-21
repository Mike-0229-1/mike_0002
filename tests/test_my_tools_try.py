"""試用 through the port of the 我的工具 page: a real run, and what the page shows next to the program (docs/adr/0009)."""

import time
from concurrent.futures import ThreadPoolExecutor

import pytest
import requests
from test_my_tools_use import SNACK, Project, wait_until

from shell import my_tools, my_tools_page

STAGE_PORT = 8790
STAGE = f"http://127.0.0.1:{STAGE_PORT}"


class TryProject(Project):
    """The project of the use_my_tool tests, with its 我的工具 page also open."""

    def __init__(self, root):
        super().__init__(root)
        self.page = my_tools_page.start(root, STAGE_PORT)

    def stop(self) -> None:
        self.page.stop()
        self.port.stop()

    def send(self, origin=None, **options) -> requests.Response:
        origin = self.page.url.rstrip("/") if origin is None else origin
        return requests.post(self.page.url + "api/tools/try", timeout=40,
                             headers={"Origin": origin} if origin else {}, **options)

    def try_out(self, tool_name, values=None) -> dict:
        response = self.send(json={"tool_name": tool_name, "values": values})
        assert response.status_code == 200, response.text
        return response.json()

    def listed(self, tool_name) -> dict:
        tools = requests.get(self.page.url + "api/tools", timeout=10).json()["tools"]
        return next(tool for tool in tools if tool["tool_name"] == tool_name)


@pytest.fixture
def project(tmp_path):
    project = TryProject(tmp_path)
    yield project
    project.stop()


# --- a run that ends well
def test_a_try_runs_the_saved_tool_and_changes_the_data(project):
    assert project.try_out("order_snack", SNACK) == {
        "ok": True, "tool_name": "order_snack", "title": "登記點心", "result": "已登記：小明，雞蛋糕",
        "values_text": {"name": "'小明'", "snack": "'雞蛋糕'"}, "result_text": "'已登記：小明，雞蛋糕'", "return_line": 12}
    assert project.rows() == [SNACK]


RETURNS = '''\
def t(n: int):
    def inside():
        return "inside"
    if n == 0:
        return
    if n == 1: return inside()
    try:
        if n == 2:
            return (
                "two")
        with open(__file__) as file:
            if n == 3:
                return file.name and 3
    finally:
        n = -n
    if n == -4:
        try:
            return "lost"
        finally:
            return "last"
    if n == -5:
        return t(1)
    if n == -6:
        t(1)
    if n == -7:
        return *[1], 2
'''


@pytest.mark.parametrize("n, line, result", [
    (0, 5, None), (1, 6, "inside"), (2, 9, "two"), (3, 13, 3), (4, 20, "last"), (5, 22, "inside"),
    (6, None, None), (7, 26, [1, 2]),
], ids=["no value", "one line", "finally", "with", "return in finally", "itself", "no return", "a star"])
def test_the_answer_has_the_line_of_the_return_that_ran(project, n, line, result):
    project.write(t=RETURNS)
    answer = project.try_out("t", {"n": n})
    assert (answer["return_line"], answer["result"]) == (line, result)


def test_the_values_are_also_there_as_python_writes_them(project):
    project.write(t="def t(a: float, b: bool, c: str = '', d: int = 5): return [a, b, c or None, 2 ** 64]\n")
    answer = project.try_out("t", {"a": 1.0, "b": True})
    assert answer["values_text"] == {"a": "1.0", "b": "True"}   # only the values that the student filled in
    assert answer["result_text"] == "[1.0, True, None, 18446744073709551616]"


def test_the_list_has_the_default_of_each_value(project):
    project.write(t="A = 1\ndef t(a, b: int = -1, c: str = '紅茶', *, d: bool = False, e: float, f: int = A): pass\n")
    assert [value["default"] for value in project.listed("t")["values"]] == [None, "-1", "'紅茶'", "False", None, "A"]
    assert "default" not in str(project.call("list_my_tools", {}))   # the agent gets the same list as before


# --- a run that does not start
def test_a_missing_value_does_not_run_and_has_a_chinese_message(project):
    answer = project.try_out("order_snack", {"name": "小明"})
    assert (answer["ok"], answer["error"]) == (False, "missing_values")
    assert answer["missing"] == [{"name": "snack", "label": "點心"}]
    assert "缺少：點心" in answer["message"]
    assert project.rows() == []


@pytest.mark.parametrize("body", [b"", b"{", b"[]", b"{}", b'{"tool_name": 3}', b"[" * 100_000])
def test_a_body_that_is_not_a_request_runs_nothing(project, body):
    response = project.send(data=body)
    assert (response.status_code, response.json()["error"]) == (200, "invalid_request")


def test_only_the_name_of_a_tool_in_the_list_runs(project):
    assert project.try_out("../tools/order_snack", SNACK)["error"] == "tool_not_found"
    assert project.rows() == []


# --- a run that fails
def test_an_error_has_the_line_and_the_reason(project):
    project.write(t="def t(n: int):\n    a = 1\n    return a / n\n")
    answer = project.try_out("t", {"n": 0})
    assert (answer["error"], answer["file"], answer["line"]) == ("tool_failed", "tools/t.py", 3)
    assert answer["reason"] == "ZeroDivisionError: division by zero"


def test_an_error_in_shared_code_has_the_shared_file(project):
    project.write(_prices="def price(n):\n    return {}[n]\n",
                  t="from tools._prices import price\ndef t(): return price('茶')\n")
    answer = project.try_out("t")
    assert (answer["file"], answer["line"], answer["reason"]) == ("tools/_prices.py", 2, "KeyError: '茶'")


def test_a_program_that_ends_suddenly_has_the_first_line_of_the_function(project):
    project.write(t="import os\n\ndef t():\n    a = 1\n    os._exit(3)\n")
    answer = project.try_out("t")
    assert (answer["error"], answer["file"], answer["line"]) == ("tool_failed", "tools/t.py", 3)
    assert "突然結束" in answer["reason"]


def test_a_tool_that_takes_too_long_is_stopped_and_the_page_still_answers(project, monkeypatch):
    monkeypatch.setattr(my_tools, "RUN_SECONDS", 4)
    project.write(t="def t():\n    open('started', 'w').close()\n    while True: pass\n")
    start = time.monotonic()
    with ThreadPoolExecutor(1) as pool:
        running = pool.submit(project.try_out, "t")
        wait_until((project.root / "started").exists)
        assert project.listed("order_snack")["usable"]
        assert not running.done()
        answer = running.result()
    assert time.monotonic() - start < 15
    assert answer["error"] == "timed_out"
    assert "可能已經做了一部分" in answer["message"]


# --- who can try
@pytest.mark.parametrize("origin", [STAGE, "https://example.com", "null", ""])
def test_the_stage_and_other_sites_cannot_try_a_tool(project, origin):
    response = project.send(origin=origin, json={"tool_name": "order_snack", "values": SNACK})
    assert response.status_code == 403
    assert project.rows() == []


# --- the agent
def test_the_answer_for_the_agent_has_no_more_fields_than_before(project):
    project.write(t="def t(n: int): return 1 / n\n")
    assert project.use("order_snack", SNACK) == {
        "ok": True, "tool_name": "order_snack", "title": "登記點心", "result": "已登記：小明，雞蛋糕"}
    assert project.use("t", {"n": 0}) == {
        "ok": False, "error": "tool_failed", "tool_name": "t", "title": "t", "file": "tools/t.py", "line": 1,
        "message": "工具「t」執行時出錯。tools/t.py 第 1 行：ZeroDivisionError: division by zero\n"
                   "它可能已經做了一部分。不要自己再試一次，請先告訴使用者。"}
