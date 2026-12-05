import os
import uuid

import pytest
from sqlalchemy import NullPool, create_engine, make_url, text

# The engine connects lazily, so tests that never touch the database only need some url to build it
os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://dev:spp@127.0.0.1:5432/spp")

TEST_DATABASE_URL = os.environ.get("SPP_TEST_DATABASE_URL", "")


@pytest.fixture
def database_url():
    """
    Url of a new, empty database on the server SPP_TEST_DATABASE_URL points to, dropped after the test

    Skips the test when SPP_TEST_DATABASE_URL isn't set
    """
    if not TEST_DATABASE_URL:
        pytest.skip("SPP_TEST_DATABASE_URL is not set")

    name = f"spp_test_{uuid.uuid4().hex}"
    admin = create_engine(TEST_DATABASE_URL, poolclass=NullPool, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f'CREATE DATABASE "{name}"'))

    yield make_url(TEST_DATABASE_URL).set(database=name).render_as_string(hide_password=False)

    with admin.connect() as conn:
        conn.execute(text(f'DROP DATABASE "{name}" WITH (FORCE)'))
    admin.dispose()
