"""The tools of an agent on the platform (docs/design/make-agent.md, section 6.4): which vans-mcp, and what to add.

These rules send nothing. agent_make.py sends the tools of a new agent.
"""

from __future__ import annotations

from urllib.parse import urlsplit

from .mitac import MitacClient

VANS_MCP_HOST = "mcp.vanscoding.com"   # the teacher chooses the name of the MCP server, so only its address counts
MY_TOOL_NAMES = ["list_my_tools", "use_my_tool"]

# Why the new agent has no tools (section 6.4). It can chat.
NO_VANS_MCP = "這個 Space 沒有 vans-mcp，所以它只能聊天。請問老師。"
NOT_AUTHORIZED = "它可以聊天，但是還沒接上工具，因為 vans-mcp 還沒有授權。先做第 3 步授權，再建立的 agent 才會有工具。"
NOT_OPEN = "你的帳號還沒有開放「我的工具」，所以它只能聊天。請問老師。"
TOOLS_UNREACHABLE = "它可以聊天，但是現在接不上工具。"
TOOLS_NOT_STORED = "它可以聊天，但是平台沒有存下工具。"
TOOLS_TAKEN_OUT = "它可以聊天，但是沒有工具：接上工具以後平台說它不能聊天，所以 VCStage 拿掉了工具。"
TOOLS_UNCLEAR = "它在平台上接了 vans-mcp，但是沒有寫是哪些工具，所以 VCStage 沒有改。請到 Agent Builder 看一下。"
HEALTH_UNKNOWN = "工具接上了，但是平台沒有回答它能不能聊天。請和它說一句話試試看。"


def host_of(url) -> str | None:
    try:
        return urlsplit(url).hostname if isinstance(url, str) else None
    except ValueError:
        return None


def find_vans_mcp(client: MitacClient, space_id: int, used: int | None = None) -> int | None:
    """The vans-mcp of the Space, or None. Of several: the used one, then one that this account authorized, then the
    lowest number (section 6.4)."""
    numbers = sorted(server["id"] for server in client.list_mcp_servers(space_id)
                     if host_of(server.get("url")) == VANS_MCP_HOST)
    if not numbers or used in numbers:
        return used if numbers else None
    if len(numbers) == 1:
        return numbers[0]
    items = client.list_connectable(space_id).get("mcp") or []
    connected = {item.get("server_id") for item in items if isinstance(item, dict) and item.get("connected")}
    return next((number for number in numbers if number in connected), numbers[0])


def with_my_tools(tools: dict, mcp_id: int) -> dict | None:
    """The tools of an agent with 我的工具 added, and all the other ones as they are.

    None when its vans-mcp does not say which tools it has: that can mean all of them, or none."""
    entries = tools.get("mcps") or []
    mine = next((entry for entry in entries if entry.get("mcp_id") == mcp_id), None)
    if mine is None:
        return {**tools, "mcps": [*entries, {"mcp_id": mcp_id, "tool_filter": list(MY_TOOL_NAMES)}]}
    names = mine.get("tool_filter")
    if not names:
        return None
    new = {**mine, "tool_filter": [*names, *(name for name in MY_TOOL_NAMES if name not in names)]}
    return {**tools, "mcps": [new if entry is mine else entry for entry in entries]}


def has_my_tools(tools: dict, mcp_id: int) -> bool:
    return any(entry.get("mcp_id") == mcp_id and set(MY_TOOL_NAMES) <= set(entry.get("tool_filter") or [])
               for entry in tools.get("mcps") or [])


def lost_tools(before: dict, after: dict) -> list[str]:
    """What the agent had before and has no more, as text for the student."""
    lost = []
    for kind, items in before.items():
        left = after.get(kind) or []
        if not isinstance(items, list) or not isinstance(left, list):
            if items and items != left:
                lost.append(kind)
            continue
        for item in items:
            if kind == "mcps":
                same = next((entry for entry in left if entry.get("mcp_id") == item.get("mcp_id")), None)
                names = item.get("tool_filter") or []
                if same is None:
                    lost += names or [f"MCP {item.get('mcp_id')}"]
                elif same.get("tool_filter"):
                    lost += [name for name in names if name not in same["tool_filter"]]
            elif item not in left:
                lost.append(str(item.get("name") or kind) if isinstance(item, dict) else f"{kind} {item}")
    return lost
