from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re

from bridge.workspace_store import WorkspaceStore

BACKSLASH = chr(92)
DOUBLE_QUOTE = chr(34)
INVALID_SEGMENT_CHARS = {'<', '>', ':', DOUBLE_QUOTE, "|", "?", "*"}
PREPOSITIONS = ('in ', 'at ', 'inside ', 'under ', 'within ', 'use ')
ALIAS_TOKEN_RE = re.compile(r"(?<!\S)@(?P<alias>[A-Za-z0-9][A-Za-z0-9_-]{0,31})(?=$|[\s,.:;-])")

class PathParseError(ValueError):
    pass

@dataclass(frozen=True)
class ParsedTask:
    prompt: str
    cwd: str | None
    workspace_alias: str | None = None

def parse_task_text(text: str, workspace_store: WorkspaceStore | None = None) -> ParsedTask:
    message = " ".join((text or "").split()).strip()
    if not message:
        raise PathParseError('Send a message with a Codex task.')

    matches = _collect_matches(message, workspace_store)
    if len(matches) > 1:
        raise PathParseError('Please include exactly one folder path or workspace alias per message.')
    if not matches:
        if workspace_store and workspace_store.default_alias:
            entry = workspace_store.resolve(workspace_store.default_alias)
            if entry is not None:
                return ParsedTask(prompt=message, cwd=entry.path, workspace_alias=entry.alias)
        return ParsedTask(prompt=message, cwd=None)

    kind, value, start, end = matches[0]
    workspace_alias: str | None = None

    if kind == 'path':
        path = Path(value)
        if not path.exists():
            raise PathParseError(f'Folder not found: {path}')
        if not path.is_dir():
            raise PathParseError(f'Path is not a folder: {path}')
        cwd = str(path)
    else:
        if workspace_store is None:
            raise PathParseError('Workspace aliases are not configured for this TeleCode bridge.')
        entry = workspace_store.resolve(value)
        if entry is None:
            raise PathParseError(f'Unknown workspace alias: @{value}')
        cwd = entry.path
        workspace_alias = entry.alias

    prompt = f'{message[:start]} {message[end:]}'
    prompt = ' '.join(prompt.split()).strip(' ,:;-')
    if not prompt:
        raise PathParseError('Include a task along with the folder path or workspace alias.')

    return ParsedTask(prompt=prompt, cwd=cwd, workspace_alias=workspace_alias)

def _collect_matches(message: str, workspace_store: WorkspaceStore | None) -> list[tuple[str, str, int, int]]:
    matches: list[tuple[str, str, int, int]] = []
    matches.extend(_collect_path_matches(message))
    matches.extend(_collect_alias_matches(message, workspace_store))
    matches.sort(key=lambda item: item[2])
    return matches

def _collect_path_matches(message: str) -> list[tuple[str, str, int, int]]:
    matches: list[tuple[str, str, int, int]] = []
    seen_spans: set[tuple[int, int]] = set()

    index = 0
    while index < len(message):
        if message[index] != DOUBLE_QUOTE:
            index += 1
            continue

        end_quote = message.find(DOUBLE_QUOTE, index + 1)
        if end_quote == -1:
            break

        candidate = message[index + 1 : end_quote]
        if _looks_like_windows_path(candidate):
            span = _expand_span(message, index, end_quote + 1)
            if span not in seen_spans:
                seen_spans.add(span)
                matches.append(('path', candidate, span[0], span[1]))

        index = end_quote + 1

    cursor = 0
    for token in message.split(' '):
        token_start = message.find(token, cursor)
        token_end = token_start + len(token)
        cursor = token_end

        candidate = token.strip('(),:;')
        if not _looks_like_windows_path(candidate) or ' ' in candidate:
            continue

        offset = token.find(candidate)
        span = _expand_span(message, token_start + offset, token_start + offset + len(candidate))
        if span in seen_spans:
            continue

        seen_spans.add(span)
        matches.append(('path', candidate, span[0], span[1]))

    return matches

def _collect_alias_matches(message: str, workspace_store: WorkspaceStore | None) -> list[tuple[str, str, int, int]]:
    if workspace_store is None:
        return []

    matches: list[tuple[str, str, int, int]] = []
    for alias_match in ALIAS_TOKEN_RE.finditer(message):
        alias = alias_match.group('alias').lower()
        span = _expand_span(message, alias_match.start(), alias_match.end())
        matches.append(('alias', alias, span[0], span[1]))
    return matches

def _expand_span(message: str, start: int, end: int) -> tuple[int, int]:
    prefix = message[:start].lower()
    for preposition in PREPOSITIONS:
        if prefix.endswith(preposition):
            start -= len(preposition)
            break

    while start > 0 and message[start - 1].isspace():
        start -= 1
    while end < len(message) and message[end] in ' :;,-':
        end += 1

    return start, end

def _looks_like_windows_path(candidate: str) -> bool:
    if len(candidate) < 4:
        return False
    if candidate[1] != ':' or candidate[2] != BACKSLASH:
        return False
    if candidate.endswith(BACKSLASH):
        return False

    parts = [part for part in candidate.split(BACKSLASH) if part]
    if not parts or len(parts[0]) != 2:
        return False

    for part in parts[1:]:
        if any(char in INVALID_SEGMENT_CHARS for char in part):
            return False

    return True