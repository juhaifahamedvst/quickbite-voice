"""A real database for the door, and pretend ears, mouths and models for everything else."""

import os
from collections.abc import Iterator

import psycopg
import pytest

os.environ["DB_NAME"] = "quickbite_test"  # never the one with the real orders
os.environ.setdefault("SECRET", "only-for-tests-and-longer-than-32-letters")
os.environ["SECURE_COOKIE"] = "false"

from voice.migrate import migrate  # noqa: E402
from voice.seed import fill  # noqa: E402
from voice.settings import settings  # noqa: E402

PINS = {f"C-10{n}": f"00000{n}" for n in range(1, 9)} | {"kitchen": "777777"}


@pytest.fixture(scope="session")
def database() -> str:
    address = settings().database("owner")
    with psycopg.connect(address.replace("quickbite_test", "postgres"), autocommit=True) as db:
        db.execute("DROP DATABASE IF EXISTS quickbite_test WITH (FORCE)")
        db.execute("CREATE DATABASE quickbite_test")
    migrate(address)
    return address


@pytest.fixture
def shop(database: str) -> Iterator[psycopg.Connection]:
    fill(database, fresh=True, pins=PINS)
    with psycopg.connect(database, autocommit=True, options="-c search_path=shop") as db:
        yield db
