"""Pretend callers: a computer reads their sentences, and a real kitchen or a real car is mixed in.

The voices are from VCTK (CC BY 4.0), the noise is from DEMAND (Zenodo 1227121). No real caller.
"""

from functools import lru_cache
from pathlib import Path

import numpy as np
from piper_tts import PiperVoice, SynthesisConfig

from voice.sound import RATE, Sound, load, resample

LOUDER = {"kitchen": 10, "living": 10, "car": 5}  # decibels: the voice is this much louder


@lru_cache
def reader() -> PiperVoice:
    return PiperVoice.load("voices/en_GB-vctk-medium.onnx")


@lru_cache
def noise(place: str) -> Sound:
    return load(Path("noise") / f"{place}.wav")


def level(sound: Sound) -> float:
    return float(np.sqrt(np.mean(sound**2)))


@lru_cache(maxsize=500)
def spoken(speaker: str, text: str, pace: float = 1.0) -> Sound:
    """The same text sounds the same each time: no dice in the voice."""
    who = reader().config.speaker_id_map[speaker]
    config = SynthesisConfig(
        speaker_id=who, noise_scale=0.0, noise_w_scale=0.0, length_scale=pace
    )  # fmt: skip
    parts = [chunk.audio_float_array for chunk in reader().synthesize(text, config)]
    sound = resample(np.concatenate(parts), reader().config.sample_rate)
    loud = np.flatnonzero(
        np.abs(sound) > 0.02
    )  # Piper ends with silence, and our clock with a word
    sound = sound[loud[0] : loud[-1] + RATE // 50]
    return sound * (0.08 / level(sound))


def background(place: str, count: int, start: int = 0) -> Sound:
    """So much noise that a voice at the usual level is LOUDER[place] decibels above it."""
    if place == "quiet":
        return np.random.default_rng(start).normal(0, 0.0005, count).astype(np.float32)
    whole = noise(place)
    part = np.take(whole, np.arange(start, start + count), mode="wrap")
    return (part / level(whole) * 0.08 / 10 ** (LOUDER[place] / 20)).astype(np.float32)


def say(
    speaker: str, text: str, place: str, before: float = 0.3, after: float = 0.5, pace: float = 1.0
) -> Sound:  # fmt: skip
    voice = spoken(speaker, text, pace)
    voice = np.pad(voice, (int(before * RATE), int(after * RATE)))
    return voice + background(place, len(voice), start=len(text) * 9_000)
