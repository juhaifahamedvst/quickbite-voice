"""Who may call, who may not, and what the database itself refuses."""

import json
from collections.abc import Iterator
from uuid import uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from tests.conftest import PINS
from tests.helpers import PretendEar, PretendMelody, PretendMouth, Script
from voice import server
from voice.db import RealKitchen
from voice.order import from_written
from voice.settings import settings


@pytest.fixture
def web(shop: psycopg.Connection, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    parts = {
        "ear": PretendEar([]), "finished": PretendMelody(), "mouth": PretendMouth(),
        "brain": Script(),
    }  # fmt: skip

    def pretend(house: server.House) -> None:
        house.__dict__.update(parts, ready=True, closing=False, calls={})

    monkeypatch.setattr(server.House, "wake_up", pretend)
    server.tries.clear()
    with TestClient(server.app, base_url="http://127.0.0.1", client=("127.0.0.1", 5000)) as client:
        yield client


def log_in(web: TestClient, name: str) -> dict[str, str]:
    reply = web.post("/login", data={"name": name, "pin": PINS[name]})
    assert reply.status_code == 200
    return {"origin": "http://127.0.0.1", "cookie": f"session={reply.cookies['session']}"}


def problem(web: TestClient, headers: dict[str, str]) -> str:
    with web.websocket_connect("ws://127.0.0.1/call", headers=headers) as line:
        first = line.receive()
        return json.loads(first["text"]).get("problem", "") if "text" in first else ""


def test_who_may_call(web: TestClient) -> None:
    good = log_in(web, "C-101")
    assert problem(web, good) == ""
    web.cookies.clear()
    assert problem(web, {"origin": "http://127.0.0.1"}) == "please log in"
    assert problem(web, good | {"origin": "https://stranger.test"}) == "please log in"
    assert problem(web, {"cookie": good["cookie"]}) == "please log in"  # no origin at all
    assert problem(web, log_in(web, "kitchen")) == "please log in"


def test_busy_and_closing(web: TestClient) -> None:
    good = log_in(web, "C-101")
    server.house.calls = {"C-101": 0.0}
    assert "already" in problem(web, good)
    server.house.calls = {"C-102": 0.0, "C-103": 0.0}
    assert "busy" in problem(web, good)
    server.house.calls = {}
    assert web.post("/closing").json() == {"calls": 0, "closing": True}
    assert "call again" in problem(web, good)
    assert web.get("/health").json()["closing"]


def test_closing_is_only_for_people_inside(web: TestClient) -> None:
    outside = TestClient(server.app, base_url="http://127.0.0.1", client=("10.0.0.7", 5000))
    assert outside.post("/closing").status_code == 404


def test_too_much_sound_ends_the_call(web: TestClient) -> None:
    with web.websocket_connect("ws://127.0.0.1/call", headers=log_in(web, "C-101")) as line:
        line.send_bytes(b"\0" * 9000)
        with pytest.raises(WebSocketDisconnect):
            while True:
                message = line.receive()
                line._raise_on_close(message)


def test_wrong_pins(web: TestClient) -> None:
    codes = [web.post("/login", data={"name": "C-101", "pin": "x"}).status_code for _ in range(6)]
    assert codes == [401] * 5 + [429]


def test_right_pins_dont_count(web: TestClient) -> None:
    for _ in range(8):
        log_in(web, "C-101")


def test_the_kitchens_screen_is_for_the_kitchen(web: TestClient) -> None:
    assert web.get("/orders").status_code == 401
    log_in(web, "C-101")
    assert web.get("/orders").status_code == 403
    log_in(web, "kitchen")
    assert web.get("/orders").json() == []


def test_one_call_one_order_and_the_draft_is_gone(shop: psycopg.Connection) -> None:
    call = uuid4()
    kitchen = RealKitchen("C-101", call)
    kitchen.begin()
    slip = from_written("2 dal soup no cream")
    kitchen.keep(slip, "home")
    assert RealKitchen("C-101", uuid4()).draft() == (slip, "home")
    first, second = (kitchen.send(slip, "home", 1550, "abc") for _ in range(2))
    assert first == second
    assert RealKitchen("C-101", uuid4()).draft() == ((), "home")
    assert kitchen.last_order() == slip


def test_an_old_draft_is_forgotten(shop: psycopg.Connection) -> None:
    RealKitchen("C-101", uuid4()).keep(from_written("1 dal soup"), "home")
    shop.execute("UPDATE drafts SET at = now() - interval '11 minutes'")
    assert RealKitchen("C-101", uuid4()).draft() == ((), "home")


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE shop.orders SET cents = 1",
        "DELETE FROM shop.orders",
        "UPDATE shop.people SET pin = 'x'",
        "UPDATE shop.lines SET words = 'I said yes'",
        "INSERT INTO shop.people VALUES ('me', 'x', 'kitchen')",
    ],
)
def test_what_the_door_cant_do(shop: psycopg.Connection, sql: str) -> None:
    with psycopg.connect(settings().database("door")) as db:
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            db.execute(sql)  # type: ignore[arg-type]
