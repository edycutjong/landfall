"""Run the day-0 probes and write aggregates to the derived directory (outside the repo).

    uv run python -m scripts.day0.run --checks footprint,schema,damage,ingest

Prints a compact aggregate summary. Nothing here prints rows or coordinates.
"""

from __future__ import annotations

import argparse
import json
import sys
import time

from ingest.config import ConfigError, load_paths
from scripts.day0 import probes

CHECKS = {
    "footprint": lambda p, a: probes.probe_footprint(p),
    "schema": lambda p, a: probes.probe_schema(p, max_series=a.max_series),
    "damage": lambda p, a: probes.probe_damage(p, max_series=a.damage_series),
    "ingest": lambda p, a: probes.probe_ingest(p, max_series=a.ingest_series),
}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--checks", default=",".join(CHECKS))
    ap.add_argument("--max-series", type=int, default=None, help="cap for the schema probe (default: all)")
    ap.add_argument("--damage-series", type=int, default=8)
    ap.add_argument("--ingest-series", type=int, default=3)
    args = ap.parse_args(argv)
    try:
        paths = load_paths()
    except ConfigError as exc:
        print(f"config error: {exc}", file=sys.stderr)
        return 2
    results: dict[str, object] = {"ran_at": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
    for name in [c.strip() for c in args.checks.split(",") if c.strip()]:
        if name not in CHECKS:
            print(f"unknown check {name!r}; choose from {', '.join(CHECKS)}", file=sys.stderr)
            return 2
        t0 = time.perf_counter()
        results[name] = CHECKS[name](paths, args)
        print(f"[day0] {name}: done in {time.perf_counter() - t0:.1f}s")
    out = paths.derived_dir / "day0" / f"day0-{time.strftime('%Y%m%d-%H%M%S')}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(results, indent=2, sort_keys=True))
    print(json.dumps(results, indent=2, sort_keys=True))
    print(f"[day0] aggregates written to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
