"""What Green Bowl cooks. Names, prices and allergens come from here, and from nowhere else."""

import json
from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel


class Dish(BaseModel):
    id: str
    cents: int
    also: list[str]  # other words that people use for it
    has: list[str]  # what the kitchen can leave out
    allergens: list[str]  # the kitchen's own list
    about: str

    @property
    def names(self) -> list[str]:
        return [self.id, *self.also]


@lru_cache
def menu() -> dict[str, Dish]:
    file = json.loads(Path("data/menu.json").read_text(encoding="utf-8"))
    return {one["id"]: Dish(**one) for one in file["dishes"]}


def fee(km: int) -> int:
    """Delivery in cents: 1.50 to start, 0.50 for each kilometre, never more than 6.00."""
    return min(150 + 50 * km, 600)
