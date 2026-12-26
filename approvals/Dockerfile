# The approval bot: Python only. No AI, browser, Git or Docker access.
FROM ghcr.io/astral-sh/uv:0.14.0@sha256:63f073253f2826c7776cfd6072c08003422c4ada0ed87c7edc734ad2358f2c7f AS uv
FROM python:3.12.13-slim-bookworm@sha256:4766d8b510c428e595d74b9cc5bbb2fae8e26316fffb4adc89908d79aacd58a2
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /approvals
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-cache --python /usr/local/bin/python3.12
COPY *.py ./
USER nobody
ENV PATH=/approvals/.venv/bin:$PATH PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
CMD ["python", "bot.py"]
