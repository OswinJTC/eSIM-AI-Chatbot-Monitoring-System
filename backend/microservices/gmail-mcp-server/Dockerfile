FROM python:3.12-slim

WORKDIR /app

ENV PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PATH="/app/.venv/bin:$PATH"

COPY --from=ghcr.io/astral-sh/uv:0.5.7 /uv /uvx /bin/

COPY pyproject.toml uv.lock .
RUN uv sync --locked --no-dev --no-install-project

COPY app ./app
COPY scripts ./scripts

EXPOSE 8010
CMD ["uvicorn", "app.server:app", "--host", "0.0.0.0", "--port", "8010"]
