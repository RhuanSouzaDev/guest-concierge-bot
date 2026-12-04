CREATE TABLE IF NOT EXISTS conversations (
    phone      TEXT PRIMARY KEY,
    house_id   TEXT NOT NULL,
    status     TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'paused')),
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS messages (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    whatsapp_id TEXT NOT NULL UNIQUE,  -- deduplicação: a Meta pode entregar a mesma mensagem 2x
    phone       TEXT NOT NULL,
    role        TEXT NOT NULL CHECK (role IN ('guest', 'bot')),
    text        TEXT NOT NULL,
    created_at  TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_messages_phone ON messages (phone, id);
