# When something is wrong

All commands run in the project's folder on the server.
`dc` is short for `docker compose -f compose.prod.yaml --env-file .env --env-file release.env`.

**The first day**
1. `python3 scripts/make_env.py`, then `SECURE_COOKIE=true` in `.env`.
2. `docker compose -f compose.prod.yaml --env-file .env run --rm fetch-model`
3. `python3 scripts/deploy.py ghcr.io/…/app@sha256:…`
4. `dc run --rm office python -m voice.seed` prints the PINs, once.

**Nobody gets through.** `curl http://127.0.0.1:8096/health`. No answer: `dc ps -a`, then `dc logs --tail 50
front blue green`. "closing" is true: a release was stopped in the middle. Say
`dc exec blue python -m voice.closing open`.

**"All lines are busy" all the time.** `/health` says how many are on the line. If it's nobody, start the
house again. If it's true, look at the next point.

**Answers come late.** `python3 scripts/timeline.py`. A long `ear`: the computer has too much to do. A long
`think`: the model. Is somebody else using it? `dc exec model ollama ps`.

**A wrong order is in the kitchen.** Look for the call in `shop.lines`: what did the ear write, and what did
we read out? Then write a test with exactly this sentence, and repair it after that.

**Back to the old version.** `python3 scripts/deploy.py --back`. Calls that are running aren't cut off.

**Each night:** `python3 scripts/backup.py make` and `dc run --rm office python -m voice.forget`.
**Each month:** `python3 scripts/backup.py test`.

People: Daniel Osei (the server), 555-0141. Farah Siddiqui (orders, complaints), 555-0144.
