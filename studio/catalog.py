"""Persistent local catalogue. Asset IDs identify a source and a view within it."""
import hashlib
import io
import os
import re
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from PIL import ImageOps

ROOT = Path(os.environ.get("DML_LIBRARY", Path(__file__).resolve().parents[1] / "library_data")).resolve()
ROOT.mkdir(parents=True, exist_ok=True)
DB = ROOT / "catalog.sqlite"
PUBLIC = "id,name,view,title,category,description,origin,format,width,height,bytes"


@contextmanager
def connection():
    db = sqlite3.connect(DB, timeout=60)
    db.row_factory = sqlite3.Row
    try:
        with db:
            yield db
    finally:
        db.close()


def initialize():
    with connection() as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.executescript("""
            CREATE TABLE IF NOT EXISTS assets(
                id TEXT PRIMARY KEY, name TEXT, view TEXT, title TEXT, category TEXT,
                description TEXT, origin TEXT, format TEXT, width INTEGER, height INTEGER,
                bytes INTEGER, original TEXT, preview TEXT, embedding BLOB);
            CREATE INDEX IF NOT EXISTS by_category ON assets(category);
            CREATE TABLE IF NOT EXISTS clusters(id INTEGER PRIMARY KEY,label TEXT,center BLOB);
            CREATE TABLE IF NOT EXISTS memberships(asset TEXT PRIMARY KEY,cluster INTEGER);
            CREATE INDEX IF NOT EXISTS by_cluster ON memberships(cluster);
            CREATE VIRTUAL TABLE IF NOT EXISTS captions USING fts5(id UNINDEXED, title,
                description, name, tokenize='porter unicode61');
            CREATE TRIGGER IF NOT EXISTS index_insert AFTER INSERT ON assets BEGIN
                INSERT INTO captions VALUES(new.id,new.title,new.description,new.name);
            END;
        """)


def save_blob(data, folder, suffix):
    digest = hashlib.sha256(data).hexdigest()
    path = ROOT / folder / digest[:2] / (digest + suffix)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        from tempfile import NamedTemporaryFile
        with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
            tmp.write(data)
        os.replace(tmp.name, path)
    return path


def add(db, *, original, name, view, title, category, description, origin, fmt,
        image=None, embedding=None, created=None):
    uid = hashlib.sha256(f"{original.name}|{name}|{view}".encode()).hexdigest()
    width = height = 0
    preview = ""
    if image is not None:
        image = ImageOps.exif_transpose(image).convert("RGB")
        width, height = image.size
        image.thumbnail((900, 900))
        buf = io.BytesIO()
        image.save(buf, "JPEG", quality=83)
        preview = str(save_blob(buf.getvalue(), "previews", ".jpg").relative_to(ROOT))
    inserted = db.execute("INSERT OR IGNORE INTO assets VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
               (uid, name, view, title, category, description, origin, fmt, width, height,
                original.stat().st_size, str(original.relative_to(ROOT)), preview, embedding))
    if created is not None and inserted.rowcount:
        created.append(uid)
    if embedding is not None:
        import numpy as np
        centers = db.execute("SELECT id, center FROM clusters").fetchall()
        if centers:
            vector = np.frombuffer(embedding, np.float32)
            nearest = max(centers, key=lambda c: float(np.frombuffer(c["center"], np.float32) @ vector))
            db.execute("INSERT OR REPLACE INTO memberships VALUES (?,?)", (uid, nearest["id"]))
    return uid


def keywords(query):
    stop = {"i", "me", "my", "we", "want", "need", "a", "an", "the", "is", "are", "there", "this", "that", "please", "show", "find", "with", "in", "of", "to", "and", "design", "house", "houses", "room", "image", "images", "photos"}
    return list(dict.fromkeys(w for w in re.findall(r"[\w]+", query.lower()) if w not in stop))[:18]


initialize()
