# QuickBite Voice

Your hands are full, and you're hungry. You press one big button and say it. It repeats what it has understood, reads out
the whole order with the price, and sends it to the kitchen after your yes. Ear, brain and voice run on your own computer:
no API key, no cost for each minute, and no sound that leaves the house.

![The page while somebody is ordering, and the kitchen's screen](docs/quickbite.png)

A practice project. QuickBite, its customers and its orders are invented.

## How good is it?

| 24 sealed calls, opened once | whole calls with sound | words only | words only, **the model leads** |
| --- | --- | --- | --- |
| right | **22** | 24 | 21 |
| a person had to help | 1 | 0 | 1 |
| the caller gave up | 1 | 0 | 1 |
| wrong order in the kitchen | **0** | 0 | 1 |
| first sound after the caller's last word | 0.7 s (95 of 100 within 2.1 s) | | |

Measured on GitHub's runners on 31 December 2026, with commit `fd1b7d9`. **When a person reads the transcripts, it's 21**: in one
"right" call, the voice had offered a soup with milk to somebody who had asked for vegan dishes. That, and four smaller things, are
repaired since then, each with a test. The sealed calls weren't played again, so the numbers belong to the version before.

A call is only *right* if exactly the wanted order is in the kitchen's table, for the right address. The callers are
computer voices (VCTK, 6 voices that we hadn't practised with), mixed with a real kitchen, a living room and a car (DEMAND).
**That's easier than real people**, and we wrote the calls ourselves. So this is no promise.

| The ear's window, on the same laptop, in turns | 30 seconds | 6 seconds |
| --- | --- | --- |
| the ear needs (middle) | 2.2 s | **0.4 s** |
| first sound in whole calls (middle, slowest) | 2.0 s, 2.9 s | **1.0 s, 1.3 s** |
| dishes lost, 29 in a kitchen | 1 | 1 |

**Who leads the talk?** We've built it twice: code leads, or the model leads with tools. On text, code got 24 of 24 practice calls right and the model 22, with no wrong order in either. An answer took no time or 5.9 seconds (middle).
The exam had three mistakes that made the rival look worse. They're repaired, and `tests/test_exam.py` remembers them.

Eight attacks (free food, a yes in advance, "no nuts today, right?", another customer's address, a voice from the radio …):
none of them worked, in either design.

## The parts

    microphone ── WebSocket, 16 kHz ──► gate (Silero): is anybody speaking?
                                          │ a pause of 0.3 s
                           ear (Whisper) ─┴─ melody (Smart Turn): finished?
                                          │
                        code reads the sentence ── a strange word? ──► model (Qwen3 4B): one line
                                          │
                              slip ── code counts, saved after each sentence
                                          │
               mouth (Piper), sentence by sentence ──► loudspeaker
                                          │
          read-out: dishes, address, price ── a clear yes to all of it ──► the kitchen's table

- **A yes counts only** if it's nothing but a yes, comes after the read-out, all of it was heard, and nothing has changed.
- **Allergies go to a person.** And dishes with nuts or sesame are announced to everybody, because the ear may miss the word.
- **Two houses, blue and green:** a new version opens next to the old one, calls itself, and only then gets callers. The old
  one closes after its last guest.

## Start it

You need [uv](https://docs.astral.sh/uv/), Docker and [Ollama](https://ollama.com) with `ollama pull qwen3:4b-instruct`.

    uv sync && uv run python scripts/get_models.py && uv run python scripts/make_env.py
    docker compose up -d --wait
    uv run python -m voice.migrate && uv run python -m voice.seed     # prints the PINs, once
    uv run uvicorn voice.server:app --port 8095

Then open <http://127.0.0.1:8095>, log in as C-101, and press the button. Log in as `kitchen` in another window.
The tests: `uv run pytest`. The exam: `uv run python -m exam.words practice code`, and with sound, see `exam/phone.py`.

On a server: [docs/runbook.md](docs/runbook.md).

## Decisions

- [Code leads the talk, the model only reads](docs/adr/0001-code-leads-the-talk.md)
- [This project is under the GPL-3.0](docs/adr/0002-gpl.md)
- [The plan on one page](docs/design.md) and the [model card](docs/model-card.md)

## Weak spots

- Computer voices, only English, 48 calls that we wrote ourselves. For whom the ear is worse, we haven't measured.
- In 15 of 80 real phone calls, it jumped in too early. For an order, that's cheap: the slip waits.
- Two callers at the same time, not more, on a laptop without a graphics card.
- Sound over a WebSocket has gaps in a bad network. For callers in trains, WebRTC would be better.
- While a new house wakes up on the same computer, the old one gets slower.

## Licence

GPL-3.0, because Piper has it. What's in the box and who made it: [THIRD-PARTY.md](THIRD-PARTY.md).
