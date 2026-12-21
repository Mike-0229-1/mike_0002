"""The 聊天對象: who the chat on the right talks to (docs/design/make-agent.md, sections 2.7 and 11.5)."""

import json

import pytest
from clients import another_computer, this_computer
from test_agent_list import MADE, PIRATE, RECORD, TEACHER, a_list, project  # noqa: F401  (project is a fixture)

from shell import agent_files, server


def choose(app_id, **more):
    return this_computer().post("/api/chat/partner", json={"app_id": app_id, **more})


def partner():
    return this_computer().get("/api/chat/partner").json()["partner"]


def chat_file(project):  # noqa: F811
    return project.agents.parent / ".vcstage" / "chat.json"


def asked(project):  # noqa: F811
    """The App of each question in the chat."""
    return [app_id for _space, app_id, _session in project.asked("run_sse")]


@pytest.fixture
def two(project):  # noqa: F811
    project.write(a_list(PIRATE, TEACHER))
    return project


def test_the_chat_and_its_sessions_and_its_test_follow_the_choice(two):
    assert partner()["name"] == "海盜店長"
    assert choose(81).json()["partner"]["name"] == "出題老師"

    two.chat()
    two.chat(test=True)
    this_computer().get("/api/sessions")
    this_computer().get("/api/connection")
    assert asked(two) == [81, 81]
    assert two.asked("list_sessions") == [(2, 81)] and two.asked("check_connection") == [(2, 81)]
    status = two.status()
    assert (status["agent"], status["app_id"], status["partner"]) == ("出題老師", "81", "ok")


def test_a_choice_is_only_in_chat_json_and_the_pages_keep_their_agents(two, monkeypatch):
    before = two.agents.read_bytes()
    choose(81)
    assert two.agents.read_bytes() == before
    saved = json.loads(chat_file(two).read_text(encoding="utf-8"))
    assert saved == {"base_url": "http://platform.test", "account": "student@example.com", "space_id": 2,
                     "agent_id": None, "app_id": 81, "name": "出題老師"}

    questions = []

    async def ask(_client, _space, app_id, *_more):
        questions.append(app_id)
        return "啊哈"
    monkeypatch.setattr(server.page_question, "ask", ask)
    assert this_computer().post("/api/agent/ask", json={"question": "推薦"}).json()["agent"] == "海盜店長"
    assert questions == [76]


def test_each_agent_has_its_own_open_session(two):
    two.chat()
    choose(81)
    assert this_computer().get("/api/sessions").json()["current"] is None
    two.chat()
    choose(76)
    assert this_computer().get("/api/sessions").json()["current"] is None
    this_computer().post("/api/session/open", json={"session_id": "s1"})   # the screen opens the newest one
    two.chat()
    assert two.asked("run_sse") == [(2, 76, "s1"), (2, 81, "s2"), (2, 76, "s1")]
    assert two.asked("delete_session") == []


@pytest.mark.parametrize("busy", [("reply", ("r1", object())), ("messages", 1)], ids=["a reply", "a new message"])
def test_nobody_changes_the_agent_during_a_reply(two, monkeypatch, busy):
    monkeypatch.setattr(server.STATE, *busy)
    answer = choose(81)
    assert (answer.status_code, answer.json()["code"]) == (409, "chat_running")
    assert "停止" in answer.json()["error"]
    monkeypatch.undo()
    assert not chat_file(two).exists()


# --- nobody chose yet


def test_the_first_one_is_the_default_agent_and_a_new_default_does_not_change_the_chat(two):
    two.chat()
    two.write(a_list(PIRATE, TEACHER, default="出題老師"))
    two.chat()
    assert asked(two) == [76, 76]


def test_without_a_default_it_is_the_first_one_of_the_list(project):  # noqa: F811
    project.write(a_list(TEACHER, PIRATE, default=""))
    project.chat()
    assert asked(project) == [81]


def test_an_old_project_with_only_env_has_a_chat_and_no_choice(project):  # noqa: F811
    assert this_computer().get("/api/chat/partner").json() == {"partner": None, "agents": []}
    assert project.chat()[-1] == {"done": True}
    assert asked(project) == [74]
    assert choose(76).status_code == 404
    assert not chat_file(project).exists()


@pytest.mark.parametrize("name, value", [("MITAC_EMAIL", "other@example.com"), ("MITAC_BASE_URL", "http://b.test")])
def test_the_choice_counts_only_for_one_account_and_one_platform(two, monkeypatch, name, value):
    choose(81)
    monkeypatch.setenv(name, value)
    assert partner()["name"] == "海盜店長"


@pytest.mark.parametrize("content", ["{", "[]", '{"app_id": "x"}'])
def test_a_broken_chat_json_counts_as_no_choice(two, content):
    choose(81)
    chat_file(two).write_text(content, encoding="utf-8")
    assert partner()["name"] == "海盜店長"
    assert choose(81).status_code == 200 and partner()["name"] == "出題老師"


# --- the agent is not there any more


def test_an_agent_that_left_the_project_is_gone_and_nobody_takes_its_place(two):
    choose(81)
    two.write(a_list(PIRATE))
    status = two.status()
    assert (status["partner"], status["agent"], status["app_id"], status["no_agent"]) == ("gone", "出題老師", "", False)
    [answer] = two.chat()
    assert answer["code"] == "config" and answer["error"].startswith("「出題老師」不在了。請換一個人聊")
    listed = this_computer().get("/api/sessions")
    assert (listed.status_code, listed.json()["code"]) == (400, "partner_gone")
    assert two.platform.calls == []
    assert [agent["name"] for agent in this_computer().get("/api/chat/partner").json()["agents"]] == ["海盜店長"]

    choose(76)
    two.chat()
    assert asked(two) == [76]


def test_a_new_name_keeps_the_agent(two):
    choose(81)
    two.write(a_list(PIRATE, {**TEACHER, "name": "考試老師"}))
    assert (partner()["name"], partner()["state"]) == ("考試老師", "ok")


def test_another_agent_with_the_same_name_does_not_take_the_chat(two):
    choose(81)
    two.write(a_list(PIRATE, {**TEACHER, "app_id": 90}))
    assert (partner()["state"], partner()["new"]["app_id"]) == ("replaced", 90)
    two.chat()
    choose(90)
    assert partner()["state"] == "ok"
    two.chat()
    assert asked(two) == [81, 90]


def test_a_new_app_of_the_same_agent_goes_on(project):  # noqa: F811
    project.write(a_list(MADE, default=""))
    choose(90)
    project.write(a_list({**MADE, "app_id": 95}, default=""))
    project.chat()
    assert asked(project) == [95]


# --- more


def test_an_agent_that_is_made_but_not_in_the_list_can_chat(two):
    agent_files.write_record(two.agents.parent, "snack", RECORD)
    assert choose(90).json()["partner"] == {"name": "點心師傅", "agent_id": 104, "app_id": 90, "state": "ok"}
    two.chat()
    assert asked(two) == [90]
    assert (2, 90) in server.apps_of_project()   # 測試連線 leaves temporary Sessions there too
    assert two.read() == a_list(PIRATE, TEACHER)


def test_only_an_agent_of_the_project_can_be_chosen(two):
    assert choose(999).status_code == 404
    assert not chat_file(two).exists()


def test_a_message_from_a_screen_with_another_agent_is_not_sent(two):
    choose(81)   # in another tab
    [answer] = two.chat(app_id=76)
    assert answer == {"error": "你在另一個分頁換人了。請再看一次和誰聊。", "code": "partner_changed"}
    assert two.platform.calls == []
    assert two.chat(app_id=81)[-1] == {"done": True}


def test_a_choice_needs_a_login_and_this_computer(two, monkeypatch):
    assert another_computer().get("/api/chat/partner").json()["code"] == "not_this_computer"
    assert another_computer().post("/api/chat/partner", json={"app_id": 81}).json()["code"] == "not_this_computer"
    monkeypatch.setattr(server.STATE, "client", None)
    assert choose(81).status_code == 401
    assert not chat_file(two).exists()
