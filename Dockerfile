# One image for the API and the scheduled jobs. No key, token or password is set here:
# configuration and secrets arrive as environment variables injected by ECS at runtime.
FROM python:3.15-slim AS build
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
COPY pyproject.toml uv.lock .python-version README.md LICENSE ./
RUN uv sync --frozen --no-dev --no-group harness --no-install-project
COPY cityfix ./cityfix

FROM python:3.15-slim
RUN useradd --system --uid 10001 --no-create-home cityfix
WORKDIR /app
COPY --from=build /app/.venv /app/.venv
COPY --from=build /app/cityfix /app/cityfix
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
USER cityfix
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=3s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health/live', timeout=2).status == 200 else 1)"
# Scheduled jobs reuse this image: `python -m cityfix.interface.jobs purge` (see deploy/).
CMD ["uvicorn", "cityfix.interface.main:create", "--factory", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
