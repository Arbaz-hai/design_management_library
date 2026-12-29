"""Resolve public viewer links in bounded batches. Never store the images."""

import time
from functools import lru_cache
from threading import BoundedSemaphore, Lock
from urllib.parse import parse_qs, urlsplit

import requests
from fastapi import HTTPException
from fastapi.responses import JSONResponse

from .hosted_catalog import catalogue

BATCH = 100
HOST = "datasets-server.huggingface.co"
DATASET = "FatimaSaadNaik/indoor-scenes-dataset"
_cache = {}
_locks = [Lock() for _ in range(16)]
_slots = BoundedSemaphore(3)
_resume = 0.0


@lru_cache(maxsize=1)
def names():
    return {row: name for row, name, *_ in catalogue()}


def resolve(block):
    global _resume
    offset = block * BATCH
    if block < 0 or offset > max(names()):
        raise HTTPException(404, "Unknown research page.")
    with _locks[block % len(_locks)]:
        expiry, links = _cache.get(block, (0, {}))
        if expiry <= time.time():
            with _slots:
                now = time.time()
                if now < _resume:
                    raise HTTPException(
                        503,
                        "Source busy.",
                        headers={"Retry-After": str(int(_resume - now) + 1)},
                    )
                try:
                    response = requests.get(
                        f"https://{HOST}/rows",
                        params={
                            "dataset": DATASET,
                            "config": "default",
                            "split": "train",
                            "offset": offset,
                            "length": BATCH,
                        },
                        timeout=(3, 8),
                    )
                    if response.status_code == 429:
                        delay = response.headers.get("Retry-After", "")
                        delay = int(delay) if delay.isdigit() else 60
                        _resume = time.time() + delay
                        raise HTTPException(
                            503,
                            "Source rate limited.",
                            headers={"Retry-After": str(delay)},
                        )
                    response.raise_for_status()
                    links = {}
                    expiry = now + 1800
                    for item in response.json()["rows"]:
                        row = item["row_idx"]
                        data = item["row"]
                        if (
                            not offset <= row < offset + BATCH
                            or row not in names()
                            or names()[row] != data["file_name"]
                        ):
                            continue
                        src = data["image"]["src"]
                        url = urlsplit(src)
                        if url.scheme != "https" or url.hostname != HOST:
                            continue
                        expires = parse_qs(url.query).get("Expires")
                        if expires:
                            expiry = min(expiry, int(expires[0]) - 60)
                        links[row] = src
                    if not links or expiry <= now:
                        raise ValueError("No current viewer links.")
                    _cache[block] = (expiry, links)
                except (
                    requests.RequestException,
                    KeyError,
                    TypeError,
                    ValueError,
                ) as exc:
                    raise HTTPException(502, "Source previews unavailable.") from exc
        ttl = max(0, min(300, int(expiry - time.time())))
        return JSONResponse(links, headers={"Cache-Control": f"public, max-age={ttl}"})
