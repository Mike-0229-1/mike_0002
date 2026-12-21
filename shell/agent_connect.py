"""接上工具: connect the tools of an agent that is on the platform already (docs/design/make-agent.md, section 6.4).

It sends only the tools of the settings that were sent last. A file that changed later has 儲存.
"""

from __future__ import annotations

from .agent_tools import find_tools
from .agent_update import find_mine, read_platform, send_tools, was_changed
from .agent_work import Desk, Plan, not_ready_yet, stops, success, write_agent


def plan(desk: Desk, file: str) -> Plan:
    """The row is tools_waiting."""
    name = find_mine(desk, file).record["sent"]["name"]
    return Plan("connect", {"file": file, "name": name, "message": "VCStage 會再試一次。它的個性和其他設定都不會變。"},
                {"go_on": lambda desk, plan, _given: connect(desk, plan.file)},
                do="send", kind="update", place=desk.place, file=file, name=name)


def connect(desk: Desk, file: str) -> dict:
    """tools_waiting in the result: the tools are still not there, and the notes say why."""
    mine = find_mine(desk, file)
    client, record = desk.client, mine.record
    with stops(client, record["space_id"]):
        agent = read_platform(client, record)
        if was_changed(agent, record, mine.settings):
            raise not_ready_yet("平台上的內容改過了，看差別再選")
        found = find_tools(client, record["space_id"], record["sent"]["tools"], record["mcp_id"])
        tools = send_tools(desk, file, record, agent, found)
        record = {**record, **tools.fields}
        write_agent(client, desk.place, file, record)
    return {**success(file, record, tools.notes, tools.details), "tools_waiting": record["tools_waiting"]}
