"""Which Remote Agent a 網頁提問 asks, and what the student reads when it cannot answer
(docs/adr/0008, docs/design/page-question.md section 3)."""

import asyncio
import json

import pytest
from clients import another_computer, this_computer

from shell import agent_list, mock, server
from shell.mitac import ForbiddenError, MitacError, NotFoundError, ReplyStream

PIRATE = {"name": "海盜店長", "purpose": "推薦點心", "app_id": 76, "app_name": "pirate_shop"}
TEACHER = {"name": "出題老師", "purpose": "出選擇題", "app_id": 81, "app_name": "quiz_teacher"}
ANSWERS = {74: "舊專案的回答", 76: "啊哈！", 81: "第一題"}


class FakeClient:
    """A login on the platform. apps has the visible Apps. failures has the error of an App, by step and App id."""

    def __init__(self):
        self.token, self.apps, self.failures, self.calls = "token", [74, 76, 81], {}, []

    def _call(self, step, app_id):
        self.calls.append((step, app_id))
        if (step, app_id) in self.failures:
            raise self.failures[step, app_id]

    def list_apps(self, space_id):
        self._call("apps", space_id)
        return [{"id": app_id, "name": f"app_{app_id}"} for app_id in self.apps]

    def create_session(self, space_id, app_id, name, session_id=None):
        self._call("create", app_id)
        return session_id

    def run_sse(self, space_id, app_id, session_id, text, after_stop=False):
        def items():
            self._call("run", app_id)
            yield {"delta": ANSWERS[app_id]}
        return ReplyStream(items())

    def delete_session(self, space_id, app_id, session_id):
        pass   # it runs in the background, so calls does not have it

    @property
    def asked(self):
        """The Apps that got a Session or a question."""
        return {app_id for step, app_id in self.calls if step != "apps"}


class Project:
    def __init__(self, folder, platform):
        self.file, self.platform = folder / "agents.json", platform

    def write(self, *agents, default="海盜店長"):
        self.file.write_text(json.dumps({"space_id": 2, "default": default, "agents": agents}, ensure_ascii=False),
                             encoding="utf-8")


@pytest.fixture
def project(tmp_path, monkeypatch):
    """A student who is logged in, in a project with two agents. App 74 is still in .env."""
    monkeypatch.setattr(server, "ENV_FILE", tmp_path / ".env")
    monkeypatch.setattr(server, "AGENTS_FILE", tmp_path / "agents.json")
    monkeypatch.setenv("MITAC_SPACE_ID", "1")
    monkeypatch.setenv("MITAC_APP_ID", "74")
    fake = FakeClient()
    monkeypatch.setattr(server.STATE, "client", fake)
    monkeypatch.setattr(server.STATE, "chat_session", None)
    project = Project(tmp_path, fake)
    project.write(PIRATE, TEACHER)
    return project


def ask(browser=None, **body):
    return (browser or this_computer()).post("/api/agent/ask", json={"question": "推薦一個點心", **body})


def error(response):
    return response.status_code, response.json()["code"], response.json()["error"]


# --- the right agent answers


@pytest.mark.parametrize("body, app_id, name", [({"agent": "出題老師"}, 81, "出題老師"),
                                                ({"agent": " 海盜店長 "}, 76, "海盜店長"),
                                                ({}, 76, "海盜店長")])
def test_the_agent_with_the_name_or_the_default_agent_answers(project, body, app_id, name):
    response = ask(**body)
    assert (response.status_code, response.json()) == (200, {"answer": ANSWERS[app_id], "agent": name})
    assert project.platform.calls == [("create", app_id), ("run", app_id)]


def test_a_changed_list_counts_for_the_next_question(project):
    ask()
    project.write(PIRATE, TEACHER, default="出題老師")   # as a git pull does, with no restart
    assert ask().json()["agent"] == "出題老師"


def test_a_page_question_does_not_read_the_list_on_the_event_loop(project, monkeypatch):
    load, on_loop = agent_list.load, []

    def watched(path):
        try:
            on_loop.append(bool(asyncio.get_running_loop()))
        except RuntimeError:
            on_loop.append(False)
        return load(path)
    monkeypatch.setattr(agent_list, "load", watched)
    assert ask().status_code == 200
    assert on_loop and not any(on_loop)


def test_an_old_project_with_no_list_asks_the_app_of_env(project):
    project.file.unlink()
    assert ask().json() == {"answer": "舊專案的回答", "agent": None}
    assert error(ask(agent="海盜店長"))[:2] == (400, "no_list")


def test_two_mock_agents_give_different_answers(project, monkeypatch):
    monkeypatch.setattr(mock, "STEP_SECONDS", 0)
    monkeypatch.setattr(mock, "add_note", lambda text: None)
    client = mock.MockClient("")
    client.login("a@example.com", "x")
    monkeypatch.setattr(server.STATE, "client", client)
    project.write({**PIRATE, "app_id": 12}, {**TEACHER, "app_id": 22})
    assert ask(agent="海盜店長").json()["answer"] == mock.CANNED_REPLY
    assert ask(agent="出題老師").json()["answer"] == mock.PRACTICE_REPLY


# --- each refusal. No other agent gets the question. The similar question that passes is at the end of each test.


BY_NAME_OR_DEFAULT = pytest.mark.parametrize("body", [{"agent": "海盜店長"}, {}], ids=["by name", "default"])


@BY_NAME_OR_DEFAULT
def test_a_broken_list_is_refused_with_the_reason(project, body):
    good = project.file.read_text(encoding="utf-8")
    project.file.write_text('{"space_id": 2,\n"default"}', encoding="utf-8")
    assert error(ask(**body)) == (400, "list_broken", "agent 名單（agents.json）壞了：第 2 行的 JSON 寫錯了。"
                                                      "請打開「Agent 設定」。")
    assert project.platform.calls == []   # also not the App of .env

    project.file.write_text(good, encoding="utf-8")
    assert ask(**body).status_code == 200


@BY_NAME_OR_DEFAULT
def test_an_agent_with_no_app_is_refused(project, body):
    project.write({**PIRATE, "app_id": None}, TEACHER)
    assert error(ask(**body)) == (400, "agent_no_app", "「海盜店長」還沒有選 App，請到「Agent 設定」選一個。")
    assert project.platform.calls == []
    assert ask(agent="出題老師").status_code == 200


@pytest.mark.parametrize("step", ["create", "run"])
@BY_NAME_OR_DEFAULT
def test_an_app_without_access_is_refused(project, body, step):
    project.platform.failures[step, 76] = ForbiddenError("沒有權限（403）。")
    assert error(ask(**body)) == (403, "agent_no_access",
                                  "你的帳號不能用「海盜店長」，請到「Agent 設定」換成自己的 App。")
    assert project.platform.asked == {76}
    assert ask(agent="出題老師").status_code == 200


@pytest.mark.parametrize("step", ["create", "run"])
@BY_NAME_OR_DEFAULT
def test_a_deleted_app_is_not_found(project, body, step):
    project.platform.failures[step, 76] = NotFoundError("找不到（404）。")
    project.platform.apps = [81]
    assert error(ask(**body)) == (404, "agent_not_found", "找不到「海盜店長」，目前可以用：出題老師。")
    assert project.platform.asked == {76}
    assert ask(agent="出題老師").status_code == 200


def test_a_name_that_is_not_in_the_list_is_not_found(project):
    assert error(ask(agent="算命師")) == (404, "agent_not_found", "找不到「算命師」，目前可以用：海盜店長、出題老師。")
    assert project.platform.calls == [("apps", 2)]
    assert ask(agent="海盜店長").status_code == 200


@pytest.mark.parametrize("name", [5, {"name": "海盜店長"}, False])
def test_a_name_that_is_not_text_is_not_found(project, name):
    assert error(ask(agent=name)) == (404, "agent_not_found", f"找不到「{name}」，目前可以用：海盜店長、出題老師。")
    assert project.platform.asked == set()


def test_the_usable_agents_are_in_the_list_and_visible_for_this_account(project):
    project.write(PIRATE, TEACHER, {**TEACHER, "name": "新的", "app_id": None})
    project.platform.apps = [76, 99]   # 99 is not in the list, and 81 is not visible
    assert error(ask(agent="算命師"))[2] == "找不到「算命師」，目前可以用：海盜店長。"


@pytest.mark.parametrize("failure", [MitacError("伺服器回傳錯誤 500"), ForbiddenError("沒有權限（403）。")])
def test_without_the_apps_of_the_space_the_text_gives_the_names_in_the_list(project, failure):
    project.platform.failures["apps", 2] = failure
    assert error(ask(agent="算命師")) == (404, "agent_not_found", "找不到「算命師」，名單裡有：海盜店長、出題老師。")
    project.platform.failures["create", 76] = NotFoundError("找不到（404）。")
    assert error(ask())[2] == "找不到「海盜店長」，名單裡有：出題老師。"


def test_with_no_usable_agent_the_text_says_where_to_go(project):
    project.platform.apps = []
    assert error(ask(agent="算命師")) == (404, "agent_not_found",
                                       "找不到「算命師」，目前沒有可以用的 agent，請打開「Agent 設定」。")


@pytest.mark.parametrize("failure, expected", [
    (ForbiddenError("沒有權限（403）。"), (403, "agent_no_access", "你的帳號不能用現在的 App，請到「Agent 設定」換成自己的 App。")),
    (NotFoundError("找不到（404）。"), (404, "agent_not_found", "找不到現在的 App，請到「Agent 設定」重新選一個。"))])
def test_the_app_of_an_old_project_has_the_same_codes(project, failure, expected):
    project.file.unlink()
    project.platform.failures["create", 74] = failure
    assert error(ask()) == expected
    assert project.platform.calls == [("create", 74)]
    project.platform.failures.clear()
    assert ask().status_code == 200


def test_another_error_of_the_app_is_still_an_agent_error(project):
    project.platform.failures["create", 76] = MitacError("伺服器回傳錯誤 500")
    assert error(ask()) == (502, "agent_error", "伺服器回傳錯誤 500")


def test_another_computer_learns_nothing_about_the_list(project):
    response = ask(another_computer(), agent="算命師")
    assert (response.status_code, response.json()["code"]) == (403, "not_this_computer")
    assert "海盜店長" not in response.text and project.platform.calls == []
