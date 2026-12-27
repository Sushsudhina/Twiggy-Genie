import asyncio
import os
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client


async def main():
    token = os.environ.get("TWIGGY_TOKEN")

    if not token:
        print("Token missing. Set TWIGGY_TOKEN first.")
        return

    headers = {"Authorization": f"Bearer {token}"}

    async with streamablehttp_client(
        "http://127.0.0.1:8001/mcp",
        headers=headers
    ) as (read, write, _):

        async with ClientSession(read, write) as session:
            await session.initialize()

            print("MCP connected!")

            result = await session.call_tool(
                "get_menu",
                {"restaurant_id": "R001"}
            )

            for item in result.content:
                if hasattr(item, "text"):
                    print(item.text)


if __name__ == "__main__":
    asyncio.run(main())