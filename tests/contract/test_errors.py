from tests.contract.helpers import assert_error_response


def test_unknown_route(client):
    assert_error_response(client.get("/nope"), 404, "Not Found")


def test_unsupported_method(client):
    resp = client.delete("/servers")

    assert_error_response(resp, 405, "Method Not Allowed")
    assert resp.headers.get("allow")
