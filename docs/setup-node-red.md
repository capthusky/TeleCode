# Node-RED edition setup

The Node-RED edition provides one Telegram bot with three selectable modes:

1. **Ollama Chat** for local inference
2. **OpenAI Chat** using `gpt-4o-mini` by default
3. **Codex Agent** using `gpt-5.6-terra` by default, with tools, persistent threads, interruption, workspace routing, and Markdown handoffs

The Ollama and OpenAI modes are ordinary chat routes. The Codex mode sends tasks to the same TeleCode bridge used by the n8n edition.

## Prerequisites

- Node-RED 4 or later
- Node.js 20 or later
- Python 3.11 or later
- Codex CLI installed and authenticated
- a Telegram bot token from BotFather
- Ollama for local chat, if you want mode 1
- an OpenAI API key, if you want mode 2

Install the additional Node-RED nodes from your Node-RED user directory:

```powershell
cd $HOME\.node-red
npm install node-red-contrib-telegrambot@~18.1.1 node-red-contrib-openai@~1.0.3
```

Restart Node-RED after installing the packages.

## Import and configure the flow

1. Open Node-RED at `http://127.0.0.1:1880`.
2. Choose **Menu → Import**.
3. Import [`workflows/Node-RED/TeleCode Multi-Engine.json`](../workflows/Node-RED/TeleCode%20Multi-Engine.json).
4. Open **Configure Telegram bot token** and enter your Telegram bot token.
5. Open **Configure OpenAI API key** and enter your OpenAI API key if you want mode 2.
6. Leave the flow disabled until the bridge is configured.

Only one service can consume updates from a Telegram bot at a time. Stop or disable the n8n Telegram trigger before enabling Node-RED with the same bot token.

## Node-RED environment variables

The flow has usable defaults, and these variables let you override them:

| Variable | Default | Purpose |
| --- | --- | --- |
| `TELEGRAM_OWNER_USER_ID` | empty | If set, ignore messages from every other Telegram user |
| `OLLAMA_BASE_URL` | `http://127.0.0.1:11434` | Ollama server URL |
| `OLLAMA_MODEL` | `qwen3-vl:8b-instruct` | Local chat model |
| `OPENAI_CHAT_MODEL` | `gpt-4o-mini` | OpenAI chat model |
| `CODEX_TELEGRAM_BRIDGE_URL` | `http://127.0.0.1:8787` | TeleCode bridge URL |
| `CODEX_MODEL` | `gpt-5.6-terra` | Codex agent model |
| `CODEX_REASONING_EFFORT` | `medium` | Codex reasoning effort |
| `TELECODE_BRIDGE_SECRET` | empty | Shared callback secret |

Set these in the environment that starts Node-RED or expose them through your Node-RED `settings.js`. If Node-RED runs in Docker while the bridge runs on Windows, use `http://host.docker.internal:8787` for `CODEX_TELEGRAM_BRIDGE_URL`.

## Configure the Codex bridge

Copy the Node-RED environment template:

```powershell
Copy-Item .\bridge\.env.node-red.example .\bridge\.env
```

Edit `bridge/.env` and set:

- `TELEGRAM_OWNER_USER_ID` to your numeric Telegram user ID
- `TELECODE_CALLBACK_URL` to `http://127.0.0.1:1880/telecode-node-red/events`
- `TELECODE_CALLBACK_SECRET` to the same value as Node-RED's `TELECODE_BRIDGE_SECRET`
- `CODEX_CLI_PATH` if `codex` is not available on `PATH`
- the launch, history, state, and workspace paths for your machine

Copy and edit the local workspace example:

```powershell
Copy-Item .\config\workspaces.node-red.example.json .\config\workspaces.json
```

Every workspace path is an explicit allowlist entry. A Telegram task can select one with an alias such as `@repo`.

Start the bridge in the background:

```powershell
.\scripts\start-telecode-bridge.ps1 -Background
```

Confirm that Codex and the HTTP server are ready:

```powershell
Invoke-RestMethod http://127.0.0.1:8787/healthz
```

The result should include `"ok": true` and `"appServerReady": true`.

## Enable and test

Enable and deploy the **TeleCode Multi-Engine (Node-RED)** tab. In Telegram:

```text
/engine
3
/status
```

Then send:

```text
Reply only with CODEX_LIVE_OK and show the active workspace.
```

The bot first acknowledges the task. Progress and the final answer arrive through the Node-RED callback endpoint.

## Commands

| Command | Behavior |
| --- | --- |
| `/start` | Show the engine selector |
| `/engine` | Change between Ollama, OpenAI, and Codex |
| `/status` | Show the active engine and bridge URL |
| `/new` | Clear chat history or reset the Codex thread |
| `/stop` | Interrupt the active Codex turn |
| `/workspaces` | List approved Codex workspaces |
| `/where` | Show the active Codex workspace |
| `/help` | Show all commands |

## Troubleshooting

If Telegram reports **Bridge unavailable**, check:

```powershell
Invoke-RestMethod http://127.0.0.1:8787/healthz
Get-NetTCPConnection -State Listen -LocalPort 8787
Get-Content .\bridge\.state\bridge.stderr.log -Tail 100
```

If messages go to the wrong engine, send `/engine` and then reply with `1`, `2`, or `3`. A bare number is treated as a selector only while the engine menu is waiting for a choice.

If Telegram receives duplicate responses or polling errors, make sure the same bot token is not active in both n8n and Node-RED.
