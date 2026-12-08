"""
Client for the Rospatent trademark search (searchplatform.rospatent.gov.ru).

Uses the same Socket.IO v4 WebSocket channel as the site itself, so both
text and image search are available.

Frame sequence:

    connect  wss://.../socket.io/?EIO=4&transport=websocket
    recv     "0{...}"
    send     "40/search,"
    recv     "40/search,{...}"
    send     "42/search,["send_task", payload]"
    recv     "42/search,["send_results", {...}]"
    ping     recv "2"  ->  send "3"

The payload is an HTTP request the server performs on our behalf. The
``info`` field is mandatory: base64 of "<ip>;<id>-<last>-<first>-<email>-<org>".

    >>> from ros_patent_api import search_text
    >>> search_text_sync("daisy").total
"""

from __future__ import annotations

import asyncio
import base64
import json
import urllib.request
from dataclasses import dataclass
from typing import Any, Iterable, Sequence

WS_URL = "wss://searchplatform.rospatent.gov.ru/socket.io/?EIO=4&transport=websocket"

SOURCES: dict[str, str] = {
    "trademarks": "RU trademarks",
    "known_trademarks": "Well-known marks",
    "international_trademarks": "International marks",
}
DEFAULT_SOURCES: tuple[str, ...] = tuple(SOURCES)

TEXT_KINDS: dict[str, int] = {"fuzzy": 2, "match": 1}
IMAGE_KINDS: dict[str, str] = {"trademarks": "tmk_image", "designs": "dgn_image"}


class RospatentError(RuntimeError):
    """Network failure, timeout or an error message returned by the server."""


@dataclass(frozen=True)
class SearchResult:
    """Search response: counters and records."""

    total: int
    page: int
    pages: int
    per_page: int
    items: list[dict[str, Any]]

    @classmethod
    def from_payload(cls, payload: dict[str, Any]) -> "SearchResult":
        if "message" in payload:
            raise RospatentError(str(payload["message"]))
        return cls(
            total=int(payload.get("totalResult") or 0),
            page=int(payload.get("currentPage") or 0),
            pages=int(payload.get("totalPages") or 0),
            per_page=int(payload.get("resultsPerPage") or 0),
            items=list(payload.get("data") or []),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "totalResult": self.total,
            "currentPage": self.page,
            "totalPages": self.pages,
            "resultsPerPage": self.per_page,
            "data": self.items,
        }


_ip_cache: str | None = None


def client_info() -> str:
    """Return the base64 value for the ``info`` field."""
    global _ip_cache
    if _ip_cache is None:
        try:
            with urllib.request.urlopen(
                "https://api.ipify.org?format=json", timeout=10
            ) as response:
                _ip_cache = json.loads(response.read().decode("utf-8")).get("ip", "")
        except Exception:
            _ip_cache = ""
    raw = f"{_ip_cache};undefined-undefined-undefined-undefined-undefined"
    return base64.b64encode(raw.encode("utf-8")).decode("ascii")


def _text(raw: bytes) -> str:
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("cp1251", errors="replace")


def _envelope(query: dict[str, Any], page: int, size: int) -> dict[str, Any]:
    return {
        "method": "POST",
        "service_name": "esi-search",
        "service_path": "/api/v1/search",
        "params": {"page": int(page), "size": int(size)},
        "data": {
            "query": query,
            "filter": {},
            "info": client_info(),
            "oisType": "trademarks",
        },
    }


def text_query(
    text: str,
    kind: str = "fuzzy",
    sources: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Build a text search query. ``kind`` is ``fuzzy`` or ``match``."""
    if kind not in TEXT_KINDS:
        raise ValueError(f"kind must be one of {list(TEXT_KINDS)}, got {kind!r}")
    if not text or not text.strip():
        raise ValueError("Empty search query")

    exact = kind == "match"
    return {
        "data": {
            "search_query": text.strip(),
            "parameters": {
                "algorithm_id": 1,
                "search_kind_id": "match" if exact else "fuzzy",
                "join_words": not exact,
                "use_edge_ngram": False,
                "use_reversed_edge_ngram": False,
                "split": False,
                "algorithm_val": TEXT_KINDS[kind],
                "data_sources": list(sources or DEFAULT_SOURCES),
                "similar_letter": False,
                "morphological": False,
                "stopwords": True,
                "translate": False,
                "transliteration": False,
                "languages": [],
            },
        },
        "type": "search_letter",
    }


def image_query(
    image: bytes,
    filename: str = "image.png",
    kind: str = "trademarks",
    sources: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Build an image search query. ``kind`` is ``trademarks`` or ``designs``."""
    if kind not in IMAGE_KINDS:
        raise ValueError(f"kind must be one of {list(IMAGE_KINDS)}, got {kind!r}")
    if not image:
        raise ValueError("Empty image")

    return {
        "data": {
            "search_kind_id": IMAGE_KINDS[kind],
            "data_sources": list(sources or DEFAULT_SOURCES),
            "images": [
                {
                    "file": base64.b64encode(image).decode("ascii"),
                    "file_name": filename,
                    "bbox": [],
                }
            ],
            "primary": 0,
        },
        "type": "search_image",
    }


async def _roundtrip(
    payload: dict[str, Any], timeout: float
) -> dict[str, Any]:
    import websockets

    async with websockets.connect(
        WS_URL,
        max_size=200_000_000,
        open_timeout=25,
        ping_interval=None,
    ) as ws:
        await ws.recv(decode=False)
        await ws.send("40/search,")
        await ws.recv(decode=False)
        await ws.send(
            "42/search," + json.dumps(["send_task", payload], ensure_ascii=False)
        )

        while True:
            frame = await asyncio.wait_for(ws.recv(decode=False), timeout)

            if frame == b"2":
                await ws.send("3")
                continue
            if not frame.startswith(b"42/search,"):
                continue

            event, data = json.loads(_text(frame[len(b"42/search,"):]))
            if event == "send_results":
                return data


async def _send(
    payload: dict[str, Any], timeout: float = 90.0, attempts: int = 2
) -> dict[str, Any]:
    """Send a task and wait for the ``send_results`` event."""
    from websockets.exceptions import WebSocketException

    error: Exception | None = None
    for attempt in range(1, attempts + 1):
        try:
            return await _roundtrip(payload, timeout)
        except asyncio.TimeoutError as exc:
            raise RospatentError("Server did not respond in time") from exc
        except (WebSocketException, OSError) as exc:
            error = exc
            if attempt < attempts:
                await asyncio.sleep(0.5 * attempt)
                continue

    raise RospatentError(f"Connection error: {error}") from error


async def search(
    query: dict[str, Any],
    page: int = 1,
    size: int = 10,
    timeout: float = 90.0,
) -> SearchResult:
    """Run an arbitrary query built by :func:`text_query` or :func:`image_query`."""
    payload = _envelope(query, page=page, size=size)
    return SearchResult.from_payload(await _send(payload, timeout=timeout))


async def search_text(
    text: str,
    kind: str = "fuzzy",
    sources: Iterable[str] | None = None,
    page: int = 1,
    size: int = 10,
) -> SearchResult:
    """Search marks by brand name."""
    return await search(
        text_query(text, kind=kind, sources=list(sources) if sources else None),
        page=page,
        size=size,
    )


async def search_image(
    image: bytes,
    filename: str = "image.png",
    kind: str = "trademarks",
    sources: Iterable[str] | None = None,
    page: int = 1,
    size: int = 10,
) -> SearchResult:
    """Search visually similar marks by image."""
    return await search(
        image_query(
            image,
            filename=filename,
            kind=kind,
            sources=list(sources) if sources else None,
        ),
        page=page,
        size=size,
    )


def search_text_sync(text: str, **kwargs: Any) -> SearchResult:
    """Blocking wrapper for :func:`search_text`."""
    return asyncio.run(search_text(text, **kwargs))


def search_image_sync(image: bytes, **kwargs: Any) -> SearchResult:
    """Blocking wrapper for :func:`search_image`."""
    return asyncio.run(search_image(image, **kwargs))