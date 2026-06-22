# TeleCode v1 Local Setup

This is the older hybrid mode where `n8n` may run in Docker but the TeleCode bridge runs directly on Windows beside your local Codex install.

## Steps

1. Copy [`bridge/.env.example`](../bridge/.env.example) to `bridge/.env`
2. Import the TeleCode workflows into `n8n`
3. Point Telegram at the ingress webhook
4. Start the local bridge:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\start-telecode-bridge.ps1
```

This mode is still useful for local development, but TeleCode v2 is the preferred long-term architecture.