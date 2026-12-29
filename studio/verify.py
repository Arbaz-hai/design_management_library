"""Validate the live catalogue and exercise upload formats in a temporary database."""
import hashlib
import io
import os
import subprocess
import tempfile
import zipfile
from pathlib import Path
from unittest.mock import patch

import ezdxf
import pymupdf
from fastapi.testclient import TestClient
from PIL import Image

from . import api, catalog, importer
from .api import app

client = TestClient(app)


def upload(name, data):
    result = client.post("/library/upload", files={"file": (name, data)})
    result.raise_for_status()
    return result.json()


def run():
    with catalog.connection() as db:
        rows = db.execute("SELECT DISTINCT original FROM assets WHERE origin!='Local upload'").fetchall()
        assert len(rows) >= 10000
        for row in rows:
            path = catalog.ROOT / row["original"]
            assert hashlib.sha256(path.read_bytes()).hexdigest() == path.stem
            with Image.open(path) as image:
                image.verify()
        print(f"Verified bytes and image headers of {len(rows):,} distinct dataset originals.")
        assert db.execute("SELECT count(*) FROM assets WHERE width>0 AND embedding IS NULL").fetchone()[0] == 0
        assert db.execute("SELECT count(*) FROM assets a WHERE width>0 AND NOT EXISTS "
                          "(SELECT 1 FROM memberships m WHERE m.asset=a.id)").fetchone()[0] == 0
    for query in ["I need a red carpet house", "kitchen with a table", "chairs in a meeting room"]:
        rows = client.get("/library/assets", params={"q":query}).json()
        assert len(rows) == 5 and len({r["id"] for r in rows}) == 5
        assert all("score" not in k for row in rows for k in row)
        print(query, "=>", [r["name"] for r in rows])
    sample = Path(__file__).resolve().parents[1] / "test_images/kitchen_039.jpg"
    buffer = io.BytesIO()
    with Image.open(sample) as im:
        im.save(buffer, "PNG")
    png = buffer.getvalue()
    draw_writer = catalog.ROOT / "bin/dxf2dwg.exe"
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        with patch.object(catalog, "ROOT", root), patch.object(catalog, "DB", root/"db.sqlite"), patch.object(importer, "ROOT", root), patch.object(api, "ROOT", root), patch.dict(os.environ, {"PATH":str(draw_writer.parent)+os.pathsep+os.environ["PATH"]}):
            catalog.initialize()
            item = upload("Kitchen drawing.png", png)["ids"][0]
            assert client.get(f"/library/assets/{item}/download").content == png
            assert client.get(f"/library/assets/{item}/preview").headers["content-type"] == "image/jpeg"
            retry = upload("Kitchen drawing.png", png)
            assert retry["ids"] == [item] and retry["new_views"] == 0
            for mode, expected in (("semantic", {"clip"}), ("keyword", {"bm25"}), ("hybrid", {"clip","bm25"})):
                data = client.get("/library/assets", params={"mode":mode,"q":"kitchen","explain":True,"fmt":"PNG"}).json()
                assert data["total"] == 1 and expected <= data["items"][0]["evidence"].keys()
            match = client.post("/library/similarity",files={"file":("ref.png",png)}).json()["items"][0]
            assert match["id"] == item and match["evidence"]["clip"] > 0.99
            assert client.post("/library/similarity", files={"file":("bad.png",b"broken")}).status_code == 422
            assert client.get("/library/assets",params={"similar":item}).json() == []
            image = client.get("/library/assets").json()[0]
            assert image["category"] == "Kitchen" and "table" in image["description"]
            print("PNG audit:", image["title"], image["description"])
            with pymupdf.open() as doc:
                page = doc.new_page()
                page.insert_image(page.rect, stream=png)
                assert upload("Design.pdf", doc.tobytes())["indexed"] == 1
            archive = io.BytesIO()
            with zipfile.ZipFile(archive, "w") as z:
                z.writestr("word/document.xml", '<w:document xmlns:w="urn:w"><w:t>Furniture schedule</w:t></w:document>')
                z.writestr("word/media/detail.png", png)
            assert upload("Brief.docx", archive.getvalue())["indexed"] == 2
            archive = io.BytesIO()
            with zipfile.ZipFile(archive, "w") as z:
                z.writestr("room/photo.png", png)
                z.writestr("room/schedule.csv", "material,location\nlinen,bedroom\noak,study")
                z.writestr("room/broken.png", b"not an image")
            report = upload("Drawings.zip", archive.getvalue())
            assert report["indexed"] == 3 and "broken.png" in report["issues"][0]
            drawing = ezdxf.new()
            model = drawing.modelspace()
            model.add_lwpolyline([(0, 0),(12, 0),(12, 6),(0, 6)], close=True)
            model.add_line((4, 0),(4, 5))
            dxf = root / "plan.dxf"
            drawing.saveas(dxf)
            assert upload(dxf.name, dxf.read_bytes())["indexed"] == 1
            if draw_writer.exists():
                dwg = root / "plan.dwg"
                subprocess.run([str(draw_writer), "--as", "r2000", "-o", str(dwg), str(dxf)],
                               check=True, capture_output=True)
                assert upload(dwg.name, dwg.read_bytes())["indexed"] == 1
            print("Passed original download, retry, PDF, DOCX, mixed ZIP, CSV and CAD checks.")


if __name__ == "__main__":
    run()
