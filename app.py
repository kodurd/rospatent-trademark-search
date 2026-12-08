"""
Local web server for the Rospatent trademark search.

    python app.py    ->    http://127.0.0.1:8731
"""

from __future__ import annotations

import asyncio
import hashlib
import os
import sys
import time

from fastapi import FastAPI, File, Form, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
import uvicorn

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from ros_patent_api import DEFAULT_SOURCES, SOURCES, RospatentError, search_image, search_text

STATIC_DIR = os.path.join(HERE, "static")

LIMITER = asyncio.Semaphore(3)

CACHE_TTL = 600.0
CACHE_MAX = 200
_cache: dict[str, tuple[float, dict]] = {}


def cache_get(key: str) -> dict | None:
    """Return a cached response if it is still fresh."""
    entry = _cache.get(key)
    if entry and time.monotonic() - entry[0] < CACHE_TTL:
        return entry[1]
    _cache.pop(key, None)
    return None


def cache_put(key: str, value: dict) -> None:
    if len(_cache) >= CACHE_MAX:
        _cache.clear()
    _cache[key] = (time.monotonic(), value)

app = FastAPI(title="Trademark search", version="1.0.0")
app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"]
)


def _fail(exc: Exception) -> JSONResponse:
    status = 400 if isinstance(exc, ValueError) else 502
    return JSONResponse({"error": str(exc)}, status_code=status)


@app.get("/api/health")
async def health() -> dict:
    return {"ok": True, "sources": SOURCES}


@app.get("/search/letter")
async def letter(
    q: str = Query(..., min_length=1, description="Brand name"),
    kind: str = Query("fuzzy", pattern="^(fuzzy|match)$"),
    page: int = Query(1, ge=1),
    size: int = Query(10, ge=1, le=50),
    sources: list[str] | None = Query(None),
):
    chosen = sources or DEFAULT_SOURCES
    key = "letter:%s:%s:%d:%d:%s" % (q.strip().lower(), kind, page, size, ",".join(sorted(chosen)))
    cached = cache_get(key)
    if cached is not None:
        return JSONResponse(cached)

    try:
        async with LIMITER:
            result = await search_text(
                q, kind=kind, sources=chosen, page=page, size=size
            )
        payload = result.to_dict()
        cache_put(key, payload)
        return JSONResponse(payload)
    except (RospatentError, ValueError) as exc:
        return _fail(exc)


@app.post("/search/image")
async def image(
    file: UploadFile = File(..., description="Logo image"),
    search_kind_id: str = Form("tmk_image"),
    page: int = Form(1),
    size: int = Form(10),
    data_sources: list[str] | None = Form(None),
):
    kind = "designs" if search_kind_id == "dgn_image" else "trademarks"
    chosen = data_sources or DEFAULT_SOURCES
    try:
        raw = await file.read()
    except Exception as exc:
        return _fail(ValueError(str(exc)))

    digest = hashlib.sha256(raw).hexdigest()
    key = "image:%s:%s:%d:%d:%s" % (digest, kind, page, size, ",".join(sorted(chosen)))
    cached = cache_get(key)
    if cached is not None:
        return JSONResponse(cached)

    try:
        async with LIMITER:
            result = await search_image(
                raw,
                filename=file.filename or "image.png",
                kind=kind,
                sources=chosen,
                page=page,
                size=size,
            )
        payload = result.to_dict()
        cache_put(key, payload)
        return JSONResponse(payload)
    except (RospatentError, ValueError) as exc:
        return _fail(exc)


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(os.path.join(STATIC_DIR, "index.html"))


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8731, log_level="warning")