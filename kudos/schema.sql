-- Kudos System schema (SQLite)

DROP TABLE IF EXISTS moderation_log;
DROP TABLE IF EXISTS kudos;
DROP TABLE IF EXISTS users;

CREATE TABLE users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT    NOT NULL UNIQUE,
    display_name  TEXT    NOT NULL,
    password_hash TEXT    NOT NULL,
    is_admin      INTEGER NOT NULL DEFAULT 0,          -- boolean
    created_at    TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE kudos (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    sender_id         INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    recipient_id      INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    message           TEXT    NOT NULL CHECK (length(message) BETWEEN 1 AND 500),
    created_at        TEXT    NOT NULL DEFAULT (datetime('now')),
    -- Moderation fields (added during spec review)
    is_visible        INTEGER NOT NULL DEFAULT 1,      -- boolean, default true
    moderated_by      INTEGER REFERENCES users(id) ON DELETE SET NULL,
    moderated_at      TEXT,
    moderation_reason TEXT,
    CHECK (sender_id <> recipient_id)
);

CREATE INDEX idx_kudos_feed   ON kudos (is_visible, created_at DESC);
CREATE INDEX idx_kudos_sender ON kudos (sender_id, created_at);

-- Audit trail: every hide / unhide / delete is recorded, even after a hard delete.
CREATE TABLE moderation_log (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    kudos_id   INTEGER NOT NULL,                      -- no FK: survives deletion
    admin_id   INTEGER NOT NULL REFERENCES users(id),
    action     TEXT    NOT NULL CHECK (action IN ('hide', 'unhide', 'delete')),
    reason     TEXT,
    message_snapshot TEXT,
    created_at TEXT    NOT NULL DEFAULT (datetime('now'))
);
