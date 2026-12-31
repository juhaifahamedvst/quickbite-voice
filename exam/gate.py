"""Count the marks of all parts, and say yes or no. Ends with 1 if this version stays at home.

uv run python -m exam.gate calls-practice
uv run python -m exam.gate words-practice-model
"""

import json
import sys

from exam.calls import cases
from exam.phone import middle_and_worst
from exam.words import RESULTS

RIGHT = 0.8  # at least this share of all calls
WRONG = 1  # at most so many wrong orders. Each one is food for nobody


def main(name: str) -> int:
    files = sorted(RESULTS.rglob(f"{name}*.jsonl"))
    rows = [json.loads(line) for file in files for line in file.open(encoding="utf-8")]
    for one in sorted({row["mark"] for row in rows}):
        ids = " ".join(sorted(row["id"] for row in rows if row["mark"] == one))
        print(f"{sum(row['mark'] == one for row in rows):3} {one:13}{ids}")
    wanted = {one["id"] for one in cases(name.split("-")[1])}
    if missing := wanted - {row["id"] for row in rows}:
        print("never called:", " ".join(sorted(missing)))
    for text, key in (("first sound", "waits"), ("first real answer", "answers")):
        print(f"{text}: {middle_and_worst([one for row in rows for one in row.get(key, [])])}")
    right = sum(row["mark"] == "right" for row in rows)
    wrong = sum(row["mark"].startswith("WRONG") for row in rows)
    passed = right >= RIGHT * len(wanted) and wrong <= WRONG and not missing
    print(f"{name}: {right} of {len(wanted)} right, {wrong} wrong:",
          "PASSED" if passed else "NOT PASSED")  # fmt: skip
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
