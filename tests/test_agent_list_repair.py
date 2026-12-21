"""Repair the agent 名單: an App that this account cannot use, and a broken agents.json
(docs/design/page-question.md, sections 4.2 and 4.3)."""

import os
import subprocess
from pathlib import Path

import pytest
from clients import another_computer, this_computer
from test_agent_list import MADE, PIRATE, RECORD, TEACHER, FakeClient, a_list, project  # noqa: F401 (project is a fixture)

from shell import agent_files, server
from shell.mitac import ForbiddenError, NetworkError, NotFoundError

ROOT = Path(__file__).resolve().parent.parent
BROKEN_TEXT = "{ 壞掉的內容"


# --- a broken agents.json (section 4.3)


def rebuild(*agents, default="海盜店長"):
    """儲存 after 重新建立名單."""
    return this_computer().post("/api/agents", json={"space_id": 2, "default": default, "agents": list(agents),
                                                     "rebuild": True})


def files(project):
    """The text of agents.json and of each file that VCStage put next to it."""
    return {file.name: file.read_text(encoding="utf-8") for file in project.agents.parent.glob("agents*")}


def test_a_rebuilt_list_keeps_the_broken_file_as_bak(project):
    project.write(BROKEN_TEXT)

    saved = rebuild(PIRATE)

    assert (saved.status_code, saved.json()["backup"]) == (200, "agents.json.bak")
    assert project.read() == a_list(PIRATE)
    assert files(project).keys() == {"agents.json", "agents.json.bak"}
    assert files(project)["agents.json.bak"] == BROKEN_TEXT
    assert project.chat()[-1] == {"done": True}


def test_a_save_without_rebuild_leaves_the_broken_file(project):
    project.write(BROKEN_TEXT)
    refused = project.save(PIRATE)
    assert refused.status_code == 400 and "重新建立名單" in refused.json()["error"]
    assert files(project) == {"agents.json": BROKEN_TEXT}


def test_a_later_bak_gets_a_number_and_the_old_ones_stay(project):
    for text in ("{ 1", "{ 2", "{ 3"):
        project.write(text)
        assert rebuild(PIRATE).status_code == 200
    kept = files(project)
    assert [kept.pop(name) for name in ("agents.json.bak", "agents.json.bak.2", "agents.json.bak.3")] == \
        ["{ 1", "{ 2", "{ 3"]
    assert kept.keys() == {"agents.json"}


def test_a_refused_rebuild_leaves_the_broken_file(project):
    project.write(BROKEN_TEXT)
    assert rebuild(PIRATE, PIRATE).status_code == 400
    assert files(project) == {"agents.json": BROKEN_TEXT}


def test_a_rebuild_that_cannot_write_leaves_the_broken_file(project, monkeypatch):
    project.write(BROKEN_TEXT)

    def refuse(*_):
        raise PermissionError(13, "Permission denied")
    monkeypatch.setattr(os, "replace", refuse)
    assert rebuild(PIRATE).status_code == 500
    assert files(project) == {"agents.json": BROKEN_TEXT}


def test_a_rebuild_does_not_replace_a_list_that_works_now(project):
    project.write(a_list(TEACHER, default="出題老師"))   # for example, a git pull repaired it
    assert rebuild(PIRATE).status_code == 400
    assert project.read() == a_list(TEACHER, default="出題老師")

    project.agents.unlink()
    assert rebuild(PIRATE).json()["backup"] is None
    assert files(project).keys() == {"agents.json"}


def test_a_rebuilt_list_has_the_agents_that_this_project_made_in_the_space(project):
    folder = project.agents.parent
    agent_files.write_record(folder, "snack", RECORD)
    agent_files.write_record(folder, "other_space", {**RECORD, "space_id": 3, "agent_id": 7, "app_id": 8})
    project.write(BROKEN_TEXT)

    ticked = {"name": "snack_k3f9a2c7", "purpose": "", "app_id": 90, "app_name": "snack_k3f9a2c7"}
    saved = rebuild(PIRATE, ticked)   # the student ticked its App: it is not there two times

    assert saved.json()["kept"] == ["點心師傅"]
    assert project.read() == a_list(PIRATE, {name: value for name, value in MADE.items() if name != "other_names"})


def test_a_rebuilt_list_can_be_empty(project):
    project.write(BROKEN_TEXT)
    assert rebuild(default="").status_code == 200
    assert project.read() == a_list(default="")


@pytest.mark.parametrize("name, ignored", [("agents.json", False), ("agents.json.bak", True),
                                           ("agents.json.bak.2", True)])
def test_git_takes_the_list_but_not_a_bak(name, ignored):
    found = subprocess.run(["git", "check-ignore", "-q", "--no-index", name], cwd=ROOT)
    assert found.returncode == (0 if ignored else 1)


# --- an App that this account cannot use (section 4.2)


class OtherAccount(FakeClient):
    """Space 2 has one App that everyone can use. App 76 belongs to another student, and every other App is gone.
    Space 9 is closed to this account, and there is no Space 10."""

    def __init__(self):
        super().__init__()
        self.offline = False

    def _open(self, space_id, app_id=None):
        if self.offline:
            raise NetworkError("連不到伺服器")
        if space_id == 9 or app_id == 76:
            raise ForbiddenError("沒有權限（403）。")
        if space_id == 10 or app_id not in (None, 90):
            raise NotFoundError("找不到（404）。")

    def list_apps(self, space_id):
        self._open(space_id)
        return [{"id": 90, "name": "my_shop"}]

    def list_sessions(self, space_id, app_id):
        self._open(space_id, app_id)
        return super().list_sessions(space_id, app_id)

    def create_session(self, space_id, app_id, name):
        self._open(space_id, app_id)
        return super().create_session(space_id, app_id, name)


@pytest.fixture
def other(project, monkeypatch):  # noqa: F811
    """The project of another student, after a login with this student's own account."""
    project.platform = OtherAccount()
    monkeypatch.setattr(server.STATE, "client", project.platform)
    return project


def checks():
    return this_computer().get("/api/agents/check").json()["agents"]


def test_each_agent_says_if_this_account_can_use_its_app(other):
    other.write(a_list(PIRATE, TEACHER, {**PIRATE, "name": "我的", "app_id": 90, "app_name": "my_shop"},
                       {**PIRATE, "name": "空的", "app_id": None}))
    assert checks() == [
        {"name": "海盜店長", "app_id": 76, "state": "no_access", "app_name": None},
        {"name": "出題老師", "app_id": 81, "state": "not_found", "app_name": None},
        {"name": "我的", "app_id": 90, "state": "ok", "app_name": "my_shop"},
        {"name": "空的", "app_id": None, "state": "no_app", "app_name": None},
    ]


@pytest.mark.parametrize("space_id, state", [(9, "no_access"), (10, "not_found")])
def test_no_agent_works_when_this_account_cannot_use_the_space(other, space_id, state):
    other.write({**a_list(PIRATE, {**TEACHER, "app_id": 90}), "space_id": space_id})
    assert [agent["state"] for agent in checks()] == [state, state]


def test_no_answer_from_the_platform_does_not_mark_an_agent(other):
    other.write(a_list(PIRATE))
    other.platform.offline = True
    assert this_computer().get("/api/agents/check").status_code == 502


def test_the_check_needs_a_login_and_a_list(other, monkeypatch):
    assert checks() == []   # an old project with no list
    other.write(BROKEN_TEXT)
    assert this_computer().get("/api/agents/check").status_code == 400
    other.write(a_list(PIRATE))
    assert another_computer().get("/api/agents/check").json()["code"] == "not_this_computer"
    monkeypatch.setattr(server.STATE, "client", None)
    assert this_computer().get("/api/agents/check").status_code == 401


def test_another_app_takes_the_place_and_the_name_and_the_purpose_stay(other):
    other.write(a_list({**PIRATE, "color": "red"}, TEACHER))
    other.save({**PIRATE, "old_name": "海盜店長", "app_id": 90, "app_name": "my_shop"},
               {**TEACHER, "old_name": "出題老師"})
    assert other.read() == a_list({**PIRATE, "color": "red", "app_id": 90, "app_name": "my_shop"}, TEACHER)
    assert other.chat()[-1] == {"done": True}


def test_after_another_space_the_agents_get_their_apps_one_by_one(other):
    other.write({**a_list(PIRATE, TEACHER), "space_id": 9})
    empty = [{**PIRATE, "old_name": "海盜店長", "app_id": None}, {**TEACHER, "old_name": "出題老師", "app_id": None}]

    assert other.save(*empty).status_code == 200
    assert [agent["state"] for agent in checks()] == ["no_app", "no_app"]
    other.save({**empty[0], "app_id": 90, "app_name": "my_shop"}, empty[1])
    assert [agent["state"] for agent in checks()] == ["ok", "no_app"]
    assert [(agent["name"], agent["purpose"]) for agent in other.read()["agents"]] == \
        [("海盜店長", PIRATE["purpose"]), ("出題老師", "")]


def test_another_name_of_the_app_does_not_stop_the_agent(other):
    other.write(a_list({**PIRATE, "app_id": 90}))
    [agent] = checks()
    assert (agent["state"], agent["app_name"]) == ("ok", "my_shop")   # the list says pirate_shop
    assert other.chat()[-1] == {"done": True}


@pytest.mark.parametrize("agent, reason", [(PIRATE, "你的帳號不能用「海盜店長」"), (TEACHER, "找不到「出題老師」的 App")])
def test_the_chat_says_why_the_default_agent_does_not_work_and_uses_no_other_agent(other, agent, reason):
    other.write(a_list(agent, {**PIRATE, "name": "我的", "app_id": 90}, default=agent["name"]))

    [answer] = other.chat()
    assert answer["code"] == "config" and reason in answer["error"] and "Agent 設定" in answer["error"]
    listed = this_computer().get("/api/sessions")
    assert listed.status_code in (403, 404) and listed.json()["error"] == answer["error"]
    assert other.platform.calls == []


def test_an_open_session_also_says_that_the_account_lost_the_agent(other):
    other.write(a_list({**PIRATE, "app_id": 90}))
    assert other.chat()[-1] == {"done": True}

    def closed(*_, **__):
        raise ForbiddenError("沒有權限（403）。")
    other.platform.run_sse = closed
    [answer] = other.chat()
    assert answer["code"] == "config" and "你的帳號不能用「海盜店長」" in answer["error"]


def test_an_open_session_that_is_not_found_gives_both_reasons(other):
    """The platform gives the same 404 when the App is deleted and when only the Session is gone."""
    other.write(a_list({**PIRATE, "app_id": 90}))
    other.chat()

    def gone(*_, **__):
        raise NotFoundError("找不到（404）。")
    other.platform.run_sse = gone
    [answer] = other.chat()
    assert answer["code"] == "config"
    for part in ("找不到這個對話", "App", "新對話", "Agent 設定"):
        assert part in answer["error"]
    [answer] = other.chat(test=True)   # the Session of the settings test is new, so only the App can be gone
    assert "找不到「海盜店長」的 App" in answer["error"] and "新對話" not in answer["error"]


def test_the_authorization_step_names_step_2_as_it_is_now(other):
    other.write(a_list(PIRATE))

    def gone(*_):
        raise NotFoundError("找不到（404）。")
    other.platform.list_connectable = gone
    answer = this_computer().get("/api/oauth_links")
    assert answer.status_code == 404 and "Space 和 agent" in answer.json()["error"]


def test_an_old_project_with_no_list_says_why_its_app_does_not_work(other):
    [answer] = other.chat()   # App 74 of .env
    assert answer["code"] == "config" and "找不到現在的 App" in answer["error"]
