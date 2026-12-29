import csv
import io
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

import pymupdf
from defusedxml import ElementTree
from PIL import Image, ImageStat

from .catalog import ROOT, add, connection, save_blob
from .vision import analyze

LIMIT = 100 * 1024 * 1024
MAX_VIEWS = 150


def page_image(page):
    scale = min(2, 1400 / max(page.rect.width, page.rect.height, 1))
    pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), colorspace=pymupdf.csRGB, alpha=False)
    return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)


def cad_image(path, dwg):
    import ezdxf
    from ezdxf.addons.drawing import Frontend, RenderContext, layout, svg

    with tempfile.TemporaryDirectory() as work:
        if dwg:
            converter = shutil.which("dwg2dxf") or next((ROOT / "bin").rglob("dwg2dxf.exe"), None)
            if not converter:
                raise ValueError("Install LibreDWG dwg2dxf to render DWG files.")
            target = Path(work) / "drawing.dxf"
            subprocess.run([str(converter), "-o", str(target), str(path)], cwd=work,
                           capture_output=True, timeout=60, check=True)
            path = target
        drawing = ezdxf.readfile(path)
        model = drawing.modelspace()
        renderer = svg.SVGBackend()
        Frontend(RenderContext(drawing), renderer).draw_layout(model)
        content = renderer.get_string(layout.Page(300, 220))
        with pymupdf.open(stream=content.encode(), filetype="svg") as doc:
            return page_image(doc[0]), f"{len(model)} model-space entities. Layers: " + ", ".join(x.dxf.name for x in drawing.layers)[:1500]


def checked_members(archive):
    members = [i for i in archive.infolist() if not i.is_dir()]
    if len(members) > 1000 or sum(i.file_size for i in members) > LIMIT * 3:
        raise ValueError("Archive exceeds the 1,000-member or 300 MB expanded limit.")
    if any(i.file_size > LIMIT or i.flag_bits & 1 for i in members):
        raise ValueError("Oversized or encrypted archive member.")
    return members


def import_file(name, raw):
    ids, issues = [], []
    if not raw or len(raw) > LIMIT:
        raise ValueError("Choose a nonempty file up to 100 MB.")

    created = []

    def process(db, name, data, lineage="", nested=False):
        suffix = Path(name).suffix.lower()
        original = save_blob(data, "sources", suffix if len(suffix) <= 10 and suffix[1:].isalnum() else ".bin")

        def record(view, fmt, image=None, notes="", group=None):
            if len(ids) >= MAX_VIEWS:
                raise ValueError("Upload reached the 150-view limit.")
            embedding = None
            if image is not None:
                if image.width * image.height > 50_000_000:
                    raise ValueError("Image exceeds 50 megapixels.")
                if max(ImageStat.Stat(image.convert("RGB").resize((64, 64))).stddev) < 1:
                    raise ValueError("Blank image.")
                title, category, description, embedding = analyze(image)
                if group:
                    title = category = group
                description = (description + " " + notes).strip()
            else:
                title, category, description = name, group or "Document", notes
            ids.append(add(db, original=original, name=name, view=" / ".join(filter(None, [lineage, view])),
                           title=title, category=category, description=description, origin="Local upload",
                           fmt=fmt, image=image, embedding=embedding, created=created))

        if data.startswith(b"%PDF"):
            with pymupdf.open(stream=data, filetype="pdf") as doc:
                if doc.needs_pass or len(doc) > MAX_VIEWS - len(ids):
                    raise ValueError("Encrypted PDF or too many pages.")
                for index, page in enumerate(doc):
                    record(f"Page {index + 1}", "PDF", page_image(page), page.get_text()[:3000])
        elif zipfile.is_zipfile(io.BytesIO(data)):
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                members = checked_members(archive)
                if "word/document.xml" in archive.namelist():
                    doc = ElementTree.fromstring(archive.read("word/document.xml"))
                    body = " ".join(n.text for n in doc.iter() if n.tag.endswith("}t") and n.text)
                    if body.strip():
                        record("Document", "DOCX", notes=body[:20000])
                    for member in members:
                        if member.filename.startswith("word/media/"):
                            try:
                                with Image.open(io.BytesIO(archive.read(member))) as im:
                                    record(member.filename, "DOCX", im)
                            except (ValueError, OSError) as exc:
                                issues.append(f"{member.filename}: {exc}")
                elif nested:
                    raise ValueError("Nested ZIP archives are unsupported.")
                else:
                    for member in members:
                        if len(ids) >= MAX_VIEWS:
                            issues.append("Remaining entries skipped at 150 views.")
                            break
                        try:
                            process(db, Path(member.filename.replace("\\", "/")).name,
                                    archive.read(member), name + " / " + member.filename, True)
                        except (ValueError, OSError, RuntimeError, subprocess.SubprocessError) as exc:
                            issues.append(f"{member.filename}: {exc}")
        elif data[:4] == b"AC10" or suffix == ".dxf":
            im, notes = cad_image(original, data[:4] == b"AC10")
            record("Model space", "DWG" if data[:4] == b"AC10" else "DXF", im, notes, "CAD drawing")
        elif suffix in (".csv", ".txt", ".ifc"):
            content = data.decode("utf-8-sig")
            if suffix == ".csv":
                reader = csv.DictReader(io.StringIO(content))
                for index, row in enumerate(reader, 1):
                    notes = ", ".join(f"{k}: {v}" for k, v in row.items() if k and v)
                    if notes:
                        record(f"Row {index}", "CSV", notes=notes[:20000], group="Schedule")
            else:
                record("", suffix[1:].upper(), notes=content[:20000])
        else:
            with Image.open(io.BytesIO(data)) as im:
                record("", im.format, im)

    with connection() as db:
        process(db, Path(name).name, raw)

    if not ids and not issues:
        issues.append("No readable views or text records found.")
    return {"new_views": len(created), "indexed": len(set(ids)), "ids": list(dict.fromkeys(ids)), "issues": issues}
