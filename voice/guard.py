"""The last check before the voice speaks. What was said can't be taken back.

If code leads, each sentence is ours. If a model writes one, it has to get past this door.
"""

import re

from voice.menu import menu
from voice.words import money

PROMISE = r"allerg|\bsafe\b|nut.free|gluten.free|healthy|\bfree\b|discount|refund|\bminutes?\b"
SENT = r"\b(sent|placed|confirmed|on its way|in the kitchen)\b"


def problem(sentence: str) -> str:
    """Why this sentence must not be said. Nothing: it may go out."""
    low = sentence.lower()
    if len(sentence) > 400 or re.search(r"https?:|[<>{}\[\]*#_|]", sentence):
        return "that's nothing for an ear"
    if re.search(PROMISE, low):
        return "a promise that nobody may make"
    if re.search(SENT, low):  # only the kitchen's own answer may say this
        return "it says that something was sent"
    prices = {f"{one.cents / 100:.2f}" for one in menu().values()}
    if not {found.replace(",", ".") for found in re.findall(r"\d+[.,]\d\d\b", low)} <= prices:
        return "a price that isn't on the menu"
    spoken = {money(one.cents) for one in menu().values()}
    said = re.findall(r"([a-z-]+(?: hundred)?) dollars?", low)
    if any(f"{one} dollar" not in {x.rstrip("s") for x in spoken} for one in said):
        return "a price that isn't on the menu"
    return ""
