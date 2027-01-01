FROM ghcr.io/astral-sh/uv:python3.14-bookworm-slim

RUN useradd -m appuser

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

WORKDIR /app

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY src ./src
COPY README.md ./
RUN uv sync --frozen --no-dev

USER appuser

CMD ["uv", "run", "--no-sync", "python", "-m", "lab_monitor.collector"]
