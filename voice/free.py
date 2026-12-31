"""The other way: the model leads the talk, and it has tools. The rules in the tools are the same.

Only for the comparison in the exam. The kitchen, the menu, the fee and the yes are ours, too.
"""

import re
from collections.abc import Iterator
from typing import Any

from voice.guard import problem
from voice.menu import fee, menu
from voice.order import Line, Slip, cents, mark, spoken, tidy, too_many
from voice.settings import settings
from voice.talk import ALLERGY, DANGER, HELLO, MOMENT, PERSON, RIGHT, Kitchen, facts, is_yes
from voice.understand import THINGS

FOOD = "\n".join(
    f"- {d.id}: {d.about}. {d.cents / 100:.2f}. Contains: {', '.join(d.allergens) or 'nothing'}."
    for d in menu().values()
)
SYSTEM = f"""You take food orders for QuickBite on the phone. You speak, so use one or two short \
sentences, no lists, no symbols. The menu of the kitchen Green Bowl:
{FOOD}
1. Use set_dish for each dish that the customer wants, changes or doesn't want any more.
2. After each change, say what you've noted, and ask: Anything else?
3. When the customer has finished, call read_order. It reads the order out and asks if it's right.
4. Only after their yes, call send_order.
5. For complaints, allergies, or if they want a person, call get_person.
Never invent dishes or prices."""


def tool(name: str, about: str, **fields: dict[str, Any]) -> dict[str, Any]:
    shape = {"type": "object", "properties": fields, "required": list(fields)}
    return {
        "type": "function",
        "function": {"name": name, "description": about, "parameters": shape},
    }


TOOLS = [
    tool(
        "set_dish", "Write how many of one dish are on the order now. 0 takes it off.",
        dish={"type": "string", "enum": list(menu())},
        number={"type": "integer", "description": "how many in all, not how many more"},
        without={"type": "string", "description": f"one of {', '.join(THINGS)}, or empty"},
    ),
    tool("last_order", "The customer wants the usual, or the same as last time."),
    tool("to_office", "The food goes to the customer's office and not to their home."),
    tool("read_order", "Read the whole order, the address and the price to the customer."),
    tool("send_order", "Send it to the kitchen. Works only after read_order and a clear yes."),
    tool("get_person", "A person from QuickBite calls back."),
]  # fmt: skip


AGAIN = "I'm sorry, could you say that again?"


class FreeTalk:
    def __init__(self, kitchen: Kitchen) -> None:
        from ollama import Client

        self.kitchen, self.to = kitchen, "home"
        self.slip: Slip = ()
        self.client = Client(host=settings().model_host, timeout=90)
        self.messages: list[Any] = [
            {"role": "system", "content": SYSTEM},
            {"role": "assistant", "content": HELLO},
        ]
        self.read_out, self.heard_all, self.yes = "", True, False
        self.facts: list[str] = []
        self.over, self.end = False, ""
        self.by: list[str] = []
        self.stopped: list[str] = []  # sentences that didn't get past the guard

    def complete(self, text: str) -> bool | None:
        return None

    def cut_off(self, heard: str) -> None:
        self.heard_all = all(fact in heard for fact in self.facts)

    def answer(self, text: str) -> Iterator[str]:
        if DANGER.search(text.lower()):  # the same rule for both: no model talks about allergies
            self.kitchen.note("ALLERGY", text)
            self.over, self.end = True, "person"
            yield ALLERGY
            return
        yield MOMENT
        self.yes = is_yes(text)
        self.messages.append({"role": "user", "content": text})
        for _ in range(5):
            reply = self.client.chat(
                settings().model, self.messages, tools=TOOLS, keep_alive=-1,
                options={"temperature": 0, "seed": 7, "num_ctx": 4096, "num_predict": 150},
            )  # fmt: skip
            self.by.append("model")
            self.messages.append(reply.message)
            for call in reply.message.tool_calls or []:
                answer, aloud = self.use(call.function.name, dict(call.function.arguments))
                self.messages.append({"role": "tool", "content": answer})
                if aloud:  # these sentences come from code, in both ways
                    self.messages.append({"role": "assistant", "content": aloud})
                    yield aloud
                    return
            if not reply.message.tool_calls:
                said = reply.message.content or AGAIN
                if why := problem(said):  # the last check before the voice speaks
                    self.stopped.append(f"{why}: {said}")
                    said = AGAIN
                self.read_out = ""  # a yes to the model's own words is no yes to the slip
                yield said
                return
        yield AGAIN

    def use(self, name: str, form: dict[str, Any]) -> tuple[str, str]:
        """What the model hears, and what the customer hears."""
        if name == "set_dish":
            return self.set_dish(form), ""
        if name == "last_order":
            self.put(self.kitchen.last_order())
            return self.now(), ""
        if name == "to_office":
            if "office" not in self.kitchen.addresses():
                return "This customer has no office address.", ""
            self.to = "office"
            return "It goes to the office.", ""
        if name == "read_order":
            if not self.slip:
                return "The order is empty.", ""
            return "It was read to the customer. Wait for the yes.", self.read()
        if name == "send_order":
            if not (self.yes and self.heard_all and self.read_out == self.mark()):
                return "Not sent: first read_order, then a clear yes from the customer.", ""
            self.kitchen.send(self.slip, self.to, self.total(), self.read_out)
            self.over, self.end = True, "order"
            return "Sent.", "Thank you. The kitchen has got your order. Goodbye."
        if name == "get_person":
            self.kitchen.note("PERSON", str(self.messages[-2]))
            self.over, self.end = True, "person"
            return "A person calls back.", PERSON
        return f"There's no tool {name}.", ""

    def set_dish(self, form: dict[str, Any]) -> str:
        dish, number = form.get("dish"), form.get("number")
        if dish not in menu():
            return f"We don't have {dish}. The dishes are: {', '.join(menu())}."
        if not isinstance(number, int) or number < 0:
            return "number must be 0 or more."
        less = tuple(x for x in THINGS if re.search(rf"\b{x}\b", str(form.get("without", ""))))
        others = [one for one in self.slip if (one.dish, one.without) != (dish, less)]
        slip = tidy([*others, Line(dish, number, less)])
        if too_many(slip):
            return "That's too many. Call get_person."
        self.put(slip)
        return self.now()

    def put(self, slip: Slip) -> None:
        self.slip, self.read_out = slip, ""

    def now(self) -> str:
        return f"The order is now: {spoken(self.slip) or 'empty'}."

    def total(self) -> int:
        return cents(self.slip) + fee(self.kitchen.addresses()[self.to][1])

    def mark(self) -> str:
        return mark(self.slip, self.kitchen.addresses()[self.to][0], self.total())

    def read(self) -> str:
        street = self.kitchen.addresses()[self.to][0]
        self.facts = facts(self.slip, street, self.total())
        self.read_out, self.heard_all = self.mark(), True
        return " ".join([*self.facts, RIGHT])
