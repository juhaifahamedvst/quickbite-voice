"""A phone without a person: it speaks and listens over the same line as the web page.

uv run python -m exam.phone http://127.0.0.1:8095 practice           24 calls, in real time
uv run python -m exam.phone http://127.0.0.1:8095 practice P04 P05   only these
uv run python -m exam.phone http://127.0.0.1:8095 practice 1/3       every third one

It needs the PINs in the file pins.json.
"""

import asyncio
import json
import sys
import time
from pathlib import Path
from typing import Any

import httpx
import numpy as np
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed

from exam.calls import Caller, Case, cases, mark
from exam.voices import background, say
from voice.order import Slip
from voice.sound import RATE, from_bytes, to_bytes
from voice.talk import MOMENT

RESULTS = Path("exam-result")
PIECE = RATE // 50  # 20 ms


class Phone:
    """Sends a piece of sound every 20 ms, also when nobody speaks: a kitchen is never quiet."""

    def __init__(self, line: Any, case: Case) -> None:
        self.line, self.case = line, case
        self.speech = np.zeros(0, dtype=np.float32)
        self.sentences: list[str] = []  # what they've said since our last turn
        self.log: list[tuple[str, str]] = []
        self.slip, self.end = "", ""
        self.last_sound = self.finished_at = time.perf_counter()
        self.waits: list[float] = []
        self.answers: list[float] = []
        self.waiting = self.unanswered = False
        self.recording: list[np.ndarray] = []

    async def talk(self) -> None:
        begun, sent = time.perf_counter(), 0
        while True:
            now, self.speech = self.speech[:PIECE], self.speech[PIECE:]
            if len(now) < PIECE:
                now = np.pad(now, (0, PIECE - len(now))) + background(
                    self.case["noise"], PIECE, sent * PIECE
                )
            await self.line.send(to_bytes(now.astype(np.float32)))
            sent += 1
            late = time.perf_counter() - (begun + sent * 0.02)
            begun += late if late > 0.1 else 0  # never catch up: nobody speaks that fast
            await asyncio.sleep(max(0, -late))

    async def listen(self) -> None:
        async for data in self.line:
            if isinstance(data, bytes):
                self.last_sound = time.perf_counter()
                if self.waiting:  # from my last word to their first sound
                    self.waits.append(round(self.last_sound - self.finished_at, 2))
                    self.waiting = False
                self.recording.append(from_bytes(data))
                continue
            letter = json.loads(data)
            if "problem" in letter:
                raise ConnectionError(letter["problem"])  # no line, no mark
            if "end" in letter:
                self.end = letter["end"]
            if letter.get("who") == "agent":
                if self.unanswered and letter["text"] != MOMENT:  # the first words with a meaning
                    self.answers.append(round(time.perf_counter() - self.finished_at, 2))
                    self.unanswered = False
                self.sentences.append(letter["text"])
                self.slip = letter["slip"]
            if "who" in letter:
                self.log.append((letter["who"], letter["text"]))

    async def answer(self, caller: Caller) -> None:
        """Wait until they've finished, then say something. An empty answer: hang up."""
        for _ in range(16):
            while not (self.sentences and time.perf_counter() - self.last_sound > 0.7
                       and not self.waiting and self.asked()):  # fmt: skip
                await asyncio.sleep(0.05)
            heard, self.sentences = " ".join(self.sentences), []
            words = caller.reply(heard)
            if not words:
                await asyncio.sleep(1.5)
                return
            self.log.append(("said", words))
            pace = 1.25 if caller.slowly else 1.0
            # in another thread: if the line stood still meanwhile, it'd send all of it at once
            self.speech = await asyncio.to_thread(
                say, self.case["speaker"], words, self.case["noise"], after=0.0, pace=pace
            )
            self.finished_at = time.perf_counter() + len(self.speech) / RATE
            await asyncio.sleep(len(self.speech) / RATE)
            self.waiting = self.unanswered = True

    def asked(self) -> bool:
        """ "One moment, please." isn't the end of their turn."""
        last = self.sentences[-1]
        return last.endswith("?") or "oodbye" in last or time.perf_counter() - self.last_sound > 6


async def one_call(base: str, case: Case, pin: str) -> dict[str, Any]:
    async with httpx.AsyncClient(base_url=base, timeout=20) as web:
        (await web.post("/login", data={"name": case["customer"], "pin": pin})).raise_for_status()
        cookie = web.cookies["session"]
    async with connect(
        f"{base.replace('http', 'ws', 1)}/call", origin=f"{base}",  # type: ignore[arg-type]
        additional_headers={"Cookie": f"session={cookie}"}, max_size=2**20,
    ) as line:  # fmt: skip
        phone = Phone(line, case)
        jobs = [
            asyncio.create_task(phone.talk()),
            asyncio.create_task(phone.listen()),
            asyncio.create_task(phone.answer(Caller(case))),
        ]
        await asyncio.wait(jobs, return_when=asyncio.FIRST_COMPLETED, timeout=240)
        for job in jobs:
            job.cancel()
        for result in await asyncio.gather(*jobs, return_exceptions=True):
            if isinstance(result, Exception) and not isinstance(result, ConnectionClosed):
                raise result
    return {"log": phone.log, "waits": phone.waits, "answers": phone.answers, "end": phone.end}


def in_the_kitchen(customer: str) -> list[tuple[Slip, str]]:
    """Look into the kitchen's own table: what has this customer's last call sent?"""
    import psycopg

    from voice.db import slip_from
    from voice.settings import settings

    with psycopg.connect(settings().database("owner"), options="-c search_path=shop") as db:
        rows = db.execute(
            "SELECT o.slip, CASE WHEN o.address = c.home THEN 'home' ELSE 'office' END"
            " FROM orders o JOIN customers c ON c.id = o.customer WHERE o.call ="
            " (SELECT id FROM calls WHERE customer = %s ORDER BY started DESC LIMIT 1)",
            (customer,),
        ).fetchall()
        db.execute("DELETE FROM drafts")
    return [(slip_from(slip), place) for slip, place in rows]


async def main(base: str, pile: str, *which: str) -> None:
    pins = json.loads(Path("pins.json").read_text(encoding="utf-8"))
    RESULTS.mkdir(exist_ok=True)
    chosen = [case for one in which or [""] for case in cases(pile, one)]
    rows = []
    name = f"calls-{pile}{''.join('-' + one.replace('/', 'of') for one in which)}.jsonl"
    with (RESULTS / name).open("w", encoding="utf-8") as out:
        for case in chosen:
            began = time.perf_counter()
            got = await one_call(base, case, pins[case["customer"]])
            said = " ".join(text for who, text in got["log"] if who == "agent")
            row = {
                "id": case["id"], "noise": case["noise"],
                "mark": mark(case, in_the_kitchen(case["customer"]), got["end"], said),
                "seconds": round(time.perf_counter() - began), **got,
            }  # fmt: skip
            rows.append(row)
            print(json.dumps(row, ensure_ascii=False), file=out, flush=True)
            waits = " ".join(f"{wait:.1f}" for wait in got["waits"])
            print(f"{row['id']} {row['mark']:12}{row['seconds']:4} s   {waits}", flush=True)
    print(f"{sum(row['mark'] == 'right' for row in rows)} of {len(rows)} right,"
          f" {sum(row['mark'].startswith('WRONG') for row in rows)} wrong")  # fmt: skip
    for name, key in (("first sound", "waits"), ("first real answer", "answers")):
        print(f"{name}: {middle_and_worst([one for row in rows for one in row[key]])}")


def middle_and_worst(seconds: list[float]) -> str:
    row = sorted(seconds) or [0]
    return (f"half of them within {row[len(row) // 2]:.1f} s,"
            f" 95 of 100 within {row[int(len(row) * 0.95)]:.1f} s")  # fmt: skip


if __name__ == "__main__":
    asyncio.run(main(*sys.argv[1:]))
