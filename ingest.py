import os
from PIL import Image

from pipeline.image_parser import ImageParser
from pipeline.threshold_gate import check_image
from pipeline.quality_enhancer import fix_exif_rotation, upscale_if_small
from storage.vector_store import VectorStore
from storage.bm25_store import BM25Store


images_folder = "test_images"


def infer_category(file_name, description=""):
    text = f"{file_name} {description}".lower()
    category_keywords = [
        ("living", ["living", "lounge", "sofa", "couch", "tv"]),
        ("bedroom", ["bedroom", "bed room", "bed", "dresser"]),
        ("kitchen", ["kitchen", "counter", "cabinet", "sink"]),
        ("bathroom", ["bathroom", "toilet", "shower", "basin"]),
        ("exterior", ["exterior", "facade", "house", "pool", "garden"]),
        ("dining", ["dining", "table"]),
        ("office", ["office", "desk", "workspace"]),
    ]
    for category, keywords in category_keywords:
        if any(keyword in text for keyword in keywords):
            return category
    return file_name.split("_")[0] if "_" in file_name else "unknown"


def open_image(full_path):
    if os.path.splitext(full_path)[1].lower() == ".svg":
        try:
            import cairosvg
        except Exception as exc:
            raise RuntimeError("SVG support requires cairosvg. Install it with: pip install cairosvg") from exc

        import io
        png_bytes = cairosvg.svg2png(url=full_path)
        return Image.open(io.BytesIO(png_bytes)).convert("RGB")

    return Image.open(full_path).convert("RGB")


def ingest(folder, parser=None, vector_store=None, bm25_store=None):
    source_path = folder.strip().strip('"')
    if not os.path.exists(source_path):
        raise ValueError(f"Path does not exist: {source_path}")

    parser = parser or ImageParser()
    vector_store = vector_store or VectorStore()
    bm25_store = bm25_store or BM25Store()
    if vector_store.client is None:
        raise RuntimeError("Vector database is not ready")

    valid_extensions = [".jpg", ".jpeg", ".jfif", ".png", ".bmp", ".tif", ".tiff", ".gif", ".webp", ".svg"]
    all_files = []
    if os.path.isfile(source_path):
        if os.path.splitext(source_path)[1].lower() not in valid_extensions:
            raise ValueError(f"File is not a supported image: {source_path}")
        all_files.append(source_path)
    else:
        for root, _, files in os.walk(source_path):
            for file_name in files:
                if os.path.splitext(file_name)[1].lower() in valid_extensions:
                    all_files.append(os.path.join(root, file_name))

    point_id = vector_store.total_count() + 1
    saved = 0
    skipped = 0
    quality_rejected = 0
    duplicate_skipped = 0

    bm25_batch = []

    print("ingestion started:", source_path)
    print("images found:", len(all_files))

    for full_path in all_files:
        file_name = os.path.basename(full_path)

        if vector_store.path_already_indexed(full_path):
            print("skip duplicate:", file_name)
            duplicate_skipped += 1
            continue

        if os.path.splitext(full_path)[1].lower() != ".svg":
            passed_quality, quality_reason = check_image(full_path)
            if not passed_quality:
                print("skip quality:", file_name, quality_reason)
                quality_rejected += 1
                continue

        try:
            pil_image = open_image(full_path)
        except Exception as e:
            print("skip open error:", file_name, str(e))
            skipped += 1
            continue

        pil_image = fix_exif_rotation(pil_image)
        pil_image = upscale_if_small(pil_image)

        semantic_vector, structural_vector, status = parser.get_vector_from_pil(pil_image, file_name)
        if semantic_vector is None:
            print("skip vector:", file_name, status)
            skipped += 1
            pil_image.close()
            continue

        description = parser.get_image_description(pil_image)
        print("saved:", file_name)

        category = infer_category(file_name, description)

        metadata = {
            "file_name": file_name,
            "original_file": file_name,
            "file_path": full_path,
            "category": category,
            "description": description,
            "project_type": "building_design",
            "firm": "client_architecture_firm",
            "is_augmented": False,
        }

        unique_id = vector_store.save_vector(
            point_id=point_id,
            semantic_vector=semantic_vector,
            structural_vector=structural_vector,
            metadata=metadata
        )
        if unique_id is None:
            print("skip vector save:", file_name)
            skipped += 1
            pil_image.close()
            continue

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

    summary_parts = [f"saved {saved}"]
    if duplicate_skipped:
        summary_parts.append(f"duplicates skipped {duplicate_skipped}")
    if quality_rejected:
        summary_parts.append(f"quality skipped {quality_rejected}")
    if skipped:
        summary_parts.append(f"errors {skipped}")
    summary_parts.append(f"vector total {vector_store.total_count()}")
    summary_parts.append(f"bm25 total {bm25_store.total_count()}")
    print("ingestion complete:", ", ".join(summary_parts))

    return {
        "folder": source_path,
        "images_found": len(all_files),
        "saved": saved,
        "skipped_quality": quality_rejected,
        "skipped_duplicate": duplicate_skipped,
        "skipped_error": skipped,
        "vector_db_total": vector_store.total_count(),
        "bm25_db_total": bm25_store.total_count(),
    }


if __name__ == "__main__":
    ingest(images_folder)
