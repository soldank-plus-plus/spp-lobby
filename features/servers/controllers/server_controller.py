import json
import re

from fastapi import Request
from fastapi.responses import JSONResponse

from features.servers.exceptions import RateLimitExceededError, ServerNotFoundError
from features.servers.models import RegisterServerInput, Server
from features.servers.services import RateLimiter, ServerStorage, rate_limit_base_delay_seconds
from shared.errors import error_response


def _parse_port(port: str) -> int | None:
    if not re.fullmatch(r"[0-9]{1,5}", port):
        return None
    value = int(port)
    return value if value <= 65535 else None


def _is_regular_refresh(ip: str, port: int, store: ServerStorage) -> bool:
    elapsed = store.seconds_since_registration(ip, port)
    return elapsed is not None and elapsed >= rate_limit_base_delay_seconds()


async def register_server(request: Request, store: ServerStorage, limiter: RateLimiter) -> JSONResponse:
    ip = request.client.host if request.client else ""

    # Parsed manually, not via a Pydantic body param, so this works
    # regardless of the request's Content-Type header
    try:
        data = json.loads(await request.body())
        input = RegisterServerInput.model_validate(data)
    # ValueError covers malformed JSON, bad encoding and Pydantic's ValidationError
    except (ValueError, RecursionError):
        input = None

    # Listed servers must be able to refresh before they expire, so only new servers,
    # too frequent refreshes and invalid requests are throttled
    if input is None or not _is_regular_refresh(ip, input.port, store):
        retry_after_seconds = limiter.check(ip)
        if retry_after_seconds is not None:
            raise RateLimitExceededError(ip, retry_after_seconds)

    if input is None:
        return error_response(400, "Invalid input")

    store.register(ip, input)
    return JSONResponse(status_code=201, content={})


def list_servers(store: ServerStorage) -> list[Server]:
    return store.list()


def get_specific_server(ip: str, port: str, store: ServerStorage) -> Server | JSONResponse:
    parsed_port = _parse_port(port)
    if parsed_port is None:
        return error_response(400, "Invalid port")

    server = store.get(ip, parsed_port)
    if server is None:
        raise ServerNotFoundError(ip, parsed_port)

    return server


def get_players_of_server(ip: str, port: str, store: ServerStorage) -> list[str] | JSONResponse:
    parsed_port = _parse_port(port)
    if parsed_port is None:
        return error_response(400, "Invalid port")

    server = store.get(ip, parsed_port)
    if server is None:
        raise ServerNotFoundError(ip, parsed_port)

    return server.players
