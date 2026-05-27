import os
from PIL import Image

from pipeline.image_parser import ImageParser
from pipeline.threshold_gate import check_image
from pipeline.quality_enhancer import fix_exif_rotation, upscale_if_small
from storage.vector_store import VectorStore
from storage.bm25_store import BM25Store
from agent.router_agent import route_query, merge_hybrid_results, get_confidence_label


images_folder = "test_images"
top_results = 5


def ingest(folder, parser, vector_store, bm25_store):
    valid_extensions = [".jpg", ".jpeg", ".png", ".bmp", ".tiff"]
    all_files = [
        f for f in os.listdir(folder)
        if os.path.splitext(f)[1].lower() in valid_extensions
    ]

    point_id = vector_store.total_count() + 1
    saved = 0
    skipped = 0
    quality_rejected = 0
    duplicate_skipped = 0

    bm25_batch = []

    print("=" * 60)
    print("INGESTION START")
    print("folder         :", folder)
    print("images found   :", len(all_files))
    print("=" * 60)

    for file_name in all_files:
        full_path = os.path.join(folder, file_name)

        if vector_store.file_already_indexed(file_name):
            print("SKIP duplicate :", file_name)
            duplicate_skipped += 1
            continue

        passed_quality, quality_reason = check_image(full_path)
        if not passed_quality:
            print("SKIP quality   :", file_name, "reason:", quality_reason)
            quality_rejected += 1
            continue

        try:
            pil_image = Image.open(full_path).convert("RGB")
        except Exception as e:
            print("SKIP open error:", file_name, str(e))
            skipped += 1
            continue

        pil_image = fix_exif_rotation(pil_image)
        pil_image = upscale_if_small(pil_image)

        semantic_vector, structural_vector, status = parser.get_vector_from_pil(pil_image, file_name)
        if semantic_vector is None:
            print("SKIP vector    :", file_name, status)
            skipped += 1
            pil_image.close()
            continue

        description = parser.get_image_description(pil_image)
        print("SAVED          :", file_name, "desc:", description)

        category = file_name.split("_")[0] if "_" in file_name else "unknown"

        metadata = {
            "file_name": file_name,
            "original_file": file_name,
            "file_path": full_path,
            "category": category,
            "description": description,
            "project_type": "building_design",
            "firm": "client_architecture_firm",
            "is_augmented": False
        }

        unique_id = vector_store.save_vector(
            point_id=point_id,
            semantic_vector=semantic_vector,
            structural_vector=structural_vector,
            metadata=metadata
        )

        bm25_batch.append({
            "file_name": file_name,
            "file_path": full_path,
            "category": category,
            "original_file": file_name,
            "unique_id": unique_id,
            "description": description,
        })

        saved += 1
        point_id += 1
        pil_image.close()

    if bm25_batch:
        bm25_store.add_documents_batch(bm25_batch)

    print("=" * 60)
    print("INGESTION COMPLETE")
    print("saved            :", saved)
    print("skipped quality  :", quality_rejected)
    print("skipped duplicate:", duplicate_skipped)
    print("skipped error    :", skipped)
    print("vector db total  :", vector_store.total_count())
    print("bm25 db total    :", bm25_store.total_count())
    print("=" * 60)


def normalize_scores(results, score_field="combined_score"):
    if not results:
        return results
    scores = [max(0.0, min(1.0, float(r.get(score_field, 0)))) for r in results]
    max_s = max(scores) if scores else 1.0
    min_s = min(scores) if scores else 0.0
    rng = max_s - min_s if max_s != min_s else 1e-9
    for r, s in zip(results, scores):
        r[score_field] = round((s - min_s) / rng, 4)
    return results


def print_results(results, search_type):
    if not results:
        print("  no results found")
        return

    print()
    print("TOP", len(results), "RESULTS  [" + search_type + "]")
    print("-" * 60)

    for rank, r in enumerate(results, 1):
        if isinstance(r, dict):
            score = r.get("combined_score") or r.get("vector_score") or r.get("bm25_score") or 0
            name = r.get("file_name", "unknown")
            uid = r.get("unique_id", "none")
            cat = r.get("category", "none")
            desc = r.get("description", "none")
            source = r.get("source", "none")
            arch = r.get("arch_score", 0.0)
            confidence = r.get("confidence_label", "")
        else:
            score = round(r.score, 4)
            name = r.payload.get("file_name", "unknown")
            uid = r.payload.get("unique_id", "none")
            cat = r.payload.get("category", "none")
            desc = r.payload.get("description", "none")
            source = "vector"
            arch = r.payload.get("arch_score", 0.0)
            confidence = ""

        print("  [" + str(rank) + "]  score=" + str(round(score, 4)) + "  source=" + source + ("  confidence=" + confidence if confidence else ""))
        print("       file        :", name)
        print("       category    :", cat)
        print("       description :", desc)
        print("       arch score  :", arch)
        print("       unique id   :", uid)
        print()


def search_by_text(parser, vector_store, bm25_store, query):
    print()
    print("TEXT SEARCH  ->  " + query)

    decision = route_query(query)
    print("agent decision :", decision)

    vector_results = []
    bm25_results = []

    if decision in ("vector", "hybrid"):
        vec, _ = parser.get_text_vector(query)
        if vec:
            vector_results = vector_store.search(vec, top_k=top_results)

    if decision in ("bm25", "hybrid"):
        bm25_results = bm25_store.search(query, top_k=top_results)

    if decision == "hybrid":
        merged = merge_hybrid_results(vector_results, bm25_results, top_results)
        for item in merged:
            item["confidence_label"] = get_confidence_label(item.get("combined_score", 0))
        print_results(merged, "HYBRID")

    elif decision == "vector":
        results = []
        for r in vector_results:
            raw = max(0.0, min(1.0, float(r.score)))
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
                "source": "vector",
            })
        normalize_scores(results)
        for item in results:
            item["confidence_label"] = get_confidence_label(item["combined_score"])
        print_results(results, "VECTOR")

    elif decision == "bm25":
        results = []
        for r in bm25_results:
            raw = max(0.0, min(1.0, float(r["score"])))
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
                "source": "bm25",
                "arch_score": 0.0,
            })
        normalize_scores(results)
        for item in results:
            item["confidence_label"] = get_confidence_label(item["combined_score"])
        print_results(results, "BM25")

    elif decision == "unique_id":
        words = query.split()
        uid = words[-1]
        hits = vector_store.search_by_unique_id(uid)
        print_results(hits if hits else [], "UNIQUE ID")


def search_by_image(parser, vector_store, image_path):
    print()
    print("IMAGE SEARCH  ->  " + image_path)

    if not os.path.exists(image_path):
        print("  ERROR: file not found:", image_path)
        return

    try:
        pil_image = Image.open(image_path).convert("RGB")
    except Exception as e:
        print("  ERROR: cannot open image:", str(e))
        return

    description = parser.get_image_description(pil_image)
    print("  query description:", description)

    semantic_vector, structural_vector, status = parser.get_vector_from_pil(pil_image, "query_image")
    pil_image.close()

    if semantic_vector is None:
        print("  ERROR: could not vectorise image:", status)
        return

    raw_results = vector_store.search(semantic_vector, top_k=top_results)

    results = []
    for r in raw_results:
        raw = max(0.0, min(1.0, float(r.score)))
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
            "source": "vector",
        })

    normalize_scores(results)
    for item in results:
        item["confidence_label"] = get_confidence_label(item["combined_score"])

    print_results(results, "VECTOR IMAGE SEARCH")


def interactive_search(parser, vector_store, bm25_store):
    print()
    print("=" * 60)
    print("ARCHITECTURE SEARCH SYSTEM READY")
    print("vector db  :", vector_store.total_count(), "images indexed")
    print("bm25 index :", bm25_store.total_count(), "documents indexed")
    print("clip model : openai/clip-vit-large-patch14")
    print("dino model : facebook/dinov2-small")
    print("desc model : Salesforce/blip-image-captioning-large")
    print("domain     : architecture firm images only")
    print("=" * 60)

    while True:
        print()
        print("choose search mode:")
        print("  1   text search")
        print("  2   image search")
        print("  3   unique id lookup")
        print("  quit")
        print()

        choice = input("your choice: ").strip().lower()

        if choice == "quit":
            print("exiting")
            break

        elif choice == "1":
            query = input("type your search query: ").strip()
            if query:
                search_by_text(parser, vector_store, bm25_store, query)
            else:
                print("empty query")

        elif choice == "2":
            path = input("paste full path to your image: ").strip()
            if path:
                search_by_image(parser, vector_store, path)
            else:
                print("empty path")

        elif choice == "3":
            uid = input("paste the unique id: ").strip()
            if uid:
                hits = vector_store.search_by_unique_id(uid)
                print_results(hits if hits else [], "UNIQUE ID LOOKUP")
            else:
                print("empty id")

        else:
            print("invalid choice type 1 2 3 or quit")


if __name__ == "__main__":
    print("architecture design library starting")
    print()

    parser = ImageParser()
    vector_store = VectorStore()
    bm25_store = BM25Store()

    run_ingestion = False

    if run_ingestion:
        ingest(images_folder, parser, vector_store, bm25_store)

    interactive_search(parser, vector_store, bm25_store)