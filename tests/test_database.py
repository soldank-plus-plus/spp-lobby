import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.main import create_app
from shared.database import SessionDep, create_session_factory, session_scope


@pytest.fixture
def session_factory(database_url):
    factory = create_session_factory(database_url)
    with factory.begin() as session:
        # Deferred, so a duplicate fails only at commit, like the deferred unique constraints on maps
        session.execute(
            text("CREATE TABLE items (name TEXT NOT NULL, UNIQUE (name) DEFERRABLE INITIALLY DEFERRED)")
        )
    yield factory
    factory.kw["bind"].dispose()


def _names(session_factory) -> list[str]:
    with session_factory() as session:
        return list(session.scalars(text("SELECT name FROM items ORDER BY name")))


def test_session_scope_commits_when_the_caller_finishes(session_factory):
    for session in session_scope(session_factory):
        session.execute(text("INSERT INTO items VALUES ('kept')"))

    assert _names(session_factory) == ["kept"]


def test_session_scope_rolls_back_when_the_caller_raises(session_factory):
    scope = session_scope(session_factory)
    session = next(scope)
    session.execute(text("INSERT INTO items VALUES ('lost')"))

    with pytest.raises(RuntimeError):
        scope.throw(RuntimeError("request failed"))

    assert _names(session_factory) == []


def test_session_factory_does_not_connect_until_the_first_query():
    factory = create_session_factory("postgresql+psycopg://nobody:nothing@127.0.0.1:1/missing")

    with factory() as session:
        assert session.bind is not None


def _app_inserting(session_factory, name: str) -> TestClient:
    app = create_app()
    app.state.session_factory = session_factory

    def insert(session: SessionDep) -> dict[str, str]:
        session.execute(text("INSERT INTO items VALUES (:name)"), {"name": name})
        return {"status": "ok"}

    app.post("/items")(insert)
    return TestClient(app, raise_server_exceptions=False)


def test_session_dep_commits_the_request(session_factory):
    response = _app_inserting(session_factory, "kept").post("/items")

    assert response.status_code == 200
    assert _names(session_factory) == ["kept"]


def test_session_dep_fails_the_response_when_the_commit_fails(session_factory):
    for session in session_scope(session_factory):
        session.execute(text("INSERT INTO items VALUES ('taken')"))

    response = _app_inserting(session_factory, "taken").post("/items")

    assert response.status_code == 500
