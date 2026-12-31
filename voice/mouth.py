"""The mouth: Piper, on our own computer. A sentence that was said before comes from the store."""

import re

import numpy as np

from voice.sound import Sound, resample

VOICE = "voices/en_GB-cori-medium.onnx"
RESPELL = {"lassi": "lassee", "dal ": "dahl ", "falafel": "fa-laffel", "paneer": "pa-neer"}


class Mouth:
    def __init__(self) -> None:
        from piper_tts import PiperVoice

        self.voice = PiperVoice.load(VOICE)
        self.store: dict[str, Sound] = {}

    def say(self, text: str, keep: bool = False) -> Sound:
        if text in self.store:
            return self.store[text]
        spelled = text
        for word, better in RESPELL.items():
            spelled = re.sub(word, better, spelled, flags=re.IGNORECASE)
        parts = [chunk.audio_float_array for chunk in self.voice.synthesize(spelled)]
        sound = resample(np.concatenate(parts), self.voice.config.sample_rate)
        if keep:
            self.store[text] = sound
        return sound
