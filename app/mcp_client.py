
import asyncio
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

MCP_SERVER_URL = "http://127.0.0.1:8001/mcp"


async def test_mcp_connection():
    print("Connecting to Twiggy Genie MCP server...")

    try:
        async with streamablehttp_client(MCP_SERVER_URL) as (
            read_stream,
            write_stream,
            _,
        ):
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()

                print("\nConnected successfully!")

                result = await session.list_tools()

                print("\nAvailable MCP tools:")

                for tool in result.tools:
                    print("-", tool.name)

    except Exception as error:
        print("MCP connection failed:", error)


if __name__ == "__main__":
    asyncio.run(test_mcp_connection())
