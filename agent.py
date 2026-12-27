"""A small agent: Claude + the MCP server's tools + a loop.

    python agent.py "Add Priya Shah, priya@example.com, as a designer and
                     assign her a note to set up her laptop"

It asks before every change. Needs a Claude API sign-in (see README.md).
"""

import asyncio
import sys
from pathlib import Path

import anthropic
from mcp import Client, StdioServerParameters

import store

MODEL = "claude-opus-5-6"
MAX_TURNS = 20

SERVER = StdioServerParameters(
    command=sys.executable,
    args=[str(Path(__file__).parent / "mcp_server.py")],
    env={"DESK_DB": str(store.DB_PATH)},  # the same database the website uses
)


def approve(tool, arguments):
    """Reading is free. Anything else needs a yes from you."""
    if tool.annotations and tool.annotations.read_only_hint:
        return True
    try:
        return input(f"   Allow {tool.name}? [y/N] ").strip().lower() == "y"
    except EOFError:
        return False


async def run_tool(mcp, tools, call):
    """Carry out one tool call that Claude asked for, through the MCP server."""
    print(f"\n[tool] {call.name} {call.input}")
    if approve(tools[call.name], call.input):
        result = await mcp.call_tool(call.name, call.input)
        text = "\n".join(c.text for c in result.content if c.type == "text")
        failed = bool(result.is_error)
    else:
        text, failed = "The user said no to this action. Do not retry it.", True
    print(f"   {'error' if failed else 'result'}: {text}")
    return {"type": "tool_result", "tool_use_id": call.id, "content": text or "(empty)", "is_error": failed}


async def main(goal):
    claude = anthropic.AsyncAnthropic()

    # 1. Connect to the MCP server and ask what it can do.
    async with Client(SERVER) as mcp:
        tools = {t.name: t for t in (await mcp.list_tools()).tools}
        print("Tools from the MCP server:", ", ".join(tools))

        # 2. Describe those tools to Claude in the shape its API expects.
        claude_tools = [
            {"name": t.name, "description": t.description or "", "input_schema": t.input_schema}
            for t in tools.values()
        ]
        messages = [{"role": "user", "content": goal}]

        # 3. The agent loop: think, act, look at the result, repeat.
        for _ in range(MAX_TURNS):
            response = await claude.beta.messages.create(
                model=MODEL,
                max_tokens=16000,
                system=mcp.instructions or "",
                tools=claude_tools,
                messages=messages,
                output_config={"effort": "medium"},
                # If a safety check declines the request, let another model try.
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
            for block in response.content:
                if block.type == "text":
                    print(f"\nClaude: {block.text}")

            if response.stop_reason == "end_turn":
                return  # Claude has nothing more to do.
            if response.stop_reason != "tool_use":
                sys.exit(f"Stopped early: {response.stop_reason}")

            # Claude only *asks* for tools. Our code runs them and reports back.
            results = [await run_tool(mcp, tools, b) for b in response.content if b.type == "tool_use"]
            messages.append({"role": "assistant", "content": response.content})
            messages.append({"role": "user", "content": results})

        sys.exit(f"Stopped after {MAX_TURNS} turns.")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit('Usage: python agent.py "what you want done"')
    asyncio.run(main(" ".join(sys.argv[1:])))
