# TeleCode Architecture

## Overview

TeleCode has two main runtime pieces:

1. `n8n` receives Telegram webhooks and sends Telegram replies
2. the local Windows bridge talks to `codex app-server --stdio` and manages thread lifecycle

This split is deliberate in v1. `n8n` is easy to containerize and share. The bridge stays local because it launches the installed Codex CLI on the host machine.

## Message lifecycle

1. Telegram posts an update to the TeleCode ingress webhook in `n8n`
2. `TeleCode Ingress` extracts `chatId`, `userId`, `messageId`, and `text`
3. `n8n` forwards that payload to `POST /telegram-task` on the local bridge
4. the bridge parses the message, handles `/new` or `/stop` if needed, and starts or resumes a Codex turn
5. Codex sends app-server events back over stdio
6. the bridge filters those events and emits normalized callbacks such as:
   - `task_accepted`
   - `assistant_message`
   - `task_completed`
   - `task_interrupted`
   - `task_failed`
7. `TeleCode Events` receives the callback and sends a clean Telegram message back to the user

## Thread model

TeleCode uses one persistent Codex thread by default for each Telegram chat.

- normal message: continue the same thread
- `/new`: interrupt if needed, export handoff, delete the old Codex thread, then clear saved state
- `/stop`: interrupt immediately but keep the same thread alive for the next message
- new message during an active run: interrupt the older run and replace it with the newer task

## Folder model

A Telegram message may optionally include one Windows folder path.

- quoted absolute path with spaces is supported
- unquoted absolute path without spaces is supported
- more than one path is rejected
- invalid or missing folders are rejected before Codex is called
- the detected folder applies only to that one turn and is not sticky

## History model

TeleCode writes local Markdown handoffs for Telegram-driven conversations.

Per chat, it keeps:

- a short readable per-thread `.md` handoff file
- `LATEST.md` as the stable latest pointer
- `latest.json` as machine-readable metadata

This makes it easy for users to find and reopen Telegram-driven work later.