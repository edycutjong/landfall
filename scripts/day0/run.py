"""Run the day-0 probes and write aggregates to the derived directory (outside the repo).

    make day0                                   # all checks
    uv run python -m scripts.day0.run --checks schema,damage

Reads STL_DATA_DIR / LANDFALL_DERIVED_DIR from the environment or from ``.env`` in the repo root.
Each check is isolated: a failure is recorded as its error class only (never a message that could
carry data). Before anything is printed or written, every string in the result (keys and values)
is checked for id-like content (UUIDs, runs of 5+ digits); a check whose output fails is replaced by
an error marker instead of being shown.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from typing import Any

from ingest.config import ConfigError, load_paths
from scripts.day0 import probes

CHECKS = {  # order matters: ingest runs before damage so the OS page cache does not flatter its timing
    "footprint": lambda p, a: probes.probe_footprint(p),
    "ingest": lambda p, a: probes.probe_ingest(p, max_series=a.ingest_series),
    "schema": lambda p, a: probes.probe_schema(p, max_series=a.max_series),
    "damage": lambda p, a: probes.probe_damage(p, max_series=a.damage_series),
}
_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.I)
_LONG_DIGITS = re.compile(r"\d{5,}")


def id_like_strings(obj: Any) -> list[str]:
    """Return the id-like strings (keys or values) found anywhere in ``obj``. Numbers are fine."""
    hits: list[str] = []

    def walk(o: Any) -> None:
        if isinstance(o, dict):
            for k, v in o.items():
                walk(str(k))
                walk(v)
        elif isinstance(o, list | tuple):
            for v in o:
                walk(v)
        elif isinstance(o, str) and (_UUID.search(o) or _LONG_DIGITS.search(o)):
            hits.append(o)

    walk(obj)
    return hits


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--checks", default=",".join(CHECKS))
    ap.add_argument("--max-series", type=int, default=None, help="cap for the schema probe (default: all)")
    ap.add_argument("--damage-series", type=int, default=8)
    ap.add_argument("--ingest-series", type=int, default=3)
    args = ap.parse_args(argv)
    names = [c.strip() for c in args.checks.split(",") if c.strip()]
    unknown = [n for n in names if n not in CHECKS]
    if unknown:
        print(f"unknown check(s) {unknown}; choose from {', '.join(CHECKS)}", file=sys.stderr)
        return 2
    try:
        paths = load_paths()
    except ConfigError as exc:
        print(f"config error: {exc}", file=sys.stderr)
        return 2
    out = paths.derived_dir / "day0" / f"day0-{time.strftime('%Y%m%d-%H%M%S')}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    results: dict[str, Any] = {"ran_at": time.strftime("%Y-%m-%d %H:%M")}
    failed = False
    for name in names:
        t0 = time.perf_counter()
        try:
            res: Any = CHECKS[name](paths, args)
        except Exception as exc:  # noqa: BLE001 - record the class only; messages may carry data
            res = {"error": type(exc).__name__}
            failed = True
        if id_like_strings(res):
            res = {"error": "output validator blocked id-like strings", "count": len(id_like_strings(res))}
            failed = True
        res["seconds"] = round(time.perf_counter() - t0, 1)
        results[name] = res
        out.write_text(json.dumps(results, indent=2, sort_keys=True))  # after every check: a crash loses nothing
        print(f"[day0] {name}: {res.get('verdict', 'error' if 'error' in res else 'done')} in {res['seconds']}s")
    print(json.dumps(results, indent=2, sort_keys=True))
    print(f"[day0] aggregates written to $LANDFALL_DERIVED_DIR/day0/{out.name}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
