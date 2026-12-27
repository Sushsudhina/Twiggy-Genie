
import asyncio
import os
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client


async def main():
    token = os.environ.get("TWIGGY_TOKEN")

    if not token:
        print("Set TWIGGY_TOKEN before running this test.")
        return

    headers = {"Authorization": f"Bearer {token}"}

    async with streamablehttp_client(
        "http://127.0.0.1:8001/mcp",
        headers=headers
    ) as (read, write, _):

        async with ClientSession(read, write) as session:
            await session.initialize()

            print("MCP connected successfully!")

            result = await session.list_tools()

            for tool in result.tools:
                print("-", tool.name)

            print("\nTesting authenticated restaurant search...")

            result = await session.call_tool(
                "search_restaurants",
                {"city": "Bengaluru", "cuisine": ""}
            )

            for item in result.content:
                if hasattr(item, "text"):
                    print(item.text[:1500])


if __name__ == "__main__":
    asyncio.run(main())
