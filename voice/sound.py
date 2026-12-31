"""Sound as numbers: 16,000 samples a second, from -1 to 1. That's what our ear wants."""

import wave
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

RATE = 16_000
Sound = NDArray[np.float32]


def resample(sound: Sound, rate: int, wanted: int = RATE) -> Sound:
    """The same sound with fewer or more samples a second (Chapter 80)."""
    count = len(sound) * wanted // rate
    tones = np.fft.rfft(sound)[: count // 2 + 1]
    return (np.fft.irfft(tones, count) * (count / len(sound))).astype(np.float32)


def to_bytes(sound: Sound) -> bytes:
    """Two bytes for each sample. This is what goes over the line."""
    return (np.clip(sound, -1, 1) * 32767).astype("<i2").tobytes()


def from_bytes(data: bytes) -> Sound:
    return np.frombuffer(data, "<i2").astype(np.float32) / 32768


def load(path: Path) -> Sound:
    with wave.open(str(path), "rb") as file:
        return resample(from_bytes(file.readframes(file.getnframes())), file.getframerate())
