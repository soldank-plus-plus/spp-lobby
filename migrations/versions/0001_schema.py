"""initial schema

Revision ID: 0001
Revises:
Create Date: 2026-12-04
"""

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

SCHEMA = """
    CREATE TYPE user_role AS ENUM ('player', 'staff');
    CREATE TYPE league AS ENUM ('climb');
    CREATE TYPE queue AS ENUM ('duel', 'cooperation', 'clanWars');
    CREATE TYPE profile_link AS ENUM ('youtube', 'twitch', 'github', 'discord');
    CREATE TYPE clan_role AS ENUM ('owner', 'member');
    CREATE TYPE friendship_status AS ENUM ('pending', 'accepted');
    CREATE TYPE match_status AS ENUM ('allocated', 'in_match', 'finished', 'cancelled');
    CREATE TYPE match_result AS ENUM ('win', 'loss', 'finished');

    CREATE TABLE countries (
        code CHAR(2) PRIMARY KEY CHECK (code ~ '^[A-Z]{2}$'),
        name TEXT NOT NULL UNIQUE
    );

    CREATE TABLE users (
        id             BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        username       TEXT NOT NULL CHECK (char_length(username) BETWEEN 1 AND 16),
        password_hash  TEXT NOT NULL,
        country_code   CHAR(2) NOT NULL REFERENCES countries (code),
        role           user_role NOT NULL DEFAULT 'player',
        created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
        last_active_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );

    CREATE UNIQUE INDEX users_username_key ON users (lower(username));
    CREATE INDEX users_country_idx ON users (country_code);

    CREATE TABLE user_links (
        user_id BIGINT NOT NULL REFERENCES users (id) ON DELETE CASCADE,
        kind    profile_link NOT NULL,
        value   TEXT NOT NULL CHECK (char_length(value) BETWEEN 1 AND 200),
        PRIMARY KEY (user_id, kind)
    );

    CREATE TABLE soldier_appearances (
        user_id          BIGINT PRIMARY KEY REFERENCES users (id) ON DELETE CASCADE,
        hair_color       CHAR(7) NOT NULL CHECK (hair_color ~ '^#[0-9a-f]{6}$'),
        shirt_color      CHAR(7) NOT NULL CHECK (shirt_color ~ '^#[0-9a-f]{6}$'),
        pants_color      CHAR(7) NOT NULL CHECK (pants_color ~ '^#[0-9a-f]{6}$'),
        skin_color       CHAR(7) NOT NULL CHECK (skin_color ~ '^#[0-9a-f]{6}$'),
        jet_flames_color CHAR(7) NOT NULL CHECK (jet_flames_color ~ '^#[0-9a-f]{6}$'),
        headwear         TEXT,
        hair             TEXT,
        beard            TEXT,
        updated_at       TIMESTAMPTZ NOT NULL DEFAULT now()
    );

    CREATE TABLE refresh_tokens (
        id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        user_id    BIGINT NOT NULL REFERENCES users (id) ON DELETE CASCADE,
        token_hash BYTEA NOT NULL UNIQUE,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        expires_at TIMESTAMPTZ NOT NULL,
        revoked_at TIMESTAMPTZ
    );

    CREATE INDEX refresh_tokens_user_idx ON refresh_tokens (user_id);

    CREATE TABLE user_passkeys (
        id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        user_id       BIGINT NOT NULL REFERENCES users (id) ON DELETE CASCADE,
        credential_id BYTEA NOT NULL UNIQUE,
        public_key    BYTEA NOT NULL,
        sign_count    BIGINT NOT NULL DEFAULT 0,
        name          TEXT NOT NULL DEFAULT '' CHECK (char_length(name) <= 64),
        created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
        last_used_at  TIMESTAMPTZ
    );

    CREATE INDEX user_passkeys_user_idx ON user_passkeys (user_id);

    CREATE TABLE friendships (
        requester_id BIGINT NOT NULL REFERENCES users (id) ON DELETE CASCADE,
        addressee_id BIGINT NOT NULL REFERENCES users (id) ON DELETE CASCADE,
        status       friendship_status NOT NULL DEFAULT 'pending',
        created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
        accepted_at  TIMESTAMPTZ,
        PRIMARY KEY (requester_id, addressee_id),
        CHECK (requester_id <> addressee_id)
    );

    CREATE UNIQUE INDEX friendships_pair_key
        ON friendships (LEAST(requester_id, addressee_id), GREATEST(requester_id, addressee_id));
    CREATE INDEX friendships_addressee_idx ON friendships (addressee_id);

    CREATE TABLE clans (
        id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        name       TEXT NOT NULL CHECK (char_length(name) BETWEEN 1 AND 32),
        tag        TEXT NOT NULL CHECK (char_length(tag) BETWEEN 1 AND 8),
        created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );

    CREATE UNIQUE INDEX clans_name_key ON clans (lower(name));
    CREATE UNIQUE INDEX clans_tag_key ON clans (lower(tag));

    CREATE TABLE clan_members (
        user_id   BIGINT PRIMARY KEY REFERENCES users (id) ON DELETE CASCADE,
        clan_id   BIGINT NOT NULL REFERENCES clans (id) ON DELETE CASCADE,
        role      clan_role NOT NULL DEFAULT 'member',
        joined_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );

    CREATE INDEX clan_members_clan_idx ON clan_members (clan_id);
    CREATE UNIQUE INDEX clan_members_owner_key ON clan_members (clan_id) WHERE role = 'owner';

    CREATE TABLE maps (
        id               BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        name             TEXT NOT NULL CHECK (char_length(name) BETWEEN 1 AND 64),
        description      TEXT NOT NULL DEFAULT '',
        added_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
        hardest_rank     INTEGER CHECK (hardest_rank > 0),
        progression_step INTEGER CHECK (progression_step > 0),
        anticoop         BOOLEAN NOT NULL DEFAULT false,
        jets             BOOLEAN NOT NULL DEFAULT false,
        m79              BOOLEAN NOT NULL DEFAULT false,
        nade             BOOLEAN NOT NULL DEFAULT false,
        switch           BOOLEAN NOT NULL DEFAULT false,
        coop             BOOLEAN NOT NULL DEFAULT false,
        m79c             BOOLEAN NOT NULL DEFAULT false,
        race             BOOLEAN NOT NULL DEFAULT false,
        CONSTRAINT maps_hardest_rank_key UNIQUE (hardest_rank) DEFERRABLE INITIALLY DEFERRED,
        CONSTRAINT maps_progression_step_key UNIQUE (progression_step) DEFERRABLE INITIALLY DEFERRED
    );

    CREATE UNIQUE INDEX maps_name_key ON maps (lower(name));

    CREATE TABLE map_creators (
        map_id  BIGINT NOT NULL REFERENCES maps (id) ON DELETE CASCADE,
        user_id BIGINT NOT NULL REFERENCES users (id) ON DELETE CASCADE,
        ordinal SMALLINT NOT NULL CHECK (ordinal >= 0),
        PRIMARY KEY (map_id, user_id),
        UNIQUE (map_id, ordinal)
    );

    CREATE INDEX map_creators_user_idx ON map_creators (user_id);

    CREATE TABLE map_pools (
        league league NOT NULL,
        queue  queue NOT NULL,
        map_id BIGINT NOT NULL REFERENCES maps (id) ON DELETE CASCADE,
        PRIMARY KEY (league, queue, map_id)
    );

    CREATE TABLE server_keys (
        id           BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        name         TEXT NOT NULL CHECK (char_length(name) BETWEEN 1 AND 64),
        public_key   BYTEA NOT NULL UNIQUE CHECK (octet_length(public_key) = 32),
        host_matches BOOLEAN NOT NULL DEFAULT false,
        created_by   BIGINT REFERENCES users (id) ON DELETE SET NULL,
        created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
        revoked_at   TIMESTAMPTZ
    );

    CREATE TABLE records (
        id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        user_id       BIGINT NOT NULL REFERENCES users (id) ON DELETE CASCADE,
        map_id        BIGINT NOT NULL REFERENCES maps (id) ON DELETE CASCADE,
        server_key_id BIGINT NOT NULL REFERENCES server_keys (id),
        time_ms       INTEGER NOT NULL CHECK (time_ms > 0),
        set_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
        deleted_at    TIMESTAMPTZ,
        deleted_by    BIGINT REFERENCES users (id) ON DELETE SET NULL,
        delete_reason TEXT,
        CHECK ((deleted_at IS NULL) = (delete_reason IS NULL))
    );

    CREATE INDEX records_map_time_idx ON records (map_id, time_ms) WHERE deleted_at IS NULL;
    CREATE INDEX records_user_map_idx ON records (user_id, map_id) WHERE deleted_at IS NULL;
    CREATE INDEX records_set_at_idx ON records (set_at DESC) WHERE deleted_at IS NULL;
    CREATE INDEX records_server_key_idx ON records (server_key_id);

    CREATE TABLE map_standings (
        map_id         BIGINT NOT NULL REFERENCES maps (id) ON DELETE CASCADE,
        user_id        BIGINT NOT NULL REFERENCES users (id) ON DELETE CASCADE,
        best_record_id BIGINT NOT NULL REFERENCES records (id) ON DELETE CASCADE,
        best_time_ms   INTEGER NOT NULL CHECK (best_time_ms > 0),
        place          INTEGER NOT NULL CHECK (place > 0),
        PRIMARY KEY (map_id, user_id)
    );

    CREATE INDEX map_standings_place_idx ON map_standings (map_id, place);
    CREATE INDEX map_standings_user_idx ON map_standings (user_id, place);

    CREATE TABLE map_positions (
        id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        map_id     BIGINT NOT NULL REFERENCES maps (id) ON DELETE CASCADE,
        user_id    BIGINT NOT NULL REFERENCES users (id) ON DELETE CASCADE,
        old_place  INTEGER CHECK (old_place > 0),
        new_place  INTEGER CHECK (new_place > 0),
        changed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        CHECK (old_place IS DISTINCT FROM new_place)
    );

    CREATE INDEX map_positions_changed_at_idx ON map_positions (changed_at DESC);
    CREATE INDEX map_positions_user_idx ON map_positions (user_id, changed_at DESC);

    CREATE TABLE climb_stats (
        user_id      BIGINT PRIMARY KEY REFERENCES users (id) ON DELETE CASCADE,
        gold         INTEGER NOT NULL DEFAULT 0,
        silver       INTEGER NOT NULL DEFAULT 0,
        bronze       INTEGER NOT NULL DEFAULT 0,
        unique_caps  INTEGER NOT NULL DEFAULT 0,
        total_caps   INTEGER NOT NULL DEFAULT 0,
        hardest      INTEGER NOT NULL DEFAULT 0,
        maps_created INTEGER NOT NULL DEFAULT 0,
        playtime_ms  BIGINT NOT NULL DEFAULT 0
    );

    CREATE INDEX climb_stats_medals_idx ON climb_stats (gold DESC, silver DESC, bronze DESC);
    CREATE INDEX climb_stats_caps_idx ON climb_stats (unique_caps DESC);
    CREATE INDEX climb_stats_hardest_idx ON climb_stats (hardest DESC);

    CREATE TABLE ratings (
        user_id    BIGINT NOT NULL REFERENCES users (id) ON DELETE CASCADE,
        league     league NOT NULL,
        mmr        INTEGER NOT NULL DEFAULT 1000,
        wins       INTEGER NOT NULL DEFAULT 0,
        losses     INTEGER NOT NULL DEFAULT 0,
        updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        PRIMARY KEY (user_id, league)
    );

    CREATE INDEX ratings_leaderboard_idx ON ratings (league, mmr DESC);

    CREATE TABLE matches (
        id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        league      league NOT NULL,
        queue       queue NOT NULL,
        ranked      BOOLEAN NOT NULL,
        map_id      BIGINT REFERENCES maps (id) ON DELETE SET NULL,
        server      TEXT NOT NULL,
        server_key_id BIGINT NOT NULL REFERENCES server_keys (id),
        status      match_status NOT NULL DEFAULT 'allocated',
        created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
        started_at  TIMESTAMPTZ,
        finished_at TIMESTAMPTZ,
        CHECK (NOT (league = 'climb' AND queue = 'cooperation' AND ranked))
    );

    CREATE INDEX matches_league_finished_idx ON matches (league, finished_at DESC);

    CREATE TABLE match_sides (
        match_id BIGINT NOT NULL REFERENCES matches (id) ON DELETE CASCADE,
        side     SMALLINT NOT NULL CHECK (side IN (0, 1)),
        clan_id  BIGINT REFERENCES clans (id) ON DELETE SET NULL,
        score    INTEGER,
        result   match_result,
        PRIMARY KEY (match_id, side)
    );

    CREATE TABLE match_players (
        match_id   BIGINT NOT NULL REFERENCES matches (id) ON DELETE CASCADE,
        user_id    BIGINT NOT NULL REFERENCES users (id) ON DELETE CASCADE,
        side       SMALLINT NOT NULL,
        mmr_before INTEGER,
        mmr_change INTEGER,
        PRIMARY KEY (match_id, user_id),
        FOREIGN KEY (match_id, side) REFERENCES match_sides (match_id, side) ON DELETE CASCADE
    );

    CREATE INDEX match_players_user_idx ON match_players (user_id, match_id DESC);

    CREATE VIEW clan_rankings AS
    SELECT
        cm.clan_id,
        r.league,
        COUNT(*)                       AS members,
        ROUND(AVG(r.mmr))::INTEGER     AS mmr,
        COALESCE(SUM(s.unique_caps), 0) AS records,
        COALESCE(MAX(s.hardest), 0)    AS hardest,
        COALESCE(SUM(s.gold), 0)       AS gold,
        COALESCE(SUM(s.silver), 0)     AS silver,
        COALESCE(SUM(s.bronze), 0)     AS bronze
    FROM clan_members cm
    JOIN ratings r ON r.user_id = cm.user_id
    LEFT JOIN climb_stats s ON s.user_id = cm.user_id AND r.league = 'climb'
    GROUP BY cm.clan_id, r.league;

    CREATE VIEW country_rankings AS
    SELECT
        u.country_code,
        r.league,
        COUNT(*)                       AS members,
        ROUND(AVG(r.mmr))::INTEGER     AS mmr,
        COALESCE(SUM(s.unique_caps), 0) AS records,
        COALESCE(MAX(s.hardest), 0)    AS hardest,
        COALESCE(SUM(s.gold), 0)       AS gold,
        COALESCE(SUM(s.silver), 0)     AS silver,
        COALESCE(SUM(s.bronze), 0)     AS bronze
    FROM users u
    JOIN ratings r ON r.user_id = u.id
    LEFT JOIN climb_stats s ON s.user_id = u.id AND r.league = 'climb'
    GROUP BY u.country_code, r.league;
"""


def upgrade() -> None:
    op.execute(SCHEMA)


def downgrade() -> None:
    op.execute("DROP VIEW country_rankings, clan_rankings")
    op.execute(
        "DROP TABLE match_players, match_sides, matches, ratings, climb_stats, map_positions, "
        "map_standings, records, server_keys, map_pools, map_creators, maps, clan_members, clans, "
        "friendships, user_passkeys, refresh_tokens, soldier_appearances, user_links, users, countries"
    )
    op.execute(
        "DROP TYPE match_result, match_status, friendship_status, clan_role, profile_link, queue, league, "
        "user_role"
    )
