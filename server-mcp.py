import os
from pathlib import Path
from typing import Any

import requests
from fastmcp import FastMCP


ROOT = Path(__file__).resolve().parent
CERT_FILE = ROOT / "cert.pem"
KEY_FILE = ROOT / "key.pem"
API_PORT = os.environ.get("PORT", "31524")
HTTPS_SETTING = os.environ.get("LIARDICE_USE_HTTPS")
USE_HTTPS = (
    HTTPS_SETTING.lower() in {"1", "true", "yes"}
    if HTTPS_SETTING is not None
    else CERT_FILE.exists() and KEY_FILE.exists()
)
DEFAULT_API_URL = (
    f"{'https://localhost' if USE_HTTPS else 'http://127.0.0.1'}:{API_PORT}"
)
API_URL = os.environ.get("LIARDICE_API_URL", DEFAULT_API_URL).rstrip("/")
VERIFY_TLS: bool | str = os.environ.get(
    "LIARDICE_API_CA_BUNDLE", str(CERT_FILE) if CERT_FILE.exists() else "true"
)
if VERIFY_TLS == "true":
    VERIFY_TLS = True
elif VERIFY_TLS == "false":
    VERIFY_TLS = False

mcp = FastMCP("Liar Dice")


def _request(
    method: str,
    endpoint: str,
    *,
    params: dict[str, Any] | None = None,
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    try:
        response = requests.request(
            method,
            f"{API_URL}/{endpoint}",
            params=params,
            json=payload,
            timeout=10,
            verify=VERIFY_TLS,
        )
    except requests.RequestException as exc:
        raise RuntimeError(f"Could not reach the Liar Dice HTTP API: {exc}") from exc

    try:
        result = response.json()
    except ValueError:
        result = {"error": response.text or "The HTTP API returned invalid JSON."}

    if not response.ok:
        detail = result.get("error", response.text)
        raise RuntimeError(
            f"HTTP API request {method} /{endpoint} failed "
            f"({response.status_code}): {detail}"
        )
    return result


@mcp.tool
def join(name: str, password: str) -> dict[str, Any]:
    """Join or reconnect to a game using a player name and password."""
    return _request("POST", "join", payload={"name": name, "password": password})


@mcp.tool
def start(duration: int | None = None) -> dict[str, Any]:
    """Start the game, optionally setting the turn timer duration in seconds."""
    payload = {} if duration is None else {"duration": duration}
    return _request("POST", "start", payload=payload)


@mcp.tool
def bid(name: str, quantity: int, face: int) -> dict[str, Any]:
    """Make a quantity and die-face bid for the current player's turn."""
    return _request(
        "POST",
        "bid",
        payload={"name": name, "quantity": quantity, "face": face},
    )


@mcp.tool
def challenge(name: str) -> dict[str, Any]:
    """Challenge the current bid as the named player."""
    return _request("POST", "challenge", payload={"name": name})


@mcp.tool
def status(name: str | None = None) -> dict[str, Any]:
    """Get game status, optionally including the named player's dice."""
    params = {} if name is None else {"name": name}
    return _request("GET", "status", params=params)


@mcp.tool
def chat_send(name: str, text: str) -> dict[str, Any]:
    """Send a chat message."""
    return _request("POST", "chat/send", payload={"name": name, "text": text})


@mcp.tool
def chat_all() -> dict[str, Any]:
    """Get all chat messages."""
    return _request("GET", "chat/all")


@mcp.tool
def chat_clear() -> dict[str, Any]:
    """Clear the chat history."""
    return _request("POST", "chat/clear")


if __name__ == "__main__":
    mcp.run(
        transport="http",
        host=os.environ.get("LIARDICE_MCP_HOST", "127.0.0.1"),
        port=int(os.environ.get("LIARDICE_MCP_PORT", "31527")),
    )
