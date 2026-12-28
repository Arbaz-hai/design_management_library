import os
import io
import re
from functools import lru_cache
from pathlib import Path

import numpy as np
from fastapi import APIRouter, FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from .catalog import PUBLIC, ROOT, connection, keywords
from .importer import LIMIT, import_file
from .vision import encode_text

UI = Path(__file__).resolve().parents[1] / "ui"
router = APIRouter(prefix="/library")


@router.get("/summary")
def summary():
    with connection() as db:
        groups = db.execute("SELECT category,count(*) AS n FROM assets GROUP BY category ORDER BY n DESC").fetchall()
        clusters = db.execute("SELECT c.id,c.label,count(*) AS n FROM clusters c JOIN memberships m "
                              "ON m.cluster=c.id GROUP BY c.id ORDER BY n DESC")
        return {"count": sum(g["n"] for g in groups), "groups": [dict(g) for g in groups],
                "clusters": [dict(c) for c in clusters]}


@router.get("/assets")
def assets(q: str = "", category: str = "", page: int = 0, cluster: int | None = None):
    with connection() as db:
        clauses = ["category=?"] if category else []
        args = (category,) if category else ()
        if cluster is not None:
            clauses.append("assets.id IN (SELECT asset FROM memberships WHERE cluster=?)")
            args = (*args, cluster)
        where = "WHERE " + " AND ".join(clauses) if clauses else ""
        if not q.strip():
            # Content hashes interleave the source categories in a deterministic gallery.
            rows = db.execute(f"SELECT {PUBLIC} FROM assets {where} ORDER BY id LIMIT 18 OFFSET ?",
                              (*args, max(page, 0) * 18))
            return [dict(row) for row in rows]

        if re.search(r"\b(house|houses|residential|home|homes)\b", q, re.I):
            rooms = ("Livingroom","Living room","Bedroom","Bathroom","Kitchen","Dining Room","Dining room",
                     "Nursery","Children Room","Closet","Pantry","Garage","Exterior","Floor plan")
            clauses.append("category IN (" + ",".join("?" for _ in rooms) + ")")
            args = (*args, *rooms)
        filters = "".join(" AND " + clause for clause in clauses)
        words = keywords(q)
        scores = {}
        if words:
            synonyms = {"carpet": ["rug"], "sofa": ["couch"], "television": ["tv"], "tv": ["television"]}
            terms = ["(" + " OR ".join(f'"{w}"' for w in [word, *synonyms.get(word, [])]) + ")" for word in words]
            for operator, weight in [(" OR ", 0.035), (" AND ", 0.36)]:
                match = operator.join(terms)
                rows = db.execute("SELECT assets.id,assets.description,rank FROM assets JOIN captions ON assets.id=captions.id "
                                  "WHERE captions MATCH ? " + filters +
                                  "ORDER BY rank LIMIT 180", (match, *args))
                for row in rows:
                    desc = row["description"].lower()
                    phrase = " ".join(words)
                    variants = [phrase, *(phrase.replace(w, s) for w in words for s in synonyms.get(w, []))]
                    bonus = 0.12 if len(words)>1 and any(v in desc for v in variants) else 0
                    scores[row["id"]] = weight + bonus + min(0.03, abs(row["rank"]) / 500)
        rows = db.execute("SELECT id,embedding FROM assets WHERE embedding IS NOT NULL " + filters, args).fetchall()
        if rows:
            vector = encode_text(q[:500])
            sims = np.frombuffer(b"".join(r["embedding"] for r in rows), dtype=np.float32).reshape(len(rows), -1) @ vector
            for row, sim in zip(rows, sims):
                if sim >= 0.19 or row["id"] in scores:
                    scores[row["id"]] = scores.get(row["id"], 0) + float(sim)
        result, seen = [], set()
        for uid in sorted(scores, key=scores.get, reverse=True):
            row = dict(db.execute(f"SELECT {PUBLIC},original FROM assets WHERE id=?", (uid,)).fetchone())
            key = (row.pop("original"), row["view"])
            if key not in seen:
                result.append(row)
                seen.add(key)
            if len(result) == 5:
                break
        return result


@router.get("/feature")
def feature():
    with connection() as db:
        row = db.execute(f"SELECT {PUBLIC} FROM assets WHERE category IN ('Livingroom','Living room') "
                         "AND width>=height*1.3 AND description LIKE '%window%' ORDER BY width DESC LIMIT 1").fetchone()
        return dict(row) if row else None


@router.get("/assets/{uid}/{action}")
def media(uid: str, action: str):
    if action not in ("preview", "download"):
        raise HTTPException(404)
    with connection() as db:
        row = db.execute("SELECT preview,original,name FROM assets WHERE id=?", (uid,)).fetchone()
    if not row or not row["preview" if action == "preview" else "original"]:
        raise HTTPException(404)
    if action == "preview":
        return FileResponse(ROOT / row["preview"], media_type="image/jpeg", headers={"Cache-Control":"private, max-age=86400"})
    return FileResponse(ROOT / row["original"], filename=Path(row["name"]).name, media_type="application/octet-stream")


@router.post("/upload")
async def upload(file: UploadFile = File(...)):
    raw = await file.read(LIMIT + 1)
    try:
        return await run_in_threadpool(import_file, file.filename or "upload", raw)
    except Exception as exc:
        raise HTTPException(422, str(exc) or "File could not be processed.") from exc


@lru_cache(maxsize=1)
def whisper():
    from faster_whisper import WhisperModel
    return WhisperModel(str(ROOT / "models/whisper"), device="cpu", compute_type="int8", cpu_threads=4)


@router.post("/voice")
def voice(file: UploadFile = File(...)):
    from faster_whisper.audio import decode_audio
    raw = file.file.read(8 * 1024 * 1024 + 1)
    if len(raw) > 8 * 1024 * 1024:
        raise HTTPException(413, "Recording exceeds 8 MB.")
    try:
        audio = decode_audio(io.BytesIO(raw))
        if len(audio) > 16000 * 65:
            raise ValueError("Record a command under one minute.")
        segments, _ = whisper().transcribe(audio, language="en", beam_size=1)
        return {"text": " ".join(s.text.strip() for s in segments).strip()}
    except Exception as exc:
        raise HTTPException(422, str(exc)) from exc


def install(app):
    app.include_router(router)
    app.mount("/studio-static", StaticFiles(directory=UI / "dist"), name="studio-static")


app = FastAPI(title="DML Architecture Library")
install(app)


@app.get("/")
def home():
    return FileResponse(UI / "studio.html")

if os.getenv("RENDER"):
    from .google_login import install_google_login
    from .hosted_catalog import seed
    seed()
    install_google_login(app)


    @app.get("/library/research")
    def research_index():
        return FileResponse(Path(__file__).with_name("research.json"),
                            headers={"Cache-Control": "public, max-age=86400"})
