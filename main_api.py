import os
import io
import base64
import uuid
from fastapi import FastAPI, UploadFile, File, Form, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from PIL import Image

from pipeline.threshold_gate import check_query_pil
from pipeline.quality_enhancer import fix_exif_rotation, upscale_if_small
from agent.router_agent import route_query, merge_hybrid_results, get_confidence_label

min_image_match_score = 0.01
min_hybrid_agreement_score = 0.12

app = FastAPI(title="Architecture Design Search API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"]
)

parser = None
vector_store = None
bm25_store = None
startup_error = ""


@app.on_event("startup")
def startup_event():
    load_systems()


def load_systems():
    global parser, vector_store, bm25_store, startup_error
    if parser is not None and vector_ready() and bm25_store is not None:
        return
    try:
        from pipeline.image_parser import ImageParser
        from storage.vector_store import VectorStore
        from storage.bm25_store import BM25Store

        print("loading models and databases")
        parser = ImageParser()
        vector_store = VectorStore()
        bm25_store = BM25Store()
        if vector_ready():
            startup_error = ""
            print("all systems ready")
        else:
            startup_error = "vector database is locked or unavailable"
            print("startup ERROR:", startup_error)
    except Exception as boot_err:
        startup_error = str(boot_err)
        print("startup ERROR:", boot_err)
        parser = None
        vector_store = None
        bm25_store = None


def vector_ready():
    return vector_store is not None and getattr(vector_store, "client", None) is not None


def systems_ok():
    return (
        parser is not None
        and getattr(parser, "clip_model", None) is not None
        and vector_ready()
        and bm25_store is not None
    )


thumb_cache = {}
ingest_jobs = {}


def generate_thumbnail(img_path):
    if not img_path or not os.path.exists(img_path):
        return ""
    if img_path in thumb_cache:
        return thumb_cache[img_path]
    try:
        thumb = Image.open(img_path).convert("RGB")
        thumb.thumbnail((200, 200))
        buffer = io.BytesIO()
        thumb.save(buffer, format="JPEG", quality=75, optimize=True)
        encoded = base64.b64encode(buffer.getvalue()).decode()
        thumb_cache[img_path] = encoded
        return encoded
    except Exception:
        return ""


def safe_clamp(v):
    try:
        return round(min(1.0, max(0.0, float(v))), 4)
    except Exception:
        return 0.0


def normalize_scores(results, score_field="combined_score"):
    if not results:
        return results
    scores = [safe_clamp(r.get(score_field, 0)) for r in results]
    max_s = max(scores) if scores else 1.0
    min_s = min(scores) if scores else 0.0
    rng = max_s - min_s if max_s != min_s else 1e-9
    for r, s in zip(results, scores):
        r[score_field] = round((s - min_s) / rng, 4)
    return results


def attach_thumbnails_and_confidence(results):
    for item in results:
        if not item.get("thumbnail"):
            item["thumbnail"] = generate_thumbnail(item.get("file_path", ""))
        item["combined_score"] = safe_clamp(item.get("combined_score", 0))
        item["confidence_label"] = get_confidence_label(item["combined_score"])
    return results


def payload_to_inventory_item(payload):
    item = {
        "unique_id": payload.get("unique_id"),
        "file_name": payload.get("file_name"),
        "original_file": payload.get("original_file"),
        "file_path": payload.get("file_path"),
        "category": payload.get("category"),
        "description": payload.get("description", ""),
        "source": payload.get("source", "indexed"),
        "thumbnail": generate_thumbnail(payload.get("file_path", "")),
        "combined_score": 1.0,
        "confidence_label": "Indexed",
    }
    return item


def dynamic_hybrid_weights(query_text):
    word_count = len(query_text.strip().split()) if query_text else 0
    if word_count > 5:
        return 0.6, 0.4
    elif word_count <= 3:
        return 0.3, 0.7
    return 0.5, 0.5


@app.get("/")
def serve_ui():
    from studio.api import home
    return home()


from studio.api import install as install_studio
install_studio(app)


@app.get("/classic")
def serve_classic_ui():
    return FileResponse("ui/index.html")


@app.get("/status")
def status():
    try:
        ready = systems_ok()
        return {
            "status": "running" if ready else "degraded",
            "detail": "" if ready else (startup_error or "vector database is not ready"),
            "clip_ready": parser is not None and getattr(parser, "clip_model", None) is not None,
            "dino_ready": parser is not None and getattr(parser, "dino_model", None) is not None,
            "vector_ready": vector_ready(),
            "vector_indexed": vector_store.total_count() if vector_ready() else 0,
            "bm25_indexed": bm25_store.total_count() if bm25_store else 0
        }
    except Exception as exc:
        return JSONResponse(status_code=500, content={"status": "error", "detail": str(exc)})


@app.get("/diagnostics")
def diagnostics():
    return {
        "status": "running" if systems_ok() else "degraded",
        "clip": {
            "loaded": parser is not None and getattr(parser, "clip_model", None) is not None,
            "vector_size": 768,
        },
        "dino": {
            "loaded": parser is not None and getattr(parser, "dino_model", None) is not None,
            "vector_size": 384,
        },
        "vector_db": {
            "ready": vector_ready(),
            "count": vector_store.total_count() if vector_ready() else 0,
        },
        "bm25": {
            "ready": bm25_store is not None,
            "count": bm25_store.total_count() if bm25_store else 0,
        },
        "hierarchy": "CLIP semantic recall + DINO structural rerank for image search",
    }


@app.get("/inventory")
def inventory(limit: int = 500):
    if not vector_ready():
        return JSONResponse(status_code=503, content={"error": "vector database is not ready", "detail": startup_error})

    points = vector_store.list_all(limit=limit)
    items = [payload_to_inventory_item(point.payload or {}) for point in points]
    items = [item for item in items if item.get("unique_id")]
    items.sort(key=lambda item: (item.get("original_file") or item.get("file_name") or "").lower())
    return {"count": len(items), "results": items}


@app.post("/inventory/{unique_id}")
def update_inventory_item(
    unique_id: str,
    original_file: str = Form(default=""),
    category: str = Form(default=""),
    description: str = Form(default=""),
):
    if not systems_ok():
        return JSONResponse(status_code=503, content={"error": "system not ready", "detail": startup_error})

    existing = bm25_store.search_by_unique_id(unique_id)
    if not existing:
        return JSONResponse(status_code=404, content={"error": "inventory item not found"})

    updated = dict(existing)
    updated["original_file"] = original_file.strip() or existing.get("original_file") or existing.get("file_name")
    updated["category"] = category.strip() or existing.get("category") or "unknown"
    updated["description"] = description.strip()

    vector_ok = vector_store.update_metadata(unique_id, {
        "original_file": updated["original_file"],
        "category": updated["category"],
        "description": updated["description"],
    })
    bm25_ok = bm25_store.update_document(
        unique_id=unique_id,
        original_file=updated["original_file"],
        category=updated["category"],
        description=updated["description"],
    )
    if not vector_ok or not bm25_ok:
        return JSONResponse(status_code=500, content={"error": "inventory update failed"})

    return {"status": "updated", "item": payload_to_inventory_item(updated)}


@app.delete("/inventory/{unique_id}")
def delete_inventory_item(unique_id: str):
    if not systems_ok():
        return JSONResponse(status_code=503, content={"error": "system not ready", "detail": startup_error})

    vector_store.delete_by_unique_id(unique_id)
    bm25_deleted = bm25_store.delete_by_unique_id(unique_id)
    thumb_cache.clear()
    if not bm25_deleted:
        return JSONResponse(status_code=404, content={"error": "inventory item not found"})
    return {
        "status": "deleted",
        "unique_id": unique_id,
        "vector_db_total": vector_store.total_count(),
        "bm25_db_total": bm25_store.total_count(),
    }


@app.post("/ingest/folder")
def ingest_folder(background_tasks: BackgroundTasks, folder_path: str = Form(...)):
    folder_path = folder_path.strip().strip('"')
    if not folder_path:
        return JSONResponse(status_code=400, content={"error": "folder path is required"})
    if not os.path.exists(folder_path):
        return JSONResponse(status_code=400, content={"error": "path does not exist", "folder_path": folder_path})

    job_id = str(uuid.uuid4())
    ingest_jobs[job_id] = {
        "status": "running",
        "folder": folder_path,
        "message": "Ingestion started"
    }
    background_tasks.add_task(run_ingest_job, job_id, folder_path)
    return {"status": "started", "job_id": job_id, "folder": folder_path}


@app.get("/ingest/status/{job_id}")
def ingest_status(job_id: str):
    job = ingest_jobs.get(job_id)
    if not job:
        return JSONResponse(status_code=404, content={"error": "job not found"})
    return job


def run_ingest_job(job_id, folder_path):
    global parser, vector_store, bm25_store
    try:
        from ingest import ingest

        if not systems_ok():
            raise RuntimeError(startup_error or "system not ready")

        stats = ingest(
            folder_path,
            parser=parser,
            vector_store=vector_store,
            bm25_store=bm25_store,
        )
        ingest_jobs[job_id] = {"status": "completed", **stats}
    except Exception as exc:
        print("ingest/folder error:", exc)
        ingest_jobs[job_id] = {
            "status": "failed",
            "folder": folder_path,
            "error": "ingestion failed",
            "detail": str(exc)
        }


def clean_file_name(file_name):
    base = os.path.basename(file_name or "uploaded_image.jpg")
    cleaned = "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in base)
    return cleaned or "uploaded_image.jpg"


@app.post("/ingest/image")
async def ingest_image(file: UploadFile = File(...)):
    if not systems_ok():
        return JSONResponse(status_code=503, content={"error": "system not ready", "detail": startup_error or "vector database is not ready"})

    try:
        contents = await file.read()
        try:
            pil_image = Image.open(io.BytesIO(contents)).convert("RGB")
        except Exception as exc:
            return JSONResponse(status_code=400, content={"error": "cannot open image", "detail": str(exc)})

        passed, reason, _ = check_query_pil(pil_image)
        if not passed and reason in ["image too small", "blank image", "corrupted file"]:
            return JSONResponse(status_code=400, content={"error": "image quality check failed", "detail": reason})

        file_name = clean_file_name(file.filename)
        name, ext = os.path.splitext(file_name)
        if not ext:
            ext = ".jpg"
            file_name = name + ext

        indexed_name = file_name
        if vector_store.file_already_indexed(indexed_name):
            indexed_name = f"{name}_{uuid.uuid4().hex[:8]}{ext}"

        pil_image = fix_exif_rotation(pil_image)
        pil_image = upscale_if_small(pil_image)

        semantic_vector, structural_vector, vector_status = parser.get_vector_from_pil(pil_image, indexed_name)
        if semantic_vector is None:
            return JSONResponse(status_code=500, content={"error": "vectorisation failed", "detail": vector_status})

        description = parser.get_image_description(pil_image)
        category = name.split("_")[0] if "_" in name else "uploaded"
        metadata = {
            "file_name": indexed_name,
            "original_file": file.filename or indexed_name,
            "file_path": "",
            "category": category,
            "description": description,
            "project_type": "building_design",
            "firm": "client_architecture_firm",
            "is_augmented": False,
            "source": "user_upload",
            "image_stored": False,
        }

        unique_id = vector_store.save_vector(
            point_id=vector_store.total_count() + 1,
            semantic_vector=semantic_vector,
            structural_vector=structural_vector,
            metadata=metadata,
        )
        if unique_id is None:
            return JSONResponse(status_code=500, content={"error": "vector save failed"})
        bm25_store.add_document(
            file_name=indexed_name,
            file_path="",
            category=category,
            original_file=file.filename or indexed_name,
            unique_id=unique_id,
            description=description,
        )

        return {
            "status": "completed",
            "saved": 1,
            "file_name": indexed_name,
            "file_path": "",
            "image_stored": False,
            "vector_db_total": vector_store.total_count(),
            "bm25_db_total": bm25_store.total_count(),
        }
    except Exception as exc:
        print("ingest/image error:", exc)
        return JSONResponse(status_code=500, content={"error": "image ingestion failed", "detail": str(exc)})


@app.post("/search/text")
def search_by_text(query: str = Form(...), top_k: int = Form(5)):
    if not systems_ok():
        return JSONResponse(status_code=503, content={"error": "system not ready"})

    try:
        decision = route_query(query)
        vector_results = []
        bm25_results = []

        if decision in ["vector", "hybrid"]:
            try:
                query_vector, _ = parser.get_text_vector(query)
                if query_vector:
                    vector_results = vector_store.search(query_vector, structural_vector=None, top_k=top_k)
            except Exception as exc:
                print("search/text vector step error:", exc)

        if decision in ["bm25", "hybrid"]:
            try:
                bm25_results = bm25_store.search(query, top_k=top_k)
            except Exception as exc:
                print("search/text bm25 step error:", exc)

        if decision == "hybrid":
            merged = merge_hybrid_results(vector_results, bm25_results, top_k)
            attach_thumbnails_and_confidence(merged)
            return {"query": query, "search_type": "hybrid", "results": merged}

        elif decision == "vector":
            results = []
            for r in vector_results:
                raw = safe_clamp(r.score)
                results.append({
                    "unique_id": r.payload.get("unique_id"),
                    "file_name": r.payload.get("file_name"),
                    "original_file": r.payload.get("original_file"),
                    "file_path": r.payload.get("file_path"),
                    "category": r.payload.get("category"),
                    "description": r.payload.get("description", ""),
                    "vector_score": raw,
                    "bm25_score": 0.0,
                    "combined_score": raw,
                    "source": "match",
                    "thumbnail": generate_thumbnail(r.payload.get("file_path"))
                })
            normalize_scores(results)
            for item in results:
                item["confidence_label"] = get_confidence_label(item["combined_score"])
            return {"query": query, "search_type": "vector", "results": results}

        elif decision == "bm25":
            results = []
            for r in bm25_results:
                raw = safe_clamp(r["score"])
                results.append({
                    "unique_id": r["metadata"].get("unique_id"),
                    "file_name": r["metadata"].get("file_name"),
                    "original_file": r["metadata"].get("original_file"),
                    "file_path": r["metadata"].get("file_path"),
                    "category": r["metadata"].get("category"),
                    "description": r["metadata"].get("description", ""),
                    "bm25_score": raw,
                    "vector_score": 0.0,
                    "combined_score": raw,
                    "source": "match",
                    "thumbnail": generate_thumbnail(r["metadata"].get("file_path"))
                })
            normalize_scores(results)
            for item in results:
                item["confidence_label"] = get_confidence_label(item["combined_score"])
            return {"query": query, "search_type": "bm25", "results": results}

        elif decision == "unique_id":
            words = query.split()
            uid = words[-1]
            return {
                "query": query,
                "search_type": "unique_id",
                "vector_result": vector_store.search_by_unique_id(uid),
                "bm25_result": bm25_store.search_by_unique_id(uid)
            }

        return {"query": query, "search_type": decision, "results": []}

    except Exception as exc:
        print("search/text unhandled error:", exc)
        return JSONResponse(status_code=500, content={"error": "search failed", "detail": str(exc)})


@app.post("/search/image")
async def search_by_image(file: UploadFile = File(...), top_k: int = Form(5)):
    if not systems_ok():
        return JSONResponse(status_code=503, content={"error": "system not ready"})

    try:
        contents = await file.read()
        try:
            pil_image = Image.open(io.BytesIO(contents)).convert("RGB")
        except Exception as e:
            return JSONResponse(status_code=400, content={"error": "cannot open image", "detail": str(e)})

        passed, reason, _ = check_query_pil(pil_image)
        if not passed and reason in ["image too small", "blank image", "corrupted file"]:
            return JSONResponse(status_code=400, content={"error": "image quality check failed", "detail": reason})

        try:
            semantic_vector, structural_vector, vector_status = parser.get_vector_from_pil(pil_image, "uploaded_query")
        except Exception as exc:
            return JSONResponse(status_code=500, content={"error": "vectorisation failed", "detail": str(exc)})

        if semantic_vector is None:
            return JSONResponse(status_code=500, content={"error": "failed to process image", "detail": vector_status})

        try:
            raw_results = vector_store.search(semantic_vector, structural_vector=structural_vector, top_k=top_k)
        except Exception as exc:
            return JSONResponse(status_code=500, content={"error": "vector search failed", "detail": str(exc)})

        results = []
        for r in raw_results:
            raw = safe_clamp(r.score)
            results.append({
                "unique_id": r.payload.get("unique_id"),
                "file_name": r.payload.get("file_name"),
                "original_file": r.payload.get("original_file"),
                "file_path": r.payload.get("file_path"),
                "category": r.payload.get("category"),
                "description": r.payload.get("description", ""),
                "clip_score": r.payload.get("clip_score"),
                "dino_score": r.payload.get("dino_score"),
                "vector_score": raw,
                "bm25_score": 0.0,
                "combined_score": raw,
                "source": "image",
                "thumbnail": generate_thumbnail(r.payload.get("file_path"))
            })

        results = [item for item in results if item["combined_score"] >= min_image_match_score]
        for item in results:
            item["confidence_label"] = get_confidence_label(item["combined_score"])

        return {
            "search_type": "image_reverse_search",
            "uploaded_file": file.filename,
            "message": "" if results else "Image not available in database.",
            "results": results
        }

    except Exception as exc:
        print("search/image unhandled error:", exc)
        return JSONResponse(status_code=500, content={"error": "image search failed", "detail": str(exc)})


@app.post("/search/hybrid")
async def search_hybrid(
    query: str = Form(default=""),
    file: UploadFile = File(default=None),
    top_k: int = Form(5)
):
    if not systems_ok():
        return JSONResponse(status_code=503, content={"error": "system not ready"})

    has_text = bool(query and query.strip())
    has_image = file is not None
    internal_top_k = max(top_k * 10, 50) if has_text and has_image else top_k

    if not has_text and not has_image:
        return JSONResponse(status_code=400, content={"error": "provide text query or image or both"})

    text_results = []
    image_results = []
    enhancement_applied = False
    image_error = None
    query_description = ""

    if has_text:
        try:
            decision = route_query(query)
            vector_results = []
            bm25_results = []

            if decision in ["vector", "hybrid"]:
                try:
                    vec, _ = parser.get_text_vector(query)
                    if vec:
                        vector_results = vector_store.search(vec, structural_vector=None, top_k=internal_top_k)
                except Exception as exc:
                    print("hybrid text-vector error:", exc)

            if decision in ["bm25", "hybrid"]:
                try:
                    bm25_results = bm25_store.search(query, top_k=internal_top_k)
                except Exception as exc:
                    print("hybrid bm25 error:", exc)

            if decision == "hybrid":
                text_results = merge_hybrid_results(vector_results, bm25_results, internal_top_k)
            elif decision == "vector":
                for r in vector_results:
                    text_results.append({
                        "unique_id": r.payload.get("unique_id"),
                        "file_name": r.payload.get("file_name"),
                        "file_path": r.payload.get("file_path"),
                        "original_file": r.payload.get("original_file"),
                        "category": r.payload.get("category"),
                        "description": r.payload.get("description", ""),
                        "vector_score": safe_clamp(r.score),
                        "bm25_score": 0.0,
                        "combined_score": safe_clamp(r.score),
                        "source": "match"
                    })
            elif decision == "bm25":
                for r in bm25_results:
                    s = safe_clamp(r["score"])
                    text_results.append({
                        "unique_id": r["metadata"].get("unique_id"),
                        "file_name": r["metadata"].get("file_name"),
                        "file_path": r["metadata"].get("file_path"),
                        "original_file": r["metadata"].get("original_file"),
                        "category": r["metadata"].get("category"),
                        "description": r["metadata"].get("description", ""),
                        "bm25_score": s,
                        "vector_score": 0.0,
                        "combined_score": s,
                        "source": "match"
                    })
        except Exception as exc:
            print("hybrid text block error:", exc)

    if has_image:
        try:
            contents = await file.read()
            pil_image = Image.open(io.BytesIO(contents)).convert("RGB")

            passed, reason, _ = check_query_pil(pil_image)
            if not passed and reason in ["image too small", "blank image", "corrupted file"]:
                image_error = "image quality check failed: " + reason
                image_results = []
            else:
                query_description = "image query"

                try:
                    img_semantic, img_structural, _ = parser.get_vector_from_pil(pil_image, "hybrid_image_query")
                    if img_semantic:
                        raw = vector_store.search(img_semantic, structural_vector=img_structural, top_k=internal_top_k)
                        for r in raw:
                            rs = safe_clamp(r.score)
                            if rs >= min_image_match_score:
                                image_results.append({
                                    "unique_id": r.payload.get("unique_id"),
                                    "file_name": r.payload.get("file_name"),
                                    "file_path": r.payload.get("file_path"),
                                    "original_file": r.payload.get("original_file"),
                                    "category": r.payload.get("category"),
                                    "description": r.payload.get("description", ""),
                                    "clip_score": r.payload.get("clip_score"),
                                    "dino_score": r.payload.get("dino_score"),
                                    "vector_score": rs,
                                    "bm25_score": 0.0,
                                    "combined_score": rs,
                                    "source": "match",
                                })
                except Exception as exc:
                    image_error = "image vectorisation failed: " + str(exc)

        except Exception as e:
            image_error = "image processing failed: " + str(e)

    if has_text and has_image:
        text_weight, image_weight = dynamic_hybrid_weights(query)
        text_by_uid = {
            item.get("unique_id"): item
            for item in text_results
            if item.get("unique_id")
        }
        image_by_uid = {
            item.get("unique_id"): item
            for item in image_results
            if item.get("unique_id")
        }
        shared_ids = set(text_by_uid).intersection(image_by_uid)

        final_results = []
        for uid in shared_ids:
            text_item = text_by_uid[uid]
            image_item = image_by_uid[uid]
            text_score = safe_clamp(text_item.get("combined_score", 0.0))
            image_score = safe_clamp(image_item.get("combined_score", 0.0))
            combined_score = safe_clamp(text_score * text_weight + image_score * image_weight)
            if combined_score < min_hybrid_agreement_score:
                continue

            entry = dict(image_item)
            entry["text_score"] = text_score
            entry["image_score"] = image_score
            entry["combined_score"] = combined_score
            entry["source"] = "match"
            final_results.append(entry)

        final_results = sorted(final_results, key=lambda x: x["combined_score"], reverse=True)[:top_k]
        search_type = "hybrid_text_image"
    elif text_results:
        final_results = text_results[:top_k]
        search_type = "semantic"
    elif image_results:
        final_results = image_results[:top_k]
        search_type = "image"
    else:
        final_results = []
        search_type = "no_results"

    attach_thumbnails_and_confidence(final_results)

    response = {
        "query": query,
        "search_type": search_type,
        "enhancement_applied": enhancement_applied,
        "message": "This combination is not available in the database." if has_text and has_image and not final_results and not image_error else ("Image not available in database." if has_image and not final_results and not image_error else ""),
        "results": final_results
    }
    if query_description:
        response["query_description"] = query_description
    if image_error:
        response["image_warning"] = image_error

    return response
