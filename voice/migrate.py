"""Bring the database up to date: run each numbered file in migrations/ once, in order.

uv run python -m voice.migrate
"""

from pathlib import Path

import psycopg
from psycopg import sql

from voice.settings import settings


def migrate(address: str) -> list[str]:
    done = []
    with psycopg.connect(address) as db:
        db.execute("SELECT pg_advisory_xact_lock(88)")  # two houses starting at once: one waits
        if not db.execute("SELECT 1 FROM pg_roles WHERE rolname = 'door'").fetchone():
            db.execute("CREATE ROLE door LOGIN")
        password = settings().door_password.get_secret_value()
        db.execute(sql.SQL("ALTER ROLE door PASSWORD {}").format(password))
        db.execute("CREATE TABLE IF NOT EXISTS migrations (name text PRIMARY KEY)")
        before = {name for (name,) in db.execute("SELECT name FROM migrations")}
        for file in sorted(Path("migrations").glob("*.sql")):
            if file.name not in before:
                db.execute(file.read_text(encoding="utf-8"))
                db.execute("INSERT INTO migrations VALUES (%s)", (file.name,))
                done.append(file.name)
    return done  # all of it in one transaction: either everything or nothing


if __name__ == "__main__":
    print("done:", ", ".join(migrate(settings().database("owner"))) or "nothing, it's up to date")
