import math
import os
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from starlette.exceptions import HTTPException

from features.servers.exceptions import RateLimitExceededError, ServerLimitExceededError, ServerNotFoundError
from features.servers.routes import router
from features.servers.services import RateLimiter, ServerStorage
from shared.database import create_session_factory
from shared.errors import error_response

FAVICON_PATH = Path(__file__).parent / "static" / "favicon.ico"


def create_app() -> FastAPI:
    # FastAPI's built-in OpenTelemetry instrumentation is on by default but unused here, and with
    # opentelemetry-api 1.46 it fails every request with a 500 (get_logger signature changed)
    app = FastAPI(telemetry={"tracing": False, "metrics": False, "logs": False})
    app.state.store = ServerStorage()
    app.state.rate_limiter = RateLimiter()
    app.state.session_factory = create_session_factory(os.environ["DATABASE_URL"])

    # app doesn't exist until this factory runs, so handlers here use explicit
    # registration instead of @decorator syntax (see docs/ARCHITECTURE.md)
    async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        return error_response(400, "Invalid input")

    app.exception_handler(RequestValidationError)(validation_error_handler)

    # Unknown routes and methods, which FastAPI would answer with "detail" instead of "message"
    async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
        response = error_response(exc.status_code, exc.detail)
        response.headers.update(exc.headers or {})
        return response

    app.exception_handler(HTTPException)(http_exception_handler)

    async def server_not_found_handler(request: Request, exc: ServerNotFoundError) -> JSONResponse:
        return error_response(404, "server not found")

    app.exception_handler(ServerNotFoundError)(server_not_found_handler)

    async def server_limit_exceeded_handler(request: Request, exc: ServerLimitExceededError) -> JSONResponse:
        return error_response(429, "too many servers registered for this ip")

    app.exception_handler(ServerLimitExceededError)(server_limit_exceeded_handler)

    async def rate_limit_exceeded_handler(request: Request, exc: RateLimitExceededError) -> JSONResponse:
        response = error_response(429, "too many registration attempts, slow down")
        response.headers["Retry-After"] = str(math.ceil(exc.retry_after_seconds))
        return response

    app.exception_handler(RateLimitExceededError)(rate_limit_exceeded_handler)

    def favicon() -> FileResponse:
        return FileResponse(FAVICON_PATH)

    app.get("/favicon.ico", include_in_schema=False)(favicon)

    app.include_router(router)

    return app


app = create_app()
