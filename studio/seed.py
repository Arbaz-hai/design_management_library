"""Download, verify and index the indoor-scenes corpus, resuming by parquet shard."""
import io
import subprocess
from pathlib import Path

import pyarrow.parquet as pq
from PIL import Image

from .catalog import ROOT, add, connection, save_blob

REPO = "FatimaSaadNaik/indoor-scenes-dataset"
REVISION = "944c5785f75fa188ff9ae52b79b17d821b014f95"


def main():
    folder = ROOT / "shards"
    folder.mkdir(exist_ok=True)
    with connection() as db:
        db.execute("CREATE TABLE IF NOT EXISTS imported(shard TEXT PRIMARY KEY)")
        for index in range(6):
            name = f"train-{index:05}-of-00006.parquet"
            if db.execute("SELECT 1 FROM imported WHERE shard=?", (name,)).fetchone():
                continue
            file = folder / name
            if not file.exists():
                part = file.with_suffix(".part")
                subprocess.run(["curl", "-fL", "--retry", "3", "-C", "-", "-o", str(part),
                                f"https://huggingface.co/datasets/{REPO}/resolve/{REVISION}/data/{name}"], check=True)
                part.replace(file)
            for batch in pq.ParquetFile(file).iter_batches(batch_size=32):
                for row in batch.to_pylist():
                    raw = row["image"]["bytes"]
                    with Image.open(io.BytesIO(raw)) as im:
                        im.load()
                        fmt = im.format
                        path = save_blob(raw, "sources", "." + fmt.lower())
                        category = row["category"].replace("_", " ").strip().title()
                        add(db, original=path, name=row["file_name"], view="", image=im,
                            fmt=fmt, origin=REPO, title=f"Interior · {category}",
                            category=category, description=row["caption"])
                db.commit()
            db.execute("INSERT INTO imported VALUES (?)", (name,))
            db.commit()
            print(name, db.execute("SELECT count(*) FROM assets").fetchone()[0], flush=True)


if __name__ == "__main__":
    main()
