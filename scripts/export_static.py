"""Freeze the running app into plain files, so the coach app can be hosted without a server.

    uv run python -m scripts.export_static --scope synthetic --out site   # make demo-synthetic running
    uv run python -m scripts.export_static --scope full --out <outside the repo>   # make app running on the full store

It asks the running API every question the app can ask and saves each answer as JSON under ``<out>/api``; the app built
with ``vite build --mode static`` reads those files instead of calling FastAPI (``staticPath`` in web/src/api.ts must
name files the same way as ``static_path`` here).

``--scope`` must match what the API reports on both calls that carry it, so invented and real numbers cannot be mixed up.
The ``full`` answers are results derived from GRID data: spots, counts, held-out rates and the plotted cast marks. They
hold no GRID file and no player, series or game id; opponents are "Opponent A, B, ...", team keys are replaced, and cast
marks are rounded to 10 cm. They are published on the results site only and never committed: one mark per cast is closer to
an extract than to an aggregate, so ``full`` refuses to write inside this repo.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import urllib.error
import urllib.request
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, quote, unquote, urlencode, urlsplit

Get = Callable[[str], Any]   # path -> parsed JSON, or None when the API answers 4xx
SCOPES = ("synthetic", "full")
MARK_CM = 10
# numeric ids (6+ digits), UUIDs and home folders: none may appear in a public answer
ID_LIKE = re.compile(r"^\d{6,}$|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}|/Users/|/home/", re.IGNORECASE)


class Refused(RuntimeError):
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
            with urllib.request.urlopen(base + path, timeout=300) as res:  # noqa: S310 - base is checked to be http(s)
                return json.load(res)
        except urllib.error.HTTPError as exc:
            if 400 <= exc.code < 500 and exc.code != 409:   # 409 = the plan does not match its store: a real fault
                return None
            raise

    return get


def overlay(card: dict[str, Any], team_card: dict[str, Any]) -> dict[str, Any]:
    """What picking an opponent changes on a league card: the opponent's counts and which marks are theirs."""
    same = {k: v for k, v in card.items() if k not in ("focus", "casts")}
    if same != {k: v for k, v in team_card.items() if k not in ("focus", "casts")} or any(
            card["casts"][k] != team_card["casts"][k] for k in card["casts"] if k != "team"):
        raise RuntimeError("an opponent card differs from its league card in more than the opponent")
    return {"focus": team_card["focus"], "casts": [i for i, t in enumerate(team_card["casts"]["team"]) if t]}


def public(files: dict[str, Any]) -> dict[str, Any]:
    """Real-data answers made fit to publish: team keys replaced everywhere, marks rounded, anything id-like refused."""
    if files["api/health.json"].get("names") != "anon":
        raise Refused("the API shows real team names; restart it with LANDFALL_NAMES=anon")
    text = json.dumps(files)
    keys: dict[str, str] = {}

    def find(o: Any) -> None:
        if isinstance(o, dict):
            if isinstance(o.get("label"), str):
                for k in ("key", "team"):
                    if isinstance(o.get(k), str):
                        keys[o[k]] = re.sub(r"[^a-z0-9]+", "-", o["label"].lower())
            for v in o.values():
                find(v)
        elif isinstance(o, list):
            for v in o:
                find(v)

    find(files)
    if len(set(keys.values())) != len(keys):
        raise Refused("two teams share one label")
    for old, new in keys.items():
        text = text.replace(old, new)
    out = json.loads(text)

    def check(o: Any, where: str) -> None:
        if isinstance(o, dict):
            for k, v in o.items():
                check(k, where)
                check(v, where)
        elif isinstance(o, list):
            for v in o:
                check(v, where)
        elif isinstance(o, str) and ID_LIKE.search(o):
            raise Refused(f"id-like text in {where}")

    for name, body in out.items():
        check(body, name)
        if isinstance(body, dict) and isinstance(body.get("casts"), dict):
            for axis in ("x", "y"):
                body["casts"][axis] = [round(v / MARK_CM) * MARK_CM for v in body["casts"][axis]]
    return out


def collect(get: Get, scope: str = "synthetic", workers: int = 1) -> dict[str, Any]:
    """Every answer the UI can request, keyed by its file name."""
    health, scopes = get("/api/health"), get("/api/scopes")
    for name, body in (("/api/health", health), ("/api/scopes", scopes)):
        if scope not in SCOPES or not body or body.get("scope") != scope:
            raise Refused(f"{name} reports scope {(body or {}).get('scope')!r}, not {scope!r}")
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
    views = get("/api/demo/views")
    add("/api/demo/views", views)
    add("/api/calibration", get("/api/calibration"))
    for mp in sorted({s["map"] for s in scopes["scopes"]}):
        add(f"/api/map/{quote(mp, safe='')}", get(f"/api/map/{quote(mp, safe='')}"))

    four = ("ability", "phase", "map", "side")

    def card_of(s: dict[str, Any]) -> tuple[str, Any]:
        q = {k: s[k] for k in four}
        path = f"/api/scope?{urlencode(q)}"
        card = get(path)
        if card is None:
            return path, None
        # the app clears the opponent when the scope changes, so only this scope's list (and the canned view) is asked
        teams = [o["key"] for o in card["opponents"]]
        teams += [v["team"] for v in (views or {}).get("views", []) if v.get("team") not in (None, *teams)
                  and all(v.get(k) == q[k] for k in four)]
        asked = {t: get(f"/api/scope?{urlencode({**q, 'team': t})}") for t in teams}
        return path, {**card, "by_team": {t: overlay(card, c) for t, c in asked.items() if c}}

    with ThreadPoolExecutor(max_workers=workers) as pool:
        for path, card in pool.map(card_of, scopes["scopes"]):
            add(path, card)
        for kind, keys in (("scout", four), ("habit", ("ability", "map", "side", "team"))):
            listing = get(f"/api/{kind}/scopes")
            add(f"/api/{kind}/scopes", listing)
            paths = [f"/api/{kind}/scope?{urlencode({k: s[k] for k in keys})}" for s in (listing or {}).get("scopes", [])]
            for path, body in zip(paths, pool.map(get, paths), strict=True):
                add(path, body)
    if scope == "full":
        out = public(out)
        named: dict[str, Any] = {}   # habit files carry the team key in their name: name them by the replaced key
        for name, body in out.items():
            if name.startswith("api/habit/scope/"):
                s = body["scope"]
                q = {"ability": s["ability"], "map": s["map"], "side": s["side"], "team": body["habit"]["team"]["key"]}
                name = static_path(f"/api/habit/scope?{urlencode(q)}")
            named[name] = body
        if len(named) != len(out):
            raise RuntimeError("two habit cards share a file name")
        out = named
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--base", default="http://127.0.0.1:3107")
    ap.add_argument("--scope", choices=SCOPES, default="synthetic")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    if a.scope == "full" and a.out.resolve().is_relative_to(Path(__file__).resolve().parents[1]):
        ap.error("the full answers must be written outside this repo")
    if urlsplit(a.base).scheme not in ("http", "https"):
        ap.error("--base must be an http(s) address")
    try:
        files = collect(http_get(a.base.rstrip("/")), a.scope, a.workers)
    except Refused as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2
    shutil.rmtree(a.out / "api", ignore_errors=True)   # an answer that no longer exists must not stay behind
    for name, body in files.items():
        target = a.out / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(body, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
    size = sum((a.out / n).stat().st_size for n in files)
    print(f"[export] {len(files)} answers from the {a.scope} scope, {size / 1e6:.1f} MB -> {a.out}/api")
    return 0


if __name__ == "__main__":
    sys.exit(main())
