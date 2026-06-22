from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import re
from typing import Any

ALIAS_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,31}$")

class WorkspaceConfigError(ValueError):
    pass

@dataclass(frozen=True)
class WorkspaceEntry:
    alias: str
    path: str
    description: str | None = None
    host_path: str | None = None

class WorkspaceStore:
    def __init__(self, workspaces: dict[str, WorkspaceEntry], default_alias: str | None = None):
        self._workspaces = dict(sorted(workspaces.items()))
        self.default_alias = default_alias if default_alias in self._workspaces else None

    @classmethod
    def from_file(cls, path: Path) -> "WorkspaceStore":
        if not path.exists():
            return cls({})

        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001
            raise WorkspaceConfigError(f"Could not read workspace config: {path}") from exc

        return cls.from_mapping(payload)

    @classmethod
    def from_mapping(cls, payload: dict[str, Any]) -> "WorkspaceStore":
        if not isinstance(payload, dict):
            raise WorkspaceConfigError("Workspace config must be a JSON object.")

        raw_workspaces = payload.get("workspaces") or {}
        if not isinstance(raw_workspaces, dict):
            raise WorkspaceConfigError("The 'workspaces' field must be an object.")

        workspaces: dict[str, WorkspaceEntry] = {}
        for raw_alias, raw_entry in raw_workspaces.items():
            alias = str(raw_alias).strip().lower()
            if not ALIAS_PATTERN.fullmatch(alias):
                raise WorkspaceConfigError(f"Invalid workspace alias: {raw_alias}")

            if isinstance(raw_entry, str):
                path_value = raw_entry
                description = None
                host_path = None
            elif isinstance(raw_entry, dict):
                path_value = str(raw_entry.get("path") or "").strip()
                description_value = raw_entry.get("description")
                host_value = raw_entry.get("hostPath") or raw_entry.get("host_path")
                description = str(description_value).strip() if description_value else None
                host_path = str(host_value).strip() if host_value else None
            else:
                raise WorkspaceConfigError(f"Workspace '{alias}' must be a string or object.")

            if not path_value:
                raise WorkspaceConfigError(f"Workspace '{alias}' is missing a container path.")

            workspaces[alias] = WorkspaceEntry(
                alias=alias,
                path=path_value,
                description=description,
                host_path=host_path,
            )

        default_alias = payload.get("defaultWorkspace")
        if default_alias is not None:
            default_alias = str(default_alias).strip().lower()
            if default_alias and default_alias not in workspaces:
                raise WorkspaceConfigError(f"Default workspace alias is not defined: {default_alias}")

        return cls(workspaces, default_alias or None)

    def aliases(self) -> list[str]:
        return list(self._workspaces.keys())

    def resolve(self, alias: str) -> WorkspaceEntry | None:
        return self._workspaces.get(str(alias).strip().lower())

    def describe(self) -> list[dict[str, str | None]]:
        rows: list[dict[str, str | None]] = []
        for entry in self._workspaces.values():
            rows.append(
                {
                    "alias": entry.alias,
                    "path": entry.path,
                    "description": entry.description,
                    "hostPath": entry.host_path,
                }
            )
        return rows