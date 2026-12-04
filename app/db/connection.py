"""Abre a conexão SQLite e aplica schema.sql."""

import sqlite3
import threading
from dataclasses import dataclass, field
from pathlib import Path

SCHEMA_PATH = Path(__file__).with_name("schema.sql")


@dataclass
class Db:
    """Conexão + lock compartilhados por todos os repositórios."""

    conn: sqlite3.Connection
    # shortcut: uma conexão + lock serializa tudo; trocar por pool se houver muito tráfego
    lock: threading.Lock = field(default_factory=threading.Lock)


def connect(path: str | Path) -> Db:
    """Use ":memory:" nos testes e no terminal."""
    if str(path) != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    # check_same_thread=False: o FastAPI e os lembretes usam threads; o lock serializa
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
    return Db(conn)
