# TeleCode

TeleCode gives you a Telegram front-end for Codex.

A Telegram message comes into `n8n`, TeleCode hands it to Codex, and the bot sends clean assistant updates and a final answer back to the same chat. You keep persistent thread behavior, interruption, and readable Markdown handoff files without exposing raw reasoning or tool chatter.

## TeleCode v2 goal

The preferred TeleCode v2 runtime is:

- one-time setup with `init-telecode.ps1`
- then normal operation with `docker compose up -d`

TeleCode v2 is designed around:

- `n8n` in Docker
- PostgreSQL in Docker
- the TeleCode bridge in Docker
- Codex CLI inside the bridge container
- host-mounted Markdown handoffs
- host-mounted workspace aliases

## Current status

This repo now contains both:

- a v1 hybrid implementation that runs the bridge locally on Windows
- a v2 Compose-first architecture scaffold for the portable product direction

## Recommended v2 quick start

1. Copy [`.env.example`](./.env.example) to `.env`, or let the init script create it.
2. Run the initializer:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\init-telecode.ps1 -PublicBaseUrl https://your-public-n8n-url -TelegramOwnerUserId 123456789 -Workspace 'repo=C:\Users\YourName\Desktop\Coding\repo'
```

3. Build the stack:

```powershell
docker compose build
```

4. Authenticate Codex once inside the bridge container:

```powershell
docker compose run --rm telecode-bridge codex
```

5. Start everything:

```powershell
docker compose up -d
```

## Workspace syntax

TeleCode v2 supports explicit workspace aliases inside Telegram messages.

Example:

```text
inspect @repo and summarize the failing tests
```

Useful commands:

- `/new` - reset the conversation and start fresh on the next message
- `/stop` - interrupt the active run but keep the same conversation
- `/workspaces` - list configured workspace aliases
- `/where` - show the current or most recent workspace
- `/help` - show TeleCode command usage

## Repo layout

- [`docker-compose.yml`](./docker-compose.yml) - main v2 runtime stack
- [`config/workspaces.example.json`](./config/workspaces.example.json) - sample workspace alias config
- [`scripts/init-telecode.ps1`](./scripts/init-telecode.ps1) - one-time setup helper
- [`bridge/`](./bridge) - FastAPI bridge, path parsing, history export, tests
- [`workflows/Utilities/`](./workflows/Utilities) - exact n8n workflow exports for TeleCode ingress and events
- [`docs/`](./docs) - architecture, host layout, setup, and legacy notes

## Included n8n flows

This repo includes the exact workflow exports used by TeleCode:

- [`TeleCode Ingress.json`](./workflows/Utilities/TeleCode%20Ingress.json)
- [`TeleCode Events.json`](./workflows/Utilities/TeleCode%20Events.json)

## Docs

- [`docs/setup.md`](./docs/setup.md) - v2 Compose-first setup
- [`docs/host-layout.md`](./docs/host-layout.md) - host folders, volumes, and workspace mapping
- [`docs/architecture.md`](./docs/architecture.md) - system behavior and lifecycle
- [`docs/docker.md`](./docs/docker.md) - image/build/runtime details
- [`docs/setup-v1.md`](./docs/setup-v1.md) - legacy v1 local-bridge setup