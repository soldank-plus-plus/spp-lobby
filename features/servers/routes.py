from typing import Any

from fastapi import APIRouter, Depends, Request

from features.servers import controllers
from features.servers.models import RegisterServerInput, Server
from features.servers.services import RateLimiter, ServerStorage
from shared.errors import ErrorMessage

router = APIRouter(prefix="/servers")

ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {"4XX": {"model": ErrorMessage, "description": "Error"}}

# The controller parses the body itself, so FastAPI can't document it on its own
REGISTER_BODY = {
    "requestBody": {
        "required": True,
        "content": {"application/json": {"schema": RegisterServerInput.model_json_schema()}},
    }
}


def get_store(request: Request) -> ServerStorage:
    return request.app.state.store


def get_rate_limiter(request: Request) -> RateLimiter:
    return request.app.state.rate_limiter


@router.get("", response_model=list[Server])
def list_servers(store: ServerStorage = Depends(get_store)) -> list[Server]:
    return controllers.list_servers(store)


@router.post("", status_code=201, responses=ERROR_RESPONSES, openapi_extra=REGISTER_BODY)
async def register_server(
    request: Request,
    store: ServerStorage = Depends(get_store),
    limiter: RateLimiter = Depends(get_rate_limiter),
):
    return await controllers.register_server(request, store, limiter)


@router.get("/{ip}/{port}", response_model=Server, responses=ERROR_RESPONSES)
def get_specific_server(ip: str, port: str, store: ServerStorage = Depends(get_store)):
    return controllers.get_specific_server(ip, port, store)


@router.get("/{ip}/{port}/players", response_model=list[str], responses=ERROR_RESPONSES)
def get_players_of_server(ip: str, port: str, store: ServerStorage = Depends(get_store)):
    return controllers.get_players_of_server(ip, port, store)
