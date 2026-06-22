# TeleCode Docker Details

## Primary runtime

TeleCode v2 is meant to be run with:

```powershell
docker compose up -d
```

## Services in `docker-compose.yml`

- `postgres` - database for `n8n`
- `n8n` - Telegram-facing workflow runtime
- `telecode-bridge` - FastAPI bridge plus Codex CLI runtime

## Persisted data

Docker volumes:

- `telecode_postgres_data`
- `telecode_n8n_data`
- `telecode_codex_home`

Host-mounted directories:

- `./config`
- `./data/history`
- `./data/state`
- `./data/default-workspace`
- workspace mounts generated into `docker-compose.override.yml`

## Bridge image

The bridge image is built from [`docker/telecode-bridge/Dockerfile`](../docker/telecode-bridge/Dockerfile).

It installs:

- Python
- bridge dependencies from `bridge/requirements.txt`
- Node.js
- the Codex CLI through `npm`

## n8n image

The `n8n` image is still built from [`docker/telecode-n8n/Dockerfile`](../docker/telecode-n8n/Dockerfile) so the TeleCode workflows can be bundled and auto-imported on first boot.

## Workspace mounting strategy

The base compose file does not hardcode your personal folders.

Instead, `scripts/init-telecode.ps1` generates `docker-compose.override.yml` with alias-specific bind mounts, for example:

```yaml
services:
  telecode-bridge:
    volumes:
      - type: bind
        source: 'C:\Users\YourName\Desktop\Coding\repo'
        target: '/workspaces/repo'
```

That is what allows Telegram messages like `inspect @repo and summarize it` to work inside the bridge container.