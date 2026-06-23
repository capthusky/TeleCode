# TeleCode v2 Setup

## Goal

After one-time setup, the normal run command should be:

```powershell
docker compose up -d
```

## 1. Create or review `.env`

You can either:

- copy [`.env.example`](../.env.example) to `.env` and edit it manually, or
- run the init script and let it generate `.env` for you

Minimum values you care about:

- `TELECODE_PUBLIC_BASE_URL`
- `TELEGRAM_OWNER_USER_ID`
- `TELEGRAM_BOT_TOKEN`

## 2. Run the initializer

Example:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\init-telecode.ps1 -PublicBaseUrl https://n8n.example.com -TelegramOwnerUserId YOUR_TELEGRAM_USER_ID -Workspace 'repo=C:\workspaces\repo' -Workspace 'docs=C:\workspaces\docs'
```

The initializer will create:

- `.env`
- `config/workspaces.json`
- `docker-compose.override.yml` when workspaces are provided
- host data folders under `data/`

By default, the initializer leaves `defaultWorkspace` as `null`, so plain Telegram messages stay in the neutral workspace unless you explicitly use `@alias`. If you want the older behavior, pass `-DefaultWorkspace repo`.

If you already have an existing TeleCode install with `defaultWorkspace` set to a repo alias, change it to `null` in `config/workspaces.json` and restart `telecode-bridge` before testing `/new`.

## 3. Build the stack

```powershell
docker compose build
```

## 4. Authenticate Codex once

The bridge container persists Codex state in a Docker volume. Run an interactive Codex session once and complete the login flow.

```powershell
docker compose run --rm telecode-bridge codex
```

After that, the persisted Codex home volume should retain the auth state.

## 5. Start TeleCode

```powershell
docker compose up -d
```

## 6. Point Telegram at n8n

Set the Telegram webhook to your public ingress URL:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\set-telecode-webhook.ps1 -BotToken <your-bot-token> -IngressWebhookUrl https://n8n.example.com/webhook/telecode-telegram-ingress
```

## 7. Smoke test

Try these messages in Telegram:

1. `hello`
2. `inspect @repo and summarize it`
3. `/workspaces`
4. `/where`
5. `/stop` during a longer task
6. `/new`

## Commands

- `/new` resets the conversation and deletes the old Codex thread after handoff export
- `/stop` interrupts the active run immediately and keeps the same thread
- `/workspaces` lists configured aliases
- `/where` shows the current or latest workspace
- `/help` shows command usage