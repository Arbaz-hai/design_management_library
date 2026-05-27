id_keywords = ["unique id", "uid", "identifier", " id "]
_cross_encoder = None


def get_cross_encoder():
    global _cross_encoder
    if _cross_encoder is None:
        from sentence_transformers import CrossEncoder
        _cross_encoder = CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2")
    return _cross_encoder


def route_query(query_text):
    q = f" {query_text.lower()} "

    if any(kw in q for kw in id_keywords):
        return "unique_id"

    return "hybrid"


def route_rule_based(query_text: str) -> str:
    """Rule-based router — unique_id detection with hybrid fallback. No LLM needed."""
    return route_query(query_text)


def rerank_results(query: str, candidates: list, top_k: int = 5) -> list:
    if not candidates or not query.strip():
        return candidates[:top_k]
    cross_encoder = get_cross_encoder()
    pairs = [
        [query, c.get("description", "") or c.get("file_name", "")]
        for c in candidates
    ]
    scores = cross_encoder.predict(pairs)
    for i, candidate in enumerate(candidates):
        candidate["cross_encoder_score"] = float(scores[i])
    reranked = sorted(candidates, key=lambda x: x.get("cross_encoder_score", 0.0), reverse=True)
    return reranked[:top_k]


def merge_hybrid_results(vector_results, bm25_results, top_k=5, vector_weight=0.65, bm25_weight=0.35, rrf_k=60):
    seen = {}

    for rank, r in enumerate(vector_results, start=1):
        uid = r.payload.get("unique_id", "") or f"v_{rank}"
        rrf_v = vector_weight / (rrf_k + rank)
        if uid not in seen:
            seen[uid] = {
                "unique_id": uid,
                "file_name": r.payload.get("file_name"),
                "original_file": r.payload.get("original_file"),
                "file_path": r.payload.get("file_path"),
                "category": r.payload.get("category"),
                "description": r.payload.get("description", ""),
                "arch_score": r.payload.get("arch_score", 0.0),
                "thumbnail": r.payload.get("thumbnail"),
                "vector_score": round(r.score, 4),
                "bm25_score": 0.0,
                "rrf_score": rrf_v,
                "source": "match",
            }
        else:
            seen[uid]["vector_score"] = round(r.score, 4)
            seen[uid]["rrf_score"] += rrf_v

    for rank, r in enumerate(bm25_results, start=1):
        uid = r["metadata"].get("unique_id", "") or f"b_{rank}"
        bm25_s = round(float(r["score"]), 4)
        rrf_b = bm25_weight / (rrf_k + rank)
        if uid not in seen:
            seen[uid] = {
                "unique_id": uid,
                "file_name": r["metadata"].get("file_name"),
                "original_file": r["metadata"].get("original_file"),
                "file_path": r["metadata"].get("file_path"),
                "category": r["metadata"].get("category"),
                "description": r["metadata"].get("description", ""),
                "arch_score": r["metadata"].get("arch_score", 0.0),
                "thumbnail": r["metadata"].get("thumbnail"),
                "vector_score": 0.0,
                "bm25_score": bm25_s,
                "rrf_score": rrf_b,
                "source": "match",
            }
        else:
            seen[uid]["bm25_score"] = bm25_s
            seen[uid]["rrf_score"] += rrf_b

    merged = list(seen.values())
    merged.sort(key=lambda x: x["rrf_score"], reverse=True)
    merged = merged[:top_k]

    if not merged:
        return merged

    max_rrf = merged[0]["rrf_score"]
    min_rrf = merged[-1]["rrf_score"]
    rrf_range = max_rrf - min_rrf if max_rrf != min_rrf else 1e-9

    for item in merged:
        normalised = (item["rrf_score"] - min_rrf) / rrf_range
        item["combined_score"] = round(normalised, 4)

    return merged


def get_confidence_label(score):
    if score >= 0.85:
        return "High match"
    elif score >= 0.65:
        return "Moderate match"
    else:
        return "Low match"
