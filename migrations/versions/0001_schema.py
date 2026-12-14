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
    CREATE TYPE profile_link AS ENUM ('youtube', 'twitch', 'github', 'discord');
    CREATE TYPE friendship_status AS ENUM ('pending', 'accepted');

    CREATE TABLE country (
        code CHAR(2) PRIMARY KEY CHECK (code ~ '^[A-Z]{2}$'),
        name TEXT NOT NULL UNIQUE
    );

    CREATE TABLE player (
        id             BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        username       TEXT NOT NULL CHECK (char_length(username) BETWEEN 1 AND 16),
        password_hash  TEXT NOT NULL,
        country_code   CHAR(2) NOT NULL REFERENCES country (code),
        created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
        last_active_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );

    CREATE UNIQUE INDEX player_username_key ON player (lower(username));
    CREATE INDEX player_country_idx ON player (country_code);

    CREATE TABLE player_link (
        player_id BIGINT NOT NULL REFERENCES player (id) ON DELETE CASCADE,
        kind      profile_link NOT NULL,
        value     TEXT NOT NULL CHECK (char_length(value) BETWEEN 1 AND 200),
        PRIMARY KEY (player_id, kind)
    );

    CREATE TABLE soldier_appearance (
        player_id        BIGINT PRIMARY KEY REFERENCES player (id) ON DELETE CASCADE,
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

    CREATE TABLE refresh_token (
        id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        player_id  BIGINT NOT NULL REFERENCES player (id) ON DELETE CASCADE,
        token_hash BYTEA NOT NULL UNIQUE,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        expires_at TIMESTAMPTZ NOT NULL,
        revoked_at TIMESTAMPTZ
    );

    CREATE INDEX refresh_token_player_idx ON refresh_token (player_id);

    CREATE TABLE player_passkey (
        id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        player_id     BIGINT NOT NULL REFERENCES player (id) ON DELETE CASCADE,
        credential_id BYTEA NOT NULL UNIQUE,
        public_key    BYTEA NOT NULL,
        sign_count    BIGINT NOT NULL DEFAULT 0,
        name          TEXT NOT NULL DEFAULT '' CHECK (char_length(name) <= 64),
        created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
        last_used_at  TIMESTAMPTZ
    );

    CREATE INDEX player_passkey_player_idx ON player_passkey (player_id);

    CREATE TABLE friendship (
        requester_id BIGINT NOT NULL REFERENCES player (id) ON DELETE CASCADE,
        addressee_id BIGINT NOT NULL REFERENCES player (id) ON DELETE CASCADE,
        status       friendship_status NOT NULL DEFAULT 'pending',
        created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
        accepted_at  TIMESTAMPTZ,
        PRIMARY KEY (requester_id, addressee_id),
        CHECK (requester_id <> addressee_id)
    );

    CREATE UNIQUE INDEX friendship_pair_key
        ON friendship (LEAST(requester_id, addressee_id), GREATEST(requester_id, addressee_id));
    CREATE INDEX friendship_addressee_idx ON friendship (addressee_id);

    CREATE TABLE clan (
        id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        name       TEXT NOT NULL CHECK (char_length(name) BETWEEN 1 AND 32),
        tag        TEXT NOT NULL CHECK (char_length(tag) BETWEEN 1 AND 8),
        created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );

    CREATE UNIQUE INDEX clan_name_key ON clan (lower(name));
    CREATE UNIQUE INDEX clan_tag_key ON clan (lower(tag));

    CREATE TABLE clan_member (
        player_id BIGINT PRIMARY KEY REFERENCES player (id) ON DELETE CASCADE,
        clan_id   BIGINT NOT NULL REFERENCES clan (id) ON DELETE CASCADE,
        joined_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );

    CREATE INDEX clan_member_clan_idx ON clan_member (clan_id);
"""


def upgrade() -> None:
    op.execute(SCHEMA)


def downgrade() -> None:
    op.execute(
        "DROP TABLE clan_member, clan, friendship, player_passkey, refresh_token, soldier_appearance, "
        "player_link, player, country"
    )
    op.execute("DROP TYPE friendship_status, profile_link")
