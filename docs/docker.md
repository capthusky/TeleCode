# TeleCode Docker Notes

## Current state in v1

TeleCode v1 is only partly containerized.

Container-friendly:

- `n8n`
- the exported TeleCode workflows
- helper scripts for importing those workflows

Host-local only:

- the TeleCode bridge
- the installed Codex CLI on Windows

That means the included Docker assets are for the `n8n` side, not for the Codex bridge itself.

## Included assets

- [`docker/telecode-n8n/Dockerfile`](../docker/telecode-n8n/Dockerfile)
- [`docker/telecode-n8n/telecode-entrypoint.sh`](../docker/telecode-n8n/telecode-entrypoint.sh)
- [`docker-compose.example.yml`](../docker-compose.example.yml)

## Build the image

```powershell
docker build -f .\docker\telecode-n8n\Dockerfile -t your-dockerhub-user\telecode-n8n:latest .
```

## Push the image

```powershell
docker push your-dockerhub-user\telecode-n8n:latest
```

## Pull and run later

Once published, others can pull the `n8n` side with:

```powershell
docker pull your-dockerhub-user\telecode-n8n:latest
```

They still need to run the local Windows TeleCode bridge separately on the same machine that has Codex installed.