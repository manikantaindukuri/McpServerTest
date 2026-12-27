"""python -m unittest discover tests   (uses a temporary database)"""

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))
TEMP = tempfile.TemporaryDirectory()
os.environ["DESK_DB"] = str(Path(TEMP.name) / "test.db")

from mcp import Client, StdioServerParameters  # noqa: E402

import store  # noqa: E402
from website import app  # noqa: E402

WEB = {"source": "website", "actor": "test"}


class Desk(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        store.DB_PATH.unlink(missing_ok=True)
        self.browser = app.test_client()

    def mcp(self):
        return Client(StdioServerParameters(
            command=sys.executable, args=[str(ROOT / "mcp_server.py")],
            env={"DESK_DB": os.environ["DESK_DB"]},
        ))

    def sign_up(self):
        return self.browser.post("/signup", data={"username": "mani", "password": "long enough"})

    def test_pages_need_a_login(self):
        for path in ("/", "/activity", "/employees/1", "/latest"):
            self.assertEqual(self.browser.get(path).location, "/login")
        self.browser.post("/employees", data={"name": "A", "email": "a@x.com", "role": "B"})
        self.assertEqual(store.list_employees(), [])

    def test_login_checks_the_password(self):
        self.sign_up()
        self.assertNotIn("long enough", store.find_user("mani")["password_hash"])
        self.browser.post("/logout")
        self.browser.post("/login", data={"username": "mani", "password": "wrong"})
        self.assertEqual(self.browser.get("/").status_code, 302)
        self.browser.post("/login", data={"username": "mani", "password": "long enough"})
        self.assertEqual(self.browser.get("/").status_code, 200)

    def test_website_adds_employee_and_note(self):
        self.sign_up()
        page = self.browser.post("/employees", follow_redirects=True,
                                 data={"name": "<b>Ana</b>", "email": "ana@x.com", "role": "Engineer"})
        self.assertIn("&lt;b&gt;Ana", page.text)
        page = self.browser.post("/employees/1/notes", data={"body": "Order laptop"}, follow_redirects=True)
        self.assertIn("Order laptop", page.text)
        self.browser.post("/notes/1", data={"done": "1"})
        self.assertTrue(store.get_employee(1)["notes"][0]["done"])

    async def test_agent_change_appears_on_website(self):
        self.sign_up()
        async with self.mcp() as mcp:
            names = {t.name for t in (await mcp.list_tools()).tools}
            self.assertEqual(names, {"list_employees", "get_employee", "add_employee", "add_note", "set_note_done"})
            added = await mcp.call_tool("add_employee", {"name": "Bo", "email": "bo@x.com", "role": "Designer"})
            self.assertFalse(added.is_error)
            await mcp.call_tool("add_note", {"employee_id": 1, "body": "Meet the team"})
            self.assertIn("Bo", str(await mcp.read_resource("desk://activity")))
            prompt = await mcp.get_prompt("onboard", {"name": "Cy", "email": "c@x.com", "role": "Chef"})
            self.assertIn("Cy", prompt.messages[0].content.text)
        self.assertIn("Meet the team", self.browser.get("/employees/1").text)
        self.assertIn("MCP server", self.browser.get("/activity").text)

    async def test_agent_gets_readable_errors(self):
        store.add_employee("Bo", "bo@x.com", "Designer", **WEB)
        async with self.mcp() as mcp:
            result = await mcp.call_tool("add_employee", {"name": "B", "email": "BO@x.com", "role": "X"})
            self.assertTrue(result.is_error)
            self.assertIn("already exists", result.content[0].text)
            result = await mcp.call_tool("add_note", {"employee_id": 99, "body": "x"})
            self.assertIn("no employee with id 99", result.content[0].text)


if __name__ == "__main__":
    unittest.main()
