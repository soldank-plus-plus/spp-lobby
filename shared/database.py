from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


class Base(DeclarativeBase):
    pass


def create_session_factory(url: str) -> sessionmaker[Session]:
    # create_engine doesn't connect until the first query, so building this needs no running database
    return sessionmaker(create_engine(url, pool_pre_ping=True), expire_on_commit=False)


def session_scope(session_factory: sessionmaker[Session]) -> Iterator[Session]:
    """One session and one transaction: committed if the caller finishes, rolled back if it raises"""
    with session_factory() as session, session.begin():
        yield session


def get_session(request: Request) -> Iterator[Session]:
    yield from session_scope(request.app.state.session_factory)


# "function" scope commits before the response goes out, so a failed commit reaches the client as an error
SessionDep = Annotated[Session, Depends(get_session, scope="function")]
