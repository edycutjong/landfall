"""landfall API + UI: one process on PORT (3107) serving ``/api/*`` and the built UI in ``web/dist``.

Read-only. Run with ``make app`` (builds the UI, then starts uvicorn). Data never leaves this machine: the API binds to
127.0.0.1 and reads the derived store outside the repo.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from ingest.config import ConfigError

from . import engine
from .store import Store, StoreMissing

DIST = Path(__file__).resolve().parents[1] / "web" / "dist"

app = FastAPI(title="landfall", docs_url=None, redoc_url=None, openapi_url=None)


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
        raise HTTPException(status_code=503, detail={
            "error": "store_missing", "missing": str(exc),
            "fix": "set STL_DATA_DIR to your GRID starter clone, then run: make store && make setups"}) from exc


@app.get("/api/health")
def health() -> dict:
    try:
        s = _store()
    except (StoreMissing, ConfigError) as exc:
        return {"status": "store_missing", "missing": str(exc)}
    h = s.query("health")[0]
    return {"status": "ok", "store": "landfall.duckdb + setups.duckdb", "store_version": h["store_version"],
            "built_at": h["built_at"], "series_loaded": int(h["series_loaded"]), "names": _names().mode}


@app.get("/api/scopes")
def scopes() -> dict:
    return engine.scopes(_ready())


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
    if not card["plan_matches_store"]:
        raise HTTPException(status_code=409, detail="recomputed plan differs from the stored product table; rerun make setups")
    return JSONResponse(card)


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
