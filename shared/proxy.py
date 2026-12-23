import os
from ipaddress import ip_network


def trusted_proxy_ips() -> list[str]:
    """
    Addresses or networks from TRUSTED_PROXY_IPS (comma-separated), empty when unset

    Only a proxy listed here may tell the client's ip through X-Forwarded-For. A malformed
    value raises, "*" included, since trusting everyone lets any client spoof its ip
    """
    ips = [ip.strip() for ip in os.environ.get("TRUSTED_PROXY_IPS", "").split(",") if ip.strip()]
    for ip in ips:
        ip_network(ip)
    return ips
