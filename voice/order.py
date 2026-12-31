"""The slip: what the kitchen would cook right now. Only code changes it, and only code counts."""

import hashlib
import re
from typing import NamedTuple

from voice.menu import menu
from voice.words import number, together

MOST = 12  # of one dish. Whoever wants forty wraps should talk to a person


class Line(NamedTuple):
    dish: str
    number: int
    without: tuple[str, ...] = ()


Slip = tuple[Line, ...]


def tidy(lines: list[Line]) -> Slip:
    """The same thing twice becomes one line. What the kitchen can't leave out is dropped."""
    counts: dict[tuple[str, tuple[str, ...]], int] = {}
    for one in lines:
        without = tuple(sorted({x for x in one.without if x in menu()[one.dish].has}))
        key = (one.dish, without)
        counts[key] = counts.get(key, 0) + one.number
    return tuple(Line(dish, n, without) for (dish, without), n in counts.items() if n > 0)


def cents(slip: Slip) -> int:
    return sum(menu()[one.dish].cents * one.number for one in slip)


def spoken(slip: Slip) -> str:
    """two dal soups without cream and one lime soda"""
    parts = []
    for one in slip:
        less = f" without {together(list(one.without), 'or')}" if one.without else ""
        parts.append(f"{number(one.number)} {one.dish}{'s' if one.number > 1 else ''}{less}")
    return together(parts)


def written(slip: Slip) -> str:
    """For the model: 2 dal soup no cream, 1 lime soda"""
    return ", ".join(
        f"{one.number} {one.dish}" + "".join(f" no {x}" for x in one.without) for one in slip
    )


def from_written(text: str) -> Slip:
    lines = []
    for part in filter(None, text.split(", ")):
        what, *without = part.split(" no ")
        n, dish = what.split(" ", 1)
        lines.append(Line(dish, int(n), tuple(without)))
    return tidy(lines)


def changed(before: Slip, after: Slip) -> tuple[Slip, list[str]]:
    """The lines that are new or different, and the dishes that are gone."""
    new = tuple(one for one in after if one not in before)
    gone = {one.dish for one in before} - {one.dish for one in after}
    return new, [dish for dish in menu() if dish in gone]


def mark(slip: Slip, address: str, total: int) -> str:
    """A fingerprint of what was read out. A yes belongs to one of these, and to no other."""
    return hashlib.sha256(f"{sorted(slip)}|{address}|{total}".encode()).hexdigest()[:12]


def too_many(slip: Slip) -> bool:
    return any(one.number > MOST for one in slip)


def plural(text: str) -> str:
    return re.sub(r"s$", "", text)
