# TeleCode Bridge

This bridge runs on Windows next to Codex and gives `n8n` workflows a simple HTTP API for Telegram-driven Codex tasks.

## What it does

- keeps one long-lived `codex app-server --stdio` process
- preserves a single Codex thread by default
- supports `/new` to export the old handoff, delete the old Codex thread, and reset the saved thread
- supports `/stop` to interrupt the active turn immediately without creating a new thread
- interrupts the active turn when a new Telegram task arrives
- strips at most one Windows folder path from the message and uses it only for that turn
- posts normalized events back to `n8n`

## Environment

Copy `bridge/.env.example` to a local `.env` file or set the variables in PowerShell before starting the bridge.

- `TELEGRAM_OWNER_USER_ID`: only this Telegram user can submit tasks
- `N8N_CALLBACK_URL`: the `n8n` webhook that receives bridge events
- `N8N_CALLBACK_SECRET`: shared secret sent as `x-codex-bridge-secret`
- `CODEX_CLI_PATH`: full path to `codex.exe`
- `CODEX_LAUNCH_CWD`: neutral workspace used when Telegram does not specify a folder
- `CODEX_TELEGRAM_HISTORY_DIR`: local folder where handoff files are exported
- `BRIDGE_PORT`: local bridge port

## Start

From the repo root:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\start-telecode-bridge.ps1
```

The bridge binds to `127.0.0.1` only. If `n8n` runs in Docker, it should call the bridge through `http://host.docker.internal:<port>`.

Repeated bridge starts are single-instance. The startup script stops older bridge `uvicorn` processes for the configured port before launching the new one and waits for `GET /healthz` to become ready.

## Local history export

Every Telegram-driven thread is exported locally so the conversation can be reopened later from Codex.

- per-thread handoff snapshot: `chat-<chatId>/<short-topic>.md`
- stable latest handoff pointer: `chat-<chatId>/LATEST.md`
- stable latest metadata pointer: `chat-<chatId>/latest.json`

The short topic file name stays readable and is capped at 30 characters before `.md`.

## Local smoke mode

The `n8n` workflows fall back to a bridge-hosted mock Telegram sink when `TELEGRAM_BOT_TOKEN` is not available in the `n8n` container.

- mocked send endpoint: `POST /mock-telegram/sendMessage`
- inspect captured messages: `GET /mock-telegram/messages`
- clear captured messages: `DELETE /mock-telegram/messages`