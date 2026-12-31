"""Pretend parts: a kitchen on paper, a model that says what we want, an ear that reads along."""

from collections.abc import Iterable

import numpy as np

from exam.words import Notebook
from voice.order import Slip
from voice.sound import Sound
from voice.talk import Talk
from voice.understand import Meaning


class Script:
    """A model that has turned against us: it answers what's on its list, whatever we ask."""

    def __init__(self, *answers: Meaning) -> None:
        self.answers = list(answers)

    def read(self, text: str, slip: Slip, named: tuple[str, ...]) -> Meaning:
        return self.answers.pop(0) if self.answers else Meaning("unclear", by="model")


def talk(*answers: Meaning, customer: str = "C-102") -> tuple[Talk, Notebook]:
    kitchen = Notebook(customer)
    return Talk(kitchen, Script(*answers)), kitchen


def say(one: Talk, *sentences: str) -> str:
    """The caller says all of this, one after the other. Gives back our last answer."""
    answer = ""
    for sentence in sentences:
        answer = " ".join(one.answer(sentence))
    return answer


class PretendEar:
    def __init__(self, texts: Iterable[str]) -> None:
        self.texts = list(texts)

    def hear(self, sound: Sound) -> str:
        return self.texts.pop(0) if self.texts else ""


class PretendGate:
    def speech(self, frame: Sound) -> bool:
        return bool(np.max(np.abs(frame)) > 0.1)


class PretendMelody:
    def score(self, sound: Sound) -> float:
        return 0.9


class PretendMouth:
    """Each letter takes 5 milliseconds."""

    def say(self, text: str, keep: bool = False) -> Sound:
        return np.full(len(text) * 80, 0.05, dtype=np.float32)
