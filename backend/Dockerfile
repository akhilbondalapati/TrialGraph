# syntax=docker/dockerfile:1.7
FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
COPY --from=ghcr.io/astral-sh/uv:0.14 /uv /usr/local/bin/uv
WORKDIR /app

# Dependencies first (cached layer). INSTALL_ML=1 adds sentence-transformers and CPU-only torch
# (pyproject.toml pins Linux torch to the PyTorch CPU index).
ARG INSTALL_ML=0
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    if [ "$INSTALL_ML" = "1" ]; then EXTRA="--extra ml"; else EXTRA=""; fi; \
    uv sync --frozen --no-dev --no-install-project $EXTRA

COPY . .
RUN --mount=type=cache,target=/root/.cache/uv \
    if [ "$INSTALL_ML" = "1" ]; then EXTRA="--extra ml"; else EXTRA=""; fi; \
    uv sync --frozen --no-dev $EXTRA

ENV PATH="/app/.venv/bin:$PATH"
# The code and virtualenv stay root-owned: the API only reads them (and `chown -R /app` would
# copy the whole virtualenv into another layer). /models is the embedding model cache (HF_HOME,
# a named volume in docker-compose.yml); a new volume takes the ownership of the image directory
# it mounts over, so it is created owned by app, or the API could not download the model.
RUN useradd --create-home --uid 10001 app && mkdir -p /models && chown app /models
USER app
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --retries=5 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://localhost:8000/health').status==200 else 1)"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "2"]
