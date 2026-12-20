"""Check a freshly started Studio MCP server or call an Outreach or schedule tool over stdio."""
import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ENTRY = Path(__file__).with_name("mcp_entry.py").resolve()
OUTREACH = frozenset({
    "company_import", "outreach_metrics", "discover_companies", "list_companies", "score_companies", "company_detail",
    "find_company_contacts", "analyze_company", "prepare_outreach_draft",
    "record_company_activity", "stage_outreach_email", "outreach_queue_status",
    "outreach_diagnostics", "outreach_cv_info", "check_outreach_replies",
})


TOOLS = OUTREACH | {"collection_schedule", "recommend_vacancies"}


async def run(tool=None, arguments=None):
    if tool is not None and tool not in TOOLS:
        raise ValueError("Unsupported tool")
    params = StdioServerParameters(command=sys.executable, args=[str(ENTRY)], env=os.environ.copy())
    async with stdio_client(params) as streams, ClientSession(*streams) as client:
        await client.initialize()
        if tool is None:
            names = {item.name for item in (await client.list_tools()).tools}
            return dict(total=len(names), outreach=sorted(OUTREACH & names), missing=sorted(TOOLS - names))
        result = await client.call_tool(tool, arguments or {})
        if result.isError:
            return dict(error=result.content[0].text)
        return json.loads(result.content[0].text)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tool", nargs="?", choices=sorted(TOOLS))
    parser.add_argument("arguments", nargs="?", help="JSON object, or - for UTF-8 stdin")
    args = parser.parse_args()
    if args.tool and not args.arguments:
        parser.error("Provide a JSON object including owner")
    try:
        raw = sys.stdin.buffer.read().decode("utf-8-sig") if args.arguments == "-" else args.arguments
        arguments = json.loads(raw or "{}")
    except ValueError:
        parser.error("Expected UTF-8 JSON")
    if not isinstance(arguments, dict):
        parser.error("Expected a JSON object")
    result = asyncio.run(run(args.tool, arguments))
    print(json.dumps(result, separators=(",", ":")))
    return int(bool(result.get("missing") or result.get("error")))


if __name__ == "__main__":
    sys.exit(main())
