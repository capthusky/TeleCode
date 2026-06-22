from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import re
from typing import Any

MAX_TOPIC_TITLE_LEN = 30
MAX_TOPIC_SLUG_LEN = 26
RECENT_MESSAGE_LIMIT = 12
GENERIC_CWD_NAMES = {"codex", "default", "documents", "telegram-bridge-default"}
STOPWORDS = {
    "a",
    "an",
    "and",
    "at",
    "for",
    "from",
    "in",
    "into",
    "is",
    "it",
    "me",
    "my",
    "of",
    "on",
    "please",
    "reply",
    "sentence",
    "short",
    "show",
    "say",
    "tell",
    "the",
    "this",
    "to",
    "one",
    "what",
    "with",
    "work",
    "write",
}


def _safe_segment(value: str) -> str:
    normalized = re.sub(r"[^A-Za-z0-9._-]+", "-", str(value).strip())
    normalized = normalized.strip("-._")
    return normalized or "unknown"


def _format_text_block(text: str) -> str:
    cleaned = (text or "").strip()
    return cleaned or "(empty)"


def _format_optional_code(value: str | None) -> str:
    if value:
        return f"`{value}`"
    return "(none)"


def _split_words(value: str) -> list[str]:
    return [segment.lower() for segment in re.findall(r"[A-Za-z0-9]+", value or "") if segment]


def _dedupe(words: list[str]) -> list[str]:
    seen: set[str] = set()
    unique: list[str] = []
    for word in words:
        if word in seen:
            continue
        seen.add(word)
        unique.append(word)
    return unique


def _topic_words(cwd: str | None, prompt: str) -> list[str]:
    words: list[str] = []
    cwd_name = Path(cwd).name if cwd else ""
    cwd_parts = _split_words(cwd_name)
    if cwd_parts and cwd_name.lower() not in GENERIC_CWD_NAMES:
        words.extend(cwd_parts)

    prompt_parts = [word for word in _split_words(prompt) if word not in STOPWORDS]
    words.extend(prompt_parts)
    words = _dedupe(words)

    if words:
        return words
    if cwd_parts:
        return cwd_parts
    return ["telegram", "chat"]


def build_topic_title(cwd: str | None, prompt: str, max_len: int = MAX_TOPIC_TITLE_LEN) -> str:
    words = [word.title() for word in _topic_words(cwd, prompt)]
    title = ""
    for word in words:
        candidate = word if not title else f"{title} {word}"
        if len(candidate) > max_len:
            break
        title = candidate
    return title or "Telegram Chat"


def build_topic_slug(cwd: str | None, prompt: str, thread_id: str, max_len: int = MAX_TOPIC_SLUG_LEN) -> str:
    suffix = _safe_segment(thread_id)[-6:] or "thread"
    max_base_len = max(4, max_len - len(suffix) - 1)
    base = "-".join(_topic_words(cwd, prompt)).lower()
    base = re.sub(r"-+", "-", base)
    base = base[:max_base_len].rstrip("-._")
    if not base:
        base = "chat"
    return f"{base}-{suffix}"


@dataclass(frozen=True)
class ThreadPaths:
    root_dir: Path
    chat_dir: Path
    handoff_path: Path
    latest_handoff_path: Path
    latest_metadata_path: Path


@dataclass
class ThreadHandoff:
    chat_id: str
    thread_id: str
    title: str
    slug: str
    updated_at: str
    status: str
    cwd: str | None
    latest_user_text: str
    latest_final_text: str
    handoff_path: str
    recent_messages: list[dict[str, str]]


class HistoryStore:
    def __init__(self, root_dir: Path):
        self.root_dir = root_dir

    def ensure_root(self) -> None:
        self.root_dir.mkdir(parents=True, exist_ok=True)

    def get_chat_dir(self, chat_id: str) -> Path:
        safe_chat = _safe_segment(chat_id)
        return self.root_dir / f"chat-{safe_chat}"

    def get_paths(self, chat_id: str, slug: str) -> ThreadPaths:
        chat_dir = self.get_chat_dir(chat_id)
        return ThreadPaths(
            root_dir=self.root_dir,
            chat_dir=chat_dir,
            handoff_path=chat_dir / f"{slug}.md",
            latest_handoff_path=chat_dir / "LATEST.md",
            latest_metadata_path=chat_dir / "latest.json",
        )

    def read_latest_metadata(self, chat_id: str) -> dict[str, Any] | None:
        path = self.get_chat_dir(chat_id) / "latest.json"
        if not path.exists():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return None

    def write_handoff(self, handoff: ThreadHandoff) -> ThreadPaths:
        paths = self.get_paths(handoff.chat_id, handoff.slug)
        paths.chat_dir.mkdir(parents=True, exist_ok=True)
        content = self._render_handoff(handoff)
        paths.handoff_path.write_text(content, encoding="utf-8")
        paths.latest_handoff_path.write_text(content, encoding="utf-8")
        latest_payload: dict[str, Any] = {
            "chatId": handoff.chat_id,
            "threadId": handoff.thread_id,
            "title": handoff.title,
            "slug": handoff.slug,
            "updatedAt": handoff.updated_at,
            "status": handoff.status,
            "cwd": handoff.cwd,
            "handoffPath": str(paths.handoff_path),
            "latestHandoffPath": str(paths.latest_handoff_path),
        }
        paths.latest_metadata_path.write_text(json.dumps(latest_payload, indent=2) + "\n", encoding="utf-8")
        return paths

    def _render_handoff(self, handoff: ThreadHandoff) -> str:
        recent_lines = []
        for message in handoff.recent_messages[-RECENT_MESSAGE_LIMIT:]:
            recent_lines.append(f"### {message['label']}")
            recent_lines.append(message["text"])
            recent_lines.append("")

        recent_block = "\n".join(recent_lines).rstrip() or "No recent messages recorded yet."

        return (
            f"# {handoff.title}\n\n"
            f"- Chat ID: `{handoff.chat_id}`\n"
            f"- Thread ID: `{handoff.thread_id}`\n"
            f"- Updated At: {handoff.updated_at}\n"
            f"- Status: `{handoff.status}`\n"
            f"- Last CWD: {_format_optional_code(handoff.cwd)}\n"
            f"- Saved File: `{handoff.handoff_path}`\n\n"
            "## Latest User Request\n\n"
            f"{_format_text_block(handoff.latest_user_text)}\n\n"
            "## Latest Final Answer\n\n"
            f"{_format_text_block(handoff.latest_final_text)}\n\n"
            "## Recent Messages\n\n"
            f"{recent_block}\n"
        )
