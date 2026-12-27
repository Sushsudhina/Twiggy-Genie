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

            result = await session.call_tool(
                "cancel_order",
                {
                    "order_id": "75bf1c08-6c1e-4e93-8078-eecaa94eb084"
                }
            )

            for item in result.content:
                if hasattr(item, "text"):
                    print(item.text)


if __name__ == "__main__":
    asyncio.run(main())