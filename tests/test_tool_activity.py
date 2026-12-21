"""The agent 動態 of the 我的工具: what /api/chat sends to the browser when the agent uses a tool of the student.

The events are made by hand (VC-403). The platform document does not say if a functionCall has args,
so the tests also have calls with no args, and args that come in a later event.
"""

import json
from pathlib import Path

import pytest
from test_reply_stream import chat, event, mock_platform, no_agent_list, platform  # noqa: F401  (fixtures)

from shell import server

REPO = Path(__file__).resolve().parent.parent
ORDER_SNACK = '''\
from shell import tool


@tool("登記點心")
def order_snack(name: str, snack: str) -> str:
    """幫一位同學登記一份點心。

    name: 名字
    snack: 點心
    """
    return f"已登記：{name}，{snack}"
'''
SNACK_ARGS = {"tool_name": "order_snack", "values": {"name": "小明", "snack": "雞蛋糕"}}


@pytest.fixture(autouse=True)
def tools(tmp_path, monkeypatch):
    """The tools/ folder of a project with the tool order_snack."""
    folder = tmp_path / "tools"
    folder.mkdir()
    (folder / "order_snack.py").write_text(ORDER_SNACK, encoding="utf-8")
    monkeypatch.setattr(server, "ROOT", tmp_path)
    return folder


def call(name, **more):
    """One platform event with one functionCall."""
    return event([{"functionCall": {"name": name, **more}}])


def activity(tool, text):
    return {"activity": "tool", "tool": tool, "text": text}


def test_use_my_tool_shows_the_chinese_name_of_the_tool(platform):  # noqa: F811
    platform.lines = call("use_my_tool", args=SNACK_ARGS)

    assert chat() == [activity("use_my_tool", "正在使用：登記點心"), {"done": True}]


def test_a_direct_tool_with_my_before_its_name_shows_the_chinese_name(platform):  # noqa: F811
    platform.lines = call("my_order_snack", args={"name": "小明", "snack": "雞蛋糕"})

    assert chat() == [activity("my_order_snack", "正在使用：登記點心"), {"done": True}]


def test_list_my_tools_shows_that_the_agent_looks_at_the_tools(platform):  # noqa: F811
    platform.lines = call("list_my_tools", args={})

    assert chat() == [activity("list_my_tools", "正在看我的工具"), {"done": True}]


@pytest.mark.parametrize("more", [{}, {"args": None}, {"args": {}}, {"args": "order_snack"},
                                  {"args": {"tool_name": None}}, {"args": {"tool_name": ["order_snack"]}}])
def test_use_my_tool_with_no_tool_name_shows_my_tools(platform, more):  # noqa: F811
    platform.lines = call("use_my_tool", **more)

    assert chat() == [activity("use_my_tool", "正在使用：我的工具"), {"done": True}]


def test_args_that_come_later_give_the_name_of_the_tool(platform):  # noqa: F811
    platform.lines = call("use_my_tool") + call("use_my_tool", args=SNACK_ARGS)

    assert chat() == [activity("use_my_tool", "正在使用：我的工具"),
                      activity("use_my_tool", "正在使用：登記點心"), {"done": True}]


@pytest.mark.parametrize("ids", [({}, {}), ({"id": "c1"}, {"id": "c1"}), ({}, {"id": "c1"})])
@pytest.mark.parametrize("name", ["use_my_tool", ""])
def test_a_later_event_of_the_call_with_no_args_keeps_the_name_of_the_tool(platform, ids, name):  # noqa: F811
    platform.lines = call("use_my_tool", args=SNACK_ARGS, **ids[0]) + call(name, **ids[1])

    assert chat() == [activity("use_my_tool", "正在使用：登記點心"), {"done": True}]


@pytest.mark.parametrize("late", [{"args": SNACK_ARGS}, {"name": None, "args": SNACK_ARGS},
                                  {"name": "", "args": SNACK_ARGS}])
def test_late_args_with_no_function_name_complete_the_line_of_the_call(platform, late):  # noqa: F811
    platform.lines = call("use_my_tool") + event([{"functionCall": late}])

    assert chat() == [activity("use_my_tool", "正在使用：我的工具"),
                      activity("use_my_tool", "正在使用：登記點心"), {"done": True}]


def test_late_args_of_another_tool_with_no_function_name_keep_its_name(platform):  # noqa: F811
    platform.lines = call("web_search") + call("", args={"q": "天氣"})

    assert chat() == [{"activity": "tool", "tool": "web_search"}, {"done": True}]


def test_args_that_come_before_the_function_name_show_no_empty_name(platform):  # noqa: F811
    platform.lines = call("", args=SNACK_ARGS) + call("use_my_tool")

    assert chat() == [activity("use_my_tool", "正在使用：登記點心"), {"done": True}]


def test_the_ids_tell_which_of_two_calls_a_late_event_completes(platform):  # noqa: F811
    platform.lines = (event([{"functionCall": {"name": "use_my_tool", "id": "c1"}},
                             {"functionCall": {"name": "web_search", "id": "c2"}}])
                      + call("", id="c1", args=SNACK_ARGS))

    assert chat() == [activity("use_my_tool", "正在使用：我的工具"), {"activity": "tool", "tool": "web_search"},
                      activity("use_my_tool", "正在使用：登記點心"), {"done": True}]


@pytest.mark.parametrize("ids", [({}, {}), ({"id": "c1"}, {"id": "c2"})])
def test_a_tool_name_with_no_function_name_and_no_id_belongs_to_use_my_tool(platform, ids):  # noqa: F811
    platform.lines = (call("use_my_tool", **ids[0]) + call("web_search", **ids[1])
                      + event([{"functionCall": {"args": SNACK_ARGS}}]))

    assert chat() == [activity("use_my_tool", "正在使用：我的工具"), {"activity": "tool", "tool": "web_search"},
                      activity("use_my_tool", "正在使用：登記點心"), {"done": True}]


ANSWER = {"functionResponse": {"name": "use_my_tool", "response": {"result": "好"}}}


def test_the_result_of_another_tool_does_not_end_the_call(platform):  # noqa: F811
    platform.lines = (call("use_my_tool", args=SNACK_ARGS) + call("web_search")
                      + event([{"functionResponse": {"name": "web_search", "response": {}}}]) + call("use_my_tool"))

    assert chat() == [activity("use_my_tool", "正在使用：登記點心"), {"activity": "tool", "tool": "web_search"},
                      {"activity": "thinking"}, activity("use_my_tool", "正在使用：登記點心"), {"done": True}]


@pytest.mark.parametrize("lines, between", [
    (call("use_my_tool", args=SNACK_ARGS) + event([ANSWER]) + call("use_my_tool"), [{"activity": "thinking"}]),
    (call("use_my_tool", args=SNACK_ARGS) + event([ANSWER], mode="hide") + call("use_my_tool"), []),
    (call("use_my_tool", args=SNACK_ARGS) + event([{"functionResponse": {"response": {}}}]) + call("use_my_tool"),
     [{"activity": "thinking"}]),
    (call("use_my_tool", args=SNACK_ARGS, id="c1") + call("use_my_tool", id="c2"), []),
    (event([{"functionCall": {"name": "use_my_tool", "args": SNACK_ARGS}},
            {"functionCall": {"name": "use_my_tool"}}]), [])])
def test_a_new_call_with_no_args_does_not_get_the_name_of_the_last_one(platform, lines, between):  # noqa: F811
    platform.lines = lines

    assert chat() == [activity("use_my_tool", "正在使用：登記點心"), *between,
                      activity("use_my_tool", "正在使用：我的工具"), {"done": True}]


@pytest.mark.parametrize("name, args", [("use_my_tool", {"tool_name": "no_such_tool"}),
                                        ("use_my_tool", {"tool_name": "../tools/order_snack"}),
                                        ("my_calendar", {}), ("order_snack", {}), ("web_search", {"q": "天氣"}),
                                        ("web_search", {"tool_name": "order_snack"})])
def test_a_tool_that_is_not_found_and_another_tool_keep_the_name_of_the_event(platform, name, args):  # noqa: F811
    platform.lines = call(name, args=args)

    assert chat() == [{"activity": "tool", "tool": name}, {"done": True}]


@pytest.mark.parametrize("content", [b"def order_snack(:\n", b"\xff\xfe\x00", b""])
def test_a_broken_tool_shows_its_english_name_and_the_reply_goes_on(platform, tools, content):  # noqa: F811
    (tools / "order_snack.py").write_bytes(content)
    platform.lines = call("use_my_tool", args=SNACK_ARGS) + event([{"text": "登記好了"}])

    assert chat() == [activity("use_my_tool", "正在使用：order_snack"), {"delta": "登記好了"}, {"done": True}]


def test_another_broken_tool_does_not_change_the_name(platform, tools):  # noqa: F811
    (tools / "a_broken_tool.py").write_text("def (", encoding="utf-8")
    platform.lines = call("use_my_tool", args=SNACK_ARGS)

    assert chat() == [activity("use_my_tool", "正在使用：登記點心"), {"done": True}]


def test_tools_that_nobody_can_read_do_not_stop_the_reply(platform, tools, monkeypatch):  # noqa: F811
    is_file = Path.is_file

    def no_access(self, *args, **options):
        if self.parent == tools:
            raise PermissionError(13, "Permission denied")
        return is_file(self, *args, **options)

    monkeypatch.setattr(Path, "is_file", no_access)
    platform.lines = call("use_my_tool", args=SNACK_ARGS) + event([{"text": "登記好了"}])

    assert chat() == [{"activity": "tool", "tool": "use_my_tool"}, {"delta": "登記好了"}, {"done": True}]


@pytest.mark.parametrize("name, args", [("use_my_tool", SNACK_ARGS), ("my_order_snack", SNACK_ARGS["values"]),
                                        ("use_my_tool", {"values": SNACK_ARGS["values"]})])
def test_the_values_do_not_go_to_the_browser(platform, name, args):  # noqa: F811
    platform.lines = call(name, args=args)

    sent = json.dumps(chat(), ensure_ascii=False)

    assert "正在使用" in sent
    assert "小明" not in sent and "雞蛋糕" not in sent


def test_the_mock_mode_shows_the_tool_of_the_template(mock_platform, tools, monkeypatch):  # noqa: F811
    from shell import mock
    monkeypatch.setattr(mock, "STEP_SECONDS", 0)
    monkeypatch.setattr(server, "ROOT", REPO)

    assert activity("use_my_tool", "正在使用：新增筆記") in chat("幫我加一筆")
