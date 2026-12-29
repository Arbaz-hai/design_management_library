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
        "image",
        "images",
        "photos",
    ]
)
ALIASES = {
    "Stairscase": "Staircase",
    "Movietheater": "Movie theater",
    "Hospitalroom": "Hospital room",
    "Computerroom": "Computer room",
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


# Normalize both source and query words. Never drop an entire nonempty query
# into browse mode. Keep a separate lookup for exact filenames.
SYNONYMS = {
    "chairs": "chair",
    "कुर्सी": "chair",
    "tables": "table",
    "टेबल": "table",
    "sofa": "couch",
    "sofas": "couch",
    "couches": "couch",
    "सोफा": "couch",
    "wooden": "wood",
    "houses": "house",
    "घर": "house",
    "home": "house",
    "kitchens": "kitchen",
    "किचन": "kitchen",
    "रसोई": "kitchen",
    "रसोईघर": "kitchen",
    "bedrooms": "bedroom",
    "बेडरूम": "bedroom",
    "शयनकक्ष": "bedroom",
    "बाथरूम": "bathroom",
    "bathrooms": "bathroom",
    "कमरा": "room",
    "ऑफिस": "office",
    "दफ्तर": "office",
    "offices": "office",
    "stairs": "staircase",
    "stairscase": "staircase",
    "सीढ़ी": "staircase",
    "लाइब्रेरी": "library",
    "गोदाम": "warehouse",
    "warehouses": "warehouse",
    "livingroom": "living room",
    "बैठक": "living room",
    "लिविंग": "living",
    "रूम": "room",
    "conference": "meeting",
    "rooms": "room",
}
TOKEN = re.compile(r"[\u0900-\u097f]+|[^\W_]+")
PHRASES = (
    (re.compile(r"\b(?:drawing|lounge) room\b"), "living room"),
    (re.compile(r"\bbed room\b"), "bedroom"),
    (re.compile(r"\bbath room\b"), "bathroom"),
)


def tokens(text):
    text = text.casefold()
    for pattern, replacement in PHRASES:
        text = pattern.sub(replacement, text)
    for word in TOKEN.findall(text):
        yield from SYNONYMS.get(word, word).split()


@lru_cache(maxsize=1)
def postings():
    words = defaultdict(list)
    names = defaultdict(list)
    for position, (_, name, category, _, text) in enumerate(catalogue()):
        names[name.casefold()].append(position)
        for word in set(tokens(text + " " + category)):
            words[word].append(position)
    return dict(words), dict(names)


def search(q, category, page, fmt, sort, explain):
    query = q[:500].strip().casefold()
    terms = list(dict.fromkeys(t for t in tokens(query) if t not in STOP))[:18]
    rows = catalogue()
    partial = False
    filename = False
    matches = []
    if fmt in ("", "Research"):
        if not query:
            matches = [(0, r) for r in rows if not category or category == r[2]]
        else:
            words, names = postings()
            filename = query in names
            scores = (
                Counter(names[query])
                if filename
                else Counter(pos for t in terms for pos in words.get(t, ()))
            )
            matches = [
                (score, rows[pos])
                for pos, score in scores.items()
                if not category or rows[pos][2] == category
            ]
            if matches and not filename:
                best = max(score for score, _ in matches)
                partial = best < len(terms)
                matches = [m for m in matches if m[0] == best]
                # Prefer an explicit room category over incidental caption hits.
                category_terms = {
                    c: set(tokens(ALIASES.get(c, c)))
                    for c in {r[2] for _, r in matches}
                }
                matches.sort(
                    key=lambda m: -len(category_terms[m[1][2]].intersection(terms))
                )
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
        {
            "items": items,
            "total": len(matches),
            "method": "File name"
            if filename
            else "Partial keyword matches"
            if partial
            else "Research keywords",
            "partial": partial,
        }
        if explain
        else items
    )
