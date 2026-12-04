"""Hospedagens e lembretes. Datas gravadas em UTC (ISO 8601) para comparar como texto."""

import sqlite3
from datetime import UTC, datetime

from app.db.connection import Db
from app.domain.models import Stay, StayKind

_COLUMNS = "id, phone, guest_name, house_id, status, created_at, checkin_at, checkout_at"


def _iso(dt: datetime | None) -> str | None:
    return dt.astimezone(UTC).isoformat() if dt else None


def _dt(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


def _stay(row: sqlite3.Row) -> Stay:
    return Stay(
        id=row["id"],
        phone=row["phone"],
        guest_name=row["guest_name"],
        house_id=row["house_id"],
        status=row["status"],
        created_at=datetime.fromisoformat(row["created_at"]),
        checkin_at=_dt(row["checkin_at"]),
        checkout_at=_dt(row["checkout_at"]),
    )


class StayRepository:
    def __init__(self, db: Db) -> None:
        self._conn = db.conn
        self._lock = db.lock

    def _query(self, sql: str, params: tuple = ()) -> list[Stay]:
        with self._lock:
            return [_stay(r) for r in self._conn.execute(sql, params).fetchall()]

    def create(self, phone: str, guest_name: str, house_id: str, now: datetime) -> Stay:
        with self._lock, self._conn:
            cur = self._conn.execute(
                "INSERT INTO stays (phone, guest_name, house_id, created_at) VALUES (?, ?, ?, ?)",
                (phone, guest_name, house_id, _iso(now)),
            )
        stay = self.get(cur.lastrowid)
        assert stay is not None
        return stay

    def get(self, stay_id: int) -> Stay | None:
        found = self._query(f"SELECT {_COLUMNS} FROM stays WHERE id = ?", (stay_id,))
        return found[0] if found else None

    def active(self, phone: str | None = None) -> list[Stay]:
        """Ativas, do check-in mais próximo para o mais distante (sem data por último)."""
        where, params = ("AND phone = ?", (phone,)) if phone else ("", ())
        return self._query(
            f"SELECT {_COLUMNS} FROM stays WHERE status = 'active' {where}"
            " ORDER BY checkin_at IS NULL, checkin_at, created_at",
            params,
        )

    def history(self, phone: str | None, limit: int, offset: int) -> list[Stay]:
        """Todas, da mais recente para a mais antiga (check-in; sem data, o cadastro)."""
        where, params = ("WHERE phone = ?", (phone,)) if phone else ("", ())
        return self._query(
            f"SELECT {_COLUMNS} FROM stays {where}"
            " ORDER BY COALESCE(checkin_at, created_at) DESC, id DESC LIMIT ? OFFSET ?",
            (*params, limit, offset),
        )

    def set_time(self, stay_id: int, kind: StayKind, when: datetime | None) -> None:
        column = "checkin_at" if kind == "checkin" else "checkout_at"
        with self._lock, self._conn:
            self._conn.execute(f"UPDATE stays SET {column} = ? WHERE id = ?", (_iso(when), stay_id))

    def close(self, stay_id: int, now: datetime) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE stays SET status = 'closed', closed_at = ? WHERE id = ?",
                (_iso(now), stay_id),
            )
            self._conn.execute(
                "DELETE FROM reminders WHERE stay_id = ? AND sent_at IS NULL", (stay_id,)
            )

    def checkout_before(self, limit: datetime) -> list[Stay]:
        """Ativas com check-out anterior a `limit` (para encerrar sozinhas)."""
        return self._query(
            f"SELECT {_COLUMNS} FROM stays WHERE status = 'active'"
            " AND checkout_at IS NOT NULL AND checkout_at < ?",
            (_iso(limit),),
        )

    def replace_reminders(self, stay_id: int, kind: StayKind, send_at: list[datetime]) -> None:
        """Apaga os lembretes pendentes desse horário e agenda os novos."""
        with self._lock, self._conn:
            self._conn.execute(
                "DELETE FROM reminders WHERE stay_id = ? AND kind = ? AND sent_at IS NULL",
                (stay_id, kind),
            )
            self._conn.executemany(
                "INSERT INTO reminders (stay_id, kind, send_at) VALUES (?, ?, ?)",
                [(stay_id, kind, _iso(t)) for t in send_at],
            )

    def due_reminders(self, now: datetime) -> list[tuple[int, StayKind, Stay]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT r.id AS reminder_id, r.kind, s.id, s.phone, s.guest_name, s.house_id,"
                " s.status, s.created_at, s.checkin_at, s.checkout_at"
                " FROM reminders r JOIN stays s ON s.id = r.stay_id"
                " WHERE r.sent_at IS NULL AND r.send_at <= ? AND s.status = 'active'"
                " ORDER BY r.send_at",
                (_iso(now),),
            ).fetchall()
        return [(r["reminder_id"], r["kind"], _stay(r)) for r in rows]

    def mark_reminder_sent(self, reminder_id: int, now: datetime) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE reminders SET sent_at = ? WHERE id = ?", (_iso(now), reminder_id)
            )
