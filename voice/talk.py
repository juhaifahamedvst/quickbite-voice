"""The talk. Text in, sentences out: there's no sound in here. Code leads, from hello to goodbye."""

import re
from collections.abc import Iterator
from typing import Literal, Protocol

from voice.match import dishes, words
from voice.menu import fee, menu, suits
from voice.order import Slip, cents, changed, mark, spoken, too_many
from voice.understand import Meaning, Reads, at_least, by_code, not_ours, thing
from voice.words import address, money, together

HELLO = "Hello, this is QuickBite. You're talking to a computer. What would you like to eat?"
MORE = "Anything else?"
RIGHT = "Is that right?"
MOMENT = "One moment, please."
SORRY = "I'm sorry, I didn't get that."
WHAT = "What would you like?"
CHANGE = "What should I change?"
PERSON = "I'll get you a person. Somebody from QuickBite will call you right back. Goodbye."
ALLERGY = (
    "With allergies, I don't want to make a mistake. Somebody from the kitchen will call you"
    " right back. Goodbye."
)
EMPTY = "Okay, I've crossed everything out. Nothing goes to the kitchen."
BYE = "Goodbye."
NOT_OURS = "I haven't found all of that on our menu."
PERHAPS = "I'm not sure that I got all of that."
LATER = "I can't hear you. I'll keep your order for ten minutes, so just call again. Goodbye."
# spoken once, then kept: these cost no time in a call
FIXED = (
    HELLO,
    MORE,
    RIGHT,
    MOMENT,
    SORRY,
    WHAT,
    CHANGE,
    PERSON,
    ALLERGY,
    EMPTY,
    BYE,
    NOT_OURS,
    LATER,
    PERHAPS,
)

# The ear once made "a mortality" out of "a nut allergy". So other words count, too: "safe for".
DANGER = re.compile(r"allerg|intoleran|\bsafe\b|reaction|\bnuts?\b.*\b(can't|cannot|die|ill|sick)")
TROUBLE = re.compile(
    r"real person|human|somebody|someone|(talk|speak) to a (person|man|woman|colleague)|manager"
    r"|money back|refund|complain|yesterday|last (week|night|order)\b.*\b(was|were)|driver"
    r"|forgot|missing|never came|too late"
)
NOTHING = re.compile(r"forget it|cancel (it|all|everything|the order)|don't want anything")
USUAL = re.compile(r"\b(the|my) usual\b|\bsame( order)? as (last time|always|before)\b")
THAT_IS_ALL = re.compile(r"that's (all|it|everything)|nothing else|no,? thank|^no[.!]?$|i'm done")
PRICE = re.compile(r"how much|what does .* cost|\bprice\b")
YES = {"yes", "yeah", "yep", "yup", "correct", "right", "exactly", "perfect"}
POLITE = {"please", "that's", "it's", "is", "it", "that", "thank", "you", "thanks", "fine", "good"}
CUT = {"and", "or", "the", "a", "an", "with", "without", "no", "to", "for", "um", "uh", "er", "of"}
SERIOUS = ("nuts", "sesame")  # the voice always says these, also if nobody asks


class Kitchen(Protocol):
    """What the talk needs from the house. In the tests, it's a pretend one."""

    def addresses(self) -> dict[str, tuple[str, int]]: ...
    def last_order(self) -> Slip: ...
    def keep(self, slip: Slip, to: str) -> None: ...
    def send(self, slip: Slip, to: str, total: int, yes: str) -> str: ...
    def note(self, kind: str, words: str) -> None: ...


def is_yes(text: str) -> bool:
    """A yes and nothing else. "Yes, but without onions" isn't one, and "okay" is too weak."""
    said = re.findall(r"[a-z']+", text.lower())
    if not said or said[0] not in YES | {"that's"}:  # "Is that right?" is a question
        return False
    return any(word in YES for word in said) and set(said) <= YES | POLITE


def facts(slip: Slip, street: str, total: int) -> list[str]:
    """What a customer must hear before a yes counts: the dishes, the address and the price."""
    told = [f"So that's {spoken(slip)}."]
    for one in dict.fromkeys(line.dish for line in slip):
        for bad in sorted(set(SERIOUS) & set(menu()[one].allergens)):
            told.append(f"The {one} has got {bad} in it.")
    told.append(f"It goes to {address(street)}.")
    told.append(f"With delivery, it's {money(total)}, and you pay at the door.")
    return told


class Talk:
    """One call. It knows what it has asked, and what the caller has really heard."""

    def __init__(self, kitchen: Kitchen, brain: Reads | None = None) -> None:
        self.kitchen, self.brain = kitchen, brain
        self.slip: Slip = ()
        self.to = "home"
        self.asked: Literal["wish", "more", "yes", "which"] = "wish"
        self.question = HELLO
        self.named: tuple[str, ...] = ()  # the dishes that we were just talking about
        self.offered = ""  # one dish that they've asked about, and that isn't on the slip yet
        self.read_out = ""  # the fingerprint of the slip that was read out
        self.facts: list[str] = []  # and its sentences: a yes counts if all of them were heard
        self.heard_all = True
        self.lost = self.quiet = 0
        self.over = False
        self.end: Literal["", "order", "person", "none"] = ""
        self.by: list[str] = []  # who has understood each sentence: code or the model

    def hello(self, slip: Slip = (), to: str = "home") -> Iterator[str]:
        """If the last call was cut off a few minutes ago, the slip is still there."""
        if slip:
            self.slip, self.to = slip, to
            yield f"Hello again, this is QuickBite's computer. I've still got {spoken(slip)}."
            yield self._ask("more", MORE)
        else:
            yield HELLO

    def silence(self) -> Iterator[str]:
        """Nobody has said anything for a while. Ask once more, then hang up and keep the slip."""
        self.quiet += 1
        if self.quiet == 1:
            yield self.question if self.question != HELLO else WHAT
        else:
            self.over = True
            yield LATER

    # --- the call asks ---
    def complete(self, text: str) -> bool | None:
        """Has the caller finished? None: the words don't tell, so listen to the melody."""
        said = words(text)
        if not said or said[-1] in CUT:
            return False
        return True if self.asked == "yes" and is_yes(text) else None

    def cut_off(self, heard: str) -> None:
        """The caller spoke over us. A yes to half a sentence isn't a yes."""
        self.heard_all = all(fact in heard for fact in self.facts)

    def answer(self, text: str) -> Iterator[str]:
        low = text.lower().replace("’", "'").strip()
        self.quiet = 0
        if DANGER.search(low):
            yield from self._person("ALLERGY", text, ALLERGY)
        elif TROUBLE.search(low):
            yield from self._person("PERSON", text, PERSON)
        elif self.asked == "yes" and is_yes(low):
            yield from self._send() if self.heard_all else self._read_out()
        elif NOTHING.search(low):
            self._put(())
            yield EMPTY
            yield self._ask("more", MORE)
        elif THAT_IS_ALL.search(low) and not dishes(words(low)):
            yield from self._finish(low)
        elif said := self._about_food(low):
            yield said
            yield self._ask("more" if self.slip else "wish", MORE if self.slip else WHAT)
        else:
            yield from self._order(low)

    # --- one step each ---
    def _order(self, low: str) -> Iterator[str]:
        for place in self.kitchen.addresses():
            if re.search(rf"\b{place}\b", low):
                self.to = place
                low = re.sub(rf"\b(to|at|for)?\s*(my|the)?\s*{place}\b", " ", low)
        slip = self.slip
        if USUAL.search(low) and (last := self.kitchen.last_order()):
            slip, low = last, USUAL.sub(" ", low)
        if self.offered:  # "I'll take two of those", after we've told them the price
            low = re.sub(r"\b(\w+) of (those|them|these)\b", rf"\1 {self.offered}", low)
            low = re.sub(r"\b(that one|it)\b", f"one {self.offered}", low)
        meaning = by_code(low, slip, again=self.asked == "yes")
        if meaning is None and slip != self.slip and not self._more_words(low):
            meaning = Meaning("slip", slip)  # only "the usual", and nothing else
        if meaning is None and self.brain:
            yield MOMENT  # from the store: it plays while the model thinks
            meaning = self.brain.read(low, slip, self.named)
        meaning = meaning or Meaning("unclear")
        if meaning.kind in ("unclear", "person") and (perhaps := at_least(low, slip)):
            yield PERHAPS
            meaning = perhaps
        self.by.append(meaning.by)
        if meaning.kind == "person" and self.lost:  # the first time, it may be the ear's mistake
            yield from self._person("PERSON", low, PERSON)
        elif meaning.kind == "dishes":
            allowed = suits(low)  # the model chooses, and the list has the last word
            fits = [one for one in meaning.dishes if one in allowed]
            if re.search(r"\bvegan|\bvegetarian", low) and "?" in low:  # they want to know all
                fits += [one for one in menu() if one in allowed and one not in fits]
            yield from self._offer(tuple(fits or allowed))
        elif meaning.kind == "slip" and meaning.slip != self.slip:
            if not_ours(low):
                yield NOT_OURS
            yield from self._new_slip(meaning.slip)
        elif not_ours(low):
            yield NOT_OURS
            yield self._ask("more" if self.slip else "wish", MORE if self.slip else WHAT)
        else:
            yield from self._again(low)

    def _more_words(self, low: str) -> bool:
        return bool(set(words(low)) - {"please", "id", "like", "ill", "have", "take", "can", "i",
                                       "get", "the", "just", "want", "us", "me"})  # fmt: skip

    def _new_slip(self, slip: Slip) -> Iterator[str]:
        if too_many(slip):
            yield from self._person("BIG ORDER", spoken(slip), PERSON)
            return
        new, gone = changed(self.slip, slip)
        self._put(slip)
        self.lost, self.named, self.offered = 0, tuple(one.dish for one in new), ""
        if gone:
            yield f"No {together(gone, 'or')}, then."
        if self.asked == "yes":  # we were nearly done: read the new slip out, and ask again
            yield from self._finish("")
            return
        if new:
            yield f"{spoken(new).capitalize()}."
        yield self._ask("more" if slip else "wish", MORE if slip else WHAT)

    def _finish(self, low: str) -> Iterator[str]:
        if self.slip and self.asked == "yes" and low.startswith("no"):
            yield self._ask("more", CHANGE)
        elif self.slip:
            yield from self._read_out()
        elif self.asked == "more" or "thank" in low:
            self.over, self.end = True, "none"
            yield BYE
        else:
            yield self._ask("wish", WHAT)

    def _total(self) -> int:
        return cents(self.slip) + fee(self.kitchen.addresses()[self.to][1])

    def _read_out(self) -> Iterator[str]:
        street = self.kitchen.addresses()[self.to][0]
        self.facts = facts(self.slip, street, self._total())
        self.read_out, self.heard_all = mark(self.slip, street, self._total()), True
        yield from self.facts
        yield self._ask("yes", RIGHT)

    def _send(self) -> Iterator[str]:
        street = self.kitchen.addresses()[self.to][0]
        if self.read_out != mark(self.slip, street, self._total()):
            yield from self._read_out()  # something has changed since then: ask again
            return
        self.kitchen.send(self.slip, self.to, self._total(), self.read_out)
        self.over, self.end = True, "order"
        yield "Thank you. The kitchen has got your order. Goodbye."

    def _about_food(self, low: str) -> str:
        """Prices and ingredients come from the menu. The model never talks about them."""
        found = [one.dish for one in dishes(words(low))]
        if not found:
            return ""
        dish = menu()[found[0]]
        if PRICE.search(low):
            self.named, self.offered = (dish.id,), dish.id
            return f"The {dish.id} is {money(dish.cents)}."
        if re.search(r"\b(is|are) there\b|\b(does|do)\b.*\b(have|contain)\b|\bwhat's in\b", low):
            known = {bad for one in menu().values() for bad in one.allergens}
            asked = [bad for bad in sorted(known) if re.search(rf"\b{bad.rstrip('s')}", low)]
            asked += [x for w in words(low) if (x := thing(w)) and x not in asked]
            if not asked:
                return ""
            self.named, self.offered = (dish.id,), dish.id
            inside = {*dish.allergens, *dish.has}
            if asked[0] in inside:
                return f"Yes, the {dish.id} has got {asked[0]} in it."
            return (
                f"On the kitchen's list, there's no {asked[0]} in the {dish.id}. But all the food"
                " comes from one kitchen, so I can't promise it."
            )
        return ""

    def _offer(self, fits: tuple[str, ...]) -> Iterator[str]:
        """The model has chosen the dishes. What we say about them is from the menu."""
        self.named, self.offered = fits, fits[0] if len(fits) == 1 else ""
        if len(fits) > 3:  # nobody can remember more than that. So only the names
            yield f"We've got {together([f'the {one}' for one in fits])}."
        else:
            about = [(one, menu()[one].about, money(menu()[one].cents)) for one in fits]
            yield f"We've got {together([f'the {a}, {b}, for {c}' for a, b, c in about])}."
        yield self._ask(
            "which", "Which one would you like?" if len(fits) > 1 else "Would you like it?"
        )

    def _person(self, kind: str, text: str, reply: str) -> Iterator[str]:
        self.kitchen.note(kind, text)
        self.over, self.end = True, "person"
        yield reply

    def _again(self, text: str) -> Iterator[str]:
        self.lost += 1
        if self.lost == 3:
            yield from self._person("NOT UNDERSTOOD", text, PERSON)
            return
        yield SORRY
        if self.asked == "yes":
            yield from self._read_out()
        else:
            yield self.question if self.question != HELLO else WHAT

    def _put(self, slip: Slip) -> None:
        self.slip, self.read_out = slip, ""
        self.kitchen.keep(slip, self.to)

    def _ask(self, what: Literal["wish", "more", "yes", "which"], question: str) -> str:
        self.asked, self.question = what, question
        return question
