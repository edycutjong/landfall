"""make demo: the judge fast path. From your own GRID clone to the coach app on http://127.0.0.1:3107.

    STL_DATA_DIR=/path/to/your/grid-starter make demo

Stages (each timed, timings in ``$LANDFALL_DEMO_DIR/evidence/bench.json``):
  1. select   the demo subset rule of docs/DEMO.md (the day-0 check 3c re-scope rule), computed from your clone's
              ``val/series.csv`` + ``meta/*.csv``; only the candidate series are decompressed, in parallel
  2. store    the derived DuckDB store for exactly those series
  3. setups   held-out setups test + league and team plans (``scripts/setups.py``, parts verdict, league, product)
  4. timing   cast-time summary (``scripts/timing_summary.py``)
  5. calibrate the throw-model calibration on the subset (``scripts/calibrate.py``)
  6. ellipse  nested 68/90% error-ellipse coverage on the subset (``scripts/ellipse.py``)
  7. serve    the API + the prebuilt UI (``web/dist`` is committed: no Node needed), opened on canned view V1

Everything it writes goes to ``LANDFALL_DEMO_DIR`` (default ``~/Data/landfall-derived/demo``), outside the repo, so the
judge's clone stays clean and the committed full-scope evidence in ``evidence/`` is never touched. Prints aggregates
only (counts, seconds); never a team id, player id or coordinate.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import socket
import subprocess  # noqa: S404
import sys
import time
import urllib.request
from collections.abc import Iterator, Mapping
from concurrent.futures import ProcessPoolExecutor
from typing import Any

from ingest.config import REPO_ROOT, ConfigError, Paths, _resolve, load_paths, read_dotenv

DEFAULT_DEMO_DIR = "~/Data/landfall-derived/demo"
RESCOPE_MAX_SERIES = 96          # the same cap as the day-0 re-scope (scripts/day0/checks.py)
DEMO_GATES = ("viper_snake_bite", "sova_shock_bolt")   # day-0 check 2's qualifying candidates (evidence/day0.json)
BUDGET_S = 600


class LazyExtracts(Mapping):
    """``{series_row: Extract}`` that extracts on first access (cache in the demo dir) and can prefetch a batch in
    parallel. The subset rule only touches the series it might pick, so a clean clone decompresses ~60, not ~850."""

    def __init__(self, paths: Paths, rows: dict[int, dict[str, str]], workers: int) -> None:
        self.paths, self.rows, self.workers = paths, rows, workers
        self.cache: dict[int, Any] = {}

    def prefetch(self, ids: list[int]) -> None:
        todo = [i for i in ids if i not in self.cache]
        if not todo:
            return
        from scripts.day0.checks import _extract_job

        if self.workers > 1 and len(todo) > 1:
            with ProcessPoolExecutor(max_workers=self.workers) as pool:
                for i, ex in pool.map(_extract_job, [(self.paths, i, self.rows[i]) for i in todo]):
                    self.cache[i] = ex
        else:
            for i in todo:
                self.cache[i] = _extract_job((self.paths, i, self.rows[i]))[1]

    def __getitem__(self, i: int) -> Any:
        if i not in self.rows:
            raise KeyError(i)
        if i not in self.cache:
            self.prefetch([i])
        return self.cache[i]

    def __iter__(self) -> Iterator[int]:
        return iter(self.rows)

    def __len__(self) -> int:
        return len(self.rows)


def select(paths: Paths, workers: int) -> dict[str, Any]:
    from scripts.day0.checks import GATES, cloud9_gc_ids, demo_subset, load_games, series_rows

    rows = dict(series_rows(paths))
    games = load_games(paths)
    c9 = cloud9_gc_ids(paths)
    if not c9:
        raise SystemExit("meta/teams.csv has no 'Cloud9 GC' team: is STL_DATA_DIR the official GRID starter?")
    exs = LazyExtracts(paths, rows, workers)
    pick = demo_subset(exs, games, c9, rows, max_series=RESCOPE_MAX_SERIES, include_c9=True,
                       calib_gates=[GATES[k] for k in DEMO_GATES], prefetch=exs.prefetch)
    return {"rows": pick["rows"], "opponents": len(pick["opponents"]), "cloud9_gc_series": pick["c9_qualifying_series"],
            "series_with_supplement": len(rows), "series_decompressed": len(exs.cache)}


def _run(mod: list[str], env: dict[str, str]) -> None:
    r = subprocess.run([sys.executable, "-m", *mod], env=env, cwd=REPO_ROOT, check=False,  # noqa: S603
                       stdout=subprocess.DEVNULL)
    if r.returncode != 0:
        raise SystemExit(f"stage failed: python -m {' '.join(mod)} (exit {r.returncode})")


def _port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex(("127.0.0.1", port)) != 0


def _get(url: str) -> dict[str, Any] | None:
    try:
        with urllib.request.urlopen(url, timeout=2) as r:  # noqa: S310 - fixed local URL
            return json.loads(r.read())
    except (OSError, ValueError):
        return None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--workers", type=int, default=min(8, os.cpu_count() or 1))
    ap.add_argument("--exit-when-served", action="store_true", help="stop the server once V1 answers (timing runs)")
    ap.add_argument("--install-started", type=float, default=None, help="epoch seconds when `uv sync` began")
    a = ap.parse_args(argv)
    t0 = time.time()
    port = int(os.environ.get("PORT", "3107"))
    demo_dir = _resolve(os.environ.get("LANDFALL_DEMO_DIR") or DEFAULT_DEMO_DIR)
    env = {**read_dotenv(REPO_ROOT / ".env"), **os.environ,
           "LANDFALL_DERIVED_DIR": str(demo_dir), "LANDFALL_EVIDENCE_DIR": str(demo_dir / "evidence"),
           "LANDFALL_SCOPE": "demo", "PORT": str(port)}
    try:
        paths = load_paths(env={k: v for k, v in env.items() if k in ("STL_DATA_DIR", "LANDFALL_DERIVED_DIR")})
    except ConfigError as exc:
        print(f"config error: {exc}", file=sys.stderr)
        return 2
    if not _port_free(port):
        print(f"port {port} is busy: stop whatever is listening there (lsof -iTCP:{port} -sTCP:LISTEN) and rerun. "
              "landfall never falls back to another port.", file=sys.stderr)
        return 3
    (demo_dir / "evidence").mkdir(parents=True, exist_ok=True)
    cached = (demo_dir / "day0" / "extract").is_dir() and any((demo_dir / "day0" / "extract").iterdir())
    print("=" * 78)
    print(f" landfall · DEMO SCOPE · a rule-picked subset of your clone, not all {len(_series(paths))} series with a supplement")
    print(f" data: STL_DATA_DIR={paths.data_dir}")
    print(f" writes only to: {demo_dir} (outside the repo){'  [extract cache present: not a clean run]' if cached else ''}")
    print("=" * 78, flush=True)

    stages: dict[str, float] = {}

    def stage(name: str, t: float) -> None:
        stages[name] = round(time.time() - t, 1)
        print(f"[demo] {name:<9} {stages[name]:>6.1f} s   (total {time.time() - t0:5.0f} s)", flush=True)

    t = time.time()
    sel = select(paths, a.workers)
    stage("select", t)
    print(f"[demo]   subset: {len(sel['rows'])} series ({sel['cloud9_gc_series']} Cloud9 GC + {sel['opponents']} "
          f"opponents' Game Changers series); decompressed {sel['series_decompressed']} of "
          f"{sel['series_with_supplement']}", flush=True)

    t = time.time()
    from ingest.store import build

    built = build(paths, workers=a.workers, only=sel["rows"])
    stage("store", t)
    print(f"[demo]   store: {built['rows']['casts']:,} casts, {built['rows']['series']} series", flush=True)

    for name, mod in (("setups", ["scripts.setups", "--parts", "verdict,league,product"]),
                      ("timing", ["scripts.timing_summary"]), ("calibrate", ["scripts.calibrate"]),
                      ("ellipse", ["scripts.ellipse"])):
        t = time.time()
        _run(mod, env)
        stage(name, t)

    t = time.time()
    server = subprocess.Popen([sys.executable, "-m", "api.app"], env=env, cwd=REPO_ROOT)  # noqa: S603
    base = f"http://127.0.0.1:{port}"
    views = None
    try:
        while time.time() - t < 60:
            if server.poll() is not None:
                print("the API exited during start-up", file=sys.stderr)
                return 4
            views = _get(f"{base}/api/demo/views")
            if views and views.get("views"):
                v1 = views["views"][0]
                q = "&".join(f"{k}={v1[k]}" for k in ("ability", "phase", "map", "side", "team") if k in v1)
                if _get(f"{base}/api/scope?{q}"):
                    break
            time.sleep(0.25)
        else:
            print("the API did not answer within 60 s", file=sys.stderr)
            server.terminate()
            return 4
        stage("serve", t)
        total = round(time.time() - t0, 1)
        bench = {"scope": "demo", "served_seconds": total, "budget_seconds": BUDGET_S, "within_budget": total <= BUDGET_S,
                 "install_seconds": round(t0 - a.install_started, 1) if a.install_started else None,
                 "stages_seconds": stages, "workers": a.workers, "clean_run": not cached,
                 "subset": {k: (len(v) if k == "rows" else v) for k, v in sel.items()},
                 "store_rows": built["rows"], "views": [{k: x[k] for k in x if k not in ("team", "label")}
                                                         for x in views["views"]],
                 "machine": {"os": platform.system(), "arch": platform.machine(), "cpus": os.cpu_count(),
                             "python": platform.python_version()},
                 "ran_at": time.strftime("%Y-%m-%d %H:%M")}
        (demo_dir / "evidence" / "bench.json").write_text(json.dumps(bench, indent=1) + "\n")
        print("=" * 78)
        print(f" served in {total:.0f} s (budget {BUDGET_S} s) -> {base}/")
        print(" opens on V1 (an opponent's post-plant plan); V2 calibration and V3 Cloud9 GC self-scout"
              " are one click away")
        print(f" timings: {demo_dir / 'evidence' / 'bench.json'}")
        print("=" * 78, flush=True)
        if a.exit_when_served:
            return 0
        server.wait()
    except KeyboardInterrupt:
        pass
    finally:
        if server.poll() is None:
            server.terminate()
            server.wait(timeout=10)
    return 0


def _series(paths: Paths) -> list:
    from scripts.day0.checks import series_rows

    return series_rows(paths)


if __name__ == "__main__":
    sys.exit(main())
