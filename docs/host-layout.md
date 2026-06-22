# TeleCode Host Layout

A typical initialized TeleCode repo ends up looking like this:

```text
TeleCode/
  .env
  docker-compose.yml
  docker-compose.override.yml
  config/
    workspaces.json
  data/
    default-workspace/
    history/
    state/
```

## What each folder is for

- `config/workspaces.json`
  - alias-to-container-path mapping
  - optional host-path reference for humans
- `data/history/`
  - Markdown handoffs such as `chat-<id>/LATEST.md`
- `data/state/`
  - bridge state like the saved Codex thread id
- `data/default-workspace/`
  - neutral cwd when no explicit workspace override is used

## Workspace aliases

Each alias in `config/workspaces.json` should correspond to a bind mount in `docker-compose.override.yml`.

Example JSON:

```json
{
  "version": 1,
  "defaultWorkspace": "repo",
  "workspaces": {
    "repo": {
      "path": "/workspaces/repo",
      "hostPath": "C:\\Users\\YourName\\Desktop\\Coding\\repo",
      "description": "Main project repository"
    }
  }
}
```

Example override mount:

```yaml
services:
  telecode-bridge:
    volumes:
      - type: bind
        source: 'C:\Users\YourName\Desktop\Coding\repo'
        target: '/workspaces/repo'
```

Those two pieces should stay aligned.