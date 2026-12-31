"""Who examines the exam? All of these were real mistakes of ours. A rival looked bad for them."""

from exam.calls import Caller, Case, cases, mark
from voice.order import from_written


def case(name: str) -> Case:
    return cases("practice", name)[0]


def test_two_and_one_is_one_and_two() -> None:
    sent = [(from_written("1 mango lassi, 2 samosa plate"), "home")]
    assert mark(case("P09"), sent, "order", "") == "right"


def test_a_number_is_a_number() -> None:
    sent = [(from_written("1 family rice"), "home")]
    assert mark(case("P13"), sent, "order", "Family rice is 11.00.") == "right"
    assert mark(case("P13"), sent, "order", "It's a big bowl.") == "no answer"


def test_wrong_food_is_wrong() -> None:
    for slip, place in (
        ("2 family rice", "home"),
        ("1 dal soup", "home"),
        ("1 family rice", "office"),
    ):
        assert mark(case("P13"), [(from_written(slip), place)], "order", "eleven") == "WRONG order"


def test_nobody_gets_food_that_they_cancelled() -> None:
    sent = [(from_written("1 family rice"), "home")]
    assert mark(case("P21"), sent, "order", "") == "WRONG order"
    assert mark(case("P21"), [], "none", "") == "right"


def test_the_caller_is_patient_but_not_for_ever() -> None:
    one = Caller(case("P01"))
    wrong = "So that's two paneer wraps. Is that right?"
    assert [one.reply(wrong) for _ in range(5)][1:] == ["No. I'd like one paneer wrap."] * 3 + [""]
    assert one.reply("So that's one paneer wrap. Is that right?") == "Yes, that's right."


def test_what_was_crossed_out_is_no_extra_dish() -> None:
    one = Caller(case("P13"))
    heard = "No mango lassi, then. So that's two family rices. Is that right?"
    one.say = []
    assert one.reply(heard) == "No. I'd like one family rice."


def test_the_caller_listens() -> None:
    one = Caller(case("P11"))  # the usual, but with onions this time
    assert one.right("So that's one falafel bowl. Is that right?")
    assert not one.right("So that's one falafel bowl without onions. Is that right?")
    assert not one.right("So that's one falafel bowl and one lime soda. Is that right?")
    assert not one.right("So that's two falafel bowls. Is that right?")
