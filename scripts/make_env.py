"""Write a .env with fresh passwords. It never overwrites one that's there."""

import secrets
from pathlib import Path

lines = Path(".env.example").read_text(encoding="utf-8").splitlines()
with Path(".env").open("x", encoding="utf-8", newline="\n") as file:  # "x": fail if it exists
    for line in lines:
        print(line + (secrets.token_urlsafe(32) if line.endswith("=") else ""), file=file)
print("wrote .env, and it stays on this computer")
