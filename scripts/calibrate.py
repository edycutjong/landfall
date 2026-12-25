"""Calibrate the throw model on the derived store and write ``evidence/calibration.json`` (aggregates only).

    uv run python -m scripts.calibrate                 # full protocol (docs/CALIBRATION.md), a few minutes
    uv run python -m scripts.calibrate --quick         # 200 bootstrap resamples, no sensitivities (smoke run)

Fitted parameters go to the ``throw_params`` table of the derived store (outside the repo), never to the tree.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from ingest.config import ConfigError, load_paths
from ingest.store import store_path
from model import calibrate

OUT = Path(__file__).resolve().parent.parent / "evidence" / "calibration.json"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--quick", action="store_true", help="200 resamples, no sensitivities; does not write evidence/")
    a = ap.parse_args(argv)
    try:
        paths = load_paths()
    except ConfigError as exc:
        print(f"config error: {exc}", file=sys.stderr)
        return 2
    db = store_path(paths)
    if not db.exists():
        print("derived store missing: run `uv run python -m ingest.store` first", file=sys.stderr)
        return 2
    import duckdb

    con = duckdb.connect(str(db))
    res, private = calibrate.run(con, n_boot=200 if a.quick else 2000, sensitivities=not a.quick)
    res["ran_at"] = time.strftime("%Y-%m-%d %H:%M")
    res["mode"] = "quick" if a.quick else "full"
    con.execute("CREATE OR REPLACE TABLE throw_params (ability VARCHAR, run_mode VARCHAR, ran_at VARCHAR, payload JSON)")
    con.executemany("INSERT INTO throw_params VALUES (?, ?, ?, ?)",
                    [(p["ability"], res["mode"], res["ran_at"], json.dumps(p)) for p in private])
    con.close()
    text = json.dumps(res, indent=1, sort_keys=False)
    if a.quick:
        print(text)
    else:
        OUT.write_text(text + "\n", encoding="utf-8")
        print(f"wrote {OUT.relative_to(OUT.parent.parent)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
