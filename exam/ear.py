"""The exam for the ear alone: how many words are wrong, and how many dishes are lost?

uv run python -m exam.ear practice kitchen car
"""

import json
import sys
import time
from pathlib import Path

from exam.calls import cases
from exam.voices import say
from voice.ear import Ear
from voice.match import dishes, words
from voice.sound import RATE
from voice.words import ONES

RESULTS = Path("exam-result")


def plain(text: str) -> list[str]:
    """ "2 wraps" and "two wraps" are the same for an ear, so they must be the same for the exam."""
    return [ONES[int(w)] if w.isdigit() and int(w) < 20 else w for w in words(text)]


def word_errors(said: list[str], heard: list[str]) -> int:
    """The same table as in voice/match.py, with words in place of letters (Chapter 78)."""
    row = list(range(len(heard) + 1))
    for i, x in enumerate(said, 1):
        before, row[0] = row[0], i
        for j, y in enumerate(heard, 1):
            before, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, before + (x != y))
    return row[-1]


def main(pile: str, *places: str) -> None:
    RESULTS.mkdir(exist_ok=True)
    ear = Ear()
    lines = [(c["id"], c["speaker"], text) for c in cases(pile) for text in c["say"] + c["late"]]
    with (RESULTS / f"ear-{pile}.jsonl").open("w", encoding="utf-8") as out:
        for place in places or ("quiet", "kitchen", "living", "car"):
            wrong = all_words = lost = ghosts = all_dishes = 0
            seconds = sound_seconds = 0.0
            for name, speaker, text in lines:
                sound = say(speaker, text, place)
                started = time.perf_counter()
                heard = ear.hear(sound)
                seconds += time.perf_counter() - started
                sound_seconds += len(sound) / RATE
                wrong += word_errors(plain(text), plain(heard))
                all_words += len(words(text))
                want = [one.dish for one in dishes(words(text))]
                got = [one.dish for one in dishes(words(heard))]
                all_dishes += len(want)
                lost += sum(dish not in got for dish in want)
                ghosts += sum(dish not in want for dish in got)
                row = {"id": name, "place": place, "said": text, "heard": heard, "dishes": got}
                print(json.dumps(row, ensure_ascii=False), file=out, flush=True)
            print(f"{place:9}{wrong / all_words:6.1%} of the words wrong, {lost} of {all_dishes}"
                  f" dishes lost, {ghosts} ghosts, {seconds / len(lines):.1f} s for"
                  f" {sound_seconds / len(lines):.1f} s of sound", flush=True)  # fmt: skip


if __name__ == "__main__":
    main(*sys.argv[1:])
