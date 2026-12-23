import os

import uvicorn

from shared.env import load_local_env
from shared.proxy import trusted_proxy_ips

if __name__ == "__main__":
    load_local_env()
    port = int(os.environ.get("PORT", "8000"))
    proxy_ips = trusted_proxy_ips()
    # proxy_headers=False without a known proxy: uvicorn otherwise trusts X-Forwarded-For
    # from 127.0.0.1 by default, letting a client spoof its registered IP
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=port,
        proxy_headers=bool(proxy_ips),
        forwarded_allow_ips=proxy_ips,
    )
