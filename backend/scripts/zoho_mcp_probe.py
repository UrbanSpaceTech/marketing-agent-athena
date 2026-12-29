#!/usr/bin/env python
"""Sign in to the Zoho Social MCP server, and list or call its tools.

Run it once to sign in before using Zoho Social live, and again if the app says the sign-in
has expired. It also shows which tools the server offers and what they return.

SETUP
=====
1. At https://mcp.zoho.com (use your Zoho data centre's domain) create a server and add only
   the Zoho Social READ tools.
2. Put the server URL in `backend/.env` as ZOHO_MCP_URL. It contains a secret key, so this
   script never prints it.

SIGN-IN
=======
The server requires OAuth. The first run opens a browser to approve access. The tokens are then
saved, unencrypted, under ~/.athena/zoho_mcp_oauth so later runs can reuse them. Delete that
folder to sign out.

USAGE (from backend/)
=====================
    uv run python scripts/zoho_mcp_probe.py
        List the tools and the arguments each one accepts.

    uv run python scripts/zoho_mcp_probe.py --call TOOL --args-file args.json
        Call one tool. The arguments go in a JSON file because PowerShell mangles inline JSON.
        This calls whatever tool you name, including one that publishes if you added it.
"""

import argparse
import asyncio
import json
import sys
from pathlib import Path

from athena.adapters.zoho_mcp import describe, quiet_libraries, redact, saved_signin
from athena.config import Settings

async def probe(url: str, tool: str, arguments: dict) -> int:
    from fastmcp import Client

    quiet_libraries()
    async with Client(url, auth=saved_signin(interactive=True)) as client:
        if not tool:
            tools = await client.list_tools()
            print(f"{len(tools)} tool(s)\n")
            for t in tools:
                print(redact(json.dumps(t.model_dump(mode="json", by_alias=True, exclude_none=True),
                                        indent=2, ensure_ascii=False), url))
            return 0

        # Keep the server's own error text: it may say how to authorize the tool.
        result = await client.call_tool(tool, arguments, raise_on_error=False)
        if result.structured_content is not None:
            output = json.dumps(result.structured_content, indent=2, ensure_ascii=False)
        else:
            output = "\n".join(getattr(block, "text", str(block)) for block in result.content)
        print(redact(output, url))
        return 1 if result.is_error else 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--call", default="", metavar="TOOL", help="tool to call (default: list tools)")
    p.add_argument("--args-file", default="", help="JSON file holding the tool's arguments")
    args = p.parse_args()

    # Post text carries emoji, which the Windows console codepage cannot encode.
    sys.stdout.reconfigure(encoding="utf-8")

    url = Settings().zoho_mcp_url
    if not url:
        print("ZOHO_MCP_URL is not set. Add it to backend/.env and run from backend/.",
              file=sys.stderr)
        return 2
    # utf-8-sig: PowerShell 5.1 writes a BOM with `Out-File -Encoding utf8`.
    arguments = (json.loads(Path(args.args_file).read_text(encoding="utf-8-sig"))
                 if args.args_file else {})

    try:
        return asyncio.run(probe(url, args.call, arguments))
    except Exception as exc:  # no traceback: it would print the URL and its key
        print(redact(describe(exc), url), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
