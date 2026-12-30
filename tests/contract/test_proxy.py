import httpx
import pytest

from tests.contract.conftest import EXTERNAL_BASE_URL
from tests.contract.helpers import register_and_require_created, valid_register_payload

pytestmark = pytest.mark.skipif(bool(EXTERNAL_BASE_URL), reason="needs its own server configuration")


@pytest.fixture
def trusted_proxy(monkeypatch):
    # The tests connect from 127.0.0.1, so they play the role of the reverse proxy
    monkeypatch.setenv("TRUSTED_PROXY_IPS", "127.0.0.1")


def _register_through_proxy(client: httpx.Client, port: int, forwarded_for: str) -> None:
    resp = client.post(
        "/servers", json=valid_register_payload(port), headers={"X-Forwarded-For": forwarded_for}
    )
    assert resp.status_code == 201, resp.text


def _listed(client: httpx.Client) -> list[tuple[str, int]]:
    return [(server["ip"], server["port"]) for server in client.get("/servers").json()]


def test_servers_behind_a_trusted_proxy_keep_their_own_ip(trusted_proxy, client):
    _register_through_proxy(client, 27000, "203.0.113.1")
    _register_through_proxy(client, 27000, "203.0.113.2")

    assert _listed(client) == [("203.0.113.1", 27000), ("203.0.113.2", 27000)]


def test_address_sent_by_the_client_does_not_override_the_one_added_by_the_proxy(trusted_proxy, client):
    _register_through_proxy(client, 27100, "198.51.100.66, 203.0.113.1")

    assert _listed(client) == [("203.0.113.1", 27100)]


def test_servers_behind_a_trusted_proxy_are_throttled_separately(trusted_proxy, client):
    for i in range(12):
        _register_through_proxy(client, 27200, f"203.0.113.{i + 1}")

    assert len(_listed(client)) == 12


def test_forwarded_address_from_an_untrusted_sender_is_ignored(monkeypatch, request):
    monkeypatch.setenv("TRUSTED_PROXY_IPS", "192.0.2.1")
    client = request.getfixturevalue("client")

    _register_through_proxy(client, 27300, "203.0.113.1")

    assert _listed(client) == [("127.0.0.1", 27300)]


def test_registration_without_a_forwarded_address_still_works(trusted_proxy, client):
    register_and_require_created(client, valid_register_payload(27400))

    assert _listed(client) == [("127.0.0.1", 27400)]
