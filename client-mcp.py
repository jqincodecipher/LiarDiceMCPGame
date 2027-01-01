import argparse
import asyncio
import json
import os
from typing import Any

from fastmcp import Client


DEFAULT_MCP_URL = "http://127.0.0.1:31524/mcp"


class LiarDiceMCPClient:
    """Convenience wrappers for the tools exposed by server-mcp.py."""

    def __init__(self, url: str | None = None) -> None:
        self._client = Client(url or os.environ.get("LIARDICE_MCP_URL", DEFAULT_MCP_URL))

    async def __aenter__(self) -> "LiarDiceMCPClient":
        await self._client.__aenter__()
        return self

    async def __aexit__(self, exc_type: Any, exc: Any, traceback: Any) -> None:
        await self._client.__aexit__(exc_type, exc, traceback)

    async def call_tool(
        self, name: str, arguments: dict[str, Any] | None = None
    ) -> Any:
        return await self._client.call_tool(name, arguments or {})

    async def join(self, name: str, password: str) -> Any:
        return await self.call_tool("join", {"name": name, "password": password})

    async def start(self, duration: int | None = None) -> Any:
        arguments = {} if duration is None else {"duration": duration}
        return await self.call_tool("start", arguments)

    async def bid(self, name: str, quantity: int, face: int) -> Any:
        return await self.call_tool(
            "bid", {"name": name, "quantity": quantity, "face": face}
        )

    async def challenge(self, name: str) -> Any:
        return await self.call_tool("challenge", {"name": name})

    async def status(self, name: str | None = None) -> Any:
        arguments = {} if name is None else {"name": name}
        return await self.call_tool("status", arguments)

    async def chat_send(self, name: str, text: str) -> Any:
        return await self.call_tool("chat_send", {"name": name, "text": text})

    async def chat_all(self) -> Any:
        return await self.call_tool("chat_all")

    async def chat_clear(self) -> Any:
        return await self.call_tool("chat_clear")


async def main() -> None:
    parser = argparse.ArgumentParser(description="Call a Liar Dice MCP tool.")
    parser.add_argument(
        "tool",
        choices=(
            "join",
            "start",
            "bid",
            "challenge",
            "status",
            "chat_send",
            "chat_all",
            "chat_clear",
        ),
    )
    parser.add_argument(
        "arguments",
        nargs="?",
        default="{}",
        help='Tool arguments as a JSON object, for example \'{"name":"Alice"}\'.',
    )
    args = parser.parse_args()
    arguments = json.loads(args.arguments)
    if not isinstance(arguments, dict):
        parser.error("arguments must be a JSON object")

    async with LiarDiceMCPClient() as client:
        result = await client.call_tool(args.tool, arguments)
    print(json.dumps(result.model_dump(mode="json"), indent=2))


if __name__ == "__main__":
    asyncio.run(main())
