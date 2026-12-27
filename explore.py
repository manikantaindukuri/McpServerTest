"""See MCP with no AI and no MCP library: just JSON messages over a pipe.

This starts mcp_server.py and plays the client by hand. "-->" is what the
client sends, "<--" is what the server answers. It only reads data.
"""

import itertools
import json
import subprocess
import sys
from pathlib import Path

server = subprocess.Popen(
    [sys.executable, str(Path(__file__).parent / "mcp_server.py")],
    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
    text=True, encoding="utf-8",
)
ids = itertools.count(1)


def send(message):
    print("\n-->", json.dumps(message, indent=2))
    server.stdin.write(json.dumps(message) + "\n")
    server.stdin.flush()


def request(method, params):
    message = {"jsonrpc": "2.0", "id": next(ids), "method": method, "params": params}
    send(message)
    while True:
        line = server.stdout.readline()
        if not line:
            sys.exit("The server stopped. Run 'python mcp_server.py' to see why.")
        reply = json.loads(line)
        if reply.get("id") == message["id"]:
            print("\n<--", json.dumps(reply, indent=2))
            return reply


def step(title):
    print(f"\n{'=' * 70}\n{title}\n{'=' * 70}")


try:
    step("1. Handshake: agree on a protocol version and say what we can do")
    request("initialize", {
        "protocolVersion": "2025-11-25",
        "capabilities": {},
        "clientInfo": {"name": "explore", "version": "1.0"},
    })
    send({"jsonrpc": "2.0", "method": "notifications/initialized"})

    step("2. Discovery: which tools do you have? (An agent shows this list to the model)")
    request("tools/list", {})

    step("3. Action: call one tool")
    request("tools/call", {"name": "list_employees", "arguments": {}})

    step("4. A mistake: the error comes back as text the model can read")
    request("tools/call", {"name": "get_employee", "arguments": {"employee_id": 9999}})
finally:
    server.stdin.close()
    server.wait(timeout=10)
