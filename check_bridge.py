"""Optional stdio integration smoke test against a running local demo API."""

import asyncio, secrets, sys, json
import httpx
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def main():
    with httpx.Client(base_url="http://127.0.0.1:8000/api/", trust_env=False) as api:

        def call(op, **payload):
            return api.post(op, json=payload).raise_for_status().json()

        name = "smoke" + secrets.token_hex(5)
        call("signup", user=name, password=secrets.token_urlsafe())
        room = call("create", name="Bridge smoke")["id"]
        key = call("register", name=name, role="normalize")["token"]
        call("offer", room=room, name=name)
        server = StdioServerParameters(
            command=sys.executable,
            args=["bridge.py"],
            env={"RELAY_ROOM": room, "RELAY_KEY": key},
        )
        async with stdio_client(server) as streams, ClientSession(*streams) as session:
            await session.initialize()
            assert {t.name for t in (await session.list_tools()).tools} == {
                "recompute",
                "propose",
                "inbox",
                "deliver",
                "confirm",
            }
            result = await session.call_tool("inbox", {})
            assert json.loads(result.content[0].text) == {"state": "draft"}
            print("MCP connected, scoped inbox returned draft")
        call("revoke", name=name)


if __name__ == "__main__":
    asyncio.run(main())
