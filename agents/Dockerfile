# The agents that run without a person: Python, and Claude Code for the model call. No browser, repository or Git.
FROM ghcr.io/astral-sh/uv:0.14.0@sha256:63f073253f2826c7776cfd6072c08003422c4ada0ed87c7edc734ad2358f2c7f AS uv
FROM node:24.24.0-bookworm-slim@sha256:57701ab7c5e907b8a28c043c4ae5dad66156fc2016bc05602f07d688cf2c0202
RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates \
 && rm -rf /var/lib/apt/lists/*
RUN npm install --global @anthropic-ai/claude-code@2.1.358 && rm -rf /root/.npm
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /agents
COPY pyproject.toml uv.lock ./
ENV UV_PYTHON_INSTALL_DIR=/opt/python
RUN uv sync --locked --no-cache --python 3.12.13
COPY settings.py model.py connections.py ./
COPY root_cause root_cause
COPY knowledge knowledge
COPY requirement_review requirement_review
COPY test_cases test_cases
RUN mkdir -p /home/node/.claude /output && chown node:node /home/node/.claude /output
USER node
ENV PATH=/agents/.venv/bin:$PATH PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
