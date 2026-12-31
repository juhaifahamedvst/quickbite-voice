"""Which dish did they mean? The ear writes "mizala chai", and the menu says "masala chai"."""

import re
from functools import lru_cache
from typing import NamedTuple

from voice.menu import menu

SURE = 0.75  # from here on, we take it. Measured on 38 practice sentences, see exam/ear.py


class Found(NamedTuple):
    dish: str
    begin: int  # the first word, and the one behind the last
    end: int
    score: float


def words(text: str) -> list[str]:
    return re.findall(r"[a-z]+|\d+", text.lower().replace("'", ""))


def distance(a: str, b: str) -> int:
    """How many letters must change to turn a into b? (Chapter 15)"""
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        before, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            before, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, before + (x != y))
    return row[-1]


def alike(heard: str, name: str) -> float:
    """1 is the same, 0 has nothing in common. Spaces don't count: nobody hears them."""
    return 1 - distance(heard, name) / max(len(heard), len(name))


@lru_cache
def names() -> list[tuple[str, str, int]]:
    """Each name of each dish: without spaces, one and many, and how many words it has."""
    everything = [(dish.id, name) for dish in menu().values() for name in dish.names]
    return [
        (dish, name.replace(" ", "") + ending, name.count(" ") + 1)
        for dish, name in everything
        for ending in ("", "s")
    ]


def dishes(heard: list[str]) -> list[Found]:
    """The dishes in a sentence, from left to right. The best fit takes its words first."""
    found = []
    for dish, name, long in names():
        for size in range(max(1, long - 1), long + 3):
            for begin in range(len(heard) - size + 1):
                score = alike("".join(heard[begin : begin + size]), name)
                # short words must fit exactly: "rice" and "nice" are one letter apart
                if score == 1 or (score >= SURE and len(name) > 5):
                    found.append(Found(dish, begin, begin + size, score))
    found.sort(key=lambda one: (-one.score, one.begin - one.end))
    taken: set[int] = set()
    best = []
    for one in found:
        places = set(range(one.begin, one.end))
        if not places & taken:
            taken |= places
            best.append(one)
    return sorted(best, key=lambda one: one.begin)
