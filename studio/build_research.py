"""Offline export from the pinned source shards. Excludes all local uploads."""
import json
import re
import sqlite3
import sys
from pathlib import Path

import pyarrow.parquet as pq

root = Path(sys.argv[1]).resolve()
source = "FatimaSaadNaik/indoor-scenes-dataset"
with sqlite3.connect((root / "catalog.sqlite").as_uri() + "?immutable=1", uri=True) as db:
    names = {r[0] for r in db.execute("SELECT name FROM assets WHERE origin=?", (source,))}
rows = []
offset = 0
stop = set("a an the this that in on with for there of is and are it to by has at as image shows from photo".split())
for shard in sorted((root / "shards").glob("train-*.parquet")):
    for row in pq.read_table(shard, columns=["file_name", "category", "caption"]).to_pylist():
        name = row["file_name"]
        if name in names:
            names.remove(name)
            terms = sorted(set(re.findall("[a-z]{2,}", row["caption"].lower())) - stop)
            rows.append([offset, name, row["category"].replace("_", " ").strip().title(), " ".join(terms)])
        offset += 1
assert offset == 15620 and not names and len(rows) == 15482
Path(__file__).with_name("research.json").write_text(json.dumps(rows, separators=(",", ":")))
print(len(rows), len({r[2] for r in rows}), rows[0][:3])
