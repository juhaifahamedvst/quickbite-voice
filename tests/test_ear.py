"""The ear itself is tested in exam/ear.py, with sound. Here, it's only about what it writes."""

import pytest

from voice.ear import HINT, once
from voice.menu import menu


@pytest.mark.parametrize(
    ("heard", "text"),
    [
        ("No, I'd like two lassis and one soup. No, I'd like two lassis and one soup.",
         "No, I'd like two lassis and one soup."),
        ("No, I'd like two lassis and one soup. No, I'd like two lassis and one",
         "No, I'd like two lassis and one soup."),
        ("No. No. One dal soup, please.", "No. No. One dal soup, please."),
        ("One dal soup. One dal soup, please.", "One dal soup. One dal soup, please."),
        ("Two dal soups. And one masala chai for my wife.",
         "Two dal soups. And one masala chai for my wife."),
        ("", ""),
    ],
)  # fmt: skip
def test_a_sentence_that_was_heard_twice(heard: str, text: str) -> None:
    assert once(heard) == text


def test_the_ear_knows_the_menu_and_the_word_that_matters_most() -> None:
    assert all(dish in HINT for dish in menu())
    assert HINT.endswith("A nut allergy.")
