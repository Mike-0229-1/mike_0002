"""The MCP server of 我的工具: the shared tools for agents (docs/adr/0006).

A thin adapter on shell/my_tools.py. It does not know how the caller connects, so each door can use it.
"""

from __future__ import annotations

import json
from pathlib import Path

import anyio.to_thread
import mcp_types as types
from mcp.server import Server
from mcp.shared.exceptions import MCPError

from . import my_tools

LIST_MY_TOOLS = types.Tool(
    name="list_my_tools",
    description="列出使用者在這個專案裡的「我的工具」：英文名字、中文名稱、用途和要填的值。這個工具只看清單，不執行任何工具。",
    input_schema={"type": "object", "properties": {}},
    annotations=types.ToolAnnotations(title="看我的工具清單", read_only_hint=True),
)


def make_server(root: Path) -> Server:
    async def list_tools(_context, _params) -> types.ListToolsResult:
        return types.ListToolsResult(tools=[LIST_MY_TOOLS])

    async def call_tool(_context, params: types.CallToolRequestParams) -> types.CallToolResult:
        if params.name != LIST_MY_TOOLS.name:
            raise MCPError(types.INVALID_PARAMS, f"Unknown tool: {params.name}")
        return answer(await anyio.to_thread.run_sync(my_tools.list_my_tools, root))

    return Server("my-tools", on_list_tools=list_tools, on_call_tool=call_tool)


def answer(result: dict) -> types.CallToolResult:
    """The object, and the same object as text for a client that reads only text."""
    return types.CallToolResult(content=[types.TextContent(text=json.dumps(result, ensure_ascii=False))],
                                structured_content=result)
