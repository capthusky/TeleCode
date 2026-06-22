# TeleCode

TeleCode lets you send a Telegram message, route it through `n8n`, hand it to Codex, and receive clean progress updates and a final answer back in the same chat.

It is built for people who want a practical Telegram front-end for Codex without exposing raw reasoning or tool chatter to the user.

## What it does

- keeps one persistent Codex conversation by default
- continues the same Telegram chat until you send `/new`
- supports `/stop` to halt the current run without resetting the thread
- interrupts an older run when a newer Telegram message arrives
- optionally detects one Windows folder path inside the message and applies it only to that turn
- sends assistant-facing progress and final messages back to Telegram
- writes readable local Markdown handoffs for each Telegram-driven thread

## Architecture

TeleCode v1 is a hybrid setup:

1. `n8n` handles Telegram webhooks and outbound Telegram replies
2. the TeleCode bridge runs on Windows next to your local Codex install
3. the bridge talks to `codex app-server --stdio`

This means `n8n` can run in Docker, but the bridge still runs locally on the machine that has Codex installed.

## Repo layout

- [`bridge/`](./bridge) - FastAPI bridge service, path parsing, history export, tests
- [`scripts/`](./scripts) - workflow generation/import helpers and bridge startup scripts
- [`workflows/Utilities/`](./workflows/Utilities) - importable n8n workflow JSON for TeleCode ingress and events
- [`docs/`](./docs) - setup, architecture, and Docker notes
- [`docker/`](./docker) - packaging assets for the `n8n` side

## Quick start

1. Prepare your Telegram bot and note its token.
2. Make sure your `n8n` instance is reachable by Telegram through a public HTTPS URL.
3. Copy [`bridge/.env.example`](./bridge/.env.example) to `bridge/.env` and fill in the values.
4. Import the TeleCode workflows into `n8n`:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\import-telecode-workflows.ps1
```

5. Point Telegram at your ingress webhook:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\set-telecode-webhook.ps1 -BotToken <your-bot-token> -IngressWebhookUrl https://your-public-n8n-url/webhook/telecode-telegram-ingress
```

6. Start the local bridge:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\start-telecode-bridge.ps1
```

## Commands

- normal message: continue the current TeleCode thread, or create one if none exists
- `/new`: export the old handoff, delete the old Codex thread, and make the next normal message start fresh
- `/stop`: interrupt the active turn immediately and keep the same thread for the next message

## Included n8n flows

This repo includes the exact workflow exports used by TeleCode:

- [`TeleCode Ingress.json`](./workflows/Utilities/TeleCode%20Ingress.json)
- [`TeleCode Events.json`](./workflows/Utilities/TeleCode%20Events.json)

## More docs

- [`docs/setup.md`](./docs/setup.md)
- [`docs/architecture.md`](./docs/architecture.md)
- [`docs/docker.md`](./docs/docker.md)