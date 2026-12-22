import asyncio
import importlib.util
import json
import os
import pathlib
import sys
import tempfile
import unittest

SERVER = pathlib.Path(__file__).resolve().parent.parent / "mcp-server"


def has_sdk():
    if not importlib.util.find_spec("mcp"):
        return False
    import mcp
    return hasattr(mcp, "Client")  # New in version 2, which the server needs.


@unittest.skipUnless(has_sdk(), "version 2 of the MCP SDK is not installed")
class TestServer(unittest.TestCase):
    def test_a_client_can_use_the_tools(self):
        from mcp import Client, StdioServerParameters, stdio_client

        async def talk(base):
            env = {**os.environ, "RATTLE_INDEX_URL": base, "PYTHONPATH": str(SERVER)}
            params = StdioServerParameters(command=sys.executable, args=["-m", "rattle_index_mcp.server"], env=env)
            async with Client(stdio_client(params)) as c:
                tools = (await c.list_tools()).tools
                found = await c.call_tool("search_projects", {"query": "http"})
                missing = await c.call_tool("get_project", {"project": "zzz"})
                return tools, found, missing

        e = {"id": "a-http", "name": "http", "description": "d", "kind": "crate", "ecosystem": "rattle", "category": "net"}
        with tempfile.TemporaryDirectory() as td:
            (pathlib.Path(td) / "index.json").write_text(json.dumps({"categories": [], "entries": [e]}), encoding="utf-8")
            tools, found, missing = asyncio.run(talk(td))
        self.assertEqual({t.name for t in tools}, {"search_projects", "get_project", "get_check_history", "list_categories"})
        self.assertTrue(all(t.annotations.read_only_hint for t in tools))
        search = next(t for t in tools if t.name == "search_projects")
        self.assertIn("proof_check", search.input_schema["properties"])
        self.assertEqual(json.loads(found.content[0].text)["projects"][0]["id"], "a-http")
        self.assertTrue(missing.is_error)
        self.assertIn("No project zzz", missing.content[0].text)


if __name__ == "__main__":
    unittest.main()
