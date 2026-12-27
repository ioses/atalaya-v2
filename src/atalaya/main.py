"""Aplicación FastAPI (T018)."""

from __future__ import annotations

from fastapi import Depends, FastAPI, Request
from fastapi.exception_handlers import http_exception_handler
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware

from atalaya.config import Settings
from atalaya.db.session import build_engine, build_session_factory
from atalaya.web.routes import health, lang, model_calls, sources, topics
from atalaya.web.security import ALLOWED_HOSTS, CsrfCookieMiddleware, csrf_protect
from atalaya.web.templating import STATIC_DIR, render


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()  # DATABASE_URL llega del entorno
    app = FastAPI(
        title="Atalaya",
        dependencies=[Depends(csrf_protect)],
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    engine = build_engine(settings)
    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = build_session_factory(engine)

    # El último middleware añadido es el más externo: Host se comprueba antes que nada.
    app.add_middleware(CsrfCookieMiddleware)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=ALLOWED_HOSTS)

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    app.include_router(health.router)
    app.include_router(lang.router)
    app.include_router(model_calls.router)
    app.include_router(topics.router)
    app.include_router(sources.router)

    @app.exception_handler(StarletteHTTPException)
    async def _http_errors(request: Request, exc: StarletteHTTPException) -> Response:
        if exc.status_code == 404:
            return render(request, "errors/404.html", status_code=404)
        return await http_exception_handler(request, exc)

    return app
