from __future__ import annotations

import tempfile
from pathlib import Path
import unittest

from bridge.app import BridgeConfig, BridgeService, TelegramTaskRequest


class FakeBridgeService(BridgeService):
    def __init__(self, config: BridgeConfig):
        super().__init__(config)
        self.reset_calls = 0
        self.stop_calls = 0
        self.stop_result = (False, None)
        self.emitted_payloads: list[dict] = []

    async def _reset_thread(self) -> None:
        self.reset_calls += 1

    async def _stop_active_turn(self) -> tuple[bool, str | None]:
        self.stop_calls += 1
        return self.stop_result

    async def _emit_callback(self, payload: dict) -> None:
        self.emitted_payloads.append(payload)


class BridgeCommandTests(unittest.IsolatedAsyncioTestCase):
    def make_service(self) -> FakeBridgeService:
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        root = Path(temp_dir.name)
        config = BridgeConfig(
            owner_user_id="",
            callback_url="",
            callback_secret="",
            cli_path="codex.exe",
            launch_cwd=root / "launch",
            history_dir=root / "history",
            port=8787,
            state_dir=root / "state",
            workspaces_file=root / "workspaces.json",
        )
        return FakeBridgeService(config)

    async def test_new_command_resets_thread(self) -> None:
        service = self.make_service()
        result = await service.handle_task(
            TelegramTaskRequest(chatId="1", userId="1", messageId="1", text="/new")
        )

        self.assertTrue(result.accepted)
        self.assertEqual(result.mode, "reset_only")
        self.assertEqual(service.reset_calls, 1)
        self.assertEqual(service.stop_calls, 0)

    async def test_stop_command_interrupts_without_resetting(self) -> None:
        service = self.make_service()
        service.stop_result = (True, "thread-123")

        result = await service.handle_task(
            TelegramTaskRequest(chatId="1", userId="1", messageId="1", text="/stop")
        )

        self.assertTrue(result.accepted)
        self.assertEqual(result.mode, "stop_only")
        self.assertEqual(service.stop_calls, 1)
        self.assertEqual(service.reset_calls, 0)
        self.assertEqual(service.emitted_payloads[-1]["eventType"], "assistant_message")
        self.assertEqual(service.emitted_payloads[-1]["text"], "Stopped the current task.")
        self.assertEqual(service.emitted_payloads[-1]["threadId"], "thread-123")

    async def test_stop_command_reports_idle_when_nothing_running(self) -> None:
        service = self.make_service()
        service.stop_result = (False, None)

        result = await service.handle_task(
            TelegramTaskRequest(chatId="1", userId="1", messageId="1", text="/stop")
        )

        self.assertTrue(result.accepted)
        self.assertEqual(result.mode, "stop_only")
        self.assertEqual(service.emitted_payloads[-1]["text"], "Nothing is running right now.")


if __name__ == "__main__":
    unittest.main()
