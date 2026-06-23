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

## What TeleCode actually is

TeleCode is mainly an orchestration layer around Codex itself.

It does not replace Codex model configuration or invent a separate model gateway. Instead, it:

- receives messages from Telegram through `n8n`
- decides whether to continue, interrupt, stop, or reset a Codex thread
- passes the task into `codex app-server --stdio`
- stores readable handoff files on disk
- sends assistant-visible progress and final answers back to Telegram

That makes this repo especially useful when you already have a Codex setup that works and you want to add:

- Telegram control
- persistent chat behavior
- interrupt and replace behavior
- exported handoff history
- workspace alias routing

## How threads work

TeleCode keeps one persistent Codex thread per Telegram chat by default.

- A normal message continues the same thread.
- `/stop` interrupts the active run immediately, but keeps the same thread alive for the next message.
- `/new` interrupts if needed, exports the handoff, deletes the old Codex thread, and makes the next normal message start a fresh thread.
- If a second Telegram message arrives while Codex is still working, TeleCode interrupts the older run and replaces it with the newer one in the same thread.

This gives Telegram a more natural chat feel while still letting Codex behave like a persistent working session instead of a stateless one-off command runner.

## How handoffs work

TeleCode writes plain Markdown handoff files to the host filesystem so you can reopen or review the work later without scraping a database.

Per Telegram chat, TeleCode keeps:

- a readable per-thread handoff file such as `chat-<chatId>/<short-topic>.md`
- `LATEST.md` as the stable latest pointer
- `latest.json` as machine-readable metadata

The handoff file is meant to be easy to browse in Explorer and easy to pass back into Codex later if you want to continue the work manually in the UI or another session.

## How this relates to Codex config, proxies, and API keys

TeleCode talks to the Codex CLI, not directly to the model provider.

In practice, that means TeleCode inherits whatever Codex configuration is already working in that environment. In v2, the bridge container persists Codex home in the `telecode_codex_home` Docker volume, so Codex auth and config survive restarts.

So if your Codex CLI is configured to work through a proxy or alternative upstream, TeleCode is generally compatible with that because it is driving Codex rather than bypassing it. For example, if you have a working local Codex setup that uses a local proxy or OpenAI-compatible gateway with its own API-key setup, TeleCode should use that same Codex-side configuration as long as the CLI itself works in the bridge environment.

The practical rule is simple:

- if `codex` works in the environment where TeleCode runs, TeleCode can usually use it
- if you need to change provider, proxy, endpoint, or API-key behavior, that is usually a Codex configuration concern rather than a TeleCode application concern

## Current status

This repo now contains both:

- a v1 hybrid implementation that runs the bridge locally on Windows
- a v2 Compose-first architecture scaffold for the portable product direction

## Recommended v2 quick start

1. Copy [`.env.example`](./.env.example) to `.env`, or let the init script create it.
2. Run the initializer:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\init-telecode.ps1 -PublicBaseUrl https://n8n.example.com -TelegramOwnerUserId YOUR_TELEGRAM_USER_ID -Workspace 'repo=C:\workspaces\repo'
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

TeleCode v2 supports explicit workspace aliases inside Telegram messages. By default, plain messages stay in the neutral workspace unless you intentionally configure `-DefaultWorkspace`.

Example:

```text
inspect @repo and summarize the failing tests
```

Useful commands:

If you want plain messages to always target one workspace, you can still opt in during setup with `-DefaultWorkspace repo`.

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