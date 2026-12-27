# Employee desk: learn MCP by watching it work

A small website where people log in, add employees and assign notes to them.
An AI agent can do the same jobs through an MCP server.

```
 You ──────────────► website.py ─────┐
                                     ├──► store.py ──► data/desk.db
 Claude ──► client ──► mcp_server.py ┘
            (Claude Desktop, or agent.py)
```

## The four ideas

| Idea | What it is | Where to look |
|---|---|---|
| **Tool** | A function the model may ask to run, such as `add_employee` | `@mcp.tool` in `mcp_server.py` |
| **MCP server** | A program that offers tools in a standard format. There is no AI in it | `mcp_server.py` |
| **MCP client** | The program that starts the server, lists its tools and calls them | `explore.py`, `agent.py`, Claude Desktop |
| **Agent** | A model in a loop: choose a tool, see the result, choose again, stop when done | the `for` loop in `agent.py` |

The model never touches your database. It only *asks* for a tool. The client
decides whether to run it, and the server does the work.

## 1. Set up

You need Python 3.11 or newer (`python3 --version`). In this folder:

```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## 2. Use the website as a person

```bash
python website.py
```

Open http://127.0.0.1:5050, create an account, add an employee and assign a note.
Leave the **Activity** page open. It shows which door each change came through.

## 3. See MCP without any AI

In a second terminal (activate `.venv` again):

```bash
python explore.py
```

This prints the real messages between a client and the server: handshake,
`tools/list`, `tools/call`, and an error. Compare the `tools/list` answer with
the functions in `mcp_server.py`: names, descriptions and parameters all come from there.

## 4. Let Claude use it

### Option A: Claude Desktop (no API key)

1. Print the settings for your computer:

   ```bash
   python -c "import json,sys,pathlib; print(json.dumps({'mcpServers': {'employee-desk': {'command': sys.executable, 'args': [str(pathlib.Path('mcp_server.py').resolve())]}}}, indent=2))"
   ```
2. In the menu bar choose **Claude > Settings > Developer > Edit Config**, and paste
   that into `claude_desktop_config.json`. If the file already has content, keep it
   and add only the `employee-desk` part inside `mcpServers`.
3. Quit Claude Desktop completely and open it again.
4. Ask: *"Add Priya Shah, priya@example.com, as a designer, and assign her a note to
   set up her laptop."* Approve the tool calls and watch the Activity page.

On a Mac, if the tools don't show up, look in `~/Library/Logs/Claude/mcp-server-employee-desk.log`.

### Option B: your own agent (uses the Claude API, which is billed separately)

```bash
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
python agent.py "Add Priya Shah, priya@example.com, as a designer and assign her a note to set up her laptop"
```

It prints every tool call and asks you before each change.

## 5. Try these

1. **Make the agent recover.** Ask it to add someone whose email already exists.
   The error text goes back to the model, which decides what to do next.
2. **Change a description.** Edit the docstring of `add_note`, restart the client and
   see how Claude's behaviour changes. Docstrings are instructions to the model.
3. **Add a tool.** Write `change_role` in `store.py`, then expose it in `mcp_server.py`
   with `@mcp.tool`. Run `explore.py` and find it in the list. `agent.py` needs no change.

## Good to know

- The website login protects the website only. The MCP server runs as you, on your
  computer, so whoever starts it has full access. A server shared over the internet
  would need its own sign-in.
- There is no delete tool, on purpose: an agent can only do what you expose.
- `python website.py` is for learning on your own computer, not for public hosting.
- Run the tests with `python -m unittest discover tests`. To start over, delete `data/`.

More: [MCP docs](https://modelcontextprotocol.io), [Python SDK docs](https://py.sdk.modelcontextprotocol.io).
