"""
Fills a local database with sample data: players, their profile links and looks, friends and clans
Every player's password is 123. Wipes everything but the country table first, so it can be run again anytime
How to use (after `alembic upgrade head`, DATABASE_URL comes from .env or .env.example):
    python scripts/seed.py
"""

import os
import sys
from datetime import UTC, datetime, timedelta

from argon2 import PasswordHasher
from sqlalchemy import Connection, NullPool, create_engine, make_url, text

from shared.env import load_local_env

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}

SEEDED_TABLES = [
    "player",
    "player_link",
    "soldier_appearance",
    "refresh_token",
    "player_passkey",
    "friendship",
    "clan",
    "clan_member",
]

# nick, country, days since joining
PLAYERS = [
    ("Developer", "PL", 400),
    ("Kowal", "PL", 350),
    ("Frost", "DE", 300),
    ("Raven", "US", 250),
    ("Mantis", "BR", 200),
    ("Nomad", "SE", 150),
    ("Vesna", "XK", 90),
    ("Tide", "GB", 30),
]

LINKS = [
    ("Developer", "github", "https://github.com/spp-developer"),
    ("Developer", "discord", "developer#0001"),
    ("Kowal", "youtube", "https://youtube.com/@kowal"),
    ("Kowal", "twitch", "https://twitch.tv/kowal"),
    ("Raven", "twitch", "https://twitch.tv/raven"),
]

# nick, hair, shirt, pants, skin, jet flames, headwear, hair style, beard
APPEARANCES = [
    ("Developer", "#000000", "#894230", "#57891f", "#e6b478", "#00ffff", "armyHelmet", "army", None),
    ("Kowal", "#6b3e26", "#1f4e89", "#333333", "#f1c27d", "#ff8800", "cap", "punk", "stubble"),
    ("Frost", "#e0e0e0", "#ffffff", "#7f8c8d", "#ffdbac", "#3498db", None, "longHair", "fullBeard"),
    ("Raven", "#111111", "#2c3e50", "#000000", "#8d5524", "#9b59b6", "bandana", "dreadlocks", None),
]

# name, tag, members in order of joining, days since founding
CLANS = [
    ("Climbers Union", "CU", ["Kowal", "Raven", "Tide"], 300),
    ("Night Owls", "NO", ["Mantis", "Nomad"], 120),
]

# requester, addressee, accepted
FRIENDSHIPS = [
    ("Kowal", "Raven", True),
    ("Kowal", "Frost", True),
    ("Developer", "Kowal", True),
    ("Mantis", "Nomad", True),
    ("Tide", "Kowal", False),
]


def ids_by_name(conn: Connection, table: str, column: str) -> dict[str, int]:
    return dict(conn.execute(text(f"SELECT {column}, id FROM {table}")).all())


def seed_players(conn: Connection, now: datetime) -> dict[str, int]:
    password_hash = PasswordHasher().hash("123")
    conn.execute(
        text(
            "INSERT INTO player (username, password_hash, country_code, created_at, last_active_at) "
            "VALUES (:nick, :hash, :country, :created_at, :last_active_at)"
        ),
        [
            {
                "nick": nick,
                "hash": password_hash,
                "country": country,
                "created_at": now - timedelta(days=days),
                "last_active_at": now - timedelta(hours=index * 7),
            }
            for index, (nick, country, days) in enumerate(PLAYERS)
        ],
    )
    players = ids_by_name(conn, "player", "username")

    conn.execute(
        text("INSERT INTO player_link (player_id, kind, value) VALUES (:player_id, :kind, :value)"),
        [{"player_id": players[nick], "kind": kind, "value": value} for nick, kind, value in LINKS],
    )
    conn.execute(
        text(
            "INSERT INTO soldier_appearance (player_id, hair_color, shirt_color, pants_color, skin_color, "
            "jet_flames_color, headwear, hair, beard) "
            "VALUES (:player_id, :hair_color, :shirt, :pants, :skin, :jet, :headwear, :hair, :beard)"
        ),
        [
            {
                "player_id": players[nick],
                "hair_color": hair_color,
                "shirt": shirt,
                "pants": pants,
                "skin": skin,
                "jet": jet,
                "headwear": headwear,
                "hair": hair,
                "beard": beard,
            }
            for nick, hair_color, shirt, pants, skin, jet, headwear, hair, beard in APPEARANCES
        ],
    )
    conn.execute(
        text(
            "INSERT INTO friendship (requester_id, addressee_id, status, accepted_at) "
            "VALUES (:requester, :addressee, :status, :accepted_at)"
        ),
        [
            {
                "requester": players[requester],
                "addressee": players[addressee],
                "status": "accepted" if accepted else "pending",
                "accepted_at": now - timedelta(days=10) if accepted else None,
            }
            for requester, addressee, accepted in FRIENDSHIPS
        ],
    )
    return players


def seed_clans(conn: Connection, players: dict[str, int], now: datetime) -> None:
    for name, tag, members, days in CLANS:
        founded = now - timedelta(days=days)
        clan_id = conn.execute(
            text("INSERT INTO clan (name, tag, created_at) VALUES (:name, :tag, :created_at) RETURNING id"),
            {"name": name, "tag": tag, "created_at": founded},
        ).scalar_one()
        conn.execute(
            text(
                "INSERT INTO clan_member (player_id, clan_id, joined_at) "
                "VALUES (:player_id, :clan_id, :joined_at)"
            ),
            [
                {
                    "player_id": players[member],
                    "clan_id": clan_id,
                    "joined_at": founded + timedelta(days=5 * index),
                }
                for index, member in enumerate(members)
            ],
        )


def main() -> None:
    load_local_env()
    url = os.environ.get("DATABASE_URL")
    if not url:
        sys.exit("DATABASE_URL is not set")
    if make_url(url).host not in LOCAL_HOSTS:
        sys.exit(f"refusing to seed {make_url(url).host}: only a database on localhost may be wiped")

    now = datetime.now(UTC)
    with create_engine(url, poolclass=NullPool).begin() as conn:
        conn.execute(text(f"TRUNCATE {', '.join(SEEDED_TABLES)} RESTART IDENTITY CASCADE"))
        players = seed_players(conn, now)
        seed_clans(conn, players, now)
    print(f"seeded {len(PLAYERS)} players and {len(CLANS)} clans, every password is 123")


if __name__ == "__main__":
    main()
