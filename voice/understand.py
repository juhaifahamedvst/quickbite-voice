"""What does this sentence do to the slip? Code reads the easy ones. A model reads the rest.

uv run python -m voice.understand "two dal soups, one of them without cream"
"""

import json
import re
import sys
from typing import Any, Literal, NamedTuple, Protocol

import httpx

from voice.match import alike, dishes, words
from voice.menu import menu
from voice.order import Line, Slip, from_written, tidy, written
from voice.settings import settings
from voice.words import NUMBERS

THINGS = sorted({thing for dish in menu().values() for thing in dish.has})
SMALL = set(  # words that don't change an order
    "hello hi hey please thanks thank you um uh er ah oh okay ok so well then also plus too and"
    " i id ill we well like love want need would could can may will have has take get got give me"
    " us order some the of with my it to go share here just add that thats be nice yes yeah"
    " everybody everyone at for in is".split()
)
FOR = re.compile(  # for me, for my son, for the four of us: that isn't "four"
    r"\bfor (me|us|him|her|them|(my|the|our) (\w+ of us|(little |old )?\w+))\b"
)
SOUNDS_LIKE = {"to": 2, "too": 2, "for": 4}  # "To chicken wraps": the ear can't know
AWAY = {"leave", "out", "no", "drop", "remove", "cancel", "take", "off", "dont"}
LESS = r"(?:without|with no|no|minus|hold the|leave out the|not any)"


class Meaning(NamedTuple):
    kind: Literal["slip", "dishes", "person", "unclear"]
    slip: Slip = ()
    dishes: tuple[str, ...] = ()
    by: str = "code"


class Reads(Protocol):
    def read(self, text: str, slip: Slip, named: tuple[str, ...]) -> Meaning: ...


def thing(word: str) -> str | None:
    """onion, onions and unions are all "onions"."""
    best = max(THINGS, key=lambda name: max(alike(word, name), alike(word + "s", name)))
    fits = max(alike(word, best), alike(word + "s", best))
    return best if fits >= 0.75 else None


def piece(text: str, slip: Slip, anew: set[str]) -> list[Line] | None:
    """The new slip after one piece of a sentence. None: I don't understand all of it.

    anew: dishes that are crossed out before they're written down again.
    """
    lines = list(slip)
    said = FOR.sub(" ", text)
    whole = words(said)
    if len(both := dishes(whole)) > 1:  # no "and" between them: cut behind the first dish
        behind = re.match(rf"( {LESS} (\w+))*", " " + " ".join(whole[both[0].end :]))
        cut = both[0].end + (len(behind[0].split()) if behind and thing(behind[2] or "") else 0)
        first = piece(" ".join(whole[:cut]), slip, anew)
        return None if first is None else piece(" ".join(whole[cut:]), tuple(first), anew)
    less = tuple(filter(None, (thing(w) for w in re.findall(rf"\b{LESS} (\w+)", said))))
    said = re.sub(rf"\b{LESS} (\w+)", lambda m: " " if thing(m[1]) else m[0], said)
    heard = words(said)
    found = dishes(heard)
    if not found:
        if any(w not in SMALL and w not in NUMBERS and w != "no" for w in heard):
            return None
        if less and lines:  # "... and without sauce"
            last = lines.pop()
            return [*lines, last._replace(without=(*last.without, *less))]
        return lines
    dish = found[0].dish
    rest = [w for i, w in enumerate(heard) if not found[0].begin <= i < found[0].end]
    counts = [NUMBERS[w] if w in NUMBERS else int(w) for w in rest if w in NUMBERS or w.isdigit()]
    if not counts and found[0].begin == 1 and heard[found[0].end - 1].endswith("s"):
        counts = [SOUNDS_LIKE[heard[0]]] if heard[0] in SOUNDS_LIKE else []
    many = max(counts, default=1)
    others = {w for w in rest if w not in SMALL and w not in NUMBERS and not w.isdigit()}
    if dish in anew and (counts or not others & AWAY):
        anew.remove(dish)
        lines = [one for one in lines if one.dish != dish]
    here = [one for one in lines if one.dish == dish]
    if not others:
        return [*lines, Line(dish, many, less)]
    if counts and others <= {"make", "only", "no"}:  # "make that two dal soups"
        if len(here) == 1:
            now = here[0]._replace(number=many, without=less or here[0].without)
            return [now if one == here[0] else one for one in lines]
        return None if here else [*lines, Line(dish, many, less)]
    if here and not counts and others <= AWAY:  # "no lime soda, please"
        return [one for one in lines if one.dish != dish]
    return None


def by_code(text: str, slip: Slip, again: bool = False) -> Meaning | None:
    """Piece by piece. If one piece is strange, the model gets the whole sentence.

    again: we've just read the slip out. "I'd like two wraps" then means two, and not two more.
    So each dish that they name is crossed out first, and written down again.
    """
    low = text.lower().replace("'", "")
    if re.search(r"\b(one|two|some) of (them|those|these)\b|\bwait\b|\binstead\b", low):
        return None
    more = re.search(r"\b(add|also|another|more|plus)\b", low)
    anew = {one.dish for one in slip} if again and not more else set()
    lines = list(slip)
    for part in re.split(r"[,.;!?]| and | plus ", low):
        if part.strip():
            after = piece(part, tuple(lines), anew)
            if after is None:
                return None
            lines = after
    now = tidy(lines)
    return Meaning("slip", now) if now != slip else None


TURNS = {"without", "not", "no", "but", "except", "instead", "wait", "dont", "than"}


def at_least(text: str, slip: Slip) -> Meaning | None:
    """Neither code nor the model has understood all of it. Is there an order in it anyway?

    "Two dal soups and one is other chai": then we take the dishes, and say that we aren't sure.
    But only if they've said how many, and never if a word could turn the sentence round.
    """
    heard, small = words(text), SMALL | set(NUMBERS)
    found = dishes(heard)
    inside = {i for one in found for i in range(one.begin, one.end)}
    others = {w for i, w in enumerate(heard) if i not in inside}
    counted = any(w in NUMBERS or w.isdigit() for w in others)
    if not found or not counted or "?" in text or others & (TURNS | AWAY):
        return None
    known = [w for i, w in enumerate(heard) if i in inside or w in small or w.isdigit()]
    return by_code(" ".join(known), slip)


def not_ours(text: str) -> bool:
    """Did they ask for something that we don't have? "a cheeseburger", but not "one of them"."""
    for part in re.split(r"[,.;!?]| and | plus ", FOR.sub(" ", text.lower())):
        for counted in re.finditer(rf"\b({'|'.join(NUMBERS)}|some|\d+) (?!of\b)(\w{{4,}})", part):
            if not dishes(words(part)) and counted[2] not in SMALL and not thing(counted[2]):
                return True
    return False


# --- the model ---
PATIENCE = 12  # seconds. Nobody waits longer on a phone
FOOD = "\n".join(f"- {d.id}: {d.about}. {d.cents / 100:.2f}" for d in menu().values())
SYSTEM = f"""You write down orders for a kitchen. The menu:
{FOOD}
You get the slip as it is now, and what the customer says next. A computer has heard it, so some \
words may be wrong.
Answer with one line:
- "slip: ..." if they order or change something. Write the WHOLE slip as it is afterwards. Each \
portion counts once.
- "dishes: ..." if they ask about food. Name only the dishes that fit.
- "person" for a complaint, an earlier order, or anything that isn't about ordering food.
- "unclear" if you can't tell."""
EXAMPLES = (
    ("1 dal soup, 3 lime soda", "One of the sodas without ice, please.",
     "slip: 1 dal soup, 2 lime soda, 1 lime soda no ice"),
    ("1 paneer wrap", "Which cold drinks do you have?", "dishes: mango lassi, lime soda"),
    ("2 chicken wrap no sauce", "One of them with sauce, please, and add a tea.",
     "slip: 1 chicken wrap no sauce, 1 chicken wrap, 1 masala chai"),
)  # fmt: skip
DISH = f"({'|'.join(menu())})"
LINE = f"[1-9] {DISH}( no ({'|'.join(THINGS)}))*"
FORM = {  # the model can't write anything that doesn't look like this
    "type": "string",
    "pattern": f"^(slip: {LINE}(, {LINE})*|slip: empty|dishes: {DISH}(, {DISH})*|person|unclear)$",
}


def ask(slip: str, text: str) -> str:
    return f"slip now: {slip or 'empty'}\ncustomer: {text}"


class Brain:
    """A small language model on our own computer. It writes one short line, never a sentence."""

    def __init__(self) -> None:
        from ollama import Client

        self.client = Client(host=settings().model_host, timeout=PATIENCE)
        self.first = Client(host=settings().model_host, timeout=300)
        self.start = [{"role": "system", "content": SYSTEM}]
        for slip, text, answer in EXAMPLES:
            self.start += [
                {"role": "user", "content": ask(slip, text)},
                {"role": "assistant", "content": json.dumps(answer)},
            ]

    def wake_up(self) -> None:
        """The model comes from the disk and reads its long prompt. That may take minutes."""
        self._line([*self.start, {"role": "user", "content": ask("", "Hello.")}], self.first)

    def read(self, text: str, slip: Slip, named: tuple[str, ...]) -> Meaning:
        """If the model is away or too slow, the talk goes on without it."""
        about = f" (we were just talking about: {', '.join(named)})" if named else ""
        question = {"role": "user", "content": ask(written(slip), text + about)}
        try:
            return from_line(self._line([*self.start, question], self.client))
        except httpx.HTTPError, ConnectionError:
            return Meaning("unclear", by="nobody")

    def _line(self, messages: list[dict[str, str]], client: Any) -> str:
        reply = client.chat(
            settings().model,
            messages,
            format=FORM,
            keep_alive=-1,
            options={"temperature": 0, "seed": 7, "num_ctx": 4096, "num_predict": 80}
            | ({"num_thread": settings().model_threads} if settings().model_threads else {}),
        )
        return reply.message.content or ""


def from_line(raw: str) -> Meaning:
    """Check it once more. A line that was cut off in the middle isn't an order."""
    try:
        line = json.loads(raw)
    except json.JSONDecodeError:
        return Meaning("unclear", by="model")
    if not isinstance(line, str) or not re.fullmatch(FORM["pattern"], line):
        return Meaning("unclear", by="model")
    kind, _, rest = line.partition(": ")
    if kind == "slip":
        return Meaning("slip", from_written("" if rest == "empty" else rest), by="model")
    if kind == "dishes":
        return Meaning("dishes", dishes=tuple(dict.fromkeys(rest.split(", "))), by="model")
    return Meaning("person" if kind == "person" else "unclear", by="model")


if __name__ == "__main__":
    heard = " ".join(sys.argv[1:])
    print(by_code(heard, ()) or Brain().read(heard, (), ()))
