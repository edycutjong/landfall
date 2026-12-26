"""Freeze the running synthetic demo into plain files, so the coach app can be hosted without a server.

    make demo-synthetic            # in one terminal: the real API on an invented league
    uv run python -m scripts.export_static --out site

It asks the running API every question the app can ask and saves each answer as JSON under ``<out>/api``; the app built
with ``vite build --mode static`` reads those files instead of calling FastAPI (``staticPath`` in web/src/api.ts must
name files the same way as ``static_path`` here). It stops unless the API reports the ``synthetic`` scope on both calls
that carry it: GRID data is licensed to each participant and must never be hosted.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, quote, unquote, urlencode, urlsplit

Get = Callable[[str], Any]   # path -> parsed JSON, or None when the API answers 4xx


class NotSynthetic(RuntimeError):
    pass


def static_path(path: str) -> str:
    """``/api/scope?side=attacker&map=X`` -> ``api/scope/X.attacker.json`` (values in key order)."""
    url = urlsplit(path)
    name = unquote(url.path).strip("/")   # a web server decodes the address before it looks for the file
    values = [re.sub(r"[^A-Za-z0-9_-]", "_", v) for _, v in sorted(parse_qsl(url.query))]
    return f"{name}/{'.'.join(values)}.json" if values else f"{name}.json"


def http_get(base: str) -> Get:
    def get(path: str) -> Any:
        try:
            with urllib.request.urlopen(base + path, timeout=60) as res:  # noqa: S310 - base is checked to be http(s)
                return json.load(res)
        except urllib.error.HTTPError as exc:
            if 400 <= exc.code < 500 and exc.code != 409:   # 409 = the plan does not match its store: a real fault
                return None
            raise

    return get


def collect(get: Get) -> dict[str, Any]:
    """Every answer the UI can request, keyed by its file name."""
    health, scopes = get("/api/health"), get("/api/scopes")
    for name, body in (("/api/health", health), ("/api/scopes", scopes)):
        if not body or body.get("scope") != "synthetic":
            raise NotSynthetic(f"{name} reports scope {(body or {}).get('scope')!r}; only the synthetic demo may be hosted")
    out: dict[str, Any] = {}

    def add(path: str, body: Any) -> None:
        if body is None:
            return
        name = static_path(path)
        if name in out:
            raise RuntimeError(f"two requests share the file {name}")
        out[name] = body

    add("/api/health", health)
    add("/api/scopes", scopes)
    for path in ("/api/demo/views", "/api/calibration"):
        add(path, get(path))
    for mp in sorted({s["map"] for s in scopes["scopes"]}):
        add(f"/api/map/{quote(mp, safe='')}", get(f"/api/map/{quote(mp, safe='')}"))

    questions = [{k: s[k] for k in ("ability", "phase", "map", "side")} for s in scopes["scopes"]]
    cards = [(q, get(f"/api/scope?{urlencode(q)}")) for q in questions]
    teams = sorted({o["key"] for _, card in cards if card for o in card["opponents"]})
    for q, card in cards:
        add(f"/api/scope?{urlencode(q)}", card)
        for team in teams:   # the app keeps the picked opponent when the map or side changes, so every pair is asked
            path = f"/api/scope?{urlencode({**q, 'team': team})}"
            add(path, get(path))

    for kind, keys in (("scout", ("ability", "phase", "map", "side")), ("habit", ("ability", "map", "side", "team"))):
        listing = get(f"/api/{kind}/scopes")
        add(f"/api/{kind}/scopes", listing)
        for s in (listing or {}).get("scopes", []):
            path = f"/api/{kind}/scope?{urlencode({k: s[k] for k in keys})}"
            add(path, get(path))
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--base", default="http://127.0.0.1:3107")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    if urlsplit(a.base).scheme not in ("http", "https"):
        ap.error("--base must be an http(s) address")
    try:
        files = collect(http_get(a.base.rstrip("/")))
    except NotSynthetic as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2
    for name, body in files.items():
        target = a.out / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(body, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
    size = sum((a.out / n).stat().st_size for n in files)
    print(f"[export] {len(files)} answers from the synthetic demo, {size / 1e6:.1f} MB -> {a.out}/api")
    return 0


if __name__ == "__main__":
    sys.exit(main())
