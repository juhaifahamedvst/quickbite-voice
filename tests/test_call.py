"""One call with pretend parts: who speaks, who stops, and what was really heard?"""

import asyncio
from typing import Any

import numpy as np

from tests.helpers import PretendEar, PretendGate, PretendMelody, PretendMouth, talk
from voice.call import Call
from voice.sound import RATE
from voice.watch import Trace

CHUNK = RATE // 50


def new_call(one: Any, *heard: str) -> tuple[Call, list[tuple[str, str]]]:
    log: list[tuple[str, str]] = []
    parts: Any = PretendEar(heard), PretendGate(), PretendMelody(), PretendMouth()
    return Call(*parts, one, Trace("test"), lambda who, text: log.append((who, text))), log


async def line(call: Call, seconds: float, loud: bool) -> int:
    """So long, the line sends speech or silence, and takes what we say."""
    played = 0
    for _ in range(int(seconds * 50)):
        call.hear(np.full(CHUNK, 0.5 if loud else 0.0, dtype=np.float32))
        played += call.take(CHUNK) is not None
        await asyncio.sleep(0.004)  # five times quicker than a real call
    return played


def test_a_whole_call() -> None:
    async def run() -> None:
        one, kitchen = talk()
        call, log = new_call(one, "Two dal soups, please.", "That's all.", "Yes, please.")
        for _ in range(3):
            await line(call, 1.0, loud=True)
            await line(call, 6.0, loud=False)
        assert kitchen.sent and [who for who, _ in log].count("caller") == 3
        assert len(call.waits) == 3

    asyncio.run(run())


def test_a_click_is_no_turn() -> None:
    async def run() -> None:
        one, _ = talk()
        call, log = new_call(one, "Never heard.")
        await line(call, 0.05, loud=True)
        await line(call, 2.0, loud=False)
        assert not log

    asyncio.run(run())


def test_we_stop_when_somebody_speaks() -> None:
    async def run() -> None:
        one, kitchen = talk()
        call, _ = new_call(one, "Two dal soups.", "That's all.", "Yes.")
        await line(call, 1.0, loud=True)
        await line(call, 3.0, loud=False)
        await line(call, 1.0, loud=True)
        while not call.voice.speaking:
            await line(call, 0.1, loud=False)
        await line(call, 0.3, loud=False)  # the first words of the read-out, and then:
        await line(call, 1.0, loud=True)
        assert call.voice.paused or not call.voice.speaking
        await line(call, 4.0, loud=False)
        assert not kitchen.sent  # a yes to half a read-out

    asyncio.run(run())


def test_a_nod_doesnt_stop_us() -> None:
    async def run() -> None:
        one, _ = talk()
        call, log = new_call(one, "Mm-hmm.")
        call.pick_up(one.hello())
        await line(call, 0.1, loud=False)
        await line(call, 0.4, loud=True)
        played = await line(call, 2.0, loud=False)
        assert played and [who for who, _ in log] == ["agent"]

    asyncio.run(run())
