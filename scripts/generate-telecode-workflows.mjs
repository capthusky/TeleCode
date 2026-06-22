import fs from "node:fs";
import path from "node:path";

const repoRoot = process.cwd();
const workflowsDir = path.join(repoRoot, "workflows", "Utilities");
const bridgeBaseExpr = "={{($env.TELECODE_BRIDGE_URL || $env.CODEX_TELEGRAM_BRIDGE_URL || 'http://host.docker.internal:8787').replace(/\\/$/, '')}}";
const bridgeTaskUrlExpr = "={{(($env.TELECODE_BRIDGE_URL || $env.CODEX_TELEGRAM_BRIDGE_URL || 'http://host.docker.internal:8787').replace(/\\/$/, '')) + '/telegram-task'}}";
const telegramSendUrlExpr = "={{$env.TELEGRAM_BOT_TOKEN ? ('https://api.telegram.org/bot' + $env.TELEGRAM_BOT_TOKEN + '/sendMessage') : ((($env.TELECODE_BRIDGE_URL || $env.CODEX_TELEGRAM_BRIDGE_URL || 'http://host.docker.internal:8787').replace(/\\/$/, '')) + '/mock-telegram/sendMessage')}}";

function writeWorkflow(fileName, workflow) {
  const targetPath = path.join(workflowsDir, fileName);
  fs.writeFileSync(targetPath, JSON.stringify(workflow, null, 2) + "\n", "utf8");
  console.log(`Wrote ${targetPath}`);
}

function telegramSendNode(id, name, position) {
  return {
    id,
    name,
    type: "n8n-nodes-base.httpRequest",
    typeVersion: 4.2,
    position,
    parameters: {
      method: "POST",
      url: telegramSendUrlExpr,
      sendBody: true,
      specifyBody: "json",
      jsonBody: "={{ JSON.stringify({ chat_id: $json.chatId, text: $json.text }) }}",
      options: {},
    },
  };
}

const ingressWorkflow = {
  id: "telecodeIngress01",
  name: "TeleCode Ingress",
  active: true,
  isArchived: false,
  nodes: [
    {
      id: "webhook",
      name: "Telegram Webhook",
      type: "n8n-nodes-base.webhook",
      typeVersion: 2.1,
      position: [260, 300],
      webhookId: "telecode-telegram-ingress",
      parameters: {
        httpMethod: "POST",
        path: "telecode-telegram-ingress",
        responseMode: "onReceived",
        options: {},
      },
    },
    {
      id: "extract",
      name: "Extract Telegram Update",
      type: "n8n-nodes-base.code",
      typeVersion: 2,
      position: [500, 300],
      parameters: {
        jsCode: [
          "const update = $json.body && typeof $json.body === 'object' && !Array.isArray($json.body) ? $json.body : $json;",
          "const message = update.message || update.edited_message || update.channel_post || update.edited_channel_post;",
          "if (!message) return [];",
          "const text = typeof message.text === 'string' && message.text.trim()",
          "  ? message.text.trim()",
          "  : (typeof message.caption === 'string' && message.caption.trim() ? message.caption.trim() : '');",
          "if (!text) return [];",
          "return [{ json: {",
          "  chatId: String(message.chat?.id ?? ''),",
          "  userId: String(message.from?.id ?? ''),",
          "  messageId: String(message.message_id ?? ''),",
          "  text,",
          "  updateType: Object.keys(update).find((key) => key.includes('message') || key.includes('post')) || 'unknown',",
          "  rawUpdate: update,",
          "} }];",
        ].join("\n"),
      },
    },
    {
      id: "owner-if",
      name: "IF Owner Allowed",
      type: "n8n-nodes-base.if",
      typeVersion: 1,
      position: [740, 300],
      parameters: {
        conditions: {
          string: [
            {
              value1: "={{$env.TELEGRAM_OWNER_USER_ID || $json.userId}}",
              operation: "equal",
              value2: "={{$json.userId}}",
            },
          ],
        },
      },
    },
    {
      id: "access-denied",
      name: "Build Access Denied Reply",
      type: "n8n-nodes-base.code",
      typeVersion: 2,
      position: [980, 460],
      parameters: {
        jsCode: [
          "return [{ json: {",
          "  chatId: String($json.chatId || ''),",
          "  text: 'This TeleCode bot only accepts messages from the configured Telegram owner.',",
          "} }];",
        ].join("\n"),
      },
    },
    {
      id: "bridge-request",
      name: "POST /telegram-task",
      type: "n8n-nodes-base.httpRequest",
      typeVersion: 4.2,
      position: [980, 220],
      parameters: {
        method: "POST",
        url: bridgeTaskUrlExpr,
        sendBody: true,
        specifyBody: "json",
        jsonBody: "={{ JSON.stringify({ chatId: $json.chatId, userId: $json.userId, messageId: $json.messageId, text: $json.text }) }}",
        options: {},
      },
    },
    {
      id: "build-immediate-reply",
      name: "Build Immediate Reply",
      type: "n8n-nodes-base.code",
      typeVersion: 2,
      position: [1220, 220],
      parameters: {
        jsCode: [
          "const original = $items('Extract Telegram Update', 0, 0)[0]?.json ?? {};",
          "const chatId = String(original.chatId || '');",
          "if ($json.accepted === false) {",
          "  return [{ json: { chatId, text: $json.error || 'Could not start the TeleCode task.' } }];",
          "}",
          "if ($json.mode === 'reset_only') {",
          "  return [{ json: { chatId, text: 'TeleCode conversation reset. Send a new message when you are ready.' } }];",
          "}",
          "return [];",
        ].join("\n"),
      },
    },
    telegramSendNode("send-reply", "Send Telegram Reply", [1460, 340]),
  ],
  connections: {
    "Telegram Webhook": {
      main: [[{ node: "Extract Telegram Update", type: "main", index: 0 }]],
    },
    "Extract Telegram Update": {
      main: [[{ node: "IF Owner Allowed", type: "main", index: 0 }]],
    },
    "IF Owner Allowed": {
      main: [
        [{ node: "POST /telegram-task", type: "main", index: 0 }],
        [{ node: "Build Access Denied Reply", type: "main", index: 0 }],
      ],
    },
    "POST /telegram-task": {
      main: [[{ node: "Build Immediate Reply", type: "main", index: 0 }]],
    },
    "Build Immediate Reply": {
      main: [[{ node: "Send Telegram Reply", type: "main", index: 0 }]],
    },
    "Build Access Denied Reply": {
      main: [[{ node: "Send Telegram Reply", type: "main", index: 0 }]],
    },
  },
  settings: {
    executionOrder: "v1",
  },
  staticData: null,
  meta: null,
  pinData: {},
  tags: [],
};

const eventsWorkflow = {
  id: "telecodeEvents01",
  name: "TeleCode Events",
  active: true,
  isArchived: false,
  nodes: [
    {
      id: "webhook",
      name: "Bridge Events Webhook",
      type: "n8n-nodes-base.webhook",
      typeVersion: 2.1,
      position: [240, 320],
      webhookId: "telecode-telegram-events",
      parameters: {
        httpMethod: "POST",
        path: "telecode-telegram-events",
        responseMode: "onReceived",
        options: {},
      },
    },
    {
      id: "normalize",
      name: "Normalize Event Payload",
      type: "n8n-nodes-base.code",
      typeVersion: 2,
      position: [500, 320],
      parameters: {
        jsCode: [
          "const payload = $json.body && typeof $json.body === 'object' && !Array.isArray($json.body) ? $json.body : $json;",
          "const headers = $json.headers || payload.headers || {};",
          "return [{ json: { ...payload, headers } }];",
        ].join("\n"),
      },
    },
    {
      id: "secret-if",
      name: "IF Secret Valid",
      type: "n8n-nodes-base.if",
      typeVersion: 1,
      position: [740, 320],
      parameters: {
        conditions: {
          string: [
            {
              value1: "={{$json.headers['x-codex-bridge-secret'] || ''}}",
              operation: "equal",
              value2: "={{$env.N8N_CALLBACK_SECRET || ''}}",
            },
          ],
        },
      },
    },
    {
      id: "map",
      name: "Build Outbound Messages",
      type: "n8n-nodes-base.code",
      typeVersion: 2,
      position: [980, 320],
      parameters: {
        jsCode: [
          "const eventType = String($json.eventType || '');",
          "const chatId = String($json.chatId || '');",
          "if (!chatId || eventType === 'task_interrupted') return [];",
          "let text = '';",
          "if (eventType === 'task_accepted') {",
          "  text = 'Working on it...';",
          "} else if (eventType === 'assistant_message') {",
          "  text = String($json.text || '');",
          "} else if (eventType === 'task_completed') {",
          "  text = String($json.finalText || 'Done.');",
          "} else if (eventType === 'task_failed') {",
          "  text = `TeleCode task failed:\n${String($json.error || 'Unknown error')}`;",
          "} else {",
          "  return [];",
          "}",
          "if (!text) return [];",
          "return [{ json: { chatId, text } }];",
        ].join("\n"),
      },
    },
    {
      id: "chunk",
      name: "Chunk Outbound Messages",
      type: "n8n-nodes-base.code",
      typeVersion: 2,
      position: [1220, 320],
      parameters: {
        jsCode: [
          "const maxLength = 3500;",
          "const outputs = [];",
          "for (const item of $input.all()) {",
          "  const chatId = String(item.json.chatId || '');",
          "  const text = String(item.json.text || '');",
          "  if (!chatId || !text) continue;",
          "  for (let index = 0; index < text.length; index += maxLength) {",
          "    outputs.push({ json: { chatId, text: text.slice(index, index + maxLength) } });",
          "  }",
          "}",
          "return outputs;",
        ].join("\n"),
      },
    },
    telegramSendNode("send", "Send Telegram Message", [1460, 320]),
  ],
  connections: {
    "Bridge Events Webhook": {
      main: [[{ node: "Normalize Event Payload", type: "main", index: 0 }]],
    },
    "Normalize Event Payload": {
      main: [[{ node: "IF Secret Valid", type: "main", index: 0 }]],
    },
    "IF Secret Valid": {
      main: [[{ node: "Build Outbound Messages", type: "main", index: 0 }], []],
    },
    "Build Outbound Messages": {
      main: [[{ node: "Chunk Outbound Messages", type: "main", index: 0 }]],
    },
    "Chunk Outbound Messages": {
      main: [[{ node: "Send Telegram Message", type: "main", index: 0 }]],
    },
  },
  settings: {
    executionOrder: "v1",
  },
  staticData: null,
  meta: null,
  pinData: {},
  tags: [],
};

writeWorkflow("TeleCode Ingress.json", ingressWorkflow);
writeWorkflow("TeleCode Events.json", eventsWorkflow);