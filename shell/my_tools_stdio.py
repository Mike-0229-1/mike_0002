"""uv run --no-sync python -m shell.my_tools_stdio: the stdio door to 我的工具, for a Coding Agent that reads .mcp.json (docs/adr/0006).

The Coding Agent starts it from .mcp.json. It needs no tool port, no connection note and no running VCStage.
It is not a project script: Windows locks the .exe of an open script, and then `uv run app` cannot install again.
"""

import anyio
from mcp.server.stdio import stdio_server

from . import my_tools, my_tools_mcp


async def serve() -> None:
    server = my_tools_mcp.make_server(my_tools.ROOT)
    async with stdio_server() as (read, write):   # UTF-8, also on Windows
        await server.run(read, write, server.create_initialization_options())


def main() -> None:
    anyio.run(serve)


if __name__ == "__main__":
    main()
