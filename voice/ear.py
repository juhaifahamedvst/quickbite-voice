"""The ear: Whisper, on our own computer. It only gets speech, and it knows the menu's words."""

import re

import numpy as np

from voice.menu import menu
from voice.settings import settings
from voice.sound import RATE, Sound

HINT = (  # what people say here. The most important words come last: they count most
    " QuickBite, what would you like? Two samosa plates, a masala chai,"
    f" {', '.join(menu())}, without onions, no sugar."
    " What drinks have you got? Is there milk in it? A nut allergy."
)
FRAMES = 100  # for each second of sound, Whisper sees 100 thin columns (Chapter 78)
WORDS = 5  # tokens for each second. Nobody speaks faster, and a loop ends here


def once(text: str) -> str:
    """With a short window, Whisper sometimes writes a whole sentence twice (1 of 40). Take it once.

    "No, no." stays as it is. Nobody says five words in a row twice, word for word.
    """
    parts = re.split(r"(?<=[.!?])\s+", text)
    kept = parts[:1]
    for part in parts[1:]:
        now, before = plain(part), plain(kept[-1])
        if len(now) < 5 or before[: len(now)] != now:
            kept.append(part)
    return " ".join(kept)


def plain(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


class Ear:
    """Whisper always looks at 30 seconds, also if you've only said "yes". That takes its time.

    So we cut the window: 6 seconds, or a little longer than the sentence. Whisper wasn't trained
    for that. It's allowed here because the exam says that it hears as well as before.
    """

    def __init__(self) -> None:
        from faster_whisper import WhisperModel
        from faster_whisper.tokenizer import Tokenizer

        self.model = WhisperModel(
            settings().ear, device="cpu", compute_type="int8", cpu_threads=settings().ear_threads
        )
        self.letters = Tokenizer(self.model.hf_tokenizer, True, task="transcribe", language="en")
        self.prompt = self.model.get_prompt(
            self.letters, self.letters.encode(HINT), without_timestamps=True
        )
        self.hear(np.zeros(RATE, dtype=np.float32))  # wake it up before the first caller

    def hear(self, sound: Sound) -> str:
        picture = self.model.feature_extractor(sound)[:, :-1]
        needed = picture.shape[1] + FRAMES // 2
        window = min(max(needed, settings().ear_window * FRAMES), 30 * FRAMES)
        picture = np.pad(picture[:, :window], ((0, 0), (0, max(0, window - picture.shape[1]))))
        seen = self.model.encode(picture)
        heard = self.model.model.generate(
            seen,
            [self.prompt],
            beam_size=1,
            max_length=min(len(self.prompt) + 10 + WORDS * needed // FRAMES, 448),
            suppress_blank=True,
        )[0]
        return once(str(self.letters.decode(heard.sequences_ids[0])).strip())
