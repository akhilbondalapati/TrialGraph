"""FastAPI application factory."""

import asyncio
import logging
import re
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from urllib.parse import unquote

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware

from app.api import health
from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.errors import envelope, install_error_handlers
from app.core.logging import configure_logging
from app.embeddings.encoder import get_encoder

log = logging.getLogger("trialgraph.api")

# A client-supplied X-Request-ID is echoed and logged only if it looks like an id.
_REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")

# The API returns JSON only: nothing on it should run scripts, load resources or be framed.
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
}
API_CSP = "default-src 'none'; frame-ancestors 'none'"
# Swagger UI and ReDoc load their scripts and styles from a CDN; they get no CSP.
_DOCS_PATHS = ("/docs", "/redoc")


def preload_default_encoder() -> bool:
    """Load the default search model and run one query through it. Returns success.

    A failure (e.g. the model is not in the offline cache) is logged, not raised: lexical
    search does not need the model, and semantic requests report their own error.
    """
    settings = get_settings()
    try:
        enc = get_encoder(settings.embedding_model, cache_dir=settings.model_cache_dir)
        enc.encode_query("warm-up")
    except Exception:
        log.exception("embedding_model_preload_failed")
        return False
    return True


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    if get_settings().preload_embedding_model:
        start = time.perf_counter()
        ok = await asyncio.to_thread(preload_default_encoder)
        log.info(
            "embedding_model_preload",
            extra={"fields": {"ok": ok, "ms": round((time.perf_counter() - start) * 1000)}},
        )
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level, settings.log_json)
    app = FastAPI(
        title="TrialGraph API",
        version="0.1.0",
        description=(
            "Hybrid search over clinical trials, biomedical entities and literature. "
            "Research use only; not medical advice."
        ),
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET"],
        allow_headers=["*"],
    )
    app.add_middleware(GZipMiddleware, minimum_size=1024)

    # Outermost middleware: every response, errors included, gets the request id, timing
    # and security headers.
    @app.middleware("http")
    async def _timing(request: Request, call_next) -> Response:
        supplied = request.headers.get("x-request-id", "")
        request_id = supplied if _REQUEST_ID.match(supplied) else uuid.uuid4().hex[:12]
        start = time.perf_counter()
        response: Response
        if "\x00" in unquote(request.url.query) or "\x00" in request.url.path:
            # PostgreSQL text cannot hold NUL; reject it before it reaches a query
            response = envelope(422, "validation_error", "Request contains a NUL character")
        else:
            try:
                response = await call_next(request)
            except Exception:
                log.exception("unhandled_error", extra={"fields": {"id": request_id}})
                response = envelope(500, "internal_error", "Internal server error")
        elapsed_ms = (time.perf_counter() - start) * 1000
        response.headers["x-request-id"] = request_id
        response.headers["server-timing"] = f"app;dur={elapsed_ms:.1f}"
        response.headers.update(SECURITY_HEADERS)
        if not request.url.path.startswith(_DOCS_PATHS):
            response.headers["Content-Security-Policy"] = API_CSP
        log.info(
            "request",
            extra={
                "fields": {
                    "id": request_id,
                    "method": request.method,
                    "path": request.url.path,
                    "status": response.status_code,
                    "ms": round(elapsed_ms, 1),
                }
            },
        )
        return response

    install_error_handlers(app)
    app.include_router(health.router)
    app.include_router(api_router, prefix="/api/v1")
    return app


app = create_app()
