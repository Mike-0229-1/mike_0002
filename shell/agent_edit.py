"""修改 an agent of this project, and 儲存 (docs/design/make-agent.md, section 7.6).

save() writes the file before it changes the platform. So the words of the student are safe when the platform fails.
"""

from __future__ import annotations

from contextlib import suppress
from dataclasses import asdict

from . import agent_files
from .agent_files import Settings, same_text
from .agent_tools import NEEDS_CONFIRMATION, needs_confirmation
from .agent_tools_send import check_tools
from .agent_update import (Mine, check_model, check_ready, find_mine, not_updated, platform_texts, read_platform,
                           same_texts, texts_now, update, was_changed)
from .agent_work import Desk, Plan, Stop, not_ready_yet, settings_from, stops

FILE_MOVED = "檔案剛剛也改過，看差別再選"
PLATFORM_MOVED = "平台上的內容改過了，看差別再選"


def plan(desk: Desk, file: str | None) -> Plan:
    """The fields have the content of the file. unsent: the file has changes that the platform does not have yet."""
    mine = find_mine(desk, file)
    with stops(desk.client, mine.record["space_id"]):
        agent = read_platform(desk.client, mine.record)
    if was_changed(agent, mine.record, mine.settings):
        raise not_ready_yet(PLATFORM_MOVED)
    check_model(desk.client, mine.record["space_id"], agent)
    fields = asdict(mine.settings)
    unsent = mine.work is not None or any(not same_text(mine.record["sent"][key], text) for key, text in fields.items())
    notes = [NEEDS_CONFIRMATION] if needs_confirmation(agent.get("tools") or {}, mine.record["mcp_id"]) else []
    return Plan("edit", {"file": file, "name": mine.settings.name, "fields": fields, "unsent": unsent, "notes": notes},
                {"save": save},
                do="edit", kind="update", place=desk.place, file=file, name=mine.settings.name,
                seen={"file": mine.version, "agent_id": mine.record["agent_id"], "platform": texts_now(agent)})


def save(desk: Desk, plan: Plan, given: dict) -> dict:
    """儲存: check the fields, the file and the platform, write the file, and then update the platform."""
    settings = settings_from(given.get("fields") or {})
    mine = find_mine(desk, plan.file)
    check_ready(mine.record, settings)
    if mine.version != plan.seen["file"] and mine.settings != settings:
        raise not_ready_yet(FILE_MOVED)
    if mine.record["agent_id"] != plan.seen["agent_id"]:   # the 建立記錄 is of another agent now
        raise not_ready_yet(PLATFORM_MOVED)
    space_id, late = mine.record["space_id"], None
    try:
        with stops(desk.client, space_id):
            agent = read_platform(desk.client, mine.record)
            if settings.tools != mine.record["sent"]["tools"]:
                check_tools(desk.client, space_id, settings.tools, mine.record["mcp_id"])
    except Stop as stop:
        # The platform has another agent or none, or it cannot give vans-mcp 全部: the student can choose again.
        if stop.code in ("not_ready_yet", "need_auth", "tools_unreachable"):
            raise
        late = stop   # no answer, or the login ended: the words still go into the file
    else:
        now = texts_now(agent)
        if not same_texts(now, plan.seen["platform"]) and not same_texts(now, platform_texts(settings)):
            raise not_ready_yet(PLATFORM_MOVED)
    write_file(desk, mine, settings)
    if late:
        raise not_updated(late)
    try:
        with stops(desk.client, space_id):
            return update(desk, mine.file, mine.record, settings, agent)
    except Stop as stop:
        raise not_updated(stop)


def write_file(desk: Desk, mine: Mine, settings: Settings) -> None:
    """The Agent 設定 and the half-done update. The work goes first, with the version of the new file: when only one
    of the two is written, they do not fit, and the row is not half_updated."""
    same = mine.settings == settings
    version = mine.version if same else agent_files.version_after(desk.root, mine.file, settings)
    agent_files.put_work(desk.place, {
        "kind": "update", "file": mine.file, "space_id": mine.record["space_id"], "agent_id": mine.record["agent_id"],
        "platform_name": mine.record["platform_name"], "sent": asdict(settings), "file_version": version})
    if same:
        return
    try:
        agent_files.replace(desk.root, mine.file, settings, mine.version)
    except (OSError, agent_files.FileChanged) as error:
        with suppress(OSError):
            agent_files.put_work(desk.place, mine.work) if mine.work else agent_files.remove_work(desk.place, mine.file)
        if isinstance(error, agent_files.FileChanged):
            raise not_ready_yet(FILE_MOVED)
        raise
