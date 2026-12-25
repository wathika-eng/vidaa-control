"""SQLite persistence for VIDAA configuration and application data."""

import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, Iterator, Optional


def get_database_path() -> Path:
    """Return the configured SQLite database path."""
    configured_path = os.environ.get("VIDAA_DB_PATH")
    if configured_path:
        return Path(configured_path).expanduser()
    return Path.home() / ".config" / "vidaa" / "vidaa.db"


class SQLiteDatabase:
    """Small SQLite data store shared by config, tokens, and preferences."""

    def __init__(self, path: Optional[Path] = None):
        self.path = Path(path).expanduser() if path is not None else get_database_path()

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            descriptor = os.open(
                self.path,
                os.O_CREAT | os.O_EXCL | os.O_WRONLY,
                0o600,
            )
            os.close(descriptor)
        except FileExistsError:
            pass
        connection = sqlite3.connect(str(self.path), timeout=10)
        try:
            connection.execute("PRAGMA busy_timeout = 10000")
            connection.execute(
                "CREATE TABLE IF NOT EXISTS app_config ("
                "id INTEGER PRIMARY KEY CHECK (id = 1), payload TEXT NOT NULL)"
            )
            connection.execute(
                "CREATE TABLE IF NOT EXISTS auth_tokens ("
                "token_key TEXT PRIMARY KEY, payload TEXT NOT NULL)"
            )
            connection.execute(
                "CREATE TABLE IF NOT EXISTS settings ("
                "key TEXT PRIMARY KEY, value TEXT NOT NULL)"
            )
            connection.execute(
                "CREATE TABLE IF NOT EXISTS metadata ("
                "key TEXT PRIMARY KEY, value TEXT NOT NULL)"
            )
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()
            try:
                os.chmod(self.path, 0o600)
            except OSError:
                pass

    def load_config(self) -> Optional[Dict[str, Any]]:
        with self._connection() as connection:
            row = connection.execute(
                "SELECT payload FROM app_config WHERE id = 1"
            ).fetchone()
        return json.loads(row[0]) if row else None

    def save_config(self, config: Dict[str, Any]) -> None:
        payload = json.dumps(config, ensure_ascii=False)
        with self._connection() as connection:
            connection.execute(
                "INSERT INTO app_config (id, payload) VALUES (1, ?) "
                "ON CONFLICT(id) DO UPDATE SET payload = excluded.payload",
                (payload,),
            )

    def load_tokens(self) -> Dict[str, Any]:
        with self._connection() as connection:
            rows = connection.execute(
                "SELECT token_key, payload FROM auth_tokens"
            ).fetchall()
        return {key: json.loads(payload) for key, payload in rows}

    def save_tokens(self, tokens: Dict[str, Any]) -> None:
        with self._connection() as connection:
            connection.execute("DELETE FROM auth_tokens")
            connection.executemany(
                "INSERT INTO auth_tokens (token_key, payload) VALUES (?, ?)",
                [
                    (key, json.dumps(value, ensure_ascii=False))
                    for key, value in tokens.items()
                ],
            )

    def get_setting(self, key: str, default: Any = None) -> Any:
        with self._connection() as connection:
            row = connection.execute(
                "SELECT value FROM settings WHERE key = ?", (key,)
            ).fetchone()
        return json.loads(row[0]) if row else default

    def set_setting(self, key: str, value: Any) -> None:
        payload = json.dumps(value, ensure_ascii=False)
        with self._connection() as connection:
            connection.execute(
                "INSERT INTO settings (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, payload),
            )

    def get_metadata(self, key: str) -> Optional[str]:
        with self._connection() as connection:
            row = connection.execute(
                "SELECT value FROM metadata WHERE key = ?", (key,)
            ).fetchone()
        return row[0] if row else None

    def set_metadata(self, key: str, value: str) -> None:
        with self._connection() as connection:
            connection.execute(
                "INSERT INTO metadata (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, value),
            )


def get_setting(key: str, default: Any = None) -> Any:
    """Get a user preference from the default database."""
    return SQLiteDatabase().get_setting(key, default)


def set_setting(key: str, value: Any) -> None:
    """Save a user preference to the default database."""
    SQLiteDatabase().set_setting(key, value)
