from __future__ import annotations

import tempfile
from pathlib import Path
import unittest

from bridge.workspace_store import WorkspaceConfigError, WorkspaceStore

class WorkspaceStoreTests(unittest.TestCase):
    def test_loads_entries_from_mapping(self) -> None:
        store = WorkspaceStore.from_mapping(
            {
                "defaultWorkspace": "repo",
                "workspaces": {
                    "repo": {
                        "path": "/workspaces/repo",
                        "hostPath": "C:\\Users\\TestUser\\Desktop\\repo",
                        "description": "Main repo",
                    },
                    "docs": "/workspaces/docs",
                },
            }
        )

        self.assertEqual(store.default_alias, "repo")
        self.assertEqual(store.resolve("repo").path, "/workspaces/repo")
        self.assertEqual(store.resolve("docs").path, "/workspaces/docs")
        self.assertEqual(store.resolve("repo").host_path, "C:\\Users\\TestUser\\Desktop\\repo")
        self.assertEqual(store.aliases(), ["docs", "repo"])

    def test_missing_default_alias_is_rejected(self) -> None:
        with self.assertRaisesRegex(WorkspaceConfigError, "Default workspace alias"):
            WorkspaceStore.from_mapping(
                {
                    "defaultWorkspace": "repo",
                    "workspaces": {
                        "docs": {"path": "/workspaces/docs"}
                    },
                }
            )

    def test_from_file_returns_empty_store_when_missing(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "workspaces.json"
            store = WorkspaceStore.from_file(path)
            self.assertEqual(store.aliases(), [])
            self.assertIsNone(store.default_alias)

if __name__ == "__main__":
    unittest.main()