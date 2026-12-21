"""The order of 「這個專案在用」, and what its title counts (docs/design/make-agent.md, section 11.2.1)."""

import json

import pytest
from clients import this_computer
from test_project_agents_list import SNACK, project  # noqa: F401  (a fixture)
from test_space_agents import add, connect, page

from shell import agent_files, agents_order, server
from shell.project_agents_list import CONNECTED_STATES, MADE_STATES

PROBLEMS = ["record_broken", "half_deleted", "half", "half_updated", "file_gone", "broken", "no_access", "gone",
            "other_agent", "app_gone", "not_ready", "not_chosen", "not_connected", "platform_changed", "tools_waiting",
            "not_listed"]


def row(state="latest", file="a", pages=1, **more):
    return {"file": file, "name": file, "agent_id": None, "state": state, "used": pages > 0,
            "pages": [{"file": f"{n}.html", "title": ""} for n in range(pages)], "unnamed_pages": [], "maybe_pages": [],
            **more}


def names(rows):
    return [one["name"] for one in agents_order.ordered(rows)]


# --- the rules


def test_the_groups_have_this_order():
    rows = [row(file="fine not used", pages=0), row("changed", "changed not used", 0), row(file="fine"),
            row("changed", "changed"), row("gone", "gone"), row(file="needed", needed=True)]
    assert names(rows) == ["needed", "gone", "changed", "fine", "changed not used", "fine not used"]


@pytest.mark.parametrize("state", PROBLEMS)
def test_a_problem_comes_before_what_is_not_sent_also_when_no_page_uses_it(state):
    assert names([row(file="fine", pages=9), row("not_sent", "not sent", 9), row(state, "problem", 0)])[0] == "problem"
    assert agents_order.counted([row(state, pages=0)]) == {"problem": 1, "unused": 1}


@pytest.mark.parametrize("state, count", [("changed", "changed"), ("not_sent", "not_sent"), ("other_space", "not_sent")])
def test_what_is_not_sent_comes_before_what_is_fine(state, count):
    assert names([row(file="fine", pages=9), row(state, "not sent")]) == ["not sent", "fine"]
    assert agents_order.counted([row(state)]) == {count: 1}


@pytest.mark.parametrize("state", ["latest", "ready", "unknown"])
def test_the_title_counts_nothing_of_an_agent_that_is_fine(state):
    assert agents_order.counted([row(state)]) == {}


def test_each_state_has_a_place():
    fine = {"latest", "ready", "unknown", "changed", "not_sent", "other_space"}
    assert {*MADE_STATES, *CONNECTED_STATES} == {*PROBLEMS, *fine}


def test_more_pages_come_first_and_then_the_file_and_the_number():
    same = [{"file": "0.html", "title": ""}]
    rows = [row("ready", None, name="n12", agent_id=12), row("ready", None, name="n9", agent_id=9),
            row("ready", None, name="no number"), row(file="b", name="1"), row(file="a", name="2"),
            row(file="z", unnamed_pages=same, maybe_pages=[{"file": "x.html", "title": ""}]),   # 2 pages: one counts one time
            row(file="many", pages=3)]
    assert names(rows) == ["many", "z", "2", "1", "n9", "n12", "no number"]


# --- the entry points


def listed(path=""):
    answer = this_computer().get("/api/project-agents" + path)
    assert answer.status_code == 200, answer.text
    return answer.json()


def shown(path=""):
    return [(one["name"], one["counted_as"]) for one in listed(path)["agents"]]


def test_the_check_puts_an_agent_that_is_gone_first(project):  # noqa: F811
    for number in (87, 88):
        add(project, number)
    connect(project, 87, 88)
    assert shown() == [("接上的87", []), ("接上的88", [])]
    del project.platform.agents[88]
    assert shown("/check?again=1") == [("接上的88", ["problem"]), ("接上的87", [])]
    assert shown() == [("接上的87", []), ("接上的88", [])]   # the files alone do not know it


def test_an_agent_that_no_page_uses_comes_last(project):  # noqa: F811
    project.make()
    project.settings("half", agent_files.as_text(agent_files.Settings("飲料師傅", "推薦飲料", "你會泡茶")))
    page(project, SNACK.name)
    assert shown() == shown("/check?again=1") == [("點心師傅", []), ("飲料師傅", ["not_sent", "unused"])]


def test_the_agent_that_a_page_needs_comes_first(project):  # noqa: F811
    project.make()
    project.settings("half", agent_files.as_text(agent_files.Settings("飲料師傅", "推薦飲料", "你會泡茶")))
    page(project, SNACK.name, SNACK.name)
    page(project, "飲料師傅", file="tea.html")
    project.platform.failures["GET", "/apps"] = (500, {})
    server.PAGE_HINT.show(server.page_hint.Need(SNACK.name, app_id=90, state="gone"))
    assert [(one["name"], one["needed"]) for one in listed()["agents"]] == [("點心師傅", True), ("飲料師傅", False)]
    server.PAGE_HINT.close()
    assert [(one["name"], one["needed"]) for one in listed()["agents"]] == [("飲料師傅", False), ("點心師傅", False)]


@pytest.mark.parametrize("unnamed", [False, True])
def test_a_name_that_only_a_page_has_can_be_the_one_that_it_needs(project, unnamed):  # noqa: F811
    project.make()
    page(project, SNACK.name, "海盜店長")
    server.PAGE_HINT.show(server.page_hint.Need(None if unnamed else "海盜店長", unnamed=unnamed))
    assert [one["needed"] for one in listed()["agents"]] == [not unnamed, False]


def test_the_list_says_when_the_platform_gave_no_answer(project):  # noqa: F811
    project.make()
    assert listed("/check?again=1")["no_answer"] is False
    project.platform.failures["GET", "/apps"] = (500, {})
    assert listed("/check?again=1")["no_answer"] is True
    project.platform.failures["GET", "/apps"] = (403, {})   # the Space is closed: that is an answer
    assert listed("/check?again=1")["no_answer"] is False


def test_an_empty_list_has_no_order(project):  # noqa: F811
    server.AGENTS_FILE.write_text(json.dumps({"space_id": 2, "default": "", "agents": []}), encoding="utf-8")
    assert agents_order.counted([]) == {} and listed()["agents"] == []
