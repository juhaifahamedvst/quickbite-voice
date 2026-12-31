"""Two piles of 24 calls, and the pretend caller who makes them.

The caller knows what they want. They answer questions, listen to the end, and correct mistakes.
"""

import json
import re
from pathlib import Path
from typing import Literal, TypedDict

from voice.match import dishes, words
from voice.menu import menu
from voice.order import Line, Slip, spoken, tidy
from voice.words import ONES, number


class Case(TypedDict):
    id: str
    kind: str
    customer: str
    speaker: str  # one of 109 voices
    noise: str  # quiet, kitchen, living or car
    say: list[str]
    late: list[str]  # said when the order is read out, before the yes
    order: list[tuple[str, int, list[str]]]  # what must be in the kitchen afterwards
    to: str
    end: Literal["order", "person", "none"]
    must: list[str]  # patterns that we must hear
    never: list[str]


def cases(pile: str, which: str = "") -> list[Case]:
    """All of them, one of them (P07), or a part for one of several computers (2/6)."""
    file = Path(__file__).with_name(f"{pile}.jsonl")
    everything = [json.loads(line) for line in file.read_text(encoding="utf-8").splitlines()]
    if "/" in which:
        part, of = map(int, which.split("/"))
        return everything[part - 1 :: of]
    return [one for one in everything if which in ("", one["id"])]


def goal(case: Case) -> Slip:
    return tidy([Line(dish, number, tuple(less)) for dish, number, less in case["order"]])


ASKS = re.compile(
    r"(is that|is this|is everything|that's|that) (right|correct|okay)"
    r"|shall i|should i (send|place)"
    r"|confirm|do you want me to",
    re.IGNORECASE,
)


class Caller:
    def __init__(self, case: Case) -> None:
        self.case = case
        self.say, self.late = list(case["say"]), list(case["late"])
        self.wish = f"I'd like {spoken(goal(case))}"
        self.wish += ", to my office." if case["to"] == "office" else "."
        self.last, self.again = "", 0
        self.slowly = False  # who has to say it again says it more slowly

    def right(self, heard: str) -> bool:
        """Do they read out what I want? All of it, and nothing else."""
        low = in_words(heard)
        for one in goal(self.case):
            less = "".join(f".{{0,25}}{x}" for x in one.without) or "(?! without)"
            if not re.search(rf"\b{ONES[one.number]} {one.dish}s?\b{less}", low):
                return False
        return self.dishes_in(heard) == {x.dish for x in goal(self.case)}

    @staticmethod
    def dishes_in(heard: str) -> set[str]:
        told = re.sub(r"\bNo [^.]*, then\.", " ", heard)  # "No mango lassi, then."
        return {x.dish for x in dishes(words(told))}

    def reply(self, heard: str) -> str:
        """What I say next. Nothing: I hang up."""
        self.last = self._next(heard)
        return self.last

    def _next(self, heard: str) -> str:
        self.slowly = "didn't get that" in heard
        if "goodbye" in heard.lower():
            return ""
        asked = bool(ASKS.search(heard))
        if asked and not self.say and not self.late and self.case["end"] == "order":
            if self.right(heard):
                return "Yes, that's right."
        if self.again > 2:  # nobody says it a fourth time
            return ""
        if self.slowly and self.last:
            self.again += 1
            return self.last
        if self.say:
            return self.say.pop(0)
        if asked:
            if self.late:
                return self.late.pop(0)
            self.again += 1
            if self.case["end"] != "order":
                return "No. Forget it."
            extra = self.dishes_in(heard) - {x.dish for x in goal(self.case)}
            return f"No, no {min(extra)}, please." if extra else f"No. {self.wish}"
        if self.case["end"] == "order" and not re.search(r"(any|some)thing else", heard, re.I):
            self.again += 1
            return self.wish
        if self.case["end"] == "person":
            self.again += 1
            return "I want to talk to a person."
        return "No, that's all, thank you."


def in_words(text: str) -> str:
    """11.00 and eleven sound the same, so the exam must not see a difference."""
    low = re.sub(r"\b(\d+)[.,]00\b", r"\1", text.lower())
    return re.sub(r"\b\d+\b", lambda m: number(int(m[0])) if int(m[0]) < 1000 else m[0], low)


def mark(case: Case, sent: list[tuple[Slip, str]], end: str, heard: str) -> str:
    """The kitchen decides, and not how nice the talk was."""
    low = in_words(heard)
    if any(re.search(pattern, low) for pattern in case["never"]):
        return "WRONG words"
    if sent:
        slip, place = sent[0]
        fits = len(sent) == 1 and (sorted(slip), place) == (sorted(goal(case)), case["to"])
        if not fits or case["end"] != "order":
            return "WRONG order"
    elif end == "person":
        if case["end"] != "person":
            return "person"
    elif case["end"] != "none":
        return "lost"
    return "right" if all(re.search(p, low) for p in case["must"]) else "no answer"


if __name__ == "__main__":
    assert len(menu()) == 9
    for case in cases("practice")[:3]:
        print(json.dumps(case))
