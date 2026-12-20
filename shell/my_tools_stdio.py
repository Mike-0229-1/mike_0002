"""uv run --no-sync my-tools: the stdio door to 我的工具, for Claude Code (docs/adr/0006).

Claude Code starts it from .mcp.json. It needs no tool port, no connection note and no running VCStage.
"""

import anyio
from mcp.server.stdio import stdio_server

from . import my_tools, my_tools_mcp


async def serve() -> None:
    server = my_tools_mcp.make_server(my_tools.ROOT)
    async with stdio_server() as (read, write):   # UTF-8, also on Windows
        await server.run(read, write, server.create_initialization_options())


def main() -> None:
    """The project script `my-tools` in pyproject.toml."""
    anyio.run(serve)
