import logging
import os

from fastapi import Depends, FastAPI, Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import RequestResponseEndpoint

from app.routes import leagues, matches, players, predictions, saved, teams
from app.security import require_api_key


SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}


def create_app() -> FastAPI:
    production = os.getenv("APP_ENV", "development").strip().lower() != "development"
    app = FastAPI(
        title="Soccer Match API",
        description="API for soccer match data",
        version="0.1.0",
        openapi_url=None if production else "/openapi.json",
    )
    app.state.production = production
    app.state.api_key = os.getenv("APP_API_KEY", "").strip()
    if not production and not app.state.api_key:
        logging.getLogger(__name__).warning(
            "API authentication is disabled. Keep this app private and local."
        )

    @app.middleware("http")
    async def security_headers(request: Request, call_next: RequestResponseEndpoint) -> Response:
        response = await call_next(request)
        response.headers.update(SECURITY_HEADERS)
        return response

    @app.exception_handler(Exception)
    async def internal_error(request: Request, exc: Exception) -> JSONResponse:
        return JSONResponse(
            status_code=500,
            content={"detail": "Internal Server Error"},
            headers=SECURITY_HEADERS,
        )

    for module in (matches, teams, leagues, players, saved, predictions):
        app.include_router(module.router, dependencies=[Depends(require_api_key)])

    @app.head("/")
    @app.get("/")
    def home() -> dict[str, str]:
        return {"message": "Soccer Match API is running"}

    @app.head("/health")
    @app.get("/health")
    def health_check() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
