"""Tell the house next to this program: no new calls, but let everybody finish.

python -m voice.closing        then it prints how many are still on the line
python -m voice.closing open   take calls again
"""

import sys
import urllib.request

if __name__ == "__main__":
    on = "false" if "open" in sys.argv else "true"
    door = f"http://127.0.0.1:8000/closing?on={on}"
    with urllib.request.urlopen(door, data=b"", timeout=5) as answer:  # noqa: S310
        print(answer.read().decode())
