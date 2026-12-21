"""The file and the platform are not the same: show it, and do what the student chooses
(docs/design/make-agent.md, sections 7.1 and 7.2). Nothing is written over before the press.

plan() is for 看差別並更新 and 看差別. It decides from the files and the platform, not from the button.
"""

from __future__ import annotations

from dataclasses import asdict

from . import agent_files
from .agent_compare import (from_platform, has_settings, lost_names, not_usable_reason, same_settings, same_texts,
                            texts_now, was_changed)
from .agent_update import Mine, check_ready, find_mine, plan_retry, read_mine, update
from .agent_work import Desk, Plan, Stop, not_ready_yet, stops, success, write_agent


def plan(desk: Desk, file: str) -> Plan:
    mine = find_mine(desk, file)
    half = agent_files.is_saved_version(mine.work, mine.version)
    try:
        with stops(desk.client, mine.record["space_id"]):
            mine, agent = read_mine(desk, mine)
    except Stop as stop:
        if half and stop.code != "not_ready_yet":
            return plan_retry(desk, mine)   # the press says why it does not work
        raise
    if was_changed(agent, mine.record, mine.settings):
        return plan_different(desk, mine, agent, "send")
    if half:
        return plan_retry(desk, mine)
    fields, sent = asdict(mine.settings), {key: mine.record["sent"][key] for key in agent_files.FIELD_NAMES}
    show = {"file": file, "name": mine.settings.name, "fields": fields}
    same_text_on_both = has_settings(agent, mine.record, mine.settings) and fields["tools"] == sent["tools"]
    if same_settings(fields, sent) or same_text_on_both:
        if not is_listed(desk, mine.record):
            raise not_ready_yet("把它接上")
        return new_plan(desk, mine, agent, "send", "same", show, {"go_on": keep_both})
    check_ready(mine.record, mine.settings)
    return new_plan(desk, mine, agent, "send", "review", {**show, "before": sent}, {"send": use_project})


def is_listed(desk: Desk, record: dict) -> bool:
    entries = (desk.agents() or {"agents": []})["agents"]
    return any(entry.get("agent_id") == record["agent_id"] or entry["app_id"] == record["app_id"] for entry in entries)


def plan_different(desk: Desk, mine: Mine, agent: dict, do: str, more: dict | None = None) -> Plan:
    """The two versions. more: other choices, for the words that the student typed."""
    platform = asdict(from_platform(agent, mine.record, mine.settings))
    lost = lost_names(agent, mine.record)
    if lost:
        platform["tools"] = f"少了 {'、'.join(lost)}"
    show = {"file": mine.file, "name": mine.settings.name, "fields": asdict(mine.settings), "platform": platform,
            "unsent": is_unsent(mine)}
    return new_plan(desk, mine, agent, do, "different", show,
                    {"use_project": use_project, "use_platform": use_platform, **(more or {})})


def new_plan(desk: Desk, mine: Mine, agent: dict, do: str, window: str, show: dict, choices: dict) -> Plan:
    return Plan(window, show, choices, do=do, kind="update", place=desk.place, file=mine.file, name=mine.settings.name,
                seen={"file": mine.version, "settings": mine.settings, "agent_id": mine.record["agent_id"],
                      "platform": texts_now(agent), "lost": lost_names(agent, mine.record)})


def is_unsent(mine: Mine) -> bool:
    """Does the file have something that the platform did not get yet?"""
    return mine.work is not None or not same_settings(asdict(mine.settings), mine.record["sent"])


# --- the choices


def look_again(desk: Desk, plan: Plan) -> tuple[Mine, dict]:
    """The files and the platform of now. They must be what the student saw."""
    mine = find_mine(desk, plan.file)
    if mine.version != plan.seen["file"]:
        raise Stop("file_changed")
    if mine.record["agent_id"] != plan.seen["agent_id"]:
        raise Stop("platform_moved")
    with stops(desk.client, mine.record["space_id"]):
        mine, agent = read_mine(desk, mine)
    if not same_texts(texts_now(agent), plan.seen["platform"]) or lost_names(agent, mine.record) != plan.seen["lost"]:
        raise Stop("platform_moved")
    return mine, agent


def use_project(desk: Desk, plan: Plan, _given: dict) -> dict:
    """用專案的, and 送出: the platform gets what the file says."""
    mine, agent = look_again(desk, plan)
    check_ready(mine.record, mine.settings)
    with stops(desk.client, mine.record["space_id"]):
        result = update(desk, mine.file, mine.record, mine.settings, agent)
    return {**result, "used": "project"}


def use_platform(desk: Desk, plan: Plan, _given: dict) -> dict:
    """用平台的: the file gets what the platform says. The platform gets nothing."""
    mine, agent = look_again(desk, plan)
    settings = agent_files.clean(from_platform(agent, mine.record, mine.settings))
    reason = not_usable_reason(agent, settings)
    if reason:
        raise Stop("platform_text_not_usable", f"平台上的內容不能放進 Agent 設定：{reason}。"
                                               "請先在平台改好，或選「用專案的」。")
    check_ready(mine.record, settings)
    previous = None
    if settings != mine.settings:
        try:
            agent_files.replace(desk.root, mine.file, settings, mine.version)
        except agent_files.FileChanged:
            raise Stop("file_changed")
        previous = f".vcstage/previous-agents/{mine.file}.md"
    return {**write_as_it_is(desk, mine, settings, agent), "used": "platform", "previous": previous}


def keep_both(desk: Desk, plan: Plan, _given: dict) -> dict:
    """The two are the same already, so only the 建立記錄 can be old."""
    mine, agent = look_again(desk, plan)
    return {**write_as_it_is(desk, mine, mine.settings, agent), "unchanged": True}


def write_as_it_is(desk: Desk, mine: Mine, settings: agent_files.Settings, agent: dict) -> dict:
    """The 建立記錄 of what the platform has now. The next update does not add a tool that somebody took out."""
    lost = lost_names(agent, mine.record)
    record = {**mine.record, "sent": {**mine.record["sent"], **asdict(settings)}, "platform": texts_now(agent),
              "tool_names": [name for name in mine.record["tool_names"] if name not in lost]}
    write_agent(desk.client, desk.place, mine.file, record)
    return success(mine.file, record, [])
