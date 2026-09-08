# TeleCode

TeleCode gives Codex a Telegram front end. Send a task from your phone, continue a persistent Codex thread, interrupt or reset work, select an approved workspace, and receive clean progress and final answers in Telegram.

TeleCode ships with two orchestration editions. Choose the one that fits your automation stack.

| Edition | Best for | Runtime | Included workflow |
| --- | --- | --- | --- |
| **n8n** | Compose-first deployments and existing n8n users | n8n, PostgreSQL, and the bridge in Docker | Two n8n workflow exports |
| **Node-RED** | Local automation, Ollama users, and visual multi-engine routing | Node-RED plus a local or separately hosted bridge | One importable multi-engine flow |

Both editions use the same FastAPI bridge and `codex app-server --stdio` integration. Run one Telegram receiver for a bot token at a time so Telegram updates are consumed by only one edition.

## Features

- persistent Codex thread per Telegram chat
- interrupt-and-replace behavior when a newer task arrives
- `/stop` to interrupt work while keeping the thread
- `/new` to export the handoff and start a fresh thread
- approved workspace aliases such as `@repo`
- Markdown handoffs with `LATEST.md` and machine-readable metadata
- configurable Codex model and reasoning effort
- clean Telegram callbacks without raw reasoning or tool chatter
- owner user ID restriction
- shared callback secret support

The Node-RED edition also adds an engine selector:

1. Ollama Chat using local inference
2. OpenAI Chat using `gpt-4o-mini` by default
3. Codex Agent using `gpt-5.6-terra` by default, with tools and workspace access

## Choose an installation

### n8n edition

Use the n8n edition for the packaged Docker Compose stack with PostgreSQL and automatic workflow import.

1. Run the initializer:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\init-telecode.ps1 -PublicBaseUrl https://n8n.example.com -TelegramOwnerUserId YOUR_TELEGRAM_USER_ID -Workspace 'repo=C:\workspaces\repo'
```

2. Build and authenticate Codex:

```powershell
docker compose build
docker compose run --rm telecode-bridge codex
```

3. Start the stack:

```powershell
docker compose up -d
```

See [the complete n8n setup guide](./docs/setup.md).

### Node-RED edition

Use the Node-RED edition when you already run Node-RED or want one Telegram bot that can switch among Ollama, OpenAI, and Codex.

1. Install `node-red-contrib-telegrambot` and `node-red-contrib-openai`.
2. Import [`TeleCode Multi-Engine.json`](./workflows/Node-RED/TeleCode%20Multi-Engine.json).
3. Configure the Telegram and OpenAI credential nodes.
4. Copy `bridge/.env.node-red.example` to `bridge/.env` and configure the owner, callback, and local paths.
5. Start the bridge:

```powershell
.\scripts\start-telecode-bridge.ps1 -Background
```

6. Enable the flow, send `/engine`, and choose `1`, `2`, or `3`.

See [the complete Node-RED setup guide](./docs/setup-node-red.md).

## How it works

```mermaid
flowchart LR
    Telegram[Telegram] --> Choice{Choose an edition}
    Choice --> N8N[n8n workflows]
    Choice --> NodeRED[Node-RED multi-engine flow]
    NodeRED --> Ollama[Ollama]
    NodeRED --> OpenAI[OpenAI chat]
    NodeRED --> Bridge[TeleCode bridge]
    N8N --> Bridge
    Bridge --> AppServer[Codex app-server]
    AppServer --> Workspace[Approved workspace]
    Bridge --> Handoffs[Markdown handoffs]
    Bridge --> N8N
    Bridge --> NodeRED
    N8N --> Telegram
    NodeRED --> Telegram
```

TeleCode is an orchestration layer around Codex. It inherits the authentication, provider, proxy, endpoint, and API-key configuration of the Codex CLI in the environment where the bridge runs.

## Thread and handoff behavior

A normal message continues the current Codex thread. A newer message interrupts active work and replaces it in the same thread. `/stop` interrupts without resetting. `/new` exports the current handoff, removes the saved thread association, and starts a fresh thread on the next task.

Per Telegram chat, the bridge writes:

- `chat-<chatId>/<short-topic>.md`
- `LATEST.md`
- `latest.json`

## Commands

| Command | Behavior |
| --- | --- |
| `/start` | Start the bot or show the Node-RED engine selector |
| `/engine` | Select an engine in the Node-RED edition |
| `/status` | Show Node-RED engine and bridge status |
| `/new` | Reset conversation state |
| `/stop` | Interrupt the active Codex turn |
| `/workspaces` | List approved workspaces |
| `/where` | Show the active workspace |
| `/help` | Show command help |

## Repository layout

- [`bridge/`](./bridge) - shared FastAPI and Codex app-server bridge
- [`workflows/Utilities/`](./workflows/Utilities) - n8n workflow exports
- [`workflows/Node-RED/`](./workflows/Node-RED) - Node-RED multi-engine flow export
- [`scripts/init-telecode.ps1`](./scripts/init-telecode.ps1) - n8n/Compose initializer
- [`scripts/start-telecode-bridge.ps1`](./scripts/start-telecode-bridge.ps1) - local Windows bridge launcher
- [`config/workspaces.example.json`](./config/workspaces.example.json) - container workspace example
- [`config/workspaces.node-red.example.json`](./config/workspaces.node-red.example.json) - local Node-RED workspace example
- [`docs/setup.md`](./docs/setup.md) - n8n setup
- [`docs/setup-node-red.md`](./docs/setup-node-red.md) - Node-RED setup
- [`docs/architecture.md`](./docs/architecture.md) - lifecycle and design
- [`docs/docker.md`](./docs/docker.md) - images and runtime details
- [`docs/setup-v1.md`](./docs/setup-v1.md) - legacy local bridge notes

## Included workflows

### n8n

- [`TeleCode Ingress.json`](./workflows/Utilities/TeleCode%20Ingress.json)
- [`TeleCode Events.json`](./workflows/Utilities/TeleCode%20Events.json)

### Node-RED

- [`TeleCode Multi-Engine.json`](./workflows/Node-RED/TeleCode%20Multi-Engine.json)

Never commit Telegram bot tokens, OpenAI keys, Codex credentials, or populated `.env` files.
