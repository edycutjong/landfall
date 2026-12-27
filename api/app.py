"""landfall API + UI: one process on PORT (3107) serving ``/api/*`` and the built UI in ``web/dist``.

Read-only. Run with ``make app`` (builds the UI, then starts uvicorn). The API binds to 127.0.0.1 and reads the
derived store outside the repo; the hosted demo is a saved copy of its answers (scripts/export_static.py).
"""

from __future__ import annotations

import logging
import os
from functools import lru_cache
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from ingest.config import ConfigError, scope_name, self_team

from . import engine
from .store import Store, StoreMissing

DIST = Path(__file__).resolve().parents[1] / "web" / "dist"
# which make target writes each evidence file, so a 503 names the right fix
_MAKE_FOR = {"setups.json": "make setups", "calibration.json": "make calibrate", "ellipse.json": "make ellipse",
             "timing.json": "make preplant", "preplant.json": "make preplant"}

log = logging.getLogger("landfall.api")
# the exception text names local folders, so it goes to the terminal; an HTTP answer carries only these fixed strings
_MISSING = "a data file or a setting; the terminal running the server says which one"
_FIX = "set STL_DATA_DIR to your GRID starter clone, then run: make store && make setups"

app = FastAPI(title="landfall", docs_url=None, redoc_url=None, openapi_url=None)
# the UI bundle and the card JSON compress about 3:1; a judge on a slow laptop gets the first paint sooner
app.add_middleware(GZipMiddleware, minimum_size=1024)


@lru_cache(maxsize=1)
def _store() -> Store:
    return Store()


@lru_cache(maxsize=1)
def _names() -> engine.Names:
    return engine.Names(_store())


def _ready() -> Store:
    try:
        return _store()
    except (StoreMissing, ConfigError) as exc:
        log.warning("store not ready: %s", exc)
        raise HTTPException(status_code=503, detail={"error": "store_missing", "missing": _MISSING, "fix": _FIX}) from exc


@app.get("/api/health")
def health() -> dict:
    try:
        s = _store()
    except (StoreMissing, ConfigError) as exc:
        log.warning("store not ready: %s", exc)
        return {"status": "store_missing", "missing": _MISSING, "scope": scope_name(), "self_team": self_team()}
    h = s.query("health")[0]
    return {"status": "ok", "store": "landfall.duckdb + setups.duckdb", "store_version": h["store_version"],
            "built_at": h["built_at"], "series_loaded": int(h["series_loaded"]), "names": _names().mode,
            "scope": scope_name(), "self_team": self_team(), "cloud9_ids_resolved": len(s.cloud9_ids())}


@app.get("/api/scopes")
def scopes() -> dict:
    # the data scope rides on the one call the UI cannot load without, so the synthetic / demo label can never fail
    # separately from the numbers (a2a r04: /api/health failing used to drop the banner and show the GRID footer)
    return {**engine.scopes(_ready()), "scope": scope_name(), "self_team": self_team()}


@lru_cache(maxsize=32)
def _map(mp: str) -> dict:
    return engine.map_base(_store(), mp)


@app.get("/api/map/{mp}")
def map_base(mp: str) -> dict:
    _ready()
    try:
        return _map(mp)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail="unknown map") from exc


@lru_cache(maxsize=128)
def _card(ability: str, phase: str, mp: str, side: str, team: str | None) -> dict:
    return engine.scope_card(_store(), _names(), ability, phase, mp, side, team)


@app.get("/api/scope")
def scope(ability: str = Query(...), phase: str = Query(...), map: str = Query(...),  # noqa: A002 - API field name
          side: str = Query(...), team: str | None = Query(None)) -> JSONResponse:
    _ready()
    try:
        card = _card(ability, phase, map, side, team or None)
    except KeyError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        name = Path(str(exc.filename)).name
        fix = {"demo": "make demo", "synthetic": "make demo-synthetic"}.get(scope_name()) or _MAKE_FOR.get(name, "make setups")
        raise HTTPException(status_code=503, detail=f"evidence file missing: {name}; run {fix}") from exc
    if not card["plan_matches_store"]:
        raise HTTPException(status_code=409, detail="recomputed plan differs from the stored product table; rerun make setups")
    return JSONResponse(card)


@lru_cache(maxsize=1)
def _scout_scopes() -> dict:
    return engine.scout_scopes(_store(), _names())


@app.get("/api/scout/scopes")
def scout_scopes() -> dict:
    _ready()
    return _scout_scopes()


@lru_cache(maxsize=64)
def _scout(ability: str, phase: str, mp: str, side: str) -> dict:
    return engine.scout_card(_store(), _names(), ability, phase, mp, side)


@app.get("/api/scout/scope")
def scout_scope(ability: str = Query(...), phase: str = Query(...), map: str = Query(...),  # noqa: A002 - API field name
                side: str = Query(...)) -> JSONResponse:
    _ready()
    try:
        card = _scout(ability, phase, map, side)
    except KeyError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if not card["plan_matches_store"]:
        raise HTTPException(status_code=409, detail="recomputed plan differs from the stored product table; rerun make setups")
    return JSONResponse(card)


@lru_cache(maxsize=1)
def _habit_scopes() -> dict:
    return engine.habit_scopes(_store(), _names())


@app.get("/api/habit/scopes")
def habit_scopes() -> dict:
    _ready()
    return _habit_scopes()


@lru_cache(maxsize=64)
def _habit(ability: str, mp: str, side: str, team: str) -> dict:
    return engine.habit_card(_store(), _names(), ability, mp, side, team)


@app.get("/api/habit/scope")
def habit_scope(ability: str = Query(...), map: str = Query(...), side: str = Query(...),  # noqa: A002 - API field name
                team: str = Query(...)) -> JSONResponse:
    _ready()
    try:
        card = _habit(ability, map, side, team)
    except KeyError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if not card["plan_matches_store"]:
        raise HTTPException(status_code=409, detail="recomputed plan differs from the stored product table; rerun make setups")
    return JSONResponse(card)


@lru_cache(maxsize=1)
def _views() -> dict:
    return engine.demo_views(_store(), _names())


@app.get("/api/demo/views")
def demo_views() -> dict:
    _ready()
    return {"scope": scope_name(), **_views()}


@app.get("/api/calibration")
def calibration() -> dict:
    _ready()
    try:
        return engine.calibration_page()
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="no calibration evidence yet: run make calibrate") from exc


if DIST.is_dir():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{path:path}")
    def spa(path: str) -> FileResponse:
        target = (DIST / path).resolve()
        if path and target.is_file() and DIST in target.parents:
            return FileResponse(target)
        return FileResponse(DIST / "index.html")


def main() -> None:
    import uvicorn

    uvicorn.run("api.app:app", host="127.0.0.1", port=int(os.environ.get("PORT", "3107")), log_level="warning")


if __name__ == "__main__":
    main()
