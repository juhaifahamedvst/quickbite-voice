"""What Green Bowl cooks. Names, prices and allergens come from here, and from nowhere else."""

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel


class Dish(BaseModel):
    id: str
    cents: int
    also: list[str]  # other words that people use for it
    has: list[str]  # what the kitchen can leave out
    allergens: list[str]  # the kitchen's own list
    diet: Literal["vegan", "vegetarian", "meat"]
    about: str

    @property
    def names(self) -> list[str]:
        return [self.id, *self.also]


def suits(text: str) -> set[str]:
    """Which dishes may we offer to somebody who says this? The list knows, a model only guesses."""
    low, everything = text.lower(), menu().values()
    fits = {one.id for one in everything}
    if "vegan" in low:
        fits &= {one.id for one in everything if one.diet == "vegan"}
    if re.search(r"vegetarian|\b(no|without|not eat|don't eat) (any )?meat", low):
        fits &= {one.id for one in everything if one.diet != "meat"}
    for bad in ("milk", "nut", "sesame", "gluten"):
        if re.search(rf"\b(no|without|not eat|don't eat) (any )?{bad}|{bad}.free", low):
            fits -= {one.id for one in everything if bad in " ".join(one.allergens)}
    return fits


@lru_cache
def menu() -> dict[str, Dish]:
    file = json.loads(Path("data/menu.json").read_text(encoding="utf-8"))
    return {one["id"]: Dish(**one) for one in file["dishes"]}


def fee(km: int) -> int:
    """Delivery in cents: 1.50 to start, 0.50 for each kilometre, never more than 6.00."""
    return min(150 + 50 * km, 600)
