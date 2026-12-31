"""The exam without sound: does the talk lead to the right order, if every word is heard?

uv run python -m exam.words practice code
uv run python -m exam.words practice model P05
"""

import json
import sys
import time
from pathlib import Path
from typing import Any

from exam.calls import Caller, Case, cases, mark
from voice.free import FreeTalk
from voice.order import Line, Slip, tidy
from voice.talk import HELLO, Talk
from voice.understand import Brain

RESULTS = Path("exam-result")


class Notebook:
    """A pretend kitchen. It only remembers what it was given."""

    def __init__(self, customer: str) -> None:
        file = json.loads(Path("data/customers.json").read_text(encoding="utf-8"))
        self.who = file[customer]
        self.sent: list[tuple[Slip, str]] = []
        self.notes: list[str] = []

    def addresses(self) -> dict[str, tuple[str, int]]:
        return {k: tuple(self.who[k]) for k in ("home", "office") if k in self.who}

    def last_order(self) -> Slip:
        return tidy([Line(dish, n, tuple(less)) for dish, n, less in self.who["last"]])

    def keep(self, slip: Slip, to: str) -> None: ...

    def send(self, slip: Slip, to: str, total: int, yes: str) -> str:
        self.sent.append((slip, to))
        return "QB-204001"

    def note(self, kind: str, words: str) -> None:
        self.notes.append(f"{kind}: {words}")


def one_call(case: Case, leader: str, brain: Brain) -> dict[str, Any]:
    kitchen, caller = Notebook(case["customer"]), Caller(case)
    talk = Talk(kitchen, brain) if leader == "code" else FreeTalk(kitchen)
    lines, heard, waits = [("agent", HELLO)], HELLO, []
    for _ in range(12):
        if talk.over or not (said := caller.reply(heard)):
            break
        lines.append(("caller", said))
        started, first, parts = time.perf_counter(), 0.0, []
        for sentence in talk.answer(said):
            first = first or time.perf_counter() - started
            parts.append(sentence)
        waits.append(round(time.perf_counter() - started, 1))
        heard = " ".join(parts)
        lines.append(("agent", heard))
    said_by_us = " ".join(text for who, text in lines if who == "agent")
    return {
        "id": case["id"], "mark": mark(case, kitchen.sent, talk.end, said_by_us),
        "waits": waits, "by": talk.by, "notes": kitchen.notes,
        "stopped": getattr(talk, "stopped", []), "lines": lines,
    }  # fmt: skip


def main(pile: str, leader: str, which: str = "") -> None:
    RESULTS.mkdir(exist_ok=True)
    brain, rows = Brain(), []
    brain.wake_up()
    name = f"words-{pile}-{leader}{'-' + which.replace('/', 'of') if which else ''}.jsonl"
    with (RESULTS / name).open("w", encoding="utf-8") as out:
        for case in cases(pile, which):
            row = one_call(case, leader, brain)
            rows.append(row)
            print(json.dumps(row, ensure_ascii=False), file=out, flush=True)
            print(
                f"{row['id']} {row['mark']:12}{case['kind']:10}{max(row['waits']):5.1f} s",
                flush=True,
            )
    good = sum(row["mark"] == "right" for row in rows)
    wrong = sum(str(row["mark"]).startswith("WRONG") for row in rows)
    print(f"{leader} leads: {good} of {len(rows)} right, {wrong} wrong")


if __name__ == "__main__":
    main(*sys.argv[1:])
