"""The tools of an agent (docs/design/make-agent.md, section 6.4): the rules, 接上工具, and vans-mcp 全部."""

import json

import pytest
from window_project import FIELDS, folder, platform, project, row  # noqa: F401 (fixtures)

from shell import agent_files, agent_tools, server
from shell.agent_tools import merge

MY, ALL = "我的工具", "vans-mcp 全部"
MINE = ["list_my_tools", "use_my_tool"]
EVERY = [*MINE, "calendar", "send_email"]
MCP = {"id": 3, "mcp_name": "老師的工具", "url": "https://mcp.vanscoding.com/mcp"}
NOT_AUTHORIZED = {("GET", "/3/tools"): (428, {})}
DOWN = {("GET", "/3/tools"): (500, {"detail": "down"})}
CONNECT = [{"text": "接上工具", "do": "send"}, {"text": "修改", "do": "edit"}, {"text": "刪除", "do": "delete"}]


def vans(*names, **more):
    return {"mcp_id": 3, "tool_filter": list(names), **more}


# --- the rules 1 to 6


def test_an_agent_with_no_vans_mcp_gets_an_entry():
    merged = merge({"mcps": [{"mcp_id": 9}]}, 3, MINE)
    assert merged.tools == {"mcps": [{"mcp_id": 9}, vans(*MINE)]}
    assert (merged.added, merged.made_entry) == (tuple(MINE), True)


def test_the_names_of_vcstage_change_and_the_ones_of_the_student_stay():
    merged = merge({"mcps": [vans("weather", *EVERY)]}, 3, MINE, ours=EVERY)
    assert merged.tools == {"mcps": [vans("weather", *MINE)]}
    assert merged.added == tuple(MINE)


def test_a_name_that_the_student_added_is_not_of_vcstage():
    merged = merge({"mcps": [vans("calendar")]}, 3, EVERY)
    assert merged.tools == {"mcps": [vans("calendar", *MINE, "send_email")]}
    assert (merged.added, merged.made_entry) == ((*MINE, "send_email"), False)


@pytest.mark.parametrize("entry", [{"mcp_id": 3}, {"mcp_id": 3, "tool_filter": []}])
def test_an_entry_that_does_not_say_its_tools_does_not_change(entry):
    assert merge({"mcps": [entry]}, 3, MINE) is None


def test_a_tool_filter_is_never_empty():
    tools = {"mcps": [{"mcp_id": 9}, vans(*MINE)]}
    assert merge(tools, 3, [], ours=MINE, made_entry=True).tools == {"mcps": [{"mcp_id": 9}]}
    assert merge(tools, 3, [], ours=MINE, made_entry=False).tools == tools
    assert merge({}, 3, []).tools == {}


def test_everything_else_stays_as_it_is():
    tools = {"agents": [{"id": 5}], "apis": [7], "mcps": [{"mcp_id": 9, "x": 1}, vans("a", require_confirmation=True)],
             "other": {"y": 2}}
    before = json.dumps(tools)
    assert merge(tools, 3, MINE).tools == {
        **tools, "mcps": [{"mcp_id": 9, "x": 1}, vans("a", *MINE, require_confirmation=True)]}
    assert json.dumps(tools) == before


# --- an agent on the platform


class Agent:
    """An agent that this project made, and the student who gives it tools."""

    def __init__(self, project, platform, **fields):
        self.project, self.platform = project, platform
        made = project.make(**fields)
        assert made["ok"], made
        self.file, self.number, self.made = made["file"], made["agent_id"], made
        platform.sent.clear()

    @property
    def tools(self):
        return self.platform.agents[self.number].get("tools")

    @tools.setter
    def tools(self, tools):
        self.platform.agents[self.number]["tools"] = tools

    def record(self, *keys):
        record = agent_files.read_record(self.project.root, self.file)
        return tuple(record[key] for key in keys or ("mcp_id", "tool_names", "made_mcp_entry", "tools_waiting"))

    def connect(self):
        plan = self.project.plan("send", self.file)
        assert plan["window"] == "connect"
        return self.project.answer(plan, "go_on")

    def save(self, **changes):
        return self.project.answer(self.project.plan("edit", self.file), "save", fields={**FIELDS, **changes})

    def again(self):
        return self.project.answer(self.project.plan("send", self.file), "go_on")

    def sent(self):
        """The body of each PUT for this agent. Nothing else was sent."""
        assert all(method == "PUT" and path.endswith(f"/agents/{self.number}") for method, path, _ in self.platform.sent)
        return [body for _, _, body in self.platform.sent]


@pytest.fixture
def vans_mcp(platform):
    platform.mcp_servers, platform.mcp_tools = [MCP], {3: EVERY}


@pytest.fixture
def waiting(project, platform, vans_mcp):
    """Made before the student authorized vans-mcp."""
    platform.failures.update(NOT_AUTHORIZED)
    agent = Agent(project, platform)
    platform.failures.clear()
    return agent


@pytest.fixture
def connected(project, platform, vans_mcp):
    return Agent(project, platform)


@pytest.fixture
def with_all(project, platform, vans_mcp):
    return Agent(project, platform, tools=ALL)


def work():
    return agent_files.all_work(server.this_place())


def unhealthy(platform, is_bad):
    def refuse(method, path, _body):
        if path.endswith("/health") and is_bad(json.dumps(next(iter(platform.agents.values())).get("tools") or {})):
            return 400, {"error_type": "MCPConnectionError"}
    platform.refuse = refuse


# --- 接上工具


def test_after_the_authorization_the_agent_gets_my_tools(waiting):
    assert waiting.made["notes"] == [agent_tools.NOT_AUTHORIZED] and "再按「接上工具」" in agent_tools.NOT_AUTHORIZED
    shown = row(check=True)
    assert (shown["state"], shown["buttons"]) == ("tools_waiting", CONNECT)
    assert shown["notes"] == ["它可以聊天，但是還沒接上工具。請按「接上工具」。"]
    result = waiting.connect()
    assert (result["ok"], result["notes"], result["tools_waiting"]) == (True, [], False)
    assert waiting.sent() == [{"tools": {"mcps": [vans(*MINE)]}}]
    assert waiting.record() == (3, MINE, True, False) and work() == []
    assert row(check=True)["state"] == "latest"


@pytest.mark.parametrize("change, reason", [
    (lambda fake: fake.failures.update(DOWN), agent_tools.TOOLS_UNREACHABLE),
    (lambda fake: fake.mcp_tools.update({3: ["calendar"]}), agent_tools.NO_MY_TOOLS),
    (lambda fake: fake.mcp_servers.clear(), agent_tools.NO_VANS_MCP)])
def test_when_it_still_does_not_work_the_reason_is_the_new_one(waiting, platform, change, reason):
    change(platform)
    result = waiting.connect()
    assert (result["ok"], result["notes"], result["tools_waiting"]) == (True, [reason], True)
    assert waiting.sent() == [] and waiting.record() == (None, [], False, True)
    shown = row(check=True)
    assert (shown["state"], shown["notes"], shown["buttons"]) == ("tools_waiting", [reason], CONNECT)


def test_a_newer_file_is_shown_before_it_goes_out_with_the_tools(waiting, project):
    settings = agent_files.Settings(**{**FIELDS, "personality": "新的"})
    agent_files.settings_path(project.root, waiting.file).write_text(agent_files.as_text(settings), encoding="utf-8")
    plan = project.plan("send", waiting.file)
    assert (plan["window"], plan["fields"]["personality"], waiting.sent()) == ("review", "新的", [])
    assert project.answer(plan, "send")["ok"]
    assert waiting.sent() == [{"instruction": "新的"}, {"tools": {"mcps": [vans(*MINE)]}}]
    assert row(check=True)["state"] == "latest"


def test_the_window_changes_nothing(waiting, project):
    before = project.files()
    plan = project.plan("send", waiting.file)
    assert (plan["ok"], plan["window"], plan["name"], plan["kind"]) == (True, "connect", "海盜店長", "update")
    assert project.files() == before and waiting.sent() == []


def test_an_agent_that_somebody_changed_on_the_platform_gets_nothing(waiting, project, platform):
    plan = project.plan("send", waiting.file)
    platform.agents[waiting.number]["instruction"] = "組員改的"
    before = project.files()
    assert project.answer(plan, "go_on")["code"] == "platform_moved"
    assert project.files() == before and waiting.sent() == []


def test_an_interruption_does_not_forget_what_vcstage_added(waiting, platform):
    def refuse(method, _path, _body):
        if method == "PUT":
            platform.failures["GET", f"/agents/{waiting.number}"] = (500, {})
    platform.refuse = refuse
    assert waiting.connect()["code"] == "not_sure"
    platform.failures.clear()
    platform.failures.update(NOT_AUTHORIZED)   # the tools are there, so nobody needs the list
    assert row(check=False)["state"] == "tools_waiting"
    assert waiting.connect()["notes"] == []
    assert waiting.record() == (3, MINE, True, False) and len(waiting.sent()) == 1


# --- the merge on the platform


def test_the_tools_of_the_student_stay(waiting):
    waiting.tools = {"agents": [{"id": 5}], "mcps": [{"mcp_id": 9}, vans("calendar", "list_my_tools")]}
    assert waiting.connect()["notes"] == []
    assert waiting.tools == {"agents": [{"id": 5}], "mcps": [{"mcp_id": 9}, vans("calendar", *MINE)]}
    assert waiting.record() == (3, ["use_my_tool"], False, False)


def test_an_entry_with_no_names_is_not_changed_and_nothing_waits(waiting):
    waiting.tools = {"mcps": [{"mcp_id": 3}]}
    result = waiting.connect()
    assert (result["notes"], result["tools_waiting"]) == ([agent_tools.TOOLS_UNCLEAR], False)
    assert waiting.sent() == [] and waiting.record() == (None, [], False, False)


def test_a_student_who_added_the_same_tools_has_them_connected(waiting):
    waiting.tools = {"mcps": [vans(*MINE)]}
    assert waiting.connect()["notes"] == []
    assert waiting.sent() == [] and waiting.record() == (3, [], False, False)
    assert row(check=False)["notes"] == []


def test_tools_that_get_lost_are_put_back_once(waiting, platform):
    waiting.tools = {"mcps": [{"mcp_id": 9, "tool_filter": ["weather", "news"]}]}
    platform.store = lambda item: {"tools": {"mcps": item["tools"]["mcps"][1:]}}   # each time the first one is lost
    result = waiting.connect()
    assert "少了它原來的工具：weather、news" in result["notes"][0] and "現在還少：weather、news" in result["notes"][0]
    assert len(waiting.sent()) == 2 and result["tools_waiting"]


def test_tools_that_were_not_stored_wait(waiting, platform):
    platform.store = lambda item: {}
    result = waiting.connect()
    assert (result["notes"], result["tools_waiting"]) == ([agent_tools.TOOLS_NOT_STORED], True)
    assert waiting.record() == (None, [], False, True)


def test_a_put_with_an_error_shows_the_details(waiting, platform):
    platform.failures["PUT", f"/agents/{waiting.number}"] = (500, {"detail": "down"})
    result = waiting.connect()
    assert (result["notes"], result["tools_waiting"]) == ([agent_tools.TOOLS_UNREACHABLE], True)
    assert result["details"]["platform_says"] == "down"


# --- health


def test_tools_that_break_the_agent_go_back_to_the_ones_from_before(waiting, platform):
    before = {"mcps": [vans("calendar")]}
    waiting.tools = before
    unhealthy(platform, lambda tools: "use_my_tool" in tools)
    result = waiting.connect()
    assert (result["notes"], result["tools_waiting"]) == ([agent_tools.TOOLS_TAKEN_OUT], True)
    assert waiting.tools == before and waiting.record() == (None, [], False, True)


def test_tools_that_cannot_be_taken_out(waiting, platform):
    unhealthy(platform, lambda tools: "use_my_tool" in tools)
    platform.store = lambda item: {} if item["tools"] == {"mcps": []} else item
    assert waiting.connect()["code"] == "tools_stuck"
    waiting.tools = {"mcps": []}   # the student took them out in Agent Builder
    platform.sent.clear()
    assert waiting.connect()["notes"] == [agent_tools.TOOLS_TAKEN_OUT]
    assert waiting.sent() == [] and work() == []


def test_an_agent_that_was_not_healthy_before_keeps_the_tools(waiting, platform):
    unhealthy(platform, lambda tools: True)
    result = waiting.connect()
    assert (result["notes"], result["tools_waiting"]) == ([agent_tools.STILL_UNHEALTHY], False)
    assert waiting.tools == {"mcps": [vans(*MINE)]}


def test_a_health_check_with_no_answer_keeps_the_tools(waiting, platform):
    platform.failures["GET", "/health"] = (500, {})
    assert waiting.connect()["notes"] == [agent_tools.HEALTH_UNKNOWN]
    assert waiting.tools == {"mcps": [vans(*MINE)]}


# --- vans-mcp 全部


def test_a_new_agent_with_all_tools_has_each_name(with_all):
    assert with_all.made["notes"] == []
    assert with_all.tools == {"mcps": [vans(*EVERY)]}
    assert with_all.record() == (3, EVERY, True, False)
    assert with_all.record("sent")[0]["tools"] == ALL


@pytest.mark.parametrize("failures, code", [(NOT_AUTHORIZED, "need_auth"), (DOWN, "tools_unreachable")])
def test_all_tools_without_their_list_makes_nothing(project, platform, vans_mcp, failures, code):
    platform.failures.update(failures)
    before = project.files()
    result = project.make(tools=ALL)
    assert (result["code"], result["file"]) == (code, None)
    assert project.files() == before and platform.sent == []


@pytest.mark.parametrize("failures, code", [(NOT_AUTHORIZED, "need_auth"), (DOWN, "tools_unreachable")])
def test_a_change_to_all_tools_without_their_list_sends_nothing(connected, project, platform, failures, code):
    plan, before = project.plan("edit", connected.file), project.files()
    platform.failures.update(failures)
    result = project.answer(plan, "save", fields={**FIELDS, "personality": "新的", "tools": ALL})
    assert result["code"] == code and "saved" not in result
    assert project.files() == before and connected.sent() == []
    platform.failures.clear()
    assert project.answer(plan, "save", fields={**FIELDS, "personality": "新的", "tools": ALL})["ok"]
    assert connected.sent() == [{"instruction": "新的"}, {"tools": {"mcps": [vans(*EVERY)]}}]


def test_from_all_back_to_my_tools_takes_out_only_what_vcstage_added(connected):
    connected.tools = {"mcps": [vans(*MINE, "calendar"), {"mcp_id": 9}]}   # the student added calendar
    assert connected.save(tools=ALL)["notes"] == []
    assert connected.record() == (3, [*MINE, "send_email"], True, False)
    assert connected.save(tools=MY)["notes"] == []
    assert connected.tools == {"mcps": [vans(*MINE, "calendar"), {"mcp_id": 9}]}
    assert connected.record() == (3, MINE, True, False)
    assert all("tools" in body and len(body) == 1 for body in connected.sent())


def test_tools_that_the_platform_does_not_take_out_stay_in_the_record(with_all, platform):
    platform.store = lambda item: {}
    result = with_all.save(tools=MY)
    assert result["ok"] and "平台沒有拿掉這些工具：calendar、send_email。" in result["notes"][0]
    assert with_all.record() == (3, EVERY, True, False)


def test_all_tools_that_break_the_agent_give_my_tools_back(connected, platform):
    unhealthy(platform, lambda tools: "calendar" in tools)
    assert connected.save(tools=ALL)["notes"] == [agent_tools.TOOLS_PUT_BACK]
    assert connected.tools == {"mcps": [vans(*MINE)]}
    assert connected.record() == (3, MINE, True, True)


def test_another_choice_after_an_interruption(connected, platform):
    """The first PUT arrived, and nobody could read it. Then the student takes 我的工具 again."""
    def refuse(method, _path, _body):
        if method == "PUT":
            platform.failures["GET", f"/agents/{connected.number}"] = (500, {})
    platform.refuse = refuse
    assert connected.save(tools=ALL)["code"] == "not_sure"
    platform.failures.clear()
    platform.refuse = lambda *_: None
    assert row(check=False)["state"] == "half_updated"
    assert connected.again()["ok"]
    assert connected.record() == (3, EVERY, True, False)
    assert connected.save(tools=MY)["ok"] and connected.tools == {"mcps": [vans(*MINE)]}


def test_an_update_without_a_change_of_the_tools_does_not_send_them(connected):
    assert connected.save(personality="新的")["ok"]
    assert connected.sent() == [{"instruction": "新的"}]


def test_an_update_of_a_waiting_agent_sends_its_text_also_without_the_tools(waiting, platform):
    platform.failures.update(NOT_AUTHORIZED)
    assert waiting.save(personality="新的")["notes"] == [agent_tools.NOT_AUTHORIZED]
    assert waiting.sent() == [{"instruction": "新的"}]
    platform.failures.clear()
    assert waiting.save(personality="更新的")["notes"] == []
    assert waiting.tools == {"mcps": [vans(*MINE)]}


# --- what the student sees


def test_the_confirmation_of_the_student_stays_and_the_window_says_what_it_means(connected, project):
    assert project.plan("edit", connected.file)["notes"] == []
    connected.tools = {"mcps": [vans(*MINE, require_confirmation=True)]}
    assert project.plan("edit", connected.file)["notes"] == [agent_tools.NEEDS_CONFIRMATION]
    assert connected.save(tools=ALL)["notes"] == [agent_tools.NEEDS_CONFIRMATION]
    assert connected.tools == {"mcps": [vans(*EVERY, require_confirmation=True)]}


def test_the_form_has_the_name_of_the_first_tool_of_the_project(project):
    assert project.plan("create")["my_tool"] is None
    (project.root / "tools").mkdir()
    (project.root / "tools" / "a_plain.py").write_text("def a_plain():\n    return 1\n", encoding="utf-8")
    (project.root / "tools" / "order_snack.py").write_text(
        'from shell import tool\n\n\n@tool("登記點心")\ndef order_snack(name: str) -> str:\n    """登記。"""\n    return name\n',
        encoding="utf-8")
    assert project.plan("create")["my_tool"] == "登記點心"
