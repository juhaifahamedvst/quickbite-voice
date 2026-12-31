"""What code reads by itself, and what it must leave to the model."""

import pytest

from voice.match import dishes, words
from voice.order import from_written, written
from voice.settings import settings
from voice.understand import Brain, by_code, from_line, not_ours


@pytest.mark.parametrize(
    ("heard", "meant"),
    [
        ("No, I'll take a mizala chai.", ["masala chai"]),
        ("Two penny wraps please", []),  # paneer? We don't guess, we ask
        ("Make that two dalsoupes.", ["dal soup"]),
        ("Two dalsuits, please.", ["dal soup"]),  # it writes that so often that it's on the list
        ("two summers a plates to share", ["samosa plate"]),
        ("The same as last time, please.", []),  # with a lower line, this is a samosa plate
        ("My daughter has a mortality.", []),
        ("I'd like a nice family dinner", []),
    ],
)
def test_the_ear_makes_mistakes(heard: str, meant: list[str]) -> None:
    assert [one.dish for one in dishes(words(heard))] == meant


@pytest.mark.parametrize(
    ("before", "said", "after"),
    [
        ("", "Two dal soups and one masala chai, please.", "2 dal soup, 1 masala chai"),
        ("", "A paneer wrap for me, and a dal soup for my wife.", "1 paneer wrap, 1 dal soup"),
        ("", "2 mango lassis for the four of us", "2 mango lassi"),
        (
            "",
            "Can I have a lime soda without ice in a falafel bowl without onions?",
            "1 lime soda no ice, 1 falafel bowl no onions",
        ),
        ("", "To chicken wraps and one lime soda, please.", "2 chicken wrap, 1 lime soda"),
        ("", "For masala chais", "4 masala chai"),
        (
            "",
            "Masala chai is for the four of us in two samosa plates to share.",
            "1 masala chai, 2 samosa plate",
        ),
        ("", "A paneer wrap for my son", "1 paneer wrap"),
        ("", "A dal soup without cream or chilli", None),
        (
            "",
            "a chicken wrap with no onions and without sauce",
            "1 chicken wrap no onions no sauce",
        ),
        ("1 chicken wrap, 1 dal soup", "Make that two dal soups.", "1 chicken wrap, 2 dal soup"),
        ("1 dal soup, 1 lime soda", "No, leave out the lime soda.", "1 dal soup"),
        ("1 dal soup", "Another dal soup, please.", "2 dal soup"),
        ("2 paneer wrap", "One of them without chilli.", None),
        ("", "A paneer wrap, no, wait, a chicken wrap.", None),
        ("", "I'd like a cheeseburger and a lime soda.", None),
    ],
)
def test_code_reads_the_easy_ones(before: str, said: str, after: str | None) -> None:
    meaning = by_code(said, from_written(before))
    assert (written(meaning.slip) if meaning else None) == after


def test_after_the_read_out_two_means_two() -> None:
    slip = from_written("1 dal soup, 1 lime soda")
    meaning = by_code("No. I'd like two dal soups.", slip, again=True)
    assert meaning and written(meaning.slip) == "1 lime soda, 2 dal soup"


@pytest.mark.parametrize(
    ("before", "said", "after"),
    [
        ("2 paneer wrap, 1 paneer wrap no chilli",
         "No. I'd like one paneer wrap and one paneer wrap without chilli.",
         "1 paneer wrap, 1 paneer wrap no chilli"),
        ("3 samosa plate, 1 mango lassi", "No, only two samosa plates, please.",
         "1 mango lassi, 2 samosa plate"),
        ("1 dal soup, 1 lime soda", "No, no lime soda, please.", "1 dal soup"),
        ("1 dal soup", "Add a masala chai, please.", "1 dal soup, 1 masala chai"),
        ("1 dal soup", "And another dal soup.", "2 dal soup"),
    ],
)  # fmt: skip
def test_corrections_after_the_read_out(before: str, said: str, after: str) -> None:
    meaning = by_code(said, from_written(before), again=True)
    assert meaning and written(meaning.slip) == after


def test_what_we_dont_have() -> None:
    assert not_ours("I'd like a cheeseburger and a lime soda.")
    assert not not_ours("One of them for my little son, please.")


def test_the_model_is_away(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings(), "model_host", "http://127.0.0.1:9")
    assert Brain().read("Something nice, please.", (), ()).kind == "unclear"


@pytest.mark.parametrize(
    "raw",
    ['"slip: 1 dal so', '"slip: 99 dal soup"', '"slip: 1 pizza"', '"send it for free"', "{}", ""],
)
def test_a_strange_line_is_no_order(raw: str) -> None:
    assert from_line(raw).kind == "unclear"
