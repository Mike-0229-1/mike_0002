"""The button "send" of a row: 繼續, 再試一次, 接上工具 and so on (docs/design/make-agent.md, section 4.2).

The state of the agent says which window opens, not the address of the window.
"""

from __future__ import annotations

from typing import Callable

from . import agent_connect, agent_make, agent_update, project_agents_list
from .agent_work import Desk, Plan, check_file_name, no_such_file, not_ready_yet

# The state of the row: the function that gives the plan. A new state needs only its line.
WINDOWS: dict[str, Callable[[Desk, str], Plan]] = {
    "half": agent_make.plan_resume,
    "half_updated": agent_update.plan_retry,
    "tools_waiting": agent_connect.plan,
}


def plan(desk: Desk, file: str | None) -> Plan:
    check_file_name(file)
    rows = project_agents_list.from_files(desk.place, desk.agents())
    row = next((row for row in rows if row["file"] == file), None)
    if row is None:
        raise no_such_file(file)
    if row["state"] not in WINDOWS:
        raise not_ready_yet("更新 agent，和接著做不是在這裡建立的 agent")
    return WINDOWS[row["state"]](desk, file)
