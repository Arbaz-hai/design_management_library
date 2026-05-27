import uuid
import numpy as np
from collections import OrderedDict
from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    VectorParams,
    PointStruct,
    Filter,
    FieldCondition,
    MatchValue,
    PayloadSchemaType,
)

qdrant_storage_path = "./qdrant_storage"
collection_name = "architecture_images"
semantic_vector_size = 768
structural_vector_size = 384
semantic_weight = 0.60
structural_weight = 0.40
minimum_candidate_pool = 50


class LRUSearchCache:

    def __init__(self, max_size=256):
        self._cache = OrderedDict()
        self._max_size = max_size

    def _make_key(self, semantic_vector, structural_vector, top_k):
        arr = np.array(semantic_vector, dtype=np.float32)
        fingerprint = np.concatenate([arr[:8], arr[-8:]]).tobytes()
        struct_tag = b"none"
        if structural_vector is not None:
            sarr = np.array(structural_vector, dtype=np.float32)
            struct_tag = np.concatenate([sarr[:4], sarr[-4:]]).tobytes()
        return f"{fingerprint.hex()}:{struct_tag.hex()}:{top_k}"

    def get(self, semantic_vector, structural_vector, top_k):
        key = self._make_key(semantic_vector, structural_vector, top_k)
        if key in self._cache:
            self._cache.move_to_end(key)
            return self._cache[key]
        return None

    def put(self, semantic_vector, structural_vector, top_k, results):
        key = self._make_key(semantic_vector, structural_vector, top_k)
        self._cache[key] = results
        self._cache.move_to_end(key)
        if len(self._cache) > self._max_size:
            self._cache.popitem(last=False)

    def invalidate(self):
        self._cache.clear()


def l2_normalize(vector):
    arr = np.array(vector, dtype=np.float32)
    norm = np.linalg.norm(arr)
    if norm == 0.0:
        return vector
    return (arr / norm).tolist()


def raw_cosine_score(raw_score):
    return max(0.0, min(1.0, float(raw_score)))


def calibrate_match_score(raw_score):
    score = raw_cosine_score(raw_score)
    if score >= 0.985:
        return 1.0
    if score <= 0.55:
        return 0.0
    calibrated = ((score - 0.55) / 0.45) ** 1.8
    return round(max(0.0, min(0.99, calibrated)), 4)


class VectorStore:

    def __init__(self, cache_size=256):
        try:
            self.client = QdrantClient(path=qdrant_storage_path)
            self._ensure_collection()
            print("vector store ready  total:", self.total_count())
        except Exception as exc:
            print("vector_store init error:", exc)
            self.client = None

        self._cache = LRUSearchCache(max_size=cache_size)

    def _ensure_collection(self):
        try:
            existing = [c.name for c in self.client.get_collections().collections]
            if collection_name not in existing:
                self.client.create_collection(
                    collection_name=collection_name,
                    vectors_config={
                        "semantic":    VectorParams(size=semantic_vector_size,    distance=Distance.COSINE),
                        "structural":  VectorParams(size=structural_vector_size,  distance=Distance.COSINE),
                    }
                )
                print("collection created:", collection_name)
                self._create_payload_indexes()
            else:
                print("collection found:", collection_name)
        except Exception as exc:
            print("vector_store _ensure_collection error:", exc)

    def _create_payload_indexes(self):
        try:
            self.client.create_payload_index(
                collection_name=collection_name,
                field_name="category",
                field_schema=PayloadSchemaType.KEYWORD
            )
            self.client.create_payload_index(
                collection_name=collection_name,
                field_name="layout_type",
                field_schema=PayloadSchemaType.KEYWORD
            )
            self.client.create_payload_index(
                collection_name=collection_name,
                field_name="arch_score",
                field_schema=PayloadSchemaType.FLOAT
            )
            print("payload indexes created for category, layout_type, arch_score")
        except Exception as exc:
            print("payload index creation error:", exc)

    def file_already_indexed(self, file_name):
        if self.client is None:
            return False
        try:
            results = self.client.scroll(
                collection_name=collection_name,
                scroll_filter=Filter(
                    must=[FieldCondition(key="file_name", match=MatchValue(value=file_name))]
                ),
                limit=1
            )
            return len(results[0]) > 0
        except Exception:
            return False

    def path_already_indexed(self, file_path):
        if self.client is None or not file_path:
            return False
        try:
            results = self.client.scroll(
                collection_name=collection_name,
                scroll_filter=Filter(
                    must=[FieldCondition(key="file_path", match=MatchValue(value=file_path))]
                ),
                limit=1
            )
            return len(results[0]) > 0
        except Exception:
            return False

    def save_vector(self, point_id, semantic_vector, metadata, structural_vector=None):
        if self.client is None:
            print("vector_store client not ready skipping save")
            return None
        try:
            unique_id = str(uuid.uuid4())
            metadata["unique_id"] = unique_id

            normalized_semantic = l2_normalize(semantic_vector)

            if structural_vector is not None:
                normalized_structural = l2_normalize(structural_vector)
                vectors = {
                    "semantic":   normalized_semantic,
                    "structural": normalized_structural,
                }
            else:
                vectors = {"semantic": normalized_semantic}

            self.client.upsert(
                collection_name=collection_name,
                points=[PointStruct(id=point_id, vector=vectors, payload=metadata)]
            )
            self._cache.invalidate()
            return unique_id
        except Exception as exc:
            print("vector_store save_vector error:", exc)
            return None

    def search(self, query_vector, structural_vector=None, top_k=5):
        if self.client is None:
            return []
        try:
            cached = self._cache.get(query_vector, structural_vector, top_k)
            if cached is not None:
                return cached

            normalized_semantic = l2_normalize(query_vector)
            candidate_limit = max(top_k * 10, minimum_candidate_pool)

            semantic_result = self.client.query_points(
                collection_name=collection_name,
                query=normalized_semantic,
                using="semantic",
                limit=candidate_limit
            )
            points = semantic_result.points

            if structural_vector is not None:
                normalized_structural = l2_normalize(structural_vector)
                structural_result = self.client.query_points(
                    collection_name=collection_name,
                    query=normalized_structural,
                    using="structural",
                    limit=max(candidate_limit * 2, 100)
                )

                structural_scores = {
                    point.id: raw_cosine_score(point.score)
                    for point in structural_result.points
                }

                reranked = []
                for point in semantic_result.points:
                    clip_score = raw_cosine_score(point.score)
                    dino_score = structural_scores.get(point.id, 0.0)
                    point.payload["clip_score"] = round(clip_score, 4)
                    point.payload["dino_score"] = round(dino_score, 4)
                    point.score = (clip_score * semantic_weight) + (dino_score * structural_weight)
                    reranked.append(point)

                points = sorted(reranked, key=lambda p: p.score, reverse=True)[:top_k]
            else:
                points = points[:top_k]

            for p in points:
                p.score = calibrate_match_score(p.score)

            self._cache.put(query_vector, structural_vector, top_k, points)
            return points

        except Exception as exc:
            print("vector_store search error:", exc)
            return []

    def search_by_unique_id(self, unique_id):
        if self.client is None:
            return None
        try:
            results = self.client.scroll(
                collection_name=collection_name,
                scroll_filter=Filter(
                    must=[FieldCondition(key="unique_id", match=MatchValue(value=unique_id))]
                ),
                limit=1
            )
            points = results[0]
            return points if points else None
        except Exception as exc:
            print("vector_store search_by_unique_id error:", exc)
            return None

    def search_by_category(self, category, top_k=20):
        if self.client is None:
            return []
        try:
            results = self.client.scroll(
                collection_name=collection_name,
                scroll_filter=Filter(
                    must=[FieldCondition(key="category", match=MatchValue(value=category))]
                ),
                limit=top_k
            )
            return results[0]
        except Exception as exc:
            print("vector_store search_by_category error:", exc)
            return []

    def list_all(self, limit=500):
        if self.client is None:
            return []
        try:
            points, _ = self.client.scroll(
                collection_name=collection_name,
                limit=limit,
                with_payload=True,
                with_vectors=False,
            )
            return points
        except Exception as exc:
            print("vector_store list_all error:", exc)
            return []

    def update_metadata(self, unique_id, metadata):
        if self.client is None:
            return False
        try:
            self.client.set_payload(
                collection_name=collection_name,
                payload=metadata,
                points=Filter(
                    must=[FieldCondition(key="unique_id", match=MatchValue(value=unique_id))]
                ),
            )
            self._cache.invalidate()
            print("updated vector metadata unique_id:", unique_id)
            return True
        except Exception as exc:
            print("vector_store update_metadata error:", exc)
            return False

    def total_count(self):
        if self.client is None:
            return 0
        try:
            info = self.client.get_collection(collection_name)
            return info.points_count
        except Exception as exc:
            print("vector_store total_count error:", exc)
            return 0

    def delete_by_unique_id(self, unique_id):
        if self.client is None:
            return
        try:
            from qdrant_client.models import FilterSelector
            self.client.delete(
                collection_name=collection_name,
                points_selector=FilterSelector(
                    filter=Filter(
                        must=[FieldCondition(key="unique_id", match=MatchValue(value=unique_id))]
                    )
                )
            )
            self._cache.invalidate()
            print("deleted unique_id:", unique_id)
        except Exception as exc:
            print("vector_store delete_by_unique_id error:", exc)

    def clear_all(self):
        if self.client is None:
            return
        try:
            self.client.delete_collection(collection_name)
            self._ensure_collection()
            self._cache.invalidate()
            print("vector store cleared and recreated")
        except Exception as exc:
            print("vector_store clear_all error:", exc)
