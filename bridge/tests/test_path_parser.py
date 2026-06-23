from __future__ import annotations

import tempfile
from pathlib import Path
import unittest

from bridge.path_parser import PathParseError, parse_task_text
from bridge.workspace_store import WorkspaceStore

class PathParserTests(unittest.TestCase):
    def test_message_without_path_is_left_alone(self) -> None:
        result = parse_task_text("hello there")
        self.assertEqual(result.prompt, "hello there")
        self.assertIsNone(result.cwd)

    def test_quoted_path_with_spaces_is_removed_from_prompt(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            repo_path = Path(temp_dir) / "Codex Repo"
            repo_path.mkdir()

            text = f'please inspect "{repo_path}" and summarize it'
            result = parse_task_text(text)

            self.assertEqual(result.cwd, str(repo_path))
            self.assertEqual(result.prompt, "please inspect and summarize it")

    def test_unquoted_path_without_spaces_is_removed_from_prompt(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            repo_path = Path(temp_dir) / "repo"
            repo_path.mkdir()

            text = f"check {repo_path} and summarize it"
            result = parse_task_text(text)

            self.assertEqual(result.cwd, str(repo_path))
            self.assertEqual(result.prompt, "check and summarize it")

    def test_workspace_alias_is_removed_from_prompt(self) -> None:
        store = WorkspaceStore.from_mapping(
            {
                "workspaces": {
                    "repo": {
                        "path": "/workspaces/repo",
                        "description": "Main repo",
                    }
                }
            }
        )

        result = parse_task_text("inspect @repo and summarize it", store)

        self.assertEqual(result.cwd, "/workspaces/repo")
        self.assertEqual(result.workspace_alias, "repo")
        self.assertEqual(result.prompt, "inspect and summarize it")

    def test_unknown_workspace_alias_is_rejected(self) -> None:
        store = WorkspaceStore.from_mapping({"workspaces": {"repo": {"path": "/workspaces/repo"}}})
        with self.assertRaisesRegex(PathParseError, "Unknown workspace alias"):
            parse_task_text("inspect @docs and summarize it", store)

    def test_multiple_targets_are_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            repo_path = Path(temp_dir) / "repo"
            repo_path.mkdir()
            store = WorkspaceStore.from_mapping({"workspaces": {"docs": {"path": "/workspaces/docs"}}})
            text = f"compare @docs and {repo_path}"
            with self.assertRaisesRegex(PathParseError, "exactly one folder path or workspace alias"):
                parse_task_text(text, store)

    def test_default_workspace_is_used_when_configured(self) -> None:
        store = WorkspaceStore.from_mapping(
            {
                "defaultWorkspace": "repo",
                "workspaces": {
                    "repo": {"path": "/workspaces/repo"}
                },
            }
        )

        result = parse_task_text("run the tests", store)
        self.assertEqual(result.cwd, "/workspaces/repo")
        self.assertEqual(result.workspace_alias, "repo")
        self.assertEqual(result.prompt, "run the tests")

    def test_message_stays_neutral_when_workspaces_have_no_default(self) -> None:
        store = WorkspaceStore.from_mapping(
            {
                "workspaces": {
                    "repo": {"path": "/workspaces/repo"},
                    "docs": {"path": "/workspaces/docs"},
                }
            }
        )

        result = parse_task_text("run the tests", store)
        self.assertIsNone(result.cwd)
        self.assertIsNone(result.workspace_alias)
        self.assertEqual(result.prompt, "run the tests")

    def test_missing_folder_is_rejected(self) -> None:
        missing = Path(tempfile.gettempdir()) / "definitely-missing-codex-folder"
        text = f'inspect "{missing}" and summarize it'
        with self.assertRaisesRegex(PathParseError, "Folder not found"):
            parse_task_text(text)

    def test_file_path_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            file_path = Path(temp_dir) / "notes.txt"
            file_path.write_text("hello", encoding="utf-8")
            text = f'use "{file_path}" and summarize it'

            with self.assertRaisesRegex(PathParseError, "not a folder"):
                parse_task_text(text)

if __name__ == "__main__":
    unittest.main()