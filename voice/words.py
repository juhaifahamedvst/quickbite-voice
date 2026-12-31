"""Words for the ear. A voice says "eleven fifty", never "11.50" (Chapter 79)."""

ONES = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen"
    " fifteen sixteen seventeen eighteen nineteen"
).split()
TENS = "- - twenty thirty forty fifty sixty seventy eighty ninety".split()
NUMBERS = {word: n for n, word in enumerate(ONES[:13]) if n} | {"a": 1, "an": 1, "another": 1}


def number(n: int) -> str:
    """0 to 999 in words."""
    if n >= 100:
        rest = f" and {number(n % 100)}" if n % 100 else ""
        return f"{ONES[n // 100]} hundred{rest}"
    if n < 20:
        return ONES[n]
    return TENS[n // 10] + (f"-{ONES[n % 10]}" if n % 10 else "")


def money(cents: int) -> str:
    whole, rest = divmod(cents, 100)
    if not rest:
        return f"{number(whole)} dollar{'s' if whole != 1 else ''}"
    return f"{number(whole)} {'oh ' if rest < 10 else ''}{number(rest)}"


def address(text: str) -> str:
    """12 Palm Street becomes "twelve Palm Street"."""
    house, street = text.split(" ", 1)
    return f"{number(int(house))} {street}"


def together(parts: list[str], word: str = "and") -> str:
    """a, b and c"""
    if len(parts) < 2:
        return "".join(parts)
    return f"{', '.join(parts[:-1])} {word} {parts[-1]}"
