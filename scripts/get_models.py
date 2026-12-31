"""Fetch the ear, the melody and the voice, each one exactly as we've tested it.

uv run python scripts/get_models.py          what the program needs (220 MB)
uv run python scripts/get_models.py --exam   also the pretend callers and the noise (400 MB)
"""

import hashlib
import io
import sys
import urllib.request
import zipfile
from pathlib import Path

HF = "https://huggingface.co"
EAR = f"{HF}/Systran/faster-whisper-base/resolve/ebe41f70d5b6dfa9166e2c581c45c9c0cfc57b66"
MELODY = f"{HF}/pipecat-ai/smart-turn-v3/resolve/f766f81d3cfdf7737ac64aad813d91bbfd56bf93"
VOICES = f"{HF}/rhasspy/piper-voices/resolve/8d2c956a41f53fda9e69322732b123196795ab29/en/en_GB"
NOISE = "https://zenodo.org/records/1227121/files"
NEEDED = {
    "models/whisper-base/config.json": (f"{EAR}/config.json", "56a6d8110d311f19"),
    "models/whisper-base/model.bin": (f"{EAR}/model.bin", "d01c3014881c9c6f"),
    "models/whisper-base/tokenizer.json": (f"{EAR}/tokenizer.json", "fb7b63191e9bb045"),
    "models/whisper-base/vocabulary.txt": (f"{EAR}/vocabulary.txt", "34ce3fe1c5041027"),
    "models/smart-turn-v3.2-cpu.onnx": (f"{MELODY}/smart-turn-v3.2-cpu.onnx", "2bb026316b14a660"),
    "voices/en_GB-cori-medium.onnx": (
        f"{VOICES}/cori/medium/en_GB-cori-medium.onnx", "2e0a55e140de672a"),
    "voices/en_GB-cori-medium.onnx.json": (
        f"{VOICES}/cori/medium/en_GB-cori-medium.onnx.json", "7204f5ead1775927"),
}  # fmt: skip
EXAM = {
    "voices/en_GB-vctk-medium.onnx": (
        f"{VOICES}/vctk/medium/en_GB-vctk-medium.onnx", "fc3d92d266b1a6c0"),
    "voices/en_GB-vctk-medium.onnx.json": (
        f"{VOICES}/vctk/medium/en_GB-vctk-medium.onnx.json", "8cc5a7678bf893c3"),
    "noise/kitchen.wav": (f"{NOISE}/DKITCHEN_16k.zip", "94eda18f9461348d"),
    "noise/living.wav": (f"{NOISE}/DLIVING_16k.zip", "9567ff039c040359"),
    "noise/car.wav": (f"{NOISE}/TCAR_16k.zip", "ffe4cac12ed78705"),
}  # fmt: skip


def mark(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:16]


def fetch(name: str, address: str, wanted: str) -> None:
    file = Path(name)
    if file.exists() and mark(file.read_bytes()) == wanted:
        return
    with urllib.request.urlopen(address, timeout=300) as answer:  # noqa: S310
        data = answer.read()
    if address.endswith(".zip"):  # sixteen microphones recorded the same kitchen. One is enough
        with zipfile.ZipFile(io.BytesIO(data)) as box:
            data = box.read(next(one for one in box.namelist() if one.endswith("ch01.wav")))
    if mark(data) != wanted:
        sys.exit(f"{name}: this isn't the file that we've tested ({mark(data)})")
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_bytes(data)
    print(f"{name}: {len(data) / 1e6:.1f} MB")


if __name__ == "__main__":
    for name, (address, wanted) in (NEEDED | (EXAM if "--exam" in sys.argv else {})).items():
        fetch(name, address, wanted)
