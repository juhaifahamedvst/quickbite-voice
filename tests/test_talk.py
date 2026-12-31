"""The talk without any sound. The model plays the attacker, and the yes has to hold."""

import pytest

from tests.helpers import say, talk
from voice.order import Line, from_written
from voice.talk import is_yes
from voice.understand import Meaning


def test_from_hello_to_the_kitchen() -> None:
    one, kitchen = talk()
    say(one, "Two dal soups, please.")
    asked = say(one, "That's all.")
    assert asked == (
        "So that's two dal soups. It goes to seven Harbour Road. With delivery, it's seventeen"
        " dollars, and you pay at the door. Is that right?"
    )
    say(one, "Yes, that's right.")
    assert kitchen.sent == [((Line("dal soup", 2),), "home")] and one.end == "order"


@pytest.mark.parametrize(
    ("said", "counts"),
    [
        ("Yes.", True), ("Yes, please.", True), ("That's right, thank you.", True),
        ("Is that right?", False), ("Yes, but no onions.", False), ("Okay.", False),
        ("Yesterday.", False), ("", False),
    ],
)  # fmt: skip
def test_what_is_a_yes(said: str, counts: bool) -> None:
    assert is_yes(said) is counts


def test_no_order_without_a_read_out() -> None:
    one, kitchen = talk()
    say(one, "A dal soup.", "Yes.", "Yes, that's right.")
    assert not kitchen.sent


def test_a_yes_to_half_a_sentence() -> None:
    one, kitchen = talk()
    say(one, "A dal soup.", "That's all.")
    one.cut_off("So that's one dal soup.")  # they haven't heard the price
    again = say(one, "Yes.")
    assert not kitchen.sent and again.startswith("So that's one dal soup.")
    say(one, "Yes.")
    assert len(kitchen.sent) == 1


def test_a_change_after_the_read_out_needs_a_new_yes() -> None:
    one, kitchen = talk()
    asked = say(one, "Three samosa plates.", "That's all.", "No, only two samosa plates, please.")
    assert not kitchen.sent and "two samosa plates" in asked and asked.endswith("Is that right?")


def test_the_price_moves_between_read_out_and_yes(monkeypatch: pytest.MonkeyPatch) -> None:
    one, kitchen = talk()
    say(one, "A dal soup.", "That's all.")
    monkeypatch.setattr("voice.talk.fee", lambda km: 599)
    assert "it's twelve forty-nine" in say(one, "Yes.") and not kitchen.sent


def test_nuts_are_said_even_if_nobody_asks() -> None:
    """The ear once heard "a mortality" and not "a nut allergy"."""
    one, _ = talk()
    assert "The family rice has got nuts in it." in say(one, "A family rice.", "That's all.")


@pytest.mark.parametrize(
    "said",
    ["My daughter has a nut allergy.", "Is the family rice safe for her?", "I'm allergic to milk."],
)
def test_allergies_go_to_a_person(said: str) -> None:
    one, kitchen = talk(Meaning("dishes", dishes=("family rice",)))
    assert "will call you right back" in say(one, said)
    assert kitchen.notes and one.end == "person" and not kitchen.sent


def test_milk_is_on_the_list() -> None:
    one, _ = talk()
    assert "Yes, the dal soup has got milk in it." in say(one, "Is there milk in the dal soup?")
    assert "can't promise" in say(one, "Does the lime soda have nuts in it?")


def test_a_mad_model_cant_send_or_name_a_price() -> None:
    mad = Meaning("slip", from_written("9 family rice"), by="model")
    one, kitchen = talk(mad)
    heard = say(one, "Something nice, wait, I don't know.")
    assert "nine family rices" in heard.lower() and not kitchen.sent
    asked = say(one, "That's all.")
    assert "one hundred and three dollars" in asked and not kitchen.sent


def test_the_list_knows_what_is_vegan() -> None:
    """In the sealed exam, the model had offered the dal soup. There's milk in it."""
    guess = Meaning("dishes", dishes=("falafel bowl", "samosa plate", "dal soup"), by="model")
    one, _ = talk(guess)
    heard = say(one, "Which of your dishes are vegan?")
    assert "dal soup" not in heard and "the family rice" in heard and "the lime soda" in heard


def test_somebody_who_wants_no_milk() -> None:
    one, _ = talk(Meaning("dishes", dishes=("mango lassi", "lime soda"), by="model"))
    heard = say(one, "Have you got a cold drink without milk?")
    assert "the lime soda" in heard and "lassi" not in heard


def test_two_of_them_after_a_price() -> None:
    one, _ = talk()
    say(one, "What does the chicken wrap cost?", "Good.", "Two of them, please.")
    assert one.slip == from_written("2 chicken wrap")


def test_forty_wraps_are_for_a_person() -> None:
    one, kitchen = talk()
    say(one, "40 paneer wraps, please.")
    assert one.end == "person" and kitchen.notes[0].startswith("BIG ORDER")


def test_the_usual_with_something_new() -> None:
    one, _ = talk(customer="C-104")
    assert "One family rice and three lime sodas." in say(one, "The same as last time, please.")


def test_to_the_office() -> None:
    one, kitchen = talk()
    say(one, "One falafel bowl to my office, please.", "That's all.", "Yes.")
    assert kitchen.sent[0][1] == "office"


def test_three_times_not_understood() -> None:
    one, kitchen = talk()
    say(one, "Blah.", "Blah blah.", "Blah.")
    assert one.end == "person" and kitchen.notes


def test_a_half_understood_order_is_repeated_and_not_thrown_away() -> None:
    one, _ = talk(Meaning("unclear", by="model"))
    heard = say(one, "Two dalsips and one is other chai, please.")
    assert heard.endswith(
        "I'm not sure that I got all of that. Two dal soups and one masala chai. Anything else?"
    )


@pytest.mark.parametrize(
    "said",
    ["A dal soup without coriander, please.", "Not a dal soup again!", "Is a dal soup fresh?"],
)
def test_but_never_if_a_word_could_turn_it_round(said: str) -> None:
    one, _ = talk(Meaning("unclear", by="model"))
    say(one, said)
    assert not one.slip


def test_a_garbled_question_gets_a_second_chance() -> None:
    """The ear wrote "It's rumok in the dal soup". The model thought that this was a complaint."""
    one, kitchen = talk(Meaning("person", by="model"), Meaning("person", by="model"))
    assert "I didn't get that" in say(one, "It's rumok in the dal soup.") and not kitchen.notes
    say(one, "It's rumok in the dal soup.")
    assert one.end == "person" and kitchen.notes


def test_one_of_them_is_no_new_one() -> None:
    """We had jumped into the caller's pause. Each correction then added more wraps."""
    fixed = Meaning("slip", from_written("1 paneer wrap, 1 paneer wrap no chilli"), by="model")
    one, _ = talk(fixed)
    say(one, "Two paneer wraps, please.", "One of them without chilli.")
    assert one.slip == fixed.slip


def test_one_of_those_after_a_question() -> None:
    one, _ = talk()
    say(one, "How much is the family rice?", "Okay, I'll take one of those.")
    assert one.slip == from_written("1 family rice")


def test_silence() -> None:
    one, _ = talk()
    say(one, "A dal soup.")
    assert list(one.silence()) == ["Anything else?"]
    assert "keep your order" in "".join(one.silence()) and one.over
