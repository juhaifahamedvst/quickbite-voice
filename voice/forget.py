"""After 30 days, we forget who said what. The orders stay: the tax office wants them.

python -m voice.forget        run it once a day, with the owner's key
"""

import psycopg

from voice.settings import settings

DAYS = 30


def forget(address: str) -> int:
    with psycopg.connect(address, options="-c search_path=shop") as db:
        gone = db.execute(
            "DELETE FROM lines WHERE at < now() - make_interval(days => %s)", (DAYS,)
        ).rowcount
        db.execute("DELETE FROM drafts WHERE at < now() - interval '1 day'")
        db.execute(
            "UPDATE notes SET words = '' WHERE at < now() - make_interval(days => %s)", (DAYS,)
        )
    return gone


if __name__ == "__main__":
    print(forget(settings().database("owner")), "lines forgotten")
