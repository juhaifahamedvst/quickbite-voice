"""The door: a login, a page with a call button, the line for the sound, and the kitchen's screen.

uv run uvicorn voice.server:app --port 8095

The sound goes over a WebSocket, 16,000 samples a second, two bytes each. Nothing of it is stored.
"""

import asyncio
import secrets
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any
from urllib.parse import urlsplit
from uuid import uuid4

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import (
    Cookie,
    Depends,
    FastAPI,
    Form,
    HTTPException,
    Request,
    Response,
    WebSocket,
    WebSocketDisconnect,
)  # fmt: skip
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from starlette.websockets import WebSocketState

from voice import watch
from voice.call import Call
from voice.db import RealKitchen, pool, slip_from
from voice.ear import Ear
from voice.mouth import Mouth
from voice.order import spoken, written
from voice.settings import settings
from voice.sound import RATE, from_bytes, to_bytes
from voice.talk import FIXED, Talk
from voice.turns import Finished, Gate
from voice.understand import Brain, by_code

HOURS = 8
CHUNK = RATE // 50  # 20 ms
AHEAD = 0.08  # seconds of sound that may be on their way. A stop is only a stop if it's little
LONGEST = 8 * 60  # seconds. Nobody needs longer for a lassi
BIGGEST = 8192  # bytes in one message of sound
HEADERS = {
    "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; form-action 'self'",
    "Permissions-Policy": "microphone=(self)",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}


class House:
    """What all calls share: the big models, and who's on the line."""

    ear: Ear
    mouth: Mouth
    finished: Finished
    brain: Brain

    def __init__(self) -> None:
        self.calls: dict[str, float] = {}  # customer: since when
        self.closing = False  # no new calls. The ones on the line go on
        self.ready = False

    def wake_up(self) -> None:
        """Load everything before the first caller, and say the fixed sentences once."""
        self.ear, self.finished, self.mouth, self.brain = Ear(), Finished(), Mouth(), Brain()
        for sentence in FIXED:
            self.mouth.say(sentence, keep=True)
        self.brain.wake_up()
        self.call_itself()
        self.ready = True

    def call_itself(self) -> None:
        """The mouth orders, and the ear must understand it. Else this house doesn't open."""
        heard = self.ear.hear(self.mouth.say("Two chicken wraps and one lime soda, please."))
        meaning = by_code(heard, ())
        if meaning is None or written(meaning.slip) != "2 chicken wrap, 1 lime soda":
            raise RuntimeError(f"the first call was understood as: {heard}")


house = House()


@asynccontextmanager
async def life(app: FastAPI) -> AsyncIterator[None]:
    watch.start(f"voice-{settings().color}")
    await asyncio.to_thread(house.wake_up)
    yield


app = FastAPI(
    title="QuickBite Voice", docs_url=None, redoc_url=None, openapi_url=None, lifespan=life
)
hasher = PasswordHasher()
NOBODY = hasher.hash(secrets.token_urlsafe())  # a wrong name takes as long as a wrong PIN
tries: dict[str, list[datetime]] = {}


@app.middleware("http")
async def safe_headers(
    request: Request, go_on: Callable[[Request], Awaitable[Response]]
) -> Response:
    response = await go_on(request)
    response.headers.update(HEADERS)
    return response


def too_often(name: str, most: int, minutes: int) -> bool:
    now = datetime.now(UTC)
    fresh = [at for at in tries.get(name, []) if at > now - timedelta(minutes=minutes)]
    tries[name] = [*fresh, now]
    return len(fresh) >= most


class Person(BaseModel):
    name: str
    role: str


def who_is(session: str | None) -> Person | None:
    try:
        name = jwt.decode(session or "", settings().secret.get_secret_value(), ["HS256"])["sub"]
    except jwt.InvalidTokenError:
        return None
    with pool().connection() as db:
        row = db.execute("SELECT name, role FROM people WHERE name = %s", (name,)).fetchone()
    return Person(**row) if row else None


def person(session: Annotated[str | None, Cookie()] = None) -> Person:
    if found := who_is(session):
        return found
    raise HTTPException(401, "please log in")


def cook(who: Annotated[Person, Depends(person)]) -> Person:
    if who.role != "kitchen":
        raise HTTPException(403, "only for the kitchen")
    return who


Me = Annotated[Person, Depends(person)]
Cook = Annotated[Person, Depends(cook)]


@app.post("/login")
def login(name: Annotated[str, Form()], pin: Annotated[str, Form()], response: Response) -> Person:
    name = name.strip()[:40]
    if too_often(f"login:{name}", 5, 15) or too_often("login", 60, 15):
        raise HTTPException(429, "too many tries. Please wait a quarter of an hour")
    with pool().connection() as db:
        row = db.execute("SELECT * FROM people WHERE name = %s", (name,)).fetchone()
    try:
        hasher.verify(row["pin"] if row else NOBODY, pin)
    except VerifyMismatchError:
        row = None
    if row is None:
        raise HTTPException(401, "name and PIN don't fit together")
    tries.pop(f"login:{name}", None)  # only wrong PINs count
    claims = {"sub": name, "exp": datetime.now(UTC) + timedelta(hours=HOURS)}
    token = jwt.encode(claims, settings().secret.get_secret_value(), "HS256")
    response.set_cookie("session", token, max_age=HOURS * 3600, httponly=True, samesite="strict",
                        secure=settings().secure_cookie)  # fmt: skip
    return Person(name=name, role=row["role"])


@app.post("/logout")
def logout(response: Response) -> None:
    response.delete_cookie("session")


@app.get("/me")
def me(who: Me) -> Person:
    return who


# --- the line ---
def refuse(line: WebSocket, who: Person | None) -> str:
    """Why this call can't begin. Nothing: it can."""
    origin = urlsplit(line.headers.get("origin", "")).netloc
    if origin != line.headers.get("host") or who is None or who.role != "customer":
        return "please log in"  # another website can't call in your name (Chapter 33)
    if house.closing or not house.ready:
        return "one moment, please call again"
    if who.name in house.calls:
        return "you're on the line already"
    if len(house.calls) >= settings().max_calls:
        return "all lines are busy. Please use the app, or try again in two minutes"
    if too_often(f"call:{who.name}", 20, 60):
        return "that's enough for this hour"
    return ""


@app.websocket("/call")
async def call(line: WebSocket) -> None:
    who = await asyncio.to_thread(who_is, line.cookies.get("session"))
    reason = refuse(line, who)
    await line.accept()
    if reason or who is None:
        await line.send_json({"problem": reason})
        await line.close(1008)
        return
    house.calls[who.name] = time.monotonic()
    try:
        await one_call(line, who.name)
    finally:
        house.calls.pop(who.name, None)


def too_long(listening: asyncio.Task[None]) -> bool:
    error = None if listening.cancelled() else listening.exception()
    return isinstance(error, WebSocketDisconnect) and error.code == 1009


async def one_call(line: WebSocket, customer: str) -> None:
    number = uuid4()
    kitchen = await asyncio.to_thread(RealKitchen, customer, number)
    await asyncio.to_thread(kitchen.begin)
    talk, trace = Talk(kitchen, house.brain), watch.Trace(str(number))
    letters: asyncio.Queue[dict[str, Any]] = asyncio.Queue()

    def tell(speaker: str, text: str) -> None:
        letters.put_nowait({"who": speaker, "text": text})

    one = Call(house.ear, Gate(), house.finished, house.mouth, talk, trace, tell)
    draft = await asyncio.to_thread(kitchen.draft)

    async def speak() -> None:
        """A message every 20 ms, by the clock, and never far ahead. So a stop is a stop."""
        begun, sent, speaking = time.perf_counter(), 0, False
        while one.voice.speaking or one.replies or not talk.over:
            if time.perf_counter() - begun > LONGEST:
                break
            part = one.take(CHUNK)
            if part is not None:
                await line.send_bytes(to_bytes(part))
            elif speaking and one.voice.paused:
                await line.send_json({"stop": True})  # throw away what you haven't played
            speaking = part is not None
            sent += 1
            await asyncio.sleep(max(0, begun + sent * 0.02 - AHEAD - time.perf_counter()))
        await asyncio.sleep(AHEAD + 0.5)
        await letters.put({"end": talk.end or "none"})

    async def write() -> None:
        while True:
            letter = await letters.get()
            if "who" in letter:
                await asyncio.to_thread(kitchen.line, letter["who"], letter["text"])
                letter["slip"] = spoken(talk.slip)
            await line.send_json(letter)
            if "end" in letter:
                await line.close()
                return

    async def listen() -> None:
        while True:
            data = await line.receive_bytes()
            if len(data) > BIGGEST or len(data) % 2:
                raise WebSocketDisconnect(1009)
            one.hear(from_bytes(data))

    one.pick_up(talk.hello(*draft))
    jobs = [asyncio.create_task(job()) for job in (speak, write, listen)]
    done, others = await asyncio.wait(jobs, return_when=asyncio.FIRST_EXCEPTION)
    for job in others:
        job.cancel()
    await asyncio.gather(*jobs, *one.replies, return_exceptions=True)
    await asyncio.to_thread(kitchen.finish, talk.end, one.waits, talk.by)
    trace.end()
    if line.application_state is WebSocketState.CONNECTED:
        await line.close(1009 if too_long(jobs[2]) else 1000)


# --- the kitchen ---
@app.get("/orders")
def orders(who: Cook) -> list[dict[str, Any]]:
    with pool().connection() as db:
        rows = db.execute(
            "SELECT number, slip, address, cents, state, at FROM orders WHERE yes <> 'app'"
            " ORDER BY number DESC LIMIT 20"
        ).fetchall()
    return [row | {"slip": spoken(slip_from(row["slip"]))} for row in rows]


@app.post("/orders/{number}/next")
def next_state(number: int, who: Cook) -> None:
    with pool().connection() as db:
        db.execute(
            "UPDATE orders SET state = CASE state WHEN 'new' THEN 'cooking' ELSE 'on its way' END"
            " WHERE number = %s",
            (number,),
        )


@app.get("/notes")
def notes(who: Cook) -> list[dict[str, Any]]:
    with pool().connection() as db:
        return db.execute(
            "SELECT id, customer, kind, words, at FROM notes WHERE NOT done ORDER BY id"
        ).fetchall()


@app.post("/notes/{note}/done")
def note_done(note: int, who: Cook) -> None:
    with pool().connection() as db:
        db.execute("UPDATE notes SET done = true WHERE id = %s", (note,))


# --- for the people who run it ---
@app.get("/health")
def health() -> dict[str, Any]:
    if not house.ready:
        raise HTTPException(503, "still waking up")
    with pool().connection() as db:
        db.execute("SELECT 1")
    return {
        "status": "ok", "house": settings().color, "version": settings().version[:7],
        "calls": len(house.calls), "closing": house.closing,
    }  # fmt: skip


@app.post("/closing")
def closing(request: Request, on: bool = True) -> dict[str, Any]:
    """No new calls from now on. Only somebody inside this container may say so."""
    if request.client is None or request.client.host != "127.0.0.1":
        raise HTTPException(404)
    house.closing = on
    return {"calls": len(house.calls), "closing": on}


app.mount("/", StaticFiles(directory="web", html=True))  # the page itself, for everybody
