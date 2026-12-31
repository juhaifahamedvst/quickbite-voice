"""The ear: Whisper, on our own computer. It only gets speech, and it knows the menu's words."""

import numpy as np

from voice.menu import menu
from voice.settings import settings
from voice.sound import RATE, Sound

HINT = f"An order at QuickBite: {', '.join(menu())}, without onions, no sugar."


class Ear:
    def __init__(self) -> None:
        from faster_whisper import WhisperModel

        self.model = WhisperModel(
            settings().ear, device="cpu", compute_type="int8", cpu_threads=settings().ear_threads
        )
        self.hear(np.zeros(RATE, dtype=np.float32))  # wake it up before the first caller

    def hear(self, sound: Sound, hint: str = HINT) -> str:
        parts, _ = self.model.transcribe(
            sound,
            language="en",
            beam_size=1,
            initial_prompt=hint or None,
            condition_on_previous_text=False,
            without_timestamps=True,
        )
        return " ".join(part.text.strip() for part in parts)
