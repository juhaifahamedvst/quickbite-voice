"""Fill in the pretend customers, and give each of them a PIN.

uv run python -m voice.seed           customers, their last orders, and logins
uv run python -m voice.seed --calls   the same, and all calls and orders are deleted before

The PINs are printed once. The table only keeps their fingerprints.
"""

import json
import secrets
import sys
from pathlib import Path
from typing import Any

import psycopg
from argon2 import PasswordHasher
from psycopg.types.json import Jsonb

from voice.db import slip_from
from voice.menu import fee
from voice.order import cents
from voice.settings import settings


def people() -> dict[str, dict[str, list[Any]]]:
    file: dict[str, dict[str, list[Any]]] = json.loads(
        Path("data/customers.json").read_text(encoding="utf-8")
    )
    return file


def fill(address: str, fresh: bool = False, pins: dict[str, str] | None = None) -> dict[str, str]:
    pins = pins or {name: f"{secrets.randbelow(10**6):06}" for name in [*people(), "kitchen"]}
    with psycopg.connect(address, options="-c search_path=shop") as db:
        if fresh:
            db.execute("TRUNCATE orders, notes, lines, calls, drafts")
        for name, one in people().items():
            office = one.get("office", [None, None])
            db.execute(
                "INSERT INTO customers VALUES (%s, %s, %s, %s, %s) ON CONFLICT DO NOTHING",
                (name, *one["home"], *office),
            )
            old = db.execute("SELECT 1 FROM orders WHERE customer = %s", (name,)).fetchone()
            if one["last"] and not old:
                slip = slip_from(one["last"])
                total = cents(slip) + fee(one["home"][1])
                db.execute(
                    "INSERT INTO orders (customer, slip, address, cents, yes, state, at)"
                    " VALUES (%s, %s, %s, %s, 'app', 'on its way', now() - interval '6 days')",
                    (name, Jsonb(slip), one["home"][0], total),
                )
        for name, pin in pins.items():
            db.execute(
                "INSERT INTO people VALUES (%s, %s, %s) ON CONFLICT (name) DO UPDATE"
                " SET pin = EXCLUDED.pin",
                (name, PasswordHasher().hash(pin), "kitchen" if name == "kitchen" else "customer"),
            )
    return pins


if __name__ == "__main__":
    print(json.dumps(fill(settings().database("owner"), "--calls" in sys.argv)))
