---
title: Liar's Dice
emoji: 🎲
colorFrom: blue
colorTo: purple
sdk: docker
pinned: false
---

# Liar's Dice — HTTPS Server + Browser Client

This adds a minimal HTTPS server (Flask + Socket.IO) and a browser client so you can play Liar's Dice from Chrome.

## Hugging Face Space

This project uses Flask and FastMCP, so the Space uses the Docker SDK. The
`Dockerfile` runs `app.py`, which starts both `server.py` and `server-mcp.py`.
The game web app listens on the port supplied by the hosting platform (31524
by default). The MCP server listens on port 31527 inside the container.

## Render

Deploy this repository as a Blueprint using `render.yaml`, or create a Docker
Web Service with this directory as its root. Render supplies `PORT`; the game
server and MCP server use it to communicate internally. Render exposes the
game web app publicly. The MCP endpoint is available through the same public
service at `/mcp`; the separate MCP port does not need its own public mapping.

Setup

1. Create a self-signed certificate (development only). In PowerShell (Git Bash / WSL / OpenSSL must be installed):

```powershell
openssl req -x509 -newkey rsa:4096 -keyout key.pem -out cert.pem -days 365 -nodes -subj "/CN=localhost"
```

2. Install Python requirements:

```powershell
python -m pip install -r requirements.txt
```

3. Run the game server and MCP server:

```powershell
python app.py
```

4. Open Chrome at: https://localhost:31524 — accept the self-signed certificate.

Notes
- The server uses `LiarDice.Player` class from the existing `LiarDice.py`. The server manages a single game room.
- This is a minimal prototype intended to demonstrate HTTPS + browser UI. It is not hardened for production.

## MCP API

`python app.py` starts both servers. The FastMCP HTTP server listens on

`http://127.0.0.1:31527/mcp` inside the container (or through the Flask
`/mcp` proxy) and forwards its tools to the Flask API on port 31524. It uses
`cert.pem` to verify the default local HTTPS
API. Set `LIARDICE_API_URL` to change the API URL or
`LIARDICE_API_CA_BUNDLE` to set a different CA bundle; set the latter to
`false` only when connecting to a development server with an untrusted
certificate. The MCP client URL can be changed with `LIARDICE_MCP_URL`.

The client module provides async wrappers for use from Python, and can invoke
tools from the command line by passing a tool name and JSON object:

```powershell
python client-mcp.py status '{"name":"Alice"}'
```
# Liar's Dice GUI

Run the GUI with:

```bash
python gui.py
```

This project uses the existing `LiarDice.py` game logic and a simple Tkinter GUI in `gui.py`.
