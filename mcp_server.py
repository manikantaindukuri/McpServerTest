"""Door 2: the MCP server, for AI agents.

You normally don't run this yourself. An MCP client (Claude Desktop, agent.py,
explore.py) starts it and talks to it over stdin and stdout.

For each tool, the client is told three things, all taken from the code below:
the function's name, its docstring, and its typed parameters. The model reads
those to decide which tool to use, so the docstrings are instructions.
"""

from typing import Annotated

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

import store

mcp = MCPServer(
    "employee-desk",
    instructions="Manage employees and the notes assigned to them. "
                 "Look an employee up to get their id before assigning a note.",
)

# Hints for the client. agent.py uses them to decide when to ask you first.
READS = ToolAnnotations(read_only_hint=True)
WRITES = ToolAnnotations(read_only_hint=False, destructive_hint=False)


def run(action, *args, **kwargs):
    """ToolError text is sent to the model, so it can read it and correct itself."""
    try:
        return action(*args, **kwargs)
    except store.DeskError as error:
        raise ToolError(str(error)) from error


# ---------- tools: actions the model can choose to take ----------

@mcp.tool(annotations=READS)
def list_employees(
    search: Annotated[str, Field(description="Part of a name, email or role. Empty lists everyone.")] = "",
) -> list[dict]:
    """Find employees and their ids, with how many notes each one has."""
    return run(store.list_employees, search)


@mcp.tool(annotations=READS)
def get_employee(employee_id: int) -> dict:
    """Get one employee with all of their notes, including each note's id."""
    return run(store.get_employee, employee_id)


@mcp.tool(annotations=WRITES)
def add_employee(name: str, email: str, role: str) -> dict:
    """Add a new employee. Returns the new employee, including their id.

    Ask the user for any detail they did not give. Never make up an email.
    """
    return run(store.add_employee, name, email, role, source="mcp", actor="add_employee")


@mcp.tool(annotations=WRITES)
def add_note(employee_id: int, body: str) -> dict:
    """Assign a note to an existing employee, such as a task or a reminder."""
    return run(store.add_note, employee_id, body, source="mcp", actor="add_note")


@mcp.tool(annotations=WRITES)
def set_note_done(note_id: int, done: bool = True) -> dict:
    """Mark a note as done, or reopen it with done=false."""
    return run(store.set_note_done, note_id, done, source="mcp", actor="set_note_done")


# ---------- a resource: data the app or user can attach as context ----------

@mcp.resource("desk://activity")
def recent_activity() -> str:
    """The latest changes, made by people and by agents."""
    return "\n".join(
        f"{a['created_at']} [{a['source']}] {a['actor']}: {a['summary']}"
        for a in store.list_activity(20)
    ) or "Nothing has happened yet."


# ---------- a prompt: a ready-made request the user can pick ----------

@mcp.prompt()
def onboard(name: str, email: str, role: str) -> str:
    """Add a new starter and assign their first notes."""
    return (f"Add {name} ({email}) as a {role}. Then assign them three short notes "
            f"for their first week that suit the role, and summarise what you did.")


if __name__ == "__main__":
    mcp.run(transport="stdio")
