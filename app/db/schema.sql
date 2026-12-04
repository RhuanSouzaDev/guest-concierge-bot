-- Estado da conversa com cada hóspede (pausa e menu de escolha de casa)
CREATE TABLE IF NOT EXISTS conversations (
    phone        TEXT PRIMARY KEY,
    status       TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'paused')),
    -- menu de quem tem 2+ hospedagens: choose (lista enviada) | more (perguntou "mais dúvidas?")
    -- | selected (respondeu "sim": a próxima pergunta vai para stay_id)
    menu         TEXT CHECK (menu IN ('choose', 'more', 'selected')),
    stay_id      INTEGER,
    updated_at   TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS messages (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    whatsapp_id TEXT NOT NULL UNIQUE,  -- deduplicação: a Meta pode entregar a mesma mensagem 2x
    phone       TEXT NOT NULL,
    role        TEXT NOT NULL CHECK (role IN ('guest', 'bot', 'host')),
    text        TEXT NOT NULL,
    created_at  TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_messages_phone ON messages (phone, id);

CREATE TABLE IF NOT EXISTS stays (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    phone       TEXT NOT NULL,
    guest_name  TEXT NOT NULL,
    house_id    TEXT NOT NULL,
    status      TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'closed')),
    checkin_at  TEXT,  -- ISO 8601 com fuso
    checkout_at TEXT,
    created_at  TEXT NOT NULL,
    closed_at   TEXT
);

CREATE INDEX IF NOT EXISTS idx_stays_phone ON stays (phone, status);

CREATE TABLE IF NOT EXISTS reminders (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    stay_id INTEGER NOT NULL REFERENCES stays (id),
    kind    TEXT NOT NULL CHECK (kind IN ('checkin', 'checkout')),
    send_at TEXT NOT NULL,  -- ISO 8601 em UTC
    sent_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_reminders_due ON reminders (sent_at, send_at);
