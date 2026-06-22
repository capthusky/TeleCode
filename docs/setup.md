# TeleCode Setup

## Requirements

- Windows machine with Codex installed locally
- `n8n` available locally or in Docker
- a Telegram bot token
- a public HTTPS URL for Telegram webhook delivery

## 1. Configure the bridge

Copy [`bridge/.env.example`](../bridge/.env.example) to `bridge/.env` and set:

- `TELEGRAM_OWNER_USER_ID`
- `N8N_CALLBACK_URL`
- `N8N_CALLBACK_SECRET`
- `CODEX_CLI_PATH`
- `CODEX_LAUNCH_CWD`
- `CODEX_TELEGRAM_HISTORY_DIR`
- `BRIDGE_PORT`

## 2. Import the TeleCode workflows into n8n

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\import-telecode-workflows.ps1
```

This generates the latest local workflow JSON and imports both TeleCode workflows into the `n8n` container named `n8n` by default.

## 3. Set the Telegram webhook

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\set-telecode-webhook.ps1 -BotToken <your-bot-token> -IngressWebhookUrl https://your-public-n8n-url/webhook/telecode-telegram-ingress
```

## 4. Start the local bridge

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\start-telecode-bridge.ps1
```

The bridge binds to `127.0.0.1` only. If `n8n` runs in Docker, it should reach the bridge through `http://host.docker.internal:<port>`.

## 5. Smoke test

Send these Telegram messages in order:

1. `hello`
2. a normal follow-up message
3. `/stop` during a longer task
4. `/new`
5. a folder-specific message like `inspect "C:\\Users\\you\\Desktop\\repo" and summarize it`

## Commands

- `/new` resets the conversation and deletes the old Codex thread after handoff export
- `/stop` interrupts the active run immediately and keeps the same thread
- any other message resumes the current thread or creates one if none exists