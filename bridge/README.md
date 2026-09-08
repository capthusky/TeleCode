# TeleCode Bridge

The TeleCode bridge is the service that turns Telegram tasks into Codex turns and sends cleaned-up events back to either `n8n` or Node-RED.

In TeleCode v2, the bridge is expected to run inside Docker together with Codex CLI. The older Windows-local bridge model is still documented as legacy setup, but it is no longer the preferred product direction.

## What it does

- keeps one long-lived `codex app-server --stdio` connection
- preserves one persistent Codex thread per Telegram chat by default
- supports `/new` to interrupt if needed, export the handoff, delete the old Codex thread, and reset saved state
- supports `/stop` to interrupt the active run immediately without creating a new thread
- supports `/workspaces`, `/where`, and `/help`
- interrupts the active turn when a newer Telegram task arrives
- resolves a workspace alias like `@repo` in v2/container mode
- still accepts at most one direct Windows path in v1/local mode
- writes plain Markdown handoff files to a host-mounted folder
- posts normalized callback events back to the selected orchestration workflow

## Main HTTP endpoints

- `POST /telegram-task`
- `GET /healthz`
- `GET /workspaces`
- `GET /history/current`

For local smoke tests without a real Telegram bot token, the bridge also exposes:

- `POST /mock-telegram/sendMessage`
- `GET /mock-telegram/messages`
- `DELETE /mock-telegram/messages`

## Environment

Preferred v2 environment variables:

- `TELEGRAM_OWNER_USER_ID`
- `TELECODE_CALLBACK_URL` (preferred shared name)
- `TELECODE_CALLBACK_SECRET` (preferred shared name)
- `CODEX_CLI_PATH`
- `TELECODE_LAUNCH_CWD`
- `TELECODE_HISTORY_DIR`
- `TELECODE_STATE_DIR`
- `TELECODE_WORKSPACES_FILE`
- `BRIDGE_PORT`

The bridge still accepts a few older v1-compatible fallbacks such as `CODEX_LAUNCH_CWD` and `CODEX_TELEGRAM_HISTORY_DIR`, but new setups should use the `TELECODE_*` names.
For compatibility, `N8N_CALLBACK_URL` and `N8N_CALLBACK_SECRET` remain valid fallbacks.

## Normal startup

From the repo root, the intended v2 startup path is:

```powershell
docker compose up -d
```

If you want to run only the bridge during local development, you can still start it directly after installing [`bridge/requirements.txt`](./requirements.txt).

## History export

Every Telegram-driven thread is exported as plain files on the host filesystem.

Per chat, TeleCode keeps:

- a readable per-thread handoff file such as `chat-<chatId>/<short-topic>.md`
- `LATEST.md` as the stable latest pointer
- `latest.json` as machine-readable metadata

The short topic filename is intentionally capped so the handoff stays easy to browse in Explorer.

## Tests

From the repo root:

```powershell
py -3 -m unittest bridge.tests.test_bridge_commands bridge.tests.test_path_parser bridge.tests.test_history_store bridge.tests.test_workspace_store
```
