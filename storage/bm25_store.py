import json
import os
from rank_bm25 import BM25Okapi


bm25_storage_path = "./bm25_storage"
bm25_index_file = os.path.join(bm25_storage_path, "bm25_index.json")


class BM25Store:

    def __init__(self):
        os.makedirs(bm25_storage_path, exist_ok=True)
        self.documents = []
        self.metadata_list = []
        self.bm25 = None
        self.load_index()
        print("bm25 store ready documents loaded:", len(self.documents))

    def load_index(self):
        if os.path.exists(bm25_index_file):
            with open(bm25_index_file, "r", encoding="utf-8") as f:
                data = json.load(f)
            self.documents = data.get("documents", [])
            self.metadata_list = data.get("metadata_list", [])
            if self.documents:
                self.bm25 = BM25Okapi([d.split() for d in self.documents])
            print("bm25 index loaded from disk")
        else:
            print("no existing bm25 index found starting fresh")

    def save_index(self):
        with open(bm25_index_file, "w", encoding="utf-8") as f:
            json.dump(
                {"documents": self.documents, "metadata_list": self.metadata_list},
                f, indent=2
            )

    def _build_document_text(self, file_name, category, original_file, description, unique_id):
        category_text = str(category or "")
        return " ".join([
            str(file_name or ""),
            category_text,
            category_text.replace("_", " "),
            str(original_file or ""),
            str(description or ""),
            str(unique_id or ""),
        ])

    def add_document(self, file_name, file_path, category, original_file, unique_id, description=""):
        document_text = self._build_document_text(file_name, category, original_file, description, unique_id)
        self.documents.append(document_text)
        self.metadata_list.append({
            "file_name": file_name,
            "file_path": file_path,
            "category": category,
            "original_file": original_file,
            "unique_id": unique_id,
            "description": description
        })
        self.bm25 = BM25Okapi([d.split() for d in self.documents])
        self.save_index()
        print("bm25 document added:", file_name)

    def add_documents_batch(self, doc_list):
        for doc in doc_list:
            document_text = self._build_document_text(
                doc["file_name"], doc["category"],
                doc["original_file"], doc.get("description", ""), doc["unique_id"]
            )
            self.documents.append(document_text)
            self.metadata_list.append({
                "file_name": doc["file_name"],
                "file_path": doc["file_path"],
                "category": doc["category"],
                "original_file": doc["original_file"],
                "unique_id": doc["unique_id"],
                "description": doc.get("description", "")
            })

        if self.documents:
            self.bm25 = BM25Okapi([d.split() for d in self.documents])
        self.save_index()
        print("bm25 batch insert complete total documents:", len(self.documents))

    def search(self, query_text, top_k=5):
        if not self.bm25 or not self.documents:
            print("bm25 index is empty")
            return []

        tokenized_query = query_text.lower().split()
        scores = self.bm25.get_scores(tokenized_query)

        top_indices = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:top_k]

        results = []
        for i in top_indices:
            if scores[i] > 0:
                results.append({
                    "score": round(float(scores[i]), 4),
                    "metadata": self.metadata_list[i]
                })
        return results

    def search_by_unique_id(self, unique_id):
        for meta in self.metadata_list:
            if meta.get("unique_id") == unique_id:
                return meta
        return None

    def search_by_category(self, category, top_k=20):
        results = []
        for meta in self.metadata_list:
            if meta.get("category", "").lower() == category.lower():
                results.append(meta)
            if len(results) >= top_k:
                break
        return results

    def update_document(self, unique_id, description, original_file=None, category=None):
        for i, meta in enumerate(self.metadata_list):
            if meta.get("unique_id") == unique_id:
                meta["description"] = description
                if original_file is not None:
                    meta["original_file"] = original_file
                if category is not None:
                    meta["category"] = category
                self.documents[i] = self._build_document_text(
                    meta["file_name"], meta["category"],
                    meta["original_file"], description, unique_id
                )
                self.bm25 = BM25Okapi([d.split() for d in self.documents])
                self.save_index()
                print("updated bm25 document unique_id:", unique_id)
                return True
        print("unique_id not found in bm25:", unique_id)
        return False

    def delete_by_unique_id(self, unique_id):
        for i, meta in enumerate(self.metadata_list):
            if meta.get("unique_id") == unique_id:
                self.documents.pop(i)
                self.metadata_list.pop(i)
                if self.documents:
                    self.bm25 = BM25Okapi([d.split() for d in self.documents])
                else:
                    self.bm25 = None
                self.save_index()
                print("deleted bm25 document unique_id:", unique_id)
                return True
        print("unique_id not found for deletion:", unique_id)
        return False

    def total_count(self):
        return len(self.documents)

    def clear_all(self):
        self.documents = []
        self.metadata_list = []
        self.bm25 = None
        self.save_index()
        print("bm25 store cleared")
