from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

BACKSLASH = chr(92)
DOUBLE_QUOTE = chr(34)
INVALID_SEGMENT_CHARS = {'<', '>', ':', DOUBLE_QUOTE, "|", "?", "*"}
PREPOSITIONS = ('in ', 'at ', 'inside ', 'under ', 'within ')


class PathParseError(ValueError):
    pass


@dataclass(frozen=True)
class ParsedTask:
    prompt: str
    cwd: str | None


def parse_task_text(text: str) -> ParsedTask:
    message = " ".join((text or "").split()).strip()
    if not message:
        raise PathParseError('Send a message with a Codex task.')

    matches = _collect_matches(message)
    if len(matches) > 1:
        raise PathParseError('Please include exactly one folder path per message.')
    if not matches:
        return ParsedTask(prompt=message, cwd=None)

    path_text, start, end = matches[0]
    path = Path(path_text)
    if not path.exists():
        raise PathParseError(f'Folder not found: {path}')
    if not path.is_dir():
        raise PathParseError(f'Path is not a folder: {path}')

    prompt = f'{message[:start]} {message[end:]}'
    prompt = " ".join(prompt.split()).strip(' ,:;-')
    if not prompt:
        raise PathParseError('Include a task along with the folder path.')

    return ParsedTask(prompt=prompt, cwd=str(path))


def _collect_matches(message: str) -> list[tuple[str, int, int]]:
    matches: list[tuple[str, int, int]] = []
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
                matches.append((candidate, span[0], span[1]))

        index = end_quote + 1

    cursor = 0
    for token in message.split(' '):
        token_start = message.find(token, cursor)
        token_end = token_start + len(token)
        cursor = token_end

        candidate = token.strip('(),:;')
        if not _looks_like_windows_path(candidate) or " " in candidate:
            continue

        offset = token.find(candidate)
        span = _expand_span(message, token_start + offset, token_start + offset + len(candidate))
        if span in seen_spans:
            continue

        seen_spans.add(span)
        matches.append((candidate, span[0], span[1]))

    matches.sort(key=lambda item: item[1])
    return matches


def _expand_span(message: str, start: int, end: int) -> tuple[int, int]:
    prefix = message[:start].lower()
    for preposition in PREPOSITIONS:
        if prefix.endswith(preposition):
            start -= len(preposition)
            break

    while start > 0 and message[start - 1].isspace():
        start -= 1
    while end < len(message) and message[end] in " :;,-":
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
