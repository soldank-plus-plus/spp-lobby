from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import NullPool, create_engine, text

ALEMBIC_INI = Path(__file__).resolve().parent.parent / "alembic.ini"

EXPECTED_TABLES = {
    "countries",
    "users",
    "user_links",
    "soldier_appearances",
    "refresh_tokens",
    "user_passkeys",
    "friendships",
    "clans",
    "clan_members",
    "maps",
    "map_creators",
    "map_pools",
    "server_keys",
    "records",
    "map_standings",
    "map_positions",
    "climb_stats",
    "ratings",
    "matches",
    "match_sides",
    "match_players",
}
EXPECTED_VIEWS = {"clan_rankings", "country_rankings"}
EXPECTED_TYPES = {
    "user_role",
    "league",
    "queue",
    "profile_link",
    "clan_role",
    "friendship_status",
    "match_status",
    "match_result",
}


def _alembic_config(url: str) -> Config:
    config = Config(ALEMBIC_INI)
    config.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    return config


def _schema(url: str) -> tuple[set[str], set[str], set[str]]:
    engine = create_engine(url, poolclass=NullPool)
    with engine.connect() as conn:
        tables = set(conn.scalars(text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")))
        views = set(conn.scalars(text("SELECT viewname FROM pg_views WHERE schemaname = 'public'")))
        types = set(
            conn.scalars(
                text(
                    "SELECT t.typname FROM pg_type t JOIN pg_namespace n ON n.oid = t.typnamespace "
                    "WHERE n.nspname = 'public' AND t.typtype = 'e'"
                )
            )
        )
    return tables - {"alembic_version"}, views, types


def _scalar(url: str, query: str) -> object:
    engine = create_engine(url, poolclass=NullPool)
    with engine.connect() as conn:
        return conn.scalar(text(query))


def test_upgrade_creates_the_whole_schema(database_url):
    command.upgrade(_alembic_config(database_url), "head")

    assert _schema(database_url) == (EXPECTED_TABLES, EXPECTED_VIEWS, EXPECTED_TYPES)


def test_upgrade_fills_countries_with_iso_codes_and_kosovo(database_url):
    command.upgrade(_alembic_config(database_url), "head")

    assert _scalar(database_url, "SELECT count(*) FROM countries") == 250
    assert _scalar(database_url, "SELECT name FROM countries WHERE code = 'XK'") == "Kosovo"
    assert _scalar(database_url, "SELECT name FROM countries WHERE code = 'PL'") == "Poland"


def test_downgrade_removes_everything(database_url):
    config = _alembic_config(database_url)
    command.upgrade(config, "head")

    command.downgrade(config, "base")

    assert _schema(database_url) == (set(), set(), set())


def test_upgrade_works_again_after_downgrade(database_url):
    config = _alembic_config(database_url)
    command.upgrade(config, "head")
    command.downgrade(config, "base")

    command.upgrade(config, "head")

    assert _schema(database_url) == (EXPECTED_TABLES, EXPECTED_VIEWS, EXPECTED_TYPES)
    assert _scalar(database_url, "SELECT count(*) FROM countries") == 250


def test_countries_downgrade_keeps_the_schema(database_url):
    config = _alembic_config(database_url)
    command.upgrade(config, "head")

    command.downgrade(config, "0001")

    assert _schema(database_url) == (EXPECTED_TABLES, EXPECTED_VIEWS, EXPECTED_TYPES)
    assert _scalar(database_url, "SELECT count(*) FROM countries") == 0
