"""Bring a new version, and let every caller finish. The new house opens before the old one closes.

uv run python scripts/deploy.py ghcr.io/you/quickbite-voice/app@sha256:…
uv run python scripts/deploy.py --back
"""

import json
import re
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

LOG = Path("releases.jsonl")  # which house got which box, and when. The last line is live
NOW = Path("release.env")  # the boxes in both houses, for everybody who works on the server
LIVE = Path("front/live.conf")  # to which house the front door leads
PATIENCE = 600  # seconds. No call is longer than eight minutes
OTHER = {"blue": "green", "green": "blue"}
FILES = ["-f", "compose.prod.yaml", "--env-file", ".env", "--env-file", str(NOW)]


def compose(*words: str, quiet: bool = False) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["docker", "compose", *FILES, *words],
        capture_output=quiet, text=True, encoding="utf-8",
    )  # fmt: skip


def releases() -> list[dict[str, str]]:
    lines = LOG.read_text(encoding="utf-8").splitlines() if LOG.exists() else []
    return [json.loads(line) for line in lines]


def lead_to(house: str) -> bool:
    """New callers go to this house from now on. Calls that are running stay where they are."""
    sign = f"zone house 64k; resolver 127.0.0.11 valid=5s; server {house}:8000 resolve;"
    LIVE.write_text(f"upstream house {{ {sign} }}\n", encoding="utf-8", newline="\n")
    if compose("ps", "-q", "front", quiet=True).stdout.strip():
        test = compose("exec", "-T", "front", "nginx", "-c", "/etc/nginx/front/nginx.conf", "-t",
                       quiet=True)  # fmt: skip
        return test.returncode == 0 and not compose(
            "exec", "-T", "front", "nginx", "-c", "/etc/nginx/front/nginx.conf", "-s", "reload",
            quiet=True,
        ).returncode  # fmt: skip
    return compose("up", "-d", "--no-deps", "front", quiet=True).returncode == 0


def let_them_finish(house: str) -> None:
    """No new calls in the old house. When the last caller has said goodbye, the light goes out."""
    begun, last = time.monotonic(), -1
    while time.monotonic() - begun < PATIENCE:
        answer = compose("exec", "-T", house, "python", "-m", "voice.closing", quiet=True)
        calls = json.loads(answer.stdout)["calls"] if answer.returncode == 0 else 0
        if calls != last:
            print(f"{house}: {calls} on the line")
            last = calls
        if calls == 0:
            break
        time.sleep(2)
    compose("stop", house, quiet=True)
    print(f"{house} is closed, {time.monotonic() - begun:.0f} s after the last new call")


def main(wish: str) -> int:
    before = releases()
    live = before[-1] if before else None
    if wish == "--back":
        others = [one["image"] for one in before if live and one["image"] != live["image"]]
        if not others:
            print("there's nothing to go back to")
            return 1
        wish = others[-1]
    if not re.search(r"@sha256:[0-9a-f]{64}$", wish):
        print("only an image with its fingerprint (@sha256:…), never a name like :latest")
        return 1
    house = OTHER[live["house"]] if live else "blue"
    boxes = {house: wish} | ({live["house"]: live["image"]} if live else {})
    lines = [f"{name.upper()}={image}" for name, image in boxes.items()]
    NOW.write_text("\n".join([*lines, f"NEXT={wish}"]) + "\n", encoding="utf-8")
    started = time.monotonic()
    if live:
        subprocess.run([sys.executable, "scripts/backup.py", "make"], check=True)
    ok = compose("up", "-d", "--wait", "db", "model", quiet=True).returncode == 0
    ok = ok and compose("run", "--rm", "office", quiet=True).returncode == 0
    ok = ok and compose("up", "-d", "--wait", "--no-deps", house, quiet=True).returncode == 0
    if not ok:
        print(f"{house} doesn't open:")
        print(compose("logs", "--no-log-prefix", "--tail", "3", house, quiet=True).stdout.strip())
        compose("stop", house, quiet=True)
        print("nothing has changed for the callers" if live else "nobody was there before")
        return 1
    print(f"{house} is open after {time.monotonic() - started:.0f} s. It has called itself")
    if not lead_to(house):
        print("the front door didn't take the new address")
        return 1
    line = {"at": datetime.now(UTC).isoformat(timespec="seconds"), "house": house, "image": wish}
    with LOG.open("a", encoding="utf-8") as file:
        print(json.dumps(line), file=file)
    if live:
        let_them_finish(live["house"])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
