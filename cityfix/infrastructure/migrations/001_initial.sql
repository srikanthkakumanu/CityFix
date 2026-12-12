CREATE EXTENSION IF NOT EXISTS postgis;

CREATE TABLE users (
    id                   uuid PRIMARY KEY,
    username             text NOT NULL UNIQUE,
    password_hash        text NOT NULL,
    role                 text NOT NULL CHECK (role IN ('resident', 'crew', 'admin')),
    created_at           timestamptz NOT NULL,
    must_change_password boolean NOT NULL DEFAULT false,
    reset_at             timestamptz,
    last_login_at        timestamptz
);

CREATE TABLE refresh_tokens (
    id          uuid PRIMARY KEY,
    family_id   uuid NOT NULL,
    user_id     uuid NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    token_hash  text NOT NULL UNIQUE,
    created_at  timestamptz NOT NULL,
    expires_at  timestamptz NOT NULL,
    rotated_at  timestamptz,
    revoked_at  timestamptz
);
CREATE INDEX refresh_tokens_user_idx ON refresh_tokens (user_id);
CREATE INDEX refresh_tokens_family_idx ON refresh_tokens (family_id);

CREATE TABLE issues (
    id               uuid PRIMARY KEY,
    issue_type       text NOT NULL,
    description      text NOT NULL,
    location         geography(Point, 4326) NOT NULL,
    address          text,
    reported_at      timestamptz NOT NULL,
    reporter_id      uuid REFERENCES users (id) ON DELETE SET NULL,
    reporter_contact text,
    duplicates       integer NOT NULL DEFAULT 0 CHECK (duplicates >= 0),
    status           text NOT NULL DEFAULT 'open',
    resolved_at      timestamptz,
    escalated_at     timestamptz
);
CREATE INDEX issues_location_idx ON issues USING gist (location);
CREATE INDEX issues_reporter_idx ON issues (reporter_id);
CREATE INDEX issues_unresolved_idx ON issues (status) WHERE status <> 'resolved';
