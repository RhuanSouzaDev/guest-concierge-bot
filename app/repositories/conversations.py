"""Acesso ao histórico de mensagens e ao estado das conversas."""

import sqlite3
import threading
from datetime import datetime

from app.domain.models import Message


class ConversationRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn
        # shortcut: uma conexão + lock serializa tudo; trocar por pool se houver muito tráfego
        self._lock = threading.Lock()

    def save_if_new(self, msg: Message) -> bool:
        """Grava a mensagem; False se o id já existia (entrega duplicada). Atômico."""
        with self._lock, self._conn:
            cur = self._conn.execute(
                "INSERT OR IGNORE INTO messages (whatsapp_id, phone, role, text, created_at)"
                " VALUES (?, ?, ?, ?, ?)",
                (msg.id, msg.phone, msg.role, msg.text, msg.created_at.isoformat()),
            )
        return cur.rowcount == 1

    def recent(self, phone: str, limit: int) -> list[Message]:
        """Últimas `limit` mensagens da conversa, da mais antiga para a mais nova."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT whatsapp_id, phone, role, text, created_at FROM messages"
                " WHERE phone = ? ORDER BY id DESC LIMIT ?",
                (phone, limit),
            ).fetchall()
        return [
            Message(
                id=r["whatsapp_id"],
                phone=r["phone"],
                text=r["text"],
                role=r["role"],
                created_at=datetime.fromisoformat(r["created_at"]),
            )
            for r in reversed(rows)
        ]

    def is_paused(self, phone: str) -> bool:
        with self._lock:
            row = self._conn.execute(
                "SELECT status FROM conversations WHERE phone = ?", (phone,)
            ).fetchone()
        return row is not None and row["status"] == "paused"

    def set_paused(self, phone: str, paused: bool, house_id: str) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO conversations (phone, house_id, status) VALUES (?, ?, ?)"
                " ON CONFLICT (phone) DO UPDATE"
                " SET status = excluded.status, updated_at = CURRENT_TIMESTAMP",
                (phone, house_id, "paused" if paused else "active"),
            )
