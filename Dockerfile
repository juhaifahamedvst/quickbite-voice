# syntax=docker/dockerfile:1
# One image with everything in it: the ear, the melody and the voice. Only the brain is outside.
FROM python:3.14.10-slim-trixie AS build
COPY --from=ghcr.io/astral-sh/uv:0.13.10 /uv /bin/
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_NO_DEV=1 UV_PYTHON_DOWNLOADS=0
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked

FROM python:3.14.10-slim-trixie AS models
WORKDIR /app
COPY scripts/get_models.py scripts/get_models.py
RUN python scripts/get_models.py

FROM python:3.14.10-slim-trixie AS runtime
ARG VERSION=dev
ENV PYTHONUNBUFFERED=1 PATH="/app/.venv/bin:$PATH" VERSION=$VERSION HF_HUB_OFFLINE=1
RUN useradd --system --uid 10001 --no-log-init waiter && install -d -o waiter /app/traces
WORKDIR /app
COPY --from=build /app/.venv /app/.venv
COPY --from=models /app/models /app/models
COPY --from=models /app/voices /app/voices
COPY LICENSE THIRD-PARTY.md ./
COPY data data
COPY migrations migrations
COPY web web
COPY voice voice
USER 10001
CMD ["uvicorn", "voice.server:app", "--host", "0.0.0.0", "--port", "8000"]
