"""One phone call. Sound comes in, sound goes out. It knows whose turn it is, and what was heard."""

import asyncio
import re
import time
from collections import deque
from collections.abc import Callable, Iterator
from typing import Protocol

import numpy as np

from voice.ear import Ear
from voice.mouth import Mouth
from voice.sound import Sound
from voice.talk import FIXED
from voice.turns import BARGE, BEGIN, FRAME, LONG, Finished, Gate, Turns
from voice.watch import Trace

NODS = re.compile(r"^(okay|ok|mm-?hmm?|uh-?huh|hmm|right|i see|sure)[.,!]?$", re.IGNORECASE)
PATIENCE = 10.0  # seconds without a word, then we ask once more


class Talks(Protocol):
    over: bool

    def answer(self, text: str) -> Iterator[str]: ...
    def silence(self) -> Iterator[str]: ...
    def complete(self, text: str) -> bool | None: ...
    def cut_off(self, heard: str) -> None: ...


class Voice:
    """What we're saying. The line takes 20 ms at a time, so we know what was heard (Chapter 80)."""

    def __init__(self) -> None:
        self.queue: deque[tuple[str, Sound]] = deque()
        self.at = 0  # samples of the first sentence that are already on the line
        self.said: list[str] = []  # whole sentences that were played since the last turn
        self.paused = False

    @property
    def speaking(self) -> bool:
        return bool(self.queue)

    def take(self, count: int) -> Sound | None:
        if self.paused or not self.queue:
            return None
        text, sound = self.queue[0]
        part = sound[self.at : self.at + count]
        self.at += count
        if self.at >= len(sound):
            self.queue.popleft()
            self.said.append(text)
            self.at = 0
        return np.pad(part, (0, count - len(part)))

    def stop(self) -> str:
        """Drop what wasn't played. Gives back the sentences that were heard to the end."""
        heard = " ".join(self.said)
        self.queue.clear()
        self.at, self.said, self.paused = 0, [], False
        return heard


class Call:
    def __init__(
        self, ear: Ear, gate: Gate, finished: Finished, mouth: Mouth, talk: Talks,
        trace: Trace, tell: Callable[[str, str], None],
    ) -> None:  # fmt: skip
        self.ear, self.gate, self.finished, self.mouth = ear, gate, finished, mouth
        self.talk, self.trace, self.tell = talk, trace, tell
        self.voice, self.turns = Voice(), Turns()
        self.rest = np.zeros(0, dtype=np.float32)  # samples that don't fill a frame yet
        self.ring: deque[Sound] = deque(maxlen=12)  # the newest 0.4 seconds
        self.turn: list[Sound] = []
        self.guess: asyncio.Task[None] | None = None  # listens, and decides if the turn is over
        self.replies: set[asyncio.Task[None]] = set()
        self.one_by_one = asyncio.Lock()  # one answer after the other: the slip has one owner
        self.number = 0  # of the newest turn. Older answers go on quietly
        self.last_word = self.last_sound = time.perf_counter()
        self.waiting, self.turn_end = False, 0.0
        self.waits: list[float] = []  # from the caller's last word to our first sound

    def pick_up(self, hello: Iterator[str]) -> None:
        for sentence in hello:
            self._speak(sentence, self.mouth.say(sentence, sentence in FIXED))

    def _speak(self, sentence: str, sound: Sound) -> None:
        self.tell("agent", sentence)
        self.voice.queue.append((sentence, sound))

    # --- the line calls these two ---
    def take(self, count: int) -> Sound | None:
        part = self.voice.take(count)
        if part is not None:
            self.last_sound = time.perf_counter()
            if self.waiting:
                self.waiting = False
                self.waits.append(self.last_sound - self.turn_end)
        return part

    def hear(self, sound: Sound) -> None:
        self.rest = np.concatenate([self.rest, sound])
        while len(self.rest) >= FRAME:
            self._frame(self.rest[:FRAME])
            self.rest = self.rest[FRAME:]
        quiet = time.perf_counter() - max(self.last_word, self.last_sound)
        if quiet > PATIENCE and not self.replies and not self.turns.talking:
            self.last_word = time.perf_counter()
            self._reply(self.talk.silence)

    # --- whose turn is it? ---
    def _frame(self, frame: Sound) -> None:
        speech = self.gate.speech(frame)
        if speech:
            self.last_word = time.perf_counter()
        (self.turn if self.turns.talking else self.ring).append(frame)
        event = self.turns.feed(speech, BARGE if self.voice.speaking else BEGIN)
        if event == "START":
            self.turn = list(self.ring)
            self.ring.clear()
            self.voice.paused = self.voice.speaking  # be quiet at once, and think afterwards
        elif event == "PAUSE":
            self.turn_end = self.last_word
            self.guess = asyncio.create_task(self._decide(np.concatenate(self.turn)))
        elif event == "GO_ON" and self.guess:
            self.guess.cancel()  # not finished after all: forget this guess

    async def _decide(self, sound: Sound) -> None:
        """Listen while we wait. If the caller goes on, we throw this work away."""
        with self.trace.step("ear", seconds_of_sound=round(len(sound) / 16_000, 1)):
            text, sure = await asyncio.gather(
                asyncio.to_thread(self.ear.hear, sound),
                asyncio.to_thread(self.finished.score, sound),
            )
        over = self.talk.complete(text)
        if not (sure > 0.5 if over is None else over):
            with self.trace.step("wait: are they finished?"):
                while self.turns.talking and self.turns.quiet < LONG - 0.05:
                    await asyncio.sleep(0.02)
        self.turns.reset()
        self.turn = []
        self._turn_is_over(text)

    def _turn_is_over(self, text: str) -> None:
        if not text or (self.voice.paused and NODS.match(text)):
            self.voice.paused = False  # a noise or a nod: we go on where we were
            return
        self.tell("caller", text)
        interrupted, heard = self.voice.speaking, self.voice.stop()
        self.waiting = True

        def answer() -> Iterator[str]:
            if interrupted:
                self.talk.cut_off(heard)
            return self.talk.answer(text)

        self._reply(answer)

    def _reply(self, make: Callable[[], Iterator[str]]) -> None:
        self.number += 1
        task = asyncio.create_task(self._answer(self.number, make))
        self.replies.add(task)
        task.add_done_callback(self.replies.discard)

    async def _answer(self, number: int, make: Callable[[], Iterator[str]]) -> None:
        """If somebody speaks over us, this answer goes on quietly: the slip must be complete."""
        async with self.one_by_one:
            answer = make()
            while True:
                with self.trace.step("think"):
                    sentence = await asyncio.to_thread(next, answer, None)
                if sentence is None:
                    return
                if number == self.number:
                    with self.trace.step("mouth", letters=len(sentence)):
                        sound = await asyncio.to_thread(self.mouth.say, sentence, sentence in FIXED)
                    if number == self.number:
                        self._speak(sentence, sound)
                    else:
                        self.talk.cut_off("")
                else:
                    self.talk.cut_off("")
