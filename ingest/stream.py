"""Streaming JSON-Lines reader for zstd files, with scrubbed errors.

Uncompressed, a single GRID series can approach 1 GB, so files are read line by line and never
loaded whole. A parse failure raises ``ScrubbedParseError`` carrying only the file name, line
number and the error class, never the offending line: licensed data must not leak into logs,
tracebacks or an agent's terminal.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import zstandard


class ScrubbedParseError(ValueError):
    """A line failed to parse. The message never contains line content."""


def iter_jsonl_zst(path: Path, *, limit: int | None = None) -> Iterator[dict[str, Any]]:
    """Yield one decoded JSON object per line of a ``.jsonl.zst`` file."""
    with zstandard.open(path, "rt", encoding="utf-8") as fh:
        for lineno, line in enumerate(fh, start=1):
            if limit is not None and lineno > limit:
                return
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ScrubbedParseError(
                    f"{path.name}:{lineno}: invalid JSON ({type(exc).__name__} at column {exc.colno})"
                ) from None
            if not isinstance(obj, dict):
                raise ScrubbedParseError(f"{path.name}:{lineno}: expected a JSON object, got {type(obj).__name__}")
            yield obj


def key_paths(obj: Any, prefix: str = "", *, max_depth: int = 6) -> Iterator[str]:
    """Yield dotted key NAMES of a nested object (lists collapse to ``[]``). Values are never yielded.

    This is what lets schema questions be answered from key names and counts alone.
    """
    if max_depth < 0:
        return
    if isinstance(obj, dict):
        for k, v in obj.items():
            p = f"{prefix}.{k}" if prefix else str(k)
            yield p
            yield from key_paths(v, p, max_depth=max_depth - 1)
    elif isinstance(obj, list):
        p = f"{prefix}[]"
        for item in obj[:3]:  # a few items are enough to learn the shape
            yield from key_paths(item, p, max_depth=max_depth - 1)
