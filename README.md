# Soldank++ Lobby

[![CI](https://github.com/max-ghz/spp-lobby/actions/workflows/ci.yml/badge.svg)](https://github.com/max-ghz/spp-lobby/actions/workflows/ci.yml)
[![codecov](https://codecov.io/gh/max-ghz/spp-lobby/branch/main/graph/badge.svg)](https://codecov.io/gh/max-ghz/spp-lobby)

[Soldank++](https://github.com/nedik/soldank-plus-plus) JSON API based lobby server. Enables registering and discovering all registered [Soldank++](https://github.com/nedik/soldank-plus-plus) servers, and keeps player accounts and clans in a PostgreSQL database.

## Endpoints
| HTTP Method | Endpoint                      | Returned type                      | Description                                                                                  |
| ----------- | ----------------------------- | ----------------------------------- | ---------------------------------------------------------------------------------------------- |
| GET         |  `/servers`                   | List<[Server](features/servers/models/server_model.py#L6)>  | Returns a list of all registered servers.                                                      |
| GET         |  `/servers/:ip/:port`         | [Server](features/servers/models/server_model.py#L6)        | Returns information about a server specified by the given `ip` and `port`.                     |
| GET         |  `/servers/:ip/:port/players` | List<string>                       | Returns a list of players of a server specified by the given `ip` and `port`.                  |
| POST        |  `/servers`                   | Empty                               | Registers a new server. Requires [RegisterServerInput](features/servers/models/register_input.py#L13) as request's body.   |

## Environment variables
Each one is read from the environment, then `.env`, then `.env.example`.
- `DATABASE_URL` (required): PostgreSQL url, e.g. `postgresql+psycopg://dev:123@127.0.0.1:5432/spp`. The app connects only on its first query, so it starts without a running database.
- `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`: the database user, password and name that `docker compose` creates the database with (defaults `dev`, `123`, `spp`). `DATABASE_URL` in `.env.example` is built from them.
- `PORT`: what to listen on when run directly (default 8000).
- `SERVER_EXPIRY_TIME_IN_SECONDS`: how long a server is kept without re-registering (default 300 = 5 minutes).
- `RATE_LIMIT_BASE_DELAY_SECONDS`: length of the first escalation tier for repeated registrations from the same ip (default 10). A listed server that waits at least this long between registrations is never throttled. Set to 0 to disable registration throttling.
- `RATE_LIMIT_RESET_SECONDS`: how long an ip must stay quiet before its registration throttling resets (default 300 = 5 minutes).
- `TRUSTED_PROXY_IPS`: comma-separated addresses or networks of the reverse proxies in front of the lobby (default empty). Only they may pass the client's ip in `X-Forwarded-For`, see [Reverse proxy](docs/DEPLOYMENT.md#reverse-proxy).

## Dependencies
The project uses the following packages:
- [FastAPI](https://fastapi.tiangolo.com/): Framework that handles HTTP connections and routing
- [Pydantic](https://docs.pydantic.dev/): Request/response validation and serialization
- [Uvicorn](https://uvicorn.dev/): ASGI server that runs the application
- [SQLAlchemy](https://www.sqlalchemy.org/) and [psycopg](https://www.psycopg.org/): PostgreSQL access
- [Alembic](https://alembic.sqlalchemy.org/): database migrations
- [argon2-cffi](https://argon2-cffi.readthedocs.io/): password hashing (argon2id)
- [python-dotenv](https://saurabh-kumar.com/python-dotenv/): reads `.env` and `.env.example`

## Setup

### Building
Make sure you have Python 3.12 (or higher) and Docker (for the database), and clone this repository:
```bash
git clone git@github.com:max-ghz/spp-lobby.git
cd spp-lobby
```

Create a virtual environment and install development dependencies:
```bash
python3 -m venv .venv
source .venv/bin/activate         # Windows: .venv\Scripts\activate
pip install -c constraints.txt -e ".[dev]"
```

`constraints.txt` pins the exact version of every package, CI and the Docker image use it too. After changing dependencies in `pyproject.toml`, regenerate it (needs `pip install uv`). Add `--upgrade` to also update the packages already pinned:
```bash
uv pip compile pyproject.toml --extra dev --universal --python-version 3.12 -o constraints.txt
```

### Database
Start PostgreSQL in Docker, create the schema and, optionally, fill it with sample data (every sample player's password is `123`). The defaults in `.env.example` work as they are, so nothing needs to be set up. To use your own values (e.g. a different password), copy `.env.example` to `.env` and edit `.env`. Values in `.env` take priority over `.env.example`, and variables set in the shell take priority over both.
```bash
docker compose up -d db
alembic upgrade head
python scripts/seed.py
```

`scripts/seed.py` wipes everything but the `country` table first and refuses to run against a database outside localhost.

To look at the schema and data, open `psql` inside the container (`\q` quits):
```bash
docker compose exec db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
```

`docker compose down -v` removes the database together with its data.

### Running
The app listens on port 8000, set `PORT` to change it.
```bash
python -m app
```

Then register a sample server:
```bash
python scripts/register_test_server.py
```

### Docker
Alternatively, you can build the image using the Dockerfile and run it as a container instead. On start the container runs `alembic upgrade head` and only then starts the app, so a new version migrates the database by itself. If the migration fails, the container exits and the error is in `docker logs`.
```bash
docker build -t spp-lobby .
docker run -d -p 8000:8000 -e DATABASE_URL=... -e SERVER_EXPIRY_TIME_IN_SECONDS=300 spp-lobby
```

To run it on a server, with the database and behind nginx, see [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## Development

### Testing

#### Unit tests
Unit tests cover `features/servers/models/` and `features/servers/services/server_storage.py` directly.
```bash
pytest                                       # all tests
pytest --cov --cov-report=term-missing       # with coverage
```

#### Database tests
`tests/test_migrations.py` and `tests/test_database.py` need a PostgreSQL server and are skipped without one. Each test creates its own empty database on the server `SPP_TEST_DATABASE_URL` points to and drops it afterwards, so the user needs the `CREATEDB` privilege. To run them against the local database, add this line to `.env` and run `pytest`:
```dotenv
SPP_TEST_DATABASE_URL=${DATABASE_URL}
```

#### Contract tests
`tests/contract/` are black-box HTTP tests: they only talk to the API over real HTTP, not to internal Python types. Each test starts its own server, so no manual setup is needed.
```bash
pytest tests/contract/
```

Optionally, you can point them at a different, already-running server instead:
```bash
SPP_LOBBY_BASE_URL=http://put_real_server_here pytest tests/contract/
```

#### Mutation testing
`mutmut` introduces small bugs into `app/`, `features/`, and `shared/` one at a time and reruns the tests, to check whether the tests actually catch real bugs and not just cover lines.
```bash
mutmut run
mutmut results
```

### Type checking and linting

#### Pyright
`pyright` type-checks `app/`, `features/`, and `shared/` in strict mode.
```bash
pyright
```

#### Ruff
`ruff` lints and formats the whole project.
```bash
ruff check .
ruff format .
```