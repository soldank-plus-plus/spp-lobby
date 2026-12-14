import os

import uvicorn

from shared.env import load_local_env

if __name__ == "__main__":
    load_local_env()
    port = int(os.environ.get("PORT", "8000"))
    # proxy_headers=False: uvicorn otherwise trusts X-Forwarded-For from
    # 127.0.0.1 by default, letting a client spoof its registered IP
    uvicorn.run("app.main:app", host="0.0.0.0", port=port, proxy_headers=False)
