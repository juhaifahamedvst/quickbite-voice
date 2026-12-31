"""One call on one page: who took how long, turn by turn?

uv run python scripts/timeline.py                          the newest call in traces/
uv run python scripts/timeline.py --folder server-traces
"""

import argparse
import json
from pathlib import Path
from typing import Any

WIDTH = 20
OURS = ("ear", "wait", "think", "mouth")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--folder", type=Path, default=Path("traces"))
    lines = [
        json.loads(line)
        for file in sorted(parser.parse_args().folder.glob("*.jsonl"))
        for line in file.read_text(encoding="utf-8").splitlines()
    ]
    newest = max((one for one in lines if one["step"] == "call"), key=lambda one: one["start"])
    spans: list[dict[str, Any]] = sorted(
        (one for one in lines if one["trace"] == newest["trace"] and one["step"].startswith(OURS)),
        key=lambda one: one["start"],
    )
    print(f"call {newest['about']['call'][:8]}, {newest['seconds']:.0f} s")
    turn: list[dict[str, Any]] = []
    for one in [*spans, None]:
        if turn and (one is None or (one["step"] == "ear" and turn[-1]["step"] != "ear")):
            show(turn, newest["start"])
            turn = []
        if one:
            turn.append(one)


def show(turn: list[dict[str, Any]], begin: float) -> None:
    first = turn[0]["start"]
    whole = max(one["start"] + one["seconds"] for one in turn) - first + 0.001
    print(f"\nafter {first - begin:.1f} s: {whole:.1f} s of work")
    for one in turn:
        if one["seconds"] < 0.02:
            continue
        left = min(round((one["start"] - first) / whole * WIDTH), WIDTH - 1)
        long = max(1, round(one["seconds"] / whole * WIDTH))
        bar = " " * left + "█" * min(long, WIDTH - left)
        name = one["step"].split(":")[0]
        print(f"  {name:6}{one['seconds']:5.2f} s  {bar}")


if __name__ == "__main__":
    main()
