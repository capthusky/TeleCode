from __future__ import annotations

import json
import tempfile
from pathlib import Path
import unittest

from bridge.history_store import HistoryStore, ThreadHandoff, build_topic_slug, build_topic_title


class HistoryStoreTests(unittest.TestCase):
    def test_store_writes_named_handoff_and_latest_pointer(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            store = HistoryStore(Path(temp_dir))
            store.ensure_root()

            slug = build_topic_slug(r"C:\temp\repo", "inspect the repo", "thread-123")
            title = build_topic_title(r"C:\temp\repo", "inspect the repo")
            paths = store.write_handoff(
                ThreadHandoff(
                    chat_id="1504642854",
                    thread_id="thread-123",
                    title=title,
                    slug=slug,
                    updated_at="2026-06-19 14:30:00 +0800",
                    status="completed",
                    cwd=r"C:\temp\repo",
                    latest_user_text="inspect the repo",
                    latest_final_text="The repo looks healthy.",
                    handoff_path=str(store.get_paths("1504642854", slug).handoff_path),
                    recent_messages=[
                        {"label": "User", "text": "inspect the repo"},
                        {"label": "Assistant (final)", "text": "The repo looks healthy."},
                    ],
                )
            )

            handoff = paths.handoff_path.read_text(encoding="utf-8")
            latest_handoff = paths.latest_handoff_path.read_text(encoding="utf-8")
            latest_metadata = json.loads(paths.latest_metadata_path.read_text(encoding="utf-8"))

            self.assertTrue(paths.handoff_path.name.endswith(".md"))
            self.assertLessEqual(len(paths.handoff_path.name), 30)
            self.assertEqual(paths.latest_handoff_path.name, "LATEST.md")
            self.assertIn("# Repo Inspect", handoff)
            self.assertIn("The repo looks healthy.", handoff)
            self.assertEqual(handoff, latest_handoff)
            self.assertEqual(latest_metadata["threadId"], "thread-123")
            self.assertEqual(latest_metadata["slug"], slug)

    def test_topic_slug_and_title_stay_short_and_readable(self) -> None:
        title = build_topic_title(
            r"C:\Users\TestUser\Desktop\Coding\repo",
            "please inspect the failing printer allocation workbook and summarize what is broken",
        )
        slug = build_topic_slug(
            r"C:\Users\TestUser\Desktop\Coding\repo",
            "please inspect the failing printer allocation workbook and summarize what is broken",
            "019ede83-6009-71c3-a172-fce67e81836a",
        )

        self.assertLessEqual(len(title), 30)
        self.assertLessEqual(len(slug) + 3, 30)
        self.assertIn("repo", slug)
        self.assertTrue(slug.endswith("81836a"))


if __name__ == "__main__":
    unittest.main()
