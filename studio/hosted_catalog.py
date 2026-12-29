"""Read-only research metadata. Photos remain at the original source."""

import json
import re
from collections import Counter, defaultdict
from functools import lru_cache
from itertools import zip_longest
from pathlib import Path

STOP = frozenset(
    [
        "i",
        "me",
        "my",
        "we",
        "want",
        "need",
        "a",
        "an",
        "the",
        "is",
        "are",
        "there",
        "this",
        "that",
        "please",
        "show",
        "find",
        "with",
        "in",
        "of",
        "to",
        "and",
        "design",
        "house",
        "houses",
        "image",
        "images",
        "photos",
    ]
)
ALIASES = {
    "Livingroom": "Living room",
    "Grocerystore": "Grocery store",
    "Waitingroom": "Waiting room",
    "Trainstation": "Train station",
    "Laboratorywet": "Wet laboratory",
    "Kindergarden": "Kindergarten",
    "Prisoncell": "Prison cell",
    "Dentaloffice": "Dental office",
}


@lru_cache(maxsize=1)
def catalogue():
    groups = defaultdict(list)
    for row, name, category, words in json.loads(
        Path(__file__).with_name("research.json").read_bytes()
    ):
        text = f"{ALIASES.get(category, category)} {words} {name}".lower()
        groups[category].append((row, name, category, words, text))
    # Rotate categories so the first page represents more than one space.
    top = [
        "Livingroom",
        "Kitchen",
        "Bedroom",
        "Bookstore",
        "Restaurant",
        "Warehouse",
        "Meeting Room",
        "Corridor",
    ]
    order = sorted(groups, key=lambda c: top.index(c) if c in top else len(top))
    return tuple(
        item
        for batch in zip_longest(*(groups[c] for c in order))
        for item in batch
        if item
    )


@lru_cache(maxsize=1)
def summary():
    rows = catalogue()
    counts = Counter(r[2] for r in rows)
    return {
        "count": len(rows),
        "groups": [{"category": c, "n": n} for c, n in counts.most_common()],
        "formats": [{"format": "Research", "n": len(rows)}],
        "clusters": [],
        "vectors": 0,
        "dimensions": None,
        "semantic": False,
        "image": False,
    }


def search(q, category, page, fmt, sort, explain):
    terms = [
        t
        for t in dict.fromkeys(re.findall("[a-z0-9]+", q[:500].lower()))
        if t not in STOP
    ][:18]
    short = [
        re.compile(r"(?<![a-z0-9])" + t + r"(?![a-z0-9])") for t in terms if len(t) <= 3
    ]
    long = [t for t in terms if len(t) > 3]
    matches = []
    for record in catalogue():
        if (category and category != record[2]) or fmt not in ("", "Research"):
            continue
        text = record[4]
        score = (
            sum(t in text for t in long) + sum(bool(p.search(text)) for p in short)
            if terms
            else 0
        )
        if not terms or score:
            matches.append((score, record))
    if terms:
        exact = [m for m in matches if m[0] == len(terms)]
        matches = exact or sorted(matches, key=lambda m: -m[0])
    if sort == "name":
        matches.sort(key=lambda m: m[1][1].casefold())
    start = max(page, 0) * 18
    items = [
        {
            "row": row,
            "name": name,
            "category": c,
            "score": score,
            "id": f"photo-{row}",
            "format": "Research",
            "title": c,
            "description": words,
        }
        for score, (row, name, c, words, _) in matches[start : start + 18]
    ]
    return (
        {"items": items, "total": len(matches), "method": "Research keywords"}
        if explain
        else items
    )
