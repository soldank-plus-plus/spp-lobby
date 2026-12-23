import pytest

from shared.proxy import trusted_proxy_ips


@pytest.mark.parametrize("value", ["", " ", ","])
def test_no_proxy_is_trusted_when_empty(monkeypatch, value):
    monkeypatch.setenv("TRUSTED_PROXY_IPS", value)
    assert trusted_proxy_ips() == []


def test_no_proxy_is_trusted_when_unset(monkeypatch):
    monkeypatch.delenv("TRUSTED_PROXY_IPS", raising=False)
    assert trusted_proxy_ips() == []


def test_accepts_addresses_and_networks(monkeypatch):
    monkeypatch.setenv("TRUSTED_PROXY_IPS", "127.0.0.1, 172.16.0.0/12,::1")
    assert trusted_proxy_ips() == ["127.0.0.1", "172.16.0.0/12", "::1"]


@pytest.mark.parametrize("value", ["*", "nginx", "127.0.0.1,172.16.0.0/99", "172.18.0.1/16"])
def test_rejects_malformed_values(monkeypatch, value):
    monkeypatch.setenv("TRUSTED_PROXY_IPS", value)
    with pytest.raises(ValueError):
        trusted_proxy_ips()
