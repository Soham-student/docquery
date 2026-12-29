FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.13 /uv /bin/uv
WORKDIR /srv
COPY pyproject.toml uv.lock .python-version ./
# The cache lets a build on a slow connection carry on where the last one stopped.
ENV UV_LINK_MODE=copy UV_HTTP_TIMEOUT=300
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev --no-install-project
COPY app ./app
ENV PATH="/srv/.venv/bin:$PATH" DATA_DIR=/data
CMD ["uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
