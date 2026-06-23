# TeleCode Architecture

## v2 runtime model

TeleCode v2 is designed as a Compose-first stack:

1. `postgres`
2. `n8n`
3. `telecode-bridge`
4. Codex CLI inside the bridge container

## Message lifecycle

1. Telegram posts an update to the TeleCode ingress webhook in `n8n`
2. `TeleCode Ingress` extracts `chatId`, `userId`, `messageId`, and `text`
3. `n8n` forwards that payload to `POST /telegram-task` on the bridge
4. the bridge resolves either:
   - a workspace alias like `@repo`
   - a direct Windows folder path in v1/local mode
   - or no workspace override
5. the bridge starts or resumes a Codex turn through `codex app-server --stdio`
6. the bridge filters the event stream and emits normalized callback events
7. `TeleCode Events` sends Telegram-visible assistant messages back to the chat

## Thread behavior

TeleCode keeps one persistent Codex thread per Telegram chat by default.

- normal message: continue the same thread
- `/new`: interrupt if needed, export the handoff, delete the old Codex thread, then clear saved state
- `/stop`: interrupt immediately but keep the same thread alive
- new message during an active run: interrupt the older run and replace it with the newer task

## Workspace behavior

TeleCode v2 prefers explicit aliases rather than arbitrary raw host paths. By default, plain Telegram messages stay in the neutral workspace unless a default workspace was intentionally configured.

Examples:

- `inspect @repo and summarize it`
- `fix @docs formatting`

This is better for a product because the bridge container only sees mounted folders that were intentionally declared during setup.

## History behavior

Handoffs remain plain Markdown files on the host filesystem, not rows in a database.

Per chat, TeleCode keeps:

- a short readable per-thread `.md` handoff file
- `LATEST.md` as the stable latest pointer
- `latest.json` as machine-readable metadata

This keeps exports easy to find, back up, search, and open without special tooling.