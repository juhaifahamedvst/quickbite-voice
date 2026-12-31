"""Open connections, and the real kitchen behind them."""

import atexit
from functools import lru_cache
from typing import Any
from uuid import UUID

import psycopg
from psycopg.rows import DictRow, dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from voice.order import Line, Slip, tidy
from voice.settings import settings

Pool = ConnectionPool[psycopg.Connection[DictRow]]
KEEP = 10  # minutes. So long, a slip waits for somebody whose call was cut off


@lru_cache
def pool() -> Pool:
    one = ConnectionPool(
        settings().database("door"),
        connection_class=psycopg.Connection[DictRow],
        kwargs={"row_factory": dict_row},
        min_size=1,
        max_size=5,
        timeout=5,  # seconds. Rather a clear error than a caller who hears nothing
        check=ConnectionPool.check_connection,  # after a restart of the database, get a new one
        open=True,
    )
    atexit.register(one.close)
    return one


def slip_from(rows: list[list[Any]]) -> Slip:
    return tidy([Line(dish, number, tuple(less)) for dish, number, less in rows])


class RealKitchen:
    """For one call. The customer comes from the login, and never from what somebody says."""

    def __init__(self, customer: str, call: UUID) -> None:
        self.customer, self.call = customer, call
        with pool().connection() as db:
            row = db.execute("SELECT * FROM customers WHERE id = %s", (customer,)).fetchone()
        if row is None:
            raise LookupError(f"there's no customer {customer}")
        self.row = row

    def addresses(self) -> dict[str, tuple[str, int]]:
        return {
            place: (self.row[place], self.row[f"{place}_km"])
            for place in ("home", "office")
            if self.row[place]
        }

    def last_order(self) -> Slip:
        with pool().connection() as db:
            row = db.execute(
                "SELECT slip FROM orders WHERE customer = %s ORDER BY at DESC LIMIT 1",
                (self.customer,),
            ).fetchone()
        return slip_from(row["slip"]) if row else ()

    def draft(self) -> tuple[Slip, str]:
        """What was on the slip when the last call was cut off."""
        with pool().connection() as db:
            row = db.execute(
                "SELECT slip, place FROM drafts WHERE customer = %s"
                " AND at > now() - make_interval(mins => %s)",
                (self.customer, KEEP),
            ).fetchone()
        return (slip_from(row["slip"]), row["place"]) if row else ((), "home")

    def keep(self, slip: Slip, to: str) -> None:
        with pool().connection() as db:
            db.execute(
                "INSERT INTO drafts VALUES (%s, %s, %s) ON CONFLICT (customer) DO UPDATE"
                " SET slip = EXCLUDED.slip, place = EXCLUDED.place, at = now()",
                (self.customer, Jsonb(slip), to),
            )

    def send(self, slip: Slip, to: str, total: int, yes: str) -> str:
        """One call, one order. PostgreSQL itself refuses the second one."""
        with pool().connection() as db:
            row = db.execute(
                "INSERT INTO orders (customer, call, slip, address, cents, yes)"
                " VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT (call) DO UPDATE"
                " SET call = EXCLUDED.call RETURNING number",
                (self.customer, self.call, Jsonb(slip), self.addresses()[to][0], total, yes),
            ).fetchone()
            db.execute("DELETE FROM drafts WHERE customer = %s", (self.customer,))
        return f"QB-{row['number']}" if row else ""

    def note(self, kind: str, words: str) -> None:
        with pool().connection() as db:
            db.execute(
                "INSERT INTO notes (customer, call, kind, words) VALUES (%s, %s, %s, %s)",
                (self.customer, self.call, kind, words[:300]),
            )

    # --- the log of the call: words only, never the sound ---
    def begin(self) -> None:
        with pool().connection() as db:
            db.execute(
                "INSERT INTO calls (id, customer, house) VALUES (%s, %s, %s)",
                (self.call, self.customer, f"{settings().color} {settings().version[:7]}"),
            )

    def line(self, who: str, text: str) -> None:
        with pool().connection() as db:
            db.execute("INSERT INTO lines VALUES (%s, now(), %s, %s)", (self.call, who, text))

    def finish(self, end: str, waits: list[float], by: list[str]) -> None:
        with pool().connection() as db:
            db.execute(
                "UPDATE calls SET ended = now(), result = %s, waits = %s, read_by = %s"
                " WHERE id = %s",
                (end or "hung up", Jsonb([round(w, 2) for w in waits]), Jsonb(by), self.call),
            )
