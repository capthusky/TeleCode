from __future__ import annotations

import asyncio
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from dataclasses import dataclass
import json
import logging
import os
import time
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx
from fastapi import Body, FastAPI
from pydantic import BaseModel

from bridge.history_store import HistoryStore, ThreadHandoff, build_topic_slug, build_topic_title
from bridge.path_parser import PathParseError, ParsedTask, parse_task_text
from bridge.workspace_store import WorkspaceStore


LOGGER = logging.getLogger("telecode_bridge")
MOCK_TELEGRAM_MAX_MESSAGES = 200
APPROVAL_RESPONSE_BY_METHOD: dict[str, dict[str, Any] | str] = {
    "item/commandExecution/requestApproval": {"decision": "acceptForSession"},
    "item/fileChange/requestApproval": {"decision": "acceptForSession"},
    "item/permissions/requestApproval": "permissions",
}


class TelegramTaskRequest(BaseModel):
    chatId: str | int
    userId: str | int
    messageId: str | int
    text: str
    model: str | None = None
    effort: str | None = None


class TelegramTaskResponse(BaseModel):
    accepted: bool
    runId: str | None = None
    mode: str
    error: str | None = None


@dataclass
class BridgeConfig:
    owner_user_id: str
    callback_url: str
    callback_secret: str
    cli_path: str
    launch_cwd: Path
    history_dir: Path
    port: int
    state_dir: Path
    workspaces_file: Path

    @classmethod
    def from_env(cls) -> "BridgeConfig":
        repo_root = Path(__file__).resolve().parent.parent
        state_dir = Path(
            os.getenv("TELECODE_STATE_DIR")
            or os.getenv("CODEX_TELEGRAM_STATE_DIR")
            or str(repo_root / "bridge" / ".state")
        )
        default_launch_cwd = Path.home() / "Documents" / "TeleCode" / "default-workspace"
        launch_cwd = Path(
            os.getenv("TELECODE_LAUNCH_CWD")
            or os.getenv("CODEX_LAUNCH_CWD")
            or str(default_launch_cwd)
        )
        history_dir = Path(
            os.getenv("TELECODE_HISTORY_DIR")
            or os.getenv("CODEX_TELEGRAM_HISTORY_DIR")
            or str(launch_cwd.parent / "history")
        )
        workspaces_file = Path(
            os.getenv("TELECODE_WORKSPACES_FILE")
            or str(repo_root / "config" / "workspaces.json")
        )
        return cls(
            owner_user_id=str(os.getenv("TELEGRAM_OWNER_USER_ID", "")).strip(),
            callback_url=str(
                os.getenv("TELECODE_CALLBACK_URL")
                or os.getenv("N8N_CALLBACK_URL", "")
            ).strip(),
            callback_secret=str(
                os.getenv("TELECODE_CALLBACK_SECRET")
                or os.getenv("N8N_CALLBACK_SECRET", "")
            ).strip(),
            cli_path=str(os.getenv("CODEX_CLI_PATH", "codex")).strip(),
            launch_cwd=launch_cwd,
            history_dir=history_dir,
            port=int(os.getenv("BRIDGE_PORT", "8787")),
            state_dir=state_dir,
            workspaces_file=workspaces_file,
        )


class AppServerClient:
    def __init__(self, cli_path: str, launch_cwd: Path):
        self.cli_path = cli_path
        self.launch_cwd = launch_cwd
        self.process: asyncio.subprocess.Process | None = None
        self.notification_handler: Any = None
        self.ready = False
        self._next_id = 1
        self._pending: dict[int, asyncio.Future[dict[str, Any]]] = {}
        self._stdout_task: asyncio.Task[None] | None = None
        self._stderr_task: asyncio.Task[None] | None = None

    async def start(self) -> None:
        if self.process and self.process.returncode is None:
            return

        self.launch_cwd.mkdir(parents=True, exist_ok=True)

        self.process = await asyncio.create_subprocess_exec(
            self.cli_path,
            "app-server",
            "--stdio",
            cwd=str(self.launch_cwd),
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        self._stdout_task = asyncio.create_task(self._read_stdout())
        self._stderr_task = asyncio.create_task(self._read_stderr())
        await self.request(
            "initialize",
            {
                "clientInfo": {
                    "name": "telecode_bridge",
                    "title": "TeleCode Bridge",
                    "version": "0.1.0",
                },
                "capabilities": {
                    "experimentalApi": True,
                },
            },
        )
        await self.notify("initialized", {})
        self.ready = True

    async def stop(self) -> None:
        self.ready = False
        if self.process and self.process.returncode is None:
            self.process.terminate()
            try:
                await asyncio.wait_for(self.process.wait(), timeout=5)
            except asyncio.TimeoutError:
                self.process.kill()
                await self.process.wait()

    async def request(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        request_id = self._next_id
        self._next_id += 1

        loop = asyncio.get_running_loop()
        future: asyncio.Future[dict[str, Any]] = loop.create_future()
        self._pending[request_id] = future
        await self._write_message({"id": request_id, "method": method, "params": params})

        response = await future
        if "error" in response:
            error = response["error"]
            raise RuntimeError(f"{method} failed: {error.get('message', 'Unknown error')}")
        return response["result"]

    async def notify(self, method: str, params: dict[str, Any]) -> None:
        await self._write_message({"method": method, "params": params})

    async def reply(self, request_id: int | str, result: dict[str, Any]) -> None:
        await self._write_message({"id": request_id, "result": result})

    async def reply_error(self, request_id: int | str, code: int, message: str) -> None:
        await self._write_message(
            {
                "id": request_id,
                "error": {
                    "code": code,
                    "message": message,
                },
            }
        )

    async def _write_message(self, payload: dict[str, Any]) -> None:
        if not self.process or self.process.returncode is not None or not self.process.stdin:
            raise RuntimeError("Codex app-server is not running.")

        self.process.stdin.write((json.dumps(payload) + "\n").encode("utf-8"))
        await self.process.stdin.drain()

    async def _read_stdout(self) -> None:
        assert self.process and self.process.stdout
        while True:
            raw_line = await self.process.stdout.readline()
            if not raw_line:
                self.ready = False
                self._fail_pending(RuntimeError("Codex app-server stdout closed."))
                return

            line = raw_line.decode("utf-8", errors="replace").strip()
            if not line:
                continue

            message = json.loads(line)
            if "id" in message and "method" not in message:
                future = self._pending.pop(int(message["id"]), None)
                if future and not future.done():
                    future.set_result(message)
                continue

            if "id" in message and "method" in message:
                await self._handle_server_request(message)
                continue

            if self.notification_handler is not None:
                await self.notification_handler(message.get("method", ""), message.get("params", {}))

    async def _read_stderr(self) -> None:
        assert self.process and self.process.stderr
        while True:
            raw_line = await self.process.stderr.readline()
            if not raw_line:
                return
            LOGGER.debug("codex app-server stderr: %s", raw_line.decode("utf-8", errors="replace").rstrip())

    async def _handle_server_request(self, message: dict[str, Any]) -> None:
        method = message.get("method", "")
        params = message.get("params", {})
        request_id = message["id"]

        template = APPROVAL_RESPONSE_BY_METHOD.get(method)
        if template is None:
            LOGGER.warning("Unsupported app-server request method: %s", method)
            await self.reply_error(request_id, -32601, f"Unsupported server request: {method}")
            return

        if template == "permissions":
            response = {
                "permissions": params.get("permissions", {}),
                "scope": "turn",
            }
        else:
            response = dict(template)

        LOGGER.info("Auto-approving app-server request: %s", method)
        await self.reply(request_id, response)

    def _fail_pending(self, error: Exception) -> None:
        for future in self._pending.values():
            if not future.done():
                future.set_exception(error)
        self._pending.clear()


@dataclass
class TurnContext:
    run_id: str
    chat_id: str
    thread_id: str
    client_message_id: str
    prompt: str
    cwd: str | None
    interrupted_previous_run: bool


@dataclass
class ThreadExportState:
    chat_id: str
    thread_id: str
    title: str
    slug: str
    latest_status: str = "idle"
    latest_user_text: str = ""
    latest_final_text: str = ""
    last_cwd: str | None = None


class BridgeService:
    def __init__(self, config: BridgeConfig):
        self.config = config
        self.client = AppServerClient(config.cli_path, config.launch_cwd)
        self.client.notification_handler = self._handle_notification
        self.history = HistoryStore(config.history_dir)
        self.workspace_store = WorkspaceStore.from_file(config.workspaces_file)
        self.http = httpx.AsyncClient(timeout=30, follow_redirects=True)
        self.state_file = config.state_dir / "bridge-state.json"
        self.op_lock = asyncio.Lock()
        self.turn_contexts: dict[str, TurnContext] = {}
        self.turn_futures: dict[str, asyncio.Future[str]] = {}
        self.agent_message_buffers: dict[str, str] = defaultdict(str)
        self.final_messages_by_turn: dict[str, str] = {}
        self.thread_exports: dict[str, ThreadExportState] = {}
        self.recent_messages_by_thread: dict[str, deque[dict[str, str]]] = defaultdict(
            lambda: deque(maxlen=12)
        )
        self.turn_interrupt_reasons: dict[str, str] = {}
        self.mock_telegram_messages: deque[dict[str, Any]] = deque(maxlen=MOCK_TELEGRAM_MAX_MESSAGES)
        self.saved_thread_id: str | None = None
        self.loaded_thread_id: str | None = None
        self.default_cwd: str | None = None
        self.active_turn_id: str | None = None
        self.active_run_id: str | None = None
        self.active_chat_id: str | None = None
        self.last_chat_id: str | None = None
        self._load_state()

    async def startup(self) -> None:
        self.config.state_dir.mkdir(parents=True, exist_ok=True)
        self.history.ensure_root()
        await self.client.start()

    async def shutdown(self) -> None:
        await self.http.aclose()
        await self.client.stop()

    def _touch_thread_export(
        self,
        chat_id: str,
        thread_id: str,
        *,
        prompt: str | None = None,
        cwd: str | None = None,
    ) -> ThreadExportState:
        state = self.thread_exports.get(thread_id)
        if state is None:
            title = build_topic_title(cwd, prompt or "")
            slug = build_topic_slug(cwd, prompt or "", thread_id)
            state = ThreadExportState(chat_id=chat_id, thread_id=thread_id, title=title, slug=slug, last_cwd=cwd)
            self.thread_exports[thread_id] = state
        else:
            state.chat_id = chat_id
            if cwd is not None:
                state.last_cwd = cwd
        return state

    async def _set_thread_name(self, thread_id: str, title: str) -> None:
        if not title:
            return
        try:
            await self.client.request("thread/name/set", {"threadId": thread_id, "name": title})
        except Exception:  # noqa: BLE001
            LOGGER.exception("Failed to set thread name for %s", thread_id)

    async def _delete_thread(self, thread_id: str) -> None:
        try:
            await self.client.request("thread/delete", {"threadId": thread_id})
        except Exception:  # noqa: BLE001
            LOGGER.exception("Failed to delete thread %s", thread_id)

    def _remember_recent_message(self, thread_id: str, label: str, text: str) -> None:
        self.recent_messages_by_thread[thread_id].append(
            {
                "label": label,
                "text": text.strip() or "(empty)",
            }
        )

    def _write_handoff(self, thread_id: str) -> None:
        state = self.thread_exports.get(thread_id)
        if state is None:
            return

        paths = self.history.get_paths(state.chat_id, state.slug)
        self.history.write_handoff(
            ThreadHandoff(
                chat_id=state.chat_id,
                thread_id=thread_id,
                title=state.title,
                slug=state.slug,
                updated_at=time.strftime("%Y-%m-%d %H:%M:%S %z"),
                status=state.latest_status,
                cwd=state.last_cwd,
                latest_user_text=state.latest_user_text,
                latest_final_text=state.latest_final_text,
                handoff_path=str(paths.handoff_path),
                recent_messages=list(self.recent_messages_by_thread[thread_id]),
            )
        )
        if thread_id == self.saved_thread_id:
            self._persist_state()

    def _record_user_message(
        self,
        *,
        chat_id: str,
        thread_id: str,
        run_id: str,
        message_id: str,
        prompt: str,
        cwd: str | None,
    ) -> None:
        state = self._touch_thread_export(chat_id, thread_id, prompt=prompt, cwd=cwd)
        state.latest_status = "running"
        state.latest_user_text = prompt
        state.latest_final_text = ""
        state.last_cwd = cwd
        self._remember_recent_message(thread_id, "User", prompt)
        self._write_handoff(thread_id)

    def _record_assistant_message(
        self,
        *,
        chat_id: str,
        thread_id: str,
        run_id: str,
        text: str,
        stage: str,
    ) -> None:
        self._touch_thread_export(chat_id, thread_id)
        label = "Assistant" if stage == "update" else f"Assistant ({stage})"
        self._remember_recent_message(thread_id, label, text)

    def _record_system_note(
        self,
        *,
        chat_id: str,
        thread_id: str,
        run_id: str | None,
        note: str,
        stage: str,
    ) -> None:
        self._touch_thread_export(chat_id, thread_id)
        self._remember_recent_message(thread_id, f"System ({stage})", note)
        self._write_handoff(thread_id)

    async def _send_command_text(
        self,
        *,
        chat_id: str,
        text: str,
        thread_id: str | None = None,
    ) -> TelegramTaskResponse:
        await self._emit_callback(
            {
                "eventType": "assistant_message",
                "chatId": chat_id,
                "runId": None,
                "threadId": thread_id,
                "text": text,
            }
        )
        return TelegramTaskResponse(accepted=True, mode="command_only")

    def _build_help_text(self) -> str:
        return (
            "TeleCode commands:\n"
            "/new - reset the current conversation and start fresh on the next message\n"
            "/stop - interrupt the active run but keep the same conversation\n"
            "/workspaces - list configured workspace aliases\n"
            "/where - show the current or most recent workspace\n\n"
            "Workspace syntax:\n"
            "Use @alias in a message, for example: inspect @repo and summarize it"
        )

    def _build_workspaces_text(self) -> str:
        entries = self.workspace_store.describe()
        if not entries:
            return "No workspace aliases are configured yet."

        lines = ["Available workspaces:"]
        for entry in entries:
            line = f"- @{entry['alias']} -> {entry['path']}"
            if entry.get("description"):
                line += f" ({entry['description']})"
            lines.append(line)

        if self.workspace_store.default_alias:
            lines.append("")
            lines.append(f"Default workspace: @{self.workspace_store.default_alias}")

        return "\n".join(lines)

    def _build_where_text(self) -> str:
        current_cwd: str | None = None
        if self.active_turn_id and self.active_turn_id in self.turn_contexts:
            current_cwd = self.turn_contexts[self.active_turn_id].cwd
        elif self.saved_thread_id and self.saved_thread_id in self.thread_exports:
            current_cwd = self.thread_exports[self.saved_thread_id].last_cwd

        if current_cwd:
            return f"Current workspace: {current_cwd}"
        if self.workspace_store.default_alias:
            entry = self.workspace_store.resolve(self.workspace_store.default_alias)
            if entry is not None:
                return f"No active workspace override. Default workspace is @{entry.alias} -> {entry.path}"
        return "No workspace is currently selected."

    async def handle_task(self, request: TelegramTaskRequest) -> TelegramTaskResponse:
        if self.config.owner_user_id and str(request.userId).strip() != self.config.owner_user_id:
            return TelegramTaskResponse(
                accepted=False,
                mode="error",
                error="This bot only accepts tasks from the configured owner.",
            )

        message_text = (request.text or "").strip()
        if message_text == "/new":
            await self._reset_thread()
            return TelegramTaskResponse(accepted=True, mode="reset_only")
        if message_text == "/stop":
            stopped, thread_id = await self._stop_active_turn()
            stop_text = "Stopped the current task." if stopped else "Nothing is running right now."
            await self._emit_callback(
                {
                    "eventType": "assistant_message",
                    "chatId": str(request.chatId),
                    "runId": None,
                    "threadId": thread_id,
                    "text": stop_text,
                }
            )
            return TelegramTaskResponse(accepted=True, mode="stop_only")
        if message_text == "/help":
            return await self._send_command_text(chat_id=str(request.chatId), text=self._build_help_text(), thread_id=self.saved_thread_id)
        if message_text == "/workspaces":
            return await self._send_command_text(chat_id=str(request.chatId), text=self._build_workspaces_text(), thread_id=self.saved_thread_id)
        if message_text == "/where":
            return await self._send_command_text(chat_id=str(request.chatId), text=self._build_where_text(), thread_id=self.saved_thread_id)

        try:
            parsed = parse_task_text(message_text, self.workspace_store)
        except PathParseError as exc:
            return TelegramTaskResponse(accepted=False, mode="error", error=str(exc))

        run_id = str(uuid4())
        try:
            mode, thread_id, interrupted_previous = await self._start_turn(
                run_id,
                str(request.chatId),
                str(request.messageId),
                parsed,
                model=request.model,
                effort=request.effort,
            )
        except Exception as exc:  # noqa: BLE001
            LOGGER.exception("Failed to start Codex turn")
            if self.saved_thread_id:
                self.last_chat_id = str(request.chatId)
                self._record_system_note(
                    chat_id=str(request.chatId),
                    thread_id=self.saved_thread_id,
                    run_id=run_id,
                    note=str(exc),
                    stage="failed_to_start",
                )
            return TelegramTaskResponse(accepted=False, mode="error", error=str(exc))

        await self._emit_callback(
            {
                "eventType": "task_accepted",
                "chatId": str(request.chatId),
                "runId": run_id,
                "threadId": thread_id,
                "cwd": parsed.cwd,
                "interruptedPreviousRun": interrupted_previous,
            }
        )
        return TelegramTaskResponse(accepted=True, runId=run_id, mode=mode)

    async def _reset_thread(self) -> None:
        async with self.op_lock:
            previous_thread_id = self.saved_thread_id
            previous_chat_id = self.active_chat_id or self.last_chat_id
            if self.active_turn_id and self.saved_thread_id:
                self.turn_interrupt_reasons[self.active_turn_id] = "reset"
                await self._interrupt_active_turn_locked()
            if previous_thread_id and previous_chat_id:
                self._record_system_note(
                    chat_id=previous_chat_id,
                    thread_id=previous_thread_id,
                    run_id=None,
                    note="Thread reset via /new. The next Telegram message will start a fresh Codex thread.",
                    stage="reset",
                )
                await self._delete_thread(previous_thread_id)
                self.thread_exports.pop(previous_thread_id, None)
                self.recent_messages_by_thread.pop(previous_thread_id, None)

            self.saved_thread_id = None
            self.loaded_thread_id = None
            self.default_cwd = None
            self.active_turn_id = None
            self.active_run_id = None
            self.active_chat_id = None
            self._persist_state()

    async def _stop_active_turn(self) -> tuple[bool, str | None]:
        async with self.op_lock:
            if not self.active_turn_id or not self.saved_thread_id:
                return False, self.saved_thread_id

            self.turn_interrupt_reasons[self.active_turn_id] = "stopped"
            thread_id = self.saved_thread_id
            await self._interrupt_active_turn_locked()
            return True, thread_id

    async def _start_turn(
        self,
        run_id: str,
        chat_id: str,
        client_message_id: str,
        parsed: ParsedTask,
        *,
        model: str | None = None,
        effort: str | None = None,
    ) -> tuple[str, str, bool]:
        interrupted_previous = False
        async with self.op_lock:
            if self.active_turn_id and self.saved_thread_id:
                interrupted_previous = True
                self.turn_interrupt_reasons[self.active_turn_id] = "replaced"
                await self._interrupt_active_turn_locked()

            if self.saved_thread_id is None:
                thread_params: dict[str, Any] = {}
                if model:
                    thread_params["model"] = model
                thread_response = await self.client.request("thread/start", thread_params)
                thread = thread_response["thread"]
                self.saved_thread_id = thread["id"]
                self.loaded_thread_id = thread["id"]
                self.default_cwd = thread_response.get("cwd")
                self._persist_state()
                mode = "new_thread"
                turn_cwd = parsed.cwd
            else:
                mode = "interrupt_and_replace" if interrupted_previous else "resume_thread"
                turn_cwd = None
                thread_response = await self._resume_thread(parsed)
                self.loaded_thread_id = thread_response["thread"]["id"]
                if self.default_cwd is None and parsed.cwd is None:
                    self.default_cwd = thread_response.get("cwd")

            assert self.saved_thread_id is not None
            self.last_chat_id = chat_id
            effective_cwd = parsed.cwd or self.default_cwd
            export_state = self._touch_thread_export(
                chat_id,
                self.saved_thread_id,
                prompt=parsed.prompt,
                cwd=effective_cwd,
            )
            await self._set_thread_name(self.saved_thread_id, export_state.title)
            self._record_user_message(
                chat_id=chat_id,
                thread_id=self.saved_thread_id,
                run_id=run_id,
                message_id=client_message_id,
                prompt=parsed.prompt,
                cwd=effective_cwd,
            )

            turn_params: dict[str, Any] = {
                "threadId": self.saved_thread_id,
                "clientUserMessageId": client_message_id,
                "input": [{"type": "text", "text": parsed.prompt}],
            }
            if model:
                turn_params["model"] = model
            if effort:
                turn_params["effort"] = effort
            if turn_cwd:
                turn_params["cwd"] = turn_cwd

            turn_response = await self.client.request("turn/start", turn_params)
            turn_id = turn_response["turn"]["id"]

            loop = asyncio.get_running_loop()
            future: asyncio.Future[str] = loop.create_future()
            self.turn_futures[turn_id] = future
            self.turn_contexts[turn_id] = TurnContext(
                run_id=run_id,
                chat_id=chat_id,
                thread_id=self.saved_thread_id,
                client_message_id=client_message_id,
                prompt=parsed.prompt,
                cwd=effective_cwd,
                interrupted_previous_run=interrupted_previous,
            )
            self.active_turn_id = turn_id
            self.active_run_id = run_id
            self.active_chat_id = chat_id
            self.final_messages_by_turn.pop(turn_id, None)

            return mode, self.saved_thread_id, interrupted_previous

    async def _resume_thread(self, parsed: ParsedTask) -> dict[str, Any]:
        assert self.saved_thread_id is not None

        resume_params: dict[str, Any] = {"threadId": self.saved_thread_id}
        target_cwd = parsed.cwd or self.default_cwd
        if target_cwd:
            resume_params["cwd"] = target_cwd

        try:
            return await self.client.request("thread/resume", resume_params)
        except RuntimeError as exc:
            LOGGER.warning("thread/resume failed, starting a fresh thread instead: %s", exc)
            thread_response = await self.client.request("thread/start", {})
            thread = thread_response["thread"]
            self.saved_thread_id = thread["id"]
            self.loaded_thread_id = thread["id"]
            self.default_cwd = thread_response.get("cwd")
            self._persist_state()
            return thread_response

    async def _interrupt_active_turn_locked(self) -> None:
        if not self.saved_thread_id or not self.active_turn_id:
            return

        turn_id = self.active_turn_id
        completion_future = self.turn_futures.get(turn_id)
        await self.client.request(
            "turn/interrupt",
            {
                "threadId": self.saved_thread_id,
                "turnId": turn_id,
            },
        )
        if completion_future is not None:
            try:
                await asyncio.wait_for(completion_future, timeout=30)
            except asyncio.TimeoutError as exc:
                raise RuntimeError("Timed out waiting for the active Codex turn to stop.") from exc

    async def _handle_notification(self, method: str, params: dict[str, Any]) -> None:
        if method == "item/agentMessage/delta":
            self.agent_message_buffers[params["itemId"]] += params.get("delta", "")
            return

        if method == "item/completed":
            await self._handle_item_completed(params)
            return

        if method == "turn/completed":
            await self._handle_turn_completed(params)
            return

    async def _handle_item_completed(self, params: dict[str, Any]) -> None:
        item = params.get("item", {})
        if item.get("type") != "agentMessage":
            return

        item_id = item.get("id", "")
        text = item.get("text") or self.agent_message_buffers.get(item_id, "")
        self.agent_message_buffers.pop(item_id, None)
        if not text:
            return

        turn_id = params.get("turnId", "")
        if item.get("phase") == "final_answer":
            self.final_messages_by_turn[turn_id] = text
            return

        context = self.turn_contexts.get(turn_id)
        if context is None:
            return

        self._record_assistant_message(
            chat_id=context.chat_id,
            thread_id=context.thread_id,
            run_id=context.run_id,
            text=text,
            stage="update",
        )
        self._write_handoff(context.thread_id)

        await self._emit_callback(
            {
                "eventType": "assistant_message",
                "chatId": context.chat_id,
                "runId": context.run_id,
                "threadId": params.get("threadId"),
                "text": text,
            }
        )

    async def _handle_turn_completed(self, params: dict[str, Any]) -> None:
        turn = params["turn"]
        turn_id = turn["id"]
        status = turn["status"]
        context = self.turn_contexts.pop(turn_id, None)
        future = self.turn_futures.pop(turn_id, None)
        final_text = self.final_messages_by_turn.pop(turn_id, "")
        interrupt_reason = self.turn_interrupt_reasons.pop(turn_id, None)

        if self.active_turn_id == turn_id:
            self.active_turn_id = None
            self.active_run_id = None
            self.active_chat_id = None

        if future and not future.done():
            future.set_result(status)

        if context is None:
            return

        thread_id = params.get("threadId") or context.thread_id
        if status == "completed":
            final_text_value = final_text or _extract_final_text(turn.get("items", []))
            state = self._touch_thread_export(context.chat_id, thread_id)
            state.latest_status = "completed"
            state.latest_final_text = final_text_value
            state.last_cwd = context.cwd
            self._record_assistant_message(
                chat_id=context.chat_id,
                thread_id=thread_id,
                run_id=context.run_id,
                text=final_text_value,
                stage="final",
            )
            self._write_handoff(thread_id)
            payload = {
                "eventType": "task_completed",
                "chatId": context.chat_id,
                "runId": context.run_id,
                "threadId": thread_id,
                "finalText": final_text_value,
            }
        elif status == "interrupted":
            state = self._touch_thread_export(context.chat_id, thread_id)
            state.latest_status = "interrupted"
            state.last_cwd = context.cwd
            note = "This Telegram run was interrupted by a newer message before completion."
            if interrupt_reason == "stopped":
                note = "This Telegram run was stopped via /stop. The thread remains available for the next message."
            elif interrupt_reason == "reset":
                note = "This Telegram run was interrupted by /new before completion."
            self._record_system_note(
                chat_id=context.chat_id,
                thread_id=thread_id,
                run_id=context.run_id,
                note=note,
                stage="interrupted",
            )
            payload = {
                "eventType": "task_interrupted",
                "chatId": context.chat_id,
                "runId": context.run_id,
                "threadId": thread_id,
            }
        else:
            error_text = (turn.get("error") or {}).get("message") or "Codex turn failed."
            state = self._touch_thread_export(context.chat_id, thread_id)
            state.latest_status = "failed"
            state.last_cwd = context.cwd
            self._record_system_note(
                chat_id=context.chat_id,
                thread_id=thread_id,
                run_id=context.run_id,
                note=error_text,
                stage="failed",
            )
            payload = {
                "eventType": "task_failed",
                "chatId": context.chat_id,
                "runId": context.run_id,
                "threadId": thread_id,
                "error": error_text,
            }

        await self._emit_callback(payload)

    async def _emit_callback(self, payload: dict[str, Any]) -> None:
        if not self.config.callback_url:
            LOGGER.warning("Skipping callback because TELECODE_CALLBACK_URL is not configured: %s", payload)
            return

        headers = {"x-codex-bridge-secret": self.config.callback_secret}
        try:
            response = await self.http.post(self.config.callback_url, headers=headers, json=payload)
            response.raise_for_status()
        except Exception:  # noqa: BLE001
            LOGGER.exception("Failed to POST callback to %s", self.config.callback_url)

    def record_mock_telegram_message(self, payload: dict[str, Any]) -> dict[str, Any]:
        entry = {
            "receivedAt": int(time.time() * 1000),
            "chatId": payload.get("chat_id") or payload.get("chatId"),
            "text": payload.get("text", ""),
            "raw": payload,
        }
        self.mock_telegram_messages.append(entry)
        return entry

    def get_mock_telegram_messages(self) -> list[dict[str, Any]]:
        return list(self.mock_telegram_messages)

    def clear_mock_telegram_messages(self) -> None:
        self.mock_telegram_messages.clear()

    def _load_state(self) -> None:
        if not self.state_file.exists():
            return

        try:
            data = json.loads(self.state_file.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            LOGGER.warning("Could not read bridge state file: %s", self.state_file)
            return

        self.saved_thread_id = data.get("threadId")
        self.last_chat_id = data.get("lastChatId")
        export_data = data.get("currentThreadExport") or {}
        if self.saved_thread_id and self.last_chat_id and export_data:
            self.thread_exports[self.saved_thread_id] = ThreadExportState(
                chat_id=self.last_chat_id,
                thread_id=self.saved_thread_id,
                title=str(export_data.get("title") or build_topic_title(None, "telegram chat")),
                slug=str(export_data.get("slug") or build_topic_slug(None, "telegram chat", self.saved_thread_id)),
                latest_status=str(export_data.get("latestStatus") or "idle"),
                latest_user_text=str(export_data.get("latestUserText") or ""),
                latest_final_text=str(export_data.get("latestFinalText") or ""),
                last_cwd=export_data.get("lastCwd"),
            )

    def _persist_state(self) -> None:
        self.config.state_dir.mkdir(parents=True, exist_ok=True)
        payload: dict[str, Any] = {
            "threadId": self.saved_thread_id,
            "lastChatId": self.last_chat_id,
        }
        if self.saved_thread_id and self.saved_thread_id in self.thread_exports:
            state = self.thread_exports[self.saved_thread_id]
            payload["currentThreadExport"] = {
                "title": state.title,
                "slug": state.slug,
                "latestStatus": state.latest_status,
                "latestUserText": state.latest_user_text,
                "latestFinalText": state.latest_final_text,
                "lastCwd": state.last_cwd,
            }
        self.state_file.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def _extract_final_text(items: list[dict[str, Any]]) -> str:
    final_messages = [
        item.get("text", "")
        for item in items
        if item.get("type") == "agentMessage" and item.get("phase") == "final_answer" and item.get("text")
    ]
    if final_messages:
        return final_messages[-1]

    any_messages = [item.get("text", "") for item in items if item.get("type") == "agentMessage" and item.get("text")]
    return any_messages[-1] if any_messages else ""


CONFIG = BridgeConfig.from_env()
SERVICE = BridgeService(CONFIG)


@asynccontextmanager
async def lifespan(_: FastAPI):
    logging.basicConfig(level=logging.INFO, format="[%(asctime)s] %(levelname)s %(name)s: %(message)s")
    await SERVICE.startup()
    try:
        yield
    finally:
        await SERVICE.shutdown()


app = FastAPI(title="TeleCode Bridge", lifespan=lifespan)


@app.get("/healthz")
async def healthz() -> dict[str, Any]:
    process = SERVICE.client.process
    return {
        "ok": bool(SERVICE.client.ready),
        "appServerReady": SERVICE.client.ready,
        "processRunning": bool(process and process.returncode is None),
        "threadId": SERVICE.saved_thread_id,
        "activeTurnId": SERVICE.active_turn_id,
        "mockTelegramCount": len(SERVICE.mock_telegram_messages),
        "historyRoot": str(SERVICE.history.root_dir),
        "workspacesFile": str(SERVICE.config.workspaces_file),
        "workspaceAliases": SERVICE.workspace_store.aliases(),
        "defaultWorkspaceAlias": SERVICE.workspace_store.default_alias,
    }

@app.get("/workspaces")
async def workspaces() -> dict[str, Any]:
    return {
        "defaultWorkspace": SERVICE.workspace_store.default_alias,
        "workspaces": SERVICE.workspace_store.describe(),
    }

@app.get("/history/current")
async def history_current() -> dict[str, Any]:
    if SERVICE.saved_thread_id and SERVICE.saved_thread_id in SERVICE.thread_exports:
        state = SERVICE.thread_exports[SERVICE.saved_thread_id]
        paths = SERVICE.history.get_paths(state.chat_id, state.slug)
        return {
            "historyRoot": str(SERVICE.history.root_dir),
            "threadId": SERVICE.saved_thread_id,
            "chatId": state.chat_id,
            "title": state.title,
            "slug": state.slug,
            "handoffPath": str(paths.handoff_path),
            "latestHandoffPath": str(paths.latest_handoff_path),
            "latestMetadataPath": str(paths.latest_metadata_path),
        }

    if SERVICE.last_chat_id:
        latest = SERVICE.history.read_latest_metadata(SERVICE.last_chat_id) or {}
        return {
            "historyRoot": str(SERVICE.history.root_dir),
            "threadId": latest.get("threadId") or SERVICE.saved_thread_id,
            "chatId": SERVICE.last_chat_id,
            "title": latest.get("title"),
            "slug": latest.get("slug"),
            "handoffPath": latest.get("handoffPath"),
            "latestHandoffPath": latest.get("latestHandoffPath"),
            "latestMetadataPath": str(SERVICE.history.get_chat_dir(SERVICE.last_chat_id) / "latest.json"),
        }

    return {
        "historyRoot": str(SERVICE.history.root_dir),
        "threadId": SERVICE.saved_thread_id,
        "chatId": SERVICE.last_chat_id,
        "title": None,
        "slug": None,
        "handoffPath": None,
        "latestHandoffPath": None,
        "latestMetadataPath": None,
    }

@app.post("/telegram-task", response_model=TelegramTaskResponse)
async def telegram_task(request: TelegramTaskRequest) -> TelegramTaskResponse:
    return await SERVICE.handle_task(request)


@app.post("/mock-telegram/sendMessage")
async def mock_telegram_send_message(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    entry = SERVICE.record_mock_telegram_message(payload)
    return {
        "ok": True,
        "result": {
            "message_id": entry["receivedAt"],
            "chat": {"id": entry["chatId"]},
            "text": entry["text"],
        },
    }


@app.get("/mock-telegram/messages")
async def mock_telegram_messages() -> dict[str, Any]:
    return {"messages": SERVICE.get_mock_telegram_messages()}


@app.delete("/mock-telegram/messages")
async def clear_mock_telegram_messages() -> dict[str, Any]:
    SERVICE.clear_mock_telegram_messages()
    return {"ok": True}
