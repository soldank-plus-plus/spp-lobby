from tests.contract.helpers import REQUIRED_FIELDS

SERVER_REF = {"$ref": "#/components/schemas/Server"}
ERROR_REF = {"$ref": "#/components/schemas/ErrorMessage"}


def _response_schema(operation: dict, status: str) -> dict:
    return operation["responses"][status]["content"]["application/json"]["schema"]


def test_registration_body_is_documented(client):
    operation = client.get("/openapi.json").json()["paths"]["/servers"]["post"]

    body = operation["requestBody"]["content"]["application/json"]["schema"]
    assert set(body["required"]) == set(REQUIRED_FIELDS)
    assert _response_schema(operation, "4XX") == ERROR_REF


def test_responses_are_documented(client):
    paths = client.get("/openapi.json").json()["paths"]
    server = paths["/servers/{ip}/{port}"]["get"]
    players = paths["/servers/{ip}/{port}/players"]["get"]

    assert _response_schema(server, "200") == SERVER_REF
    assert _response_schema(server, "4XX") == ERROR_REF
    assert _response_schema(players, "200")["items"] == {"type": "string"}
    assert "422" not in server["responses"], "invalid input is answered with 400"
