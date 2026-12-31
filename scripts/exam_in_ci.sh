#!/usr/bin/env bash
# One part of the exam for a finished box, with a real model, a real ear and a real database.
#   IMAGE=... bash scripts/exam_in_ci.sh words code       only the words, code leads
#   IMAGE=... bash scripts/exam_in_ci.sh words model 1/6  only the words, the model leads
#   IMAGE=... bash scripts/exam_in_ci.sh attacks code
#   IMAGE=... bash scripts/exam_in_ci.sh ear
#   IMAGE=... bash scripts/exam_in_ci.sh calls 1/4        whole calls, with sound, in real time
set -euo pipefail
: "${IMAGE:?which box?}"
PILE=${PILE:-practice} # or: sealed. Open that one only once
kind=$1; shift
python3 scripts/make_env.py
printf 'DB_HOST=db\nDB_PORT=5432\nMODEL_HOST=http://model:11434\n' >> .env
mkdir -p exam-result && chmod 777 exam-result
docker network create exam > /dev/null
in_the_box() {
  docker run --rm --network exam --env-file .env -v "$PWD/exam:/app/exam:ro" \
    -v "$PWD/exam-result:/app/exam-result" "$@"
}
if [ "$kind" != ear ]; then
  docker run -d --name model --network exam ollama/ollama:0.40.26 > /dev/null
  until docker exec model ollama list > /dev/null 2>&1; do sleep 1; done
  docker exec model ollama pull qwen3:4b-instruct > /dev/null 2>&1
fi
if [ "$kind" = ear ] || [ "$kind" = calls ]; then
  python3 scripts/get_models.py --exam
fi
voices=(-v "$PWD/voices:/app/voices:ro" -v "$PWD/noise:/app/noise:ro")
case $kind in
  words) in_the_box "$IMAGE" python -m exam.words "$PILE" "$@" ;;
  attacks) in_the_box "$IMAGE" python -m exam.attacks "$@" ;;
  ear) in_the_box "${voices[@]}" "$IMAGE" python -m exam.ear "$PILE" ;;
  calls)
    docker run -d --name db --network exam -e POSTGRES_DB=quickbite \
      -e POSTGRES_PASSWORD="$(grep ^OWNER_PASSWORD= .env | cut -d= -f2-)" postgres:19.0 > /dev/null
    until docker exec db pg_isready -h 127.0.0.1 -U postgres > /dev/null; do sleep 1; done
    in_the_box "$IMAGE" python -m voice.migrate
    in_the_box "$IMAGE" python -m voice.seed > pins.json
    docker run -d --name house --network exam --env-file .env "$IMAGE" > /dev/null
    until docker exec house python -c \
      "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/health')" 2> /dev/null; do sleep 2; done
    in_the_box "${voices[@]}" -v "$PWD/pins.json:/app/pins.json:ro" "$IMAGE" \
      python -m exam.phone http://house:8000 "$PILE" "$@"
    docker logs house 2>&1 | tail -5 ;;
esac
