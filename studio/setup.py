"""Fetch the pinned CPU models and Windows CAD converter used by the local UI."""
import hashlib
import os
import subprocess
import zipfile

from .catalog import ROOT

CLIP = "Xenova/clip-vit-base-patch32/resolve/6b7c523703ae26e39be4b03774966f8571c7f523/"
YOLO = "onnx-community/yolov10n/resolve/57657320425ee34056408a57ad9d29c4d4815bd8/"
WHISPER = "Systran/faster-whisper-tiny.en/resolve/0d3d19a32d3338f10357c0889762bd8d64bbdeba/"


def download(url, path):
    if path.is_file():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(path.suffix + ".part")
    subprocess.run(["curl.exe" if os.name == "nt" else "curl", "-fL", "--retry", "3", "-o",
                    str(part), url], check=True)
    part.replace(path)


def main():
    files = {"vision.onnx": CLIP + "onnx/vision_model_quantized.onnx",
             "text.onnx": CLIP + "onnx/text_model_quantized.onnx",
             "tokenizer.json": CLIP + "tokenizer.json",
             "detector.onnx": YOLO + "onnx/model.onnx", "detector.json": YOLO + "config.json"}
    for name in ["config.json", "model.bin", "tokenizer.json", "vocabulary.txt"]:
        files["whisper/" + name] = WHISPER + name
    for local, remote in files.items():
        download("https://huggingface.co/" + remote, ROOT / "models" / local)
    if os.name == "nt" and not (ROOT / "bin/dwg2dxf.exe").exists():
        archive = ROOT / "bin/libredwg-0.15-win64.zip"
        download("https://github.com/LibreDWG/libredwg/releases/download/0.15/libredwg-0.15-win64.zip", archive)
        digest = hashlib.sha256(archive.read_bytes()).hexdigest()
        if digest != "d1470a554df855d6adc6423e6e6dc564ff1ac64506d552c34816ce6b454e23da":
            raise ValueError("LibreDWG package checksum mismatch.")
        with zipfile.ZipFile(archive) as z:
            z.extractall(ROOT / "bin")


if __name__ == "__main__":
    main()
