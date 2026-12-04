"""Acesso ao histórico de mensagens e ao estado das conversas."""

from datetime import datetime

from app.db.connection import Db
from app.domain.models import Message


class ConversationRepository:
    def __init__(self, db: Db) -> None:
        self._conn = db.conn
        self._lock = db.lock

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

    def last_received_at(self, phone: str) -> datetime | None:
        """Quando esse número escreveu por último (abre a janela de 24h do WhatsApp)."""
        with self._lock:
            row = self._conn.execute(
                "SELECT MAX(created_at) AS t FROM messages WHERE phone = ? AND role = 'guest'",
                (phone,),
            ).fetchone()
        return datetime.fromisoformat(row["t"]) if row["t"] else None

    def is_paused(self, phone: str) -> bool:
        with self._lock:
            row = self._conn.execute(
                "SELECT status FROM conversations WHERE phone = ?", (phone,)
            ).fetchone()
        return row is not None and row["status"] == "paused"

    def set_paused(self, phone: str, paused: bool) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO conversations (phone, status) VALUES (?, ?)"
                " ON CONFLICT (phone) DO UPDATE"
                " SET status = excluded.status, updated_at = CURRENT_TIMESTAMP",
                (phone, "paused" if paused else "active"),
            )

    def paused_phones(self) -> set[str]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT phone FROM conversations WHERE status = 'paused'"
            ).fetchall()
        return {r["phone"] for r in rows}

    def get_menu(self, phone: str) -> tuple[str | None, int | None]:
        """(etapa do menu, hospedagem escolhida). A pergunta pendente já está no histórico."""
        with self._lock:
            row = self._conn.execute(
                "SELECT menu, stay_id FROM conversations WHERE phone = ?", (phone,)
            ).fetchone()
        return (row["menu"], row["stay_id"]) if row else (None, None)

    def set_menu(self, phone: str, menu: str | None, stay_id: int | None = None) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO conversations (phone, menu, stay_id) VALUES (?, ?, ?)"
                " ON CONFLICT (phone) DO UPDATE SET menu = excluded.menu,"
                " stay_id = excluded.stay_id, updated_at = CURRENT_TIMESTAMP",
                (phone, menu, stay_id),
            )
