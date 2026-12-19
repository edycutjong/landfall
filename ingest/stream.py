"""Streaming JSON-Lines reader for zstd files, with scrubbed errors, and schema helpers that see names only.

Uncompressed, a single GRID series can approach 1 GB, so files are read line by line and never
loaded whole. Every failure (bad JSON, bad UTF-8, a corrupt frame, a missing file) is re-raised as
``ScrubbedParseError`` carrying only a caller-chosen label (e.g. "feed #3"), the line number and
the error class: never the offending line, and never the file name, which embeds a series id.
Licensed data must not leak into logs, tracebacks or an agent's terminal.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import zstandard


class ScrubbedParseError(ValueError):
    """Reading failed. The message never contains line content or the file name."""


def iter_jsonl_zst(path: Path, *, label: str = "input", limit: int | None = None) -> Iterator[dict[str, Any]]:
    """Yield one decoded JSON object per non-blank line of a ``.jsonl.zst`` file (at most ``limit`` objects)."""
    lineno = 0
    yielded = 0
    try:
        with zstandard.open(path, "rt", encoding="utf-8") as fh:
            for lineno, line in enumerate(fh, start=1):  # noqa: B007 - lineno is used in the error path
                if limit is not None and yielded >= limit:
                    return
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError as exc:
                    raise ScrubbedParseError(f"{label}:{lineno}: invalid JSON (column {exc.colno})") from None
                if not isinstance(obj, dict):
                    raise ScrubbedParseError(f"{label}:{lineno}: expected a JSON object, got {type(obj).__name__}")
                yielded += 1
                yield obj
    except ScrubbedParseError:
        raise
    except (UnicodeDecodeError, zstandard.ZstdError, OSError, EOFError) as exc:
        raise ScrubbedParseError(f"{label}:{lineno}: unreadable ({type(exc).__name__})") from None


# A key segment is printed only if it reads like a schema field name: a letter first, word characters or
# single hyphens between letter-led parts, <= 40 chars, and no run of 4+ digits. Anything else (numeric ids,
# UUIDs, hashes) is shown as "<id>", so a dict keyed by player or team id never prints the id.
_SAFE_KEY = re.compile(r"[A-Za-z_][A-Za-z0-9_]*(?:-[A-Za-z][A-Za-z0-9_]*)*")
_DIGIT_RUN = re.compile(r"\d{4,}")
_TOKEN = re.compile(r"[A-Za-z0-9]+")


def looks_like_id(s: str) -> bool:
    """True for strings carrying an id-shaped token: a run of 4+ digits, or a hex-only token of 8+ chars
    with 2+ digits (UUID parts, hashes). Shared by every output sanitiser so they agree."""
    if _DIGIT_RUN.search(s):
        return True
    return any(len(t) >= 8 and all(c in "0123456789abcdefABCDEF" for c in t) and sum(c.isdigit() for c in t) >= 2
               for t in _TOKEN.findall(s))


def safe_key(k: object) -> str:
    s = str(k)
    if len(s) <= 40 and _SAFE_KEY.fullmatch(s) and not looks_like_id(s):
        return s
    return "<id>"


def key_paths(obj: Any, prefix: str = "", *, max_depth: int = 6) -> Iterator[str]:
    """Yield dotted, sanitised key NAMES of a nested object (lists collapse to ``[]``). Values are never yielded."""
    if max_depth < 0:
        return
    if isinstance(obj, dict):
        for k, v in obj.items():
            p = f"{prefix}.{safe_key(k)}" if prefix else safe_key(k)
            yield p
            yield from key_paths(v, p, max_depth=max_depth - 1)
    elif isinstance(obj, list):
        p = f"{prefix}[]"
        for item in obj[:3]:  # a few items are enough to learn the shape
            yield from key_paths(item, p, max_depth=max_depth - 1)
