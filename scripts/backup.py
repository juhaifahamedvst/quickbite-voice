"""A copy of the database, and the proof that it can be read again.

uv run python scripts/backup.py make     writes backups/quickbite-<time>.dump
uv run python scripts/backup.py test     brings the newest one back, into an empty database
"""

import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

FOLDER = Path("backups")
FILES = ["-f", "compose.prod.yaml", "--env-file", ".env", "--env-file", "release.env"]
DB = ["docker", "compose", *FILES, "exec", "-T", "db"]
COUNT = """SELECT (SELECT count(*) FROM shop.calls), (SELECT count(*) FROM shop.lines),
(SELECT count(*) FROM shop.orders), (SELECT count(*) FROM shop.notes)"""


def ask(database: str, sql: str) -> str:
    command = [*DB, "psql", "-U", "postgres", "-d", database, "-Atqc", sql]
    return subprocess.run(command, check=True, capture_output=True, text=True).stdout


def make() -> None:
    FOLDER.mkdir(exist_ok=True)
    started, file = (
        time.perf_counter(),
        FOLDER / f"quickbite-{datetime.now(UTC):%Y%m%d-%H%M%S}.dump",
    )
    with file.open("wb") as out:
        command = [*DB, "pg_dump", "-U", "postgres", "-Fc", "--compress=zstd:3", "quickbite"]
        subprocess.run(command, check=True, stdout=out)
    size, seconds = file.stat().st_size / 1e6, time.perf_counter() - started
    print(f"{file.name}: {size:.2f} MB in {seconds:.0f} s")


def test() -> bool:
    newest, started = max(FOLDER.glob("*.dump")), time.perf_counter()
    ask("postgres", "DROP DATABASE IF EXISTS try_out")
    ask("postgres", "CREATE DATABASE try_out")
    with newest.open("rb") as file:
        command = [*DB, "pg_restore", "-U", "postgres", "-d", "try_out", "--exit-on-error"]
        subprocess.run(command, check=True, stdin=file)
    copy, real = ask("try_out", COUNT).strip(), ask("quickbite", COUNT).strip()
    ask("postgres", "DROP DATABASE try_out")
    print(f"{newest.name} is back after {time.perf_counter() - started:.0f} s")
    print(f"in the copy: {copy}, in the real one: {real}")
    return copy == real


if __name__ == "__main__":
    if sys.argv[1] == "make":
        make()
    else:
        sys.exit(0 if test() else 1)
