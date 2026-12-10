"""Group normalized CLIP vectors by visual similarity. Use source categories to label each group."""
from collections import Counter

import numpy as np
from sklearn.cluster import MiniBatchKMeans
from threadpoolctl import threadpool_limits

from .catalog import connection
from .vision import normalized


def rebuild():
    with connection() as db:
        db.execute("BEGIN IMMEDIATE")
        rows = db.execute("SELECT id,category,embedding FROM assets WHERE embedding IS NOT NULL ORDER BY id").fetchall()
        if not rows:
            return
        matrix = np.frombuffer(b"".join(r["embedding"] for r in rows), np.float32).reshape(len(rows), -1)
        with threadpool_limits(4):
            fit = MiniBatchKMeans(n_clusters=min(36, len(rows)), batch_size=512, random_state=42,
                                  n_init=3).fit(matrix)
            centers = normalized(fit.cluster_centers_)
            groups = (matrix @ centers.T).argmax(axis=1)
        db.execute("DELETE FROM memberships")
        db.execute("DELETE FROM clusters")
        for i, center in enumerate(centers):
            counts = Counter(r["category"] for r, g in zip(rows, groups) if g == i)
            label = " · ".join(c for c, _ in counts.most_common(2))
            db.execute("INSERT INTO clusters VALUES (?,?,?)", (i, label, center.tobytes()))
        db.executemany("INSERT INTO memberships VALUES (?,?)", [(r["id"], int(g)) for r, g in zip(rows, groups)])
        print(f"Grouped {len(rows):,} images into {len(centers)} visual clusters.")


if __name__ == "__main__":
    rebuild()
