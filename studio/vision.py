"""CPU inference using the quantized OpenAI CLIP ViT-B/32 projection heads."""
import json
import os
from functools import lru_cache
from threading import Lock

import numpy as np
import onnxruntime as ort
from PIL import Image, ImageOps
from tokenizers import Tokenizer

from .catalog import ROOT, connection

MODELS = ROOT / "models"
MEAN = np.array([0.48145466, 0.4578275, 0.40821073], dtype=np.float32)
STD = np.array([0.26862954, 0.26130258, 0.27577711], dtype=np.float32)
SCENES = ["Living room", "Bedroom", "Kitchen", "Dining room", "Bathroom", "Office",
          "Lobby", "Library", "Exterior", "Floor plan", "Architectural elevation"]
OBJECTS = ["chair", "table", "sofa", "television", "bed", "bookcase", "bathtub",
           "kitchen island", "red carpet", "rug", "curtains", "cartoon artwork", "fireplace"]
lock = Lock()


@lru_cache(maxsize=3)
def session(kind):
    settings = ort.SessionOptions()
    settings.intra_op_num_threads = int(os.environ.get("DML_THREADS", 4))
    return ort.InferenceSession(str(MODELS / f"{kind}.onnx"), settings,
                                providers=["CPUExecutionProvider"])


def normalized(matrix):
    return matrix / np.maximum(np.linalg.norm(matrix, axis=-1, keepdims=True), 1e-8)


def pixels(im):
    im = ImageOps.exif_transpose(im).convert("RGB")
    crop = ImageOps.fit(im, (224, 224), method=Image.Resampling.BICUBIC)
    return ((np.asarray(crop, dtype=np.float32) / 255 - MEAN) / STD).transpose(2, 0, 1)


def encode_images(images):
    model = session("vision")
    return normalized(model.run(["image_embeds"], {"pixel_values": np.stack([pixels(i) for i in images])})[0])


@lru_cache(maxsize=256)
def encode_text(text):
    tok = tokenizer().encode(text).ids[:77]
    tok[-1] = 49407
    model = session("text")
    ids = np.array([tok], dtype=np.int64)
    inputs = {"input_ids": ids, "attention_mask": np.ones_like(ids)}
    return normalized(model.run(["text_embeds"], {i.name: inputs[i.name] for i in model.get_inputs()})[0])[0]


@lru_cache(maxsize=1)
def tokenizer():
    return Tokenizer.from_file(str(MODELS / "tokenizer.json"))


def analyze(image):
    vec = encode_images([image])[0]
    scene = max(SCENES, key=lambda s: float(vec @ encode_text("an architectural image of a " + s.lower())))
    title = scene if scene in ("Exterior", "Floor plan", "Architectural elevation") else "Interior · " + scene
    ranked = sorted(((float(vec @ encode_text("a photo of a " + obj)), obj) for obj in OBJECTS), reverse=True)
    objects = [obj for score, obj in ranked[:4] if score >= 0.245 and score >= ranked[0][0] - 0.026]
    padded = ImageOps.pad(ImageOps.exif_transpose(image).convert("RGB"), (640, 640), color=(114, 114, 114))
    tensor = (np.asarray(padded, dtype=np.float32) / 255).transpose(2, 0, 1)[None]
    boxes = session("detector").run(None, {"images": tensor})[0][0]
    labels = detector_labels()
    detected = list(dict.fromkeys(labels[str(int(box[5]))] for box in boxes if box[4] >= 0.40))
    description = scene + "."
    if detected:
        description += " Detected objects include " + ", ".join(detected) + "."
    suggested = [obj for obj in objects if obj not in detected]
    if suggested:
        description += " Possible visual features include " + ", ".join(suggested) + "."
    return title, scene, description, vec.astype("float32").tobytes()


@lru_cache(maxsize=1)
def detector_labels():
    return json.loads((MODELS / "detector.json").read_text())["id2label"]


def backfill():
    with connection() as db:
        while rows := db.execute("SELECT id,preview FROM assets WHERE embedding IS NULL AND preview != '' LIMIT 24").fetchall():
            for start in range(0, len(rows), 4):
                batch = rows[start:start+4]
                images = []
                for row in batch:
                    with Image.open(ROOT / row["preview"]) as im:
                        images.append(im.copy())
                vectors = encode_images(images)
                db.executemany("UPDATE assets SET embedding=? WHERE id=?",
                               [(v.astype("float32").tobytes(), row["id"]) for v, row in zip(vectors, batch)])
            db.commit()


if __name__ == "__main__":
    backfill()
