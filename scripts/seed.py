"""
Fills a local database with sample data: players, clans, maps, records, ratings, friends and matches
Every player's password is 123. Wipes everything but countries first, so it can be run again anytime
How to use (after `alembic upgrade head`):
    DATABASE_URL=postgresql+psycopg://dev:spp@127.0.0.1:5432/spp python scripts/seed.py
"""

import hashlib
import os
import random
import sys
from datetime import UTC, datetime, timedelta

from argon2 import PasswordHasher
from sqlalchemy import Connection, NullPool, create_engine, make_url, text

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}

SEEDED_TABLES = [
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
]

# nick, country, role, days since joining
USERS = [
    ("Developer", "PL", "staff", 400),
    ("Kowal", "PL", "player", 350),
    ("Frost", "DE", "player", 300),
    ("Raven", "US", "player", 250),
    ("Mantis", "BR", "player", 200),
    ("Nomad", "SE", "player", 150),
    ("Vesna", "XK", "player", 90),
    ("Tide", "GB", "player", 30),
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

# name, tag, owner, members, days since founding
CLANS = [
    ("Climbers Union", "CU", "Kowal", ["Raven", "Tide"], 300),
    ("Night Owls", "NO", "Mantis", ["Nomad"], 120),
]

# name, description, hardest rank, progression step, flags, creators, base time in ms
MAPS = [
    ("kz_Mantra", "A long climb with jets", 1, 4, ["jets"], ["Developer"], 95_000),
    ("kz_Glacier", "Ice walls and grenades", 2, None, ["nade", "jets"], ["Frost", "Kowal"], 120_000),
    ("kz_Spire", "Straight up", None, 1, [], ["Kowal"], 30_000),
    ("kz_Ladder", "Grenade jumps for two", None, 2, ["coop", "nade"], ["Raven"], 60_000),
    ("kz_Abyss", "Jump with the M79", 3, 3, ["m79", "switch"], ["Developer", "Mantis"], 150_000),
    ("kz_Sprint", "A race to the top", None, None, ["race"], ["Nomad"], 20_000),
]

MAP_POOLS = {
    "duel": ["kz_Mantra", "kz_Spire", "kz_Abyss", "kz_Sprint"],
    "cooperation": ["kz_Ladder", "kz_Glacier"],
    "clanWars": ["kz_Mantra", "kz_Glacier", "kz_Spire"],
}

# requester, addressee, accepted
FRIENDSHIPS = [
    ("Kowal", "Raven", True),
    ("Kowal", "Frost", True),
    ("Developer", "Kowal", True),
    ("Mantis", "Nomad", True),
    ("Tide", "Kowal", False),
]

SERVER_ADDRESS = "127.0.0.1:23073"

RECOMPUTE_STANDINGS = """
INSERT INTO map_standings (map_id, user_id, best_record_id, best_time_ms, place)
SELECT map_id, user_id, id, time_ms, RANK() OVER (PARTITION BY map_id ORDER BY time_ms)
FROM (
    SELECT DISTINCT ON (map_id, user_id) id, map_id, user_id, time_ms
    FROM records
    WHERE deleted_at IS NULL
    ORDER BY map_id, user_id, time_ms, set_at
) best
"""

# Only medal places are kept in the history, as the first time each player reached their place
RECOMPUTE_POSITIONS = """
INSERT INTO map_positions (map_id, user_id, old_place, new_place, changed_at)
SELECT s.map_id, s.user_id, NULL, s.place, r.set_at
FROM map_standings s
JOIN records r ON r.id = s.best_record_id
WHERE s.place <= 3
"""

RECOMPUTE_CLIMB_STATS = """
INSERT INTO climb_stats
    (user_id, gold, silver, bronze, unique_caps, total_caps, hardest, maps_created, playtime_ms)
SELECT
    u.id,
    (SELECT count(*) FROM map_standings s WHERE s.user_id = u.id AND s.place = 1),
    (SELECT count(*) FROM map_standings s WHERE s.user_id = u.id AND s.place = 2),
    (SELECT count(*) FROM map_standings s WHERE s.user_id = u.id AND s.place = 3),
    (SELECT count(*) FROM map_standings s WHERE s.user_id = u.id),
    (SELECT count(*) FROM records r WHERE r.user_id = u.id AND r.deleted_at IS NULL),
    (SELECT count(*) FROM map_standings s JOIN maps m ON m.id = s.map_id
        WHERE s.user_id = u.id AND m.hardest_rank IS NOT NULL),
    (SELECT count(*) FROM map_creators c WHERE c.user_id = u.id),
    (SELECT COALESCE(sum(r.time_ms), 0) FROM records r WHERE r.user_id = u.id AND r.deleted_at IS NULL)
FROM users u
"""


def ids_by_name(conn: Connection, table: str, column: str) -> dict[str, int]:
    return dict(conn.execute(text(f"SELECT {column}, id FROM {table}")).all())


def seed_users(conn: Connection, now: datetime) -> dict[str, int]:
    password_hash = PasswordHasher().hash("123")
    conn.execute(
        text(
            "INSERT INTO users (username, password_hash, country_code, role, created_at, last_active_at) "
            "VALUES (:nick, :hash, :country, :role, :created_at, :last_active_at)"
        ),
        [
            {
                "nick": nick,
                "hash": password_hash,
                "country": country,
                "role": role,
                "created_at": now - timedelta(days=days),
                "last_active_at": now - timedelta(hours=index * 7),
            }
            for index, (nick, country, role, days) in enumerate(USERS)
        ],
    )
    users = ids_by_name(conn, "users", "username")

    conn.execute(
        text("INSERT INTO user_links (user_id, kind, value) VALUES (:user_id, :kind, :value)"),
        [{"user_id": users[nick], "kind": kind, "value": value} for nick, kind, value in LINKS],
    )
    conn.execute(
        text(
            "INSERT INTO soldier_appearances (user_id, hair_color, shirt_color, pants_color, skin_color, "
            "jet_flames_color, headwear, hair, beard) "
            "VALUES (:user_id, :hair_color, :shirt, :pants, :skin, :jet, :headwear, :hair, :beard)"
        ),
        [
            {
                "user_id": users[nick],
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
            "INSERT INTO friendships (requester_id, addressee_id, status, accepted_at) "
            "VALUES (:requester, :addressee, :status, :accepted_at)"
        ),
        [
            {
                "requester": users[requester],
                "addressee": users[addressee],
                "status": "accepted" if accepted else "pending",
                "accepted_at": now - timedelta(days=10) if accepted else None,
            }
            for requester, addressee, accepted in FRIENDSHIPS
        ],
    )
    return users


def seed_clans(conn: Connection, users: dict[str, int], now: datetime) -> dict[str, int]:
    for name, tag, owner, members, days in CLANS:
        founded = now - timedelta(days=days)
        clan_id = conn.execute(
            text("INSERT INTO clans (name, tag, created_at) VALUES (:name, :tag, :created_at) RETURNING id"),
            {"name": name, "tag": tag, "created_at": founded},
        ).scalar_one()
        conn.execute(
            text(
                "INSERT INTO clan_members (user_id, clan_id, role, joined_at) "
                "VALUES (:user_id, :clan_id, :role, :joined_at)"
            ),
            [{"user_id": users[owner], "clan_id": clan_id, "role": "owner", "joined_at": founded}]
            + [
                {
                    "user_id": users[member],
                    "clan_id": clan_id,
                    "role": "member",
                    "joined_at": founded + timedelta(days=5 * (index + 1)),
                }
                for index, member in enumerate(members)
            ],
        )
    return ids_by_name(conn, "clans", "tag")


def seed_maps(conn: Connection, users: dict[str, int], now: datetime) -> dict[str, int]:
    flags = ["anticoop", "jets", "m79", "nade", "switch", "coop", "m79c", "race"]
    for index, (name, description, hardest, step, map_flags, creators, _) in enumerate(MAPS):
        map_id = conn.execute(
            text(
                f"INSERT INTO maps (name, description, added_at, hardest_rank, progression_step, "
                f"{', '.join(flags)}) VALUES (:name, :description, :added_at, :hardest, :step, "
                f"{', '.join(':' + flag for flag in flags)}) RETURNING id"
            ),
            {
                "name": name,
                "description": description,
                "added_at": now - timedelta(days=380 - index * 40),
                "hardest": hardest,
                "step": step,
                **{flag: flag in map_flags for flag in flags},
            },
        ).scalar_one()
        conn.execute(
            text("INSERT INTO map_creators (map_id, user_id, ordinal) VALUES (:map_id, :user_id, :ordinal)"),
            [
                {"map_id": map_id, "user_id": users[creator], "ordinal": ordinal}
                for ordinal, creator in enumerate(creators)
            ],
        )
    maps = ids_by_name(conn, "maps", "name")
    conn.execute(
        text("INSERT INTO map_pools (league, queue, map_id) VALUES ('climb', :queue, :map_id)"),
        [{"queue": queue, "map_id": maps[name]} for queue, names in MAP_POOLS.items() for name in names],
    )
    return maps


def seed_server_key(conn: Connection, users: dict[str, int]) -> int:
    # Placeholder public key: no private key exists for it, so nothing can log in with it
    return conn.execute(
        text(
            "INSERT INTO server_keys (name, public_key, host_matches, created_by) "
            "VALUES ('Local league server', :public_key, true, :created_by) RETURNING id"
        ),
        {"public_key": hashlib.sha256(b"spp-lobby seed").digest(), "created_by": users["Developer"]},
    ).scalar_one()


def seed_records(
    conn: Connection,
    rng: random.Random,
    users: dict[str, int],
    maps: dict[str, int],
    key_id: int,
    now: datetime,
) -> None:
    records: list[dict[str, object]] = []
    for name, *_, base_ms in MAPS:
        players = rng.sample(sorted(users), k=rng.randint(4, len(users)))
        for nick in players:
            for _ in range(rng.randint(1, 3)):
                records.append(
                    {
                        "user_id": users[nick],
                        "map_id": maps[name],
                        "time_ms": int(base_ms * rng.uniform(1.0, 1.6)),
                        "set_at": now - timedelta(days=rng.randint(1, 180), minutes=rng.randint(0, 1440)),
                    }
                )
    conn.execute(
        text(
            "INSERT INTO records (user_id, map_id, server_key_id, time_ms, set_at) "
            "VALUES (:user_id, :map_id, :server_key_id, :time_ms, :set_at)"
        ),
        [{**record, "server_key_id": key_id} for record in records],
    )
    # Faster than anything real on its map, so its deletion visibly changes the standings
    conn.execute(
        text(
            "INSERT INTO records (user_id, map_id, server_key_id, time_ms, set_at, deleted_at, deleted_by, "
            "delete_reason) VALUES (:user_id, :map_id, :server_key_id, :time_ms, :set_at, :deleted_at, "
            ":deleted_by, 'Skipped half the map through a bugged spawn')"
        ),
        {
            "user_id": users["Mantis"],
            "map_id": maps["kz_Mantra"],
            "server_key_id": key_id,
            "time_ms": 40_000,
            "set_at": now - timedelta(days=20),
            "deleted_at": now - timedelta(days=19),
            "deleted_by": users["Developer"],
        },
    )


def insert_match(
    conn: Connection,
    *,
    queue: str,
    ranked: bool,
    map_id: int,
    key_id: int,
    finished_at: datetime | None,
    sides: list[dict[str, object]],
    players: list[dict[str, object]],
) -> None:
    created_at = (finished_at or datetime.now(UTC)) - timedelta(minutes=12)
    match_id = conn.execute(
        text(
            "INSERT INTO matches (league, queue, ranked, map_id, server, server_key_id, status, created_at, "
            "started_at, finished_at) VALUES ('climb', :queue, :ranked, :map_id, :server, :key_id, :status, "
            ":created_at, :started_at, :finished_at) RETURNING id"
        ),
        {
            "queue": queue,
            "ranked": ranked,
            "map_id": map_id,
            "server": SERVER_ADDRESS,
            "key_id": key_id,
            "status": "finished" if finished_at else "cancelled",
            "created_at": created_at,
            "started_at": created_at + timedelta(minutes=1) if finished_at else None,
            "finished_at": finished_at,
        },
    ).scalar_one()
    conn.execute(
        text(
            "INSERT INTO match_sides (match_id, side, clan_id, score, result) "
            "VALUES (:match_id, :side, :clan_id, :score, :result)"
        ),
        [{"clan_id": None, "score": None, "result": None, **side, "match_id": match_id} for side in sides],
    )
    conn.execute(
        text(
            "INSERT INTO match_players (match_id, user_id, side, mmr_before, mmr_change) "
            "VALUES (:match_id, :user_id, :side, :mmr_before, :mmr_change)"
        ),
        [{"mmr_before": None, "mmr_change": None, **player, "match_id": match_id} for player in players],
    )


def seed_matches(
    conn: Connection,
    rng: random.Random,
    users: dict[str, int],
    clans: dict[str, int],
    maps: dict[str, int],
    key_id: int,
    now: datetime,
) -> None:
    mmr = dict.fromkeys(users.values(), 1000)
    wins = dict.fromkeys(users.values(), 0)
    losses = dict.fromkeys(users.values(), 0)

    def ranked_result(winners: list[int], losers: list[int]) -> list[dict[str, object]]:
        change = rng.randint(14, 26)
        players = [
            {"user_id": user, "side": 0, "mmr_before": mmr[user], "mmr_change": change} for user in winners
        ] + [{"user_id": user, "side": 1, "mmr_before": mmr[user], "mmr_change": -change} for user in losers]
        for user in winners:
            mmr[user] += change
            wins[user] += 1
        for user in losers:
            mmr[user] -= change
            losses[user] += 1
        return players

    def finished_sides(clan_ids: tuple[int | None, int | None] = (None, None)) -> list[dict[str, object]]:
        winning_time = rng.randint(30_000, 150_000)
        return [
            {"side": 0, "clan_id": clan_ids[0], "score": winning_time, "result": "win"},
            {
                "side": 1,
                "clan_id": clan_ids[1],
                "score": winning_time + rng.randint(500, 20_000),
                "result": "loss",
            },
        ]

    duel_maps = [maps[name] for name in MAP_POOLS["duel"]]
    finished_at = now - timedelta(days=60)
    for _ in range(16):
        finished_at += timedelta(days=rng.randint(1, 3), hours=rng.randint(0, 12))
        winner, loser = rng.sample(sorted(users.values()), k=2)
        players = ranked_result([winner], [loser])
        insert_match(
            conn,
            queue="duel",
            ranked=True,
            map_id=rng.choice(duel_maps),
            key_id=key_id,
            finished_at=finished_at,
            sides=finished_sides(),
            players=players,
        )

    players = ranked_result([users["Kowal"], users["Raven"]], [users["Mantis"], users["Nomad"]])
    insert_match(
        conn,
        queue="clanWars",
        ranked=True,
        map_id=maps["kz_Glacier"],
        key_id=key_id,
        finished_at=now - timedelta(days=2),
        sides=finished_sides((clans["CU"], clans["NO"])),
        players=players,
    )

    insert_match(
        conn,
        queue="cooperation",
        ranked=False,
        map_id=maps["kz_Ladder"],
        key_id=key_id,
        finished_at=now - timedelta(days=1),
        sides=[{"side": 0, "score": 71_250, "result": "finished"}],
        players=[{"user_id": users["Frost"], "side": 0}, {"user_id": users["Tide"], "side": 0}],
    )

    insert_match(
        conn,
        queue="duel",
        ranked=True,
        map_id=maps["kz_Spire"],
        key_id=key_id,
        finished_at=None,
        sides=[{"side": 0}, {"side": 1}],
        players=[{"user_id": users["Vesna"], "side": 0}, {"user_id": users["Nomad"], "side": 1}],
    )

    conn.execute(
        text(
            "INSERT INTO ratings (user_id, league, mmr, wins, losses) "
            "VALUES (:user_id, 'climb', :mmr, :wins, :losses)"
        ),
        [
            {"user_id": user, "mmr": mmr[user], "wins": wins[user], "losses": losses[user]}
            for user in users.values()
        ],
    )


def main() -> None:
    url = os.environ.get("DATABASE_URL")
    if not url:
        sys.exit("DATABASE_URL is not set")
    if make_url(url).host not in LOCAL_HOSTS:
        sys.exit(f"refusing to seed {make_url(url).host}: only a database on localhost may be wiped")

    now = datetime.now(UTC)
    # Fixed seed, so every run produces the same data
    rng = random.Random(1)
    with create_engine(url, poolclass=NullPool).begin() as conn:
        conn.execute(text(f"TRUNCATE {', '.join(SEEDED_TABLES)} RESTART IDENTITY CASCADE"))
        users = seed_users(conn, now)
        clans = seed_clans(conn, users, now)
        maps = seed_maps(conn, users, now)
        key_id = seed_server_key(conn, users)
        seed_records(conn, rng, users, maps, key_id, now)
        seed_matches(conn, rng, users, clans, maps, key_id, now)
        conn.execute(text(RECOMPUTE_STANDINGS))
        conn.execute(text(RECOMPUTE_POSITIONS))
        conn.execute(text(RECOMPUTE_CLIMB_STATS))
    print(f"seeded {len(USERS)} players, {len(CLANS)} clans and {len(MAPS)} maps, every password is 123")


if __name__ == "__main__":
    main()
