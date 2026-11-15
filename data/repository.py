"""SQLite persistence: profiles, backups, activity_log, settings.

The database lives at ~/.remote_pg_backup.db. Passwords are NEVER stored
here — they belong to core.security / the OS keyring.
"""
import os
import sqlite3
import threading
from datetime import datetime

DB_PATH = os.path.join(os.path.expanduser("~"), ".remote_pg_backup_new.db")

DEFAULT_SETTINGS = {
    "remote_staging_dir": "~/.pg_backups_staging",
    "local_backup_dir": "~/PostgresBackups",
    "default_format": "custom",
    "delete_remote": "1",
    "retention_keep": "10",
    "active_profile_id": "",
}

PROFILE_FIELDS = ("name", "ssh_host", "ssh_port", "ssh_user", "auth_method",
                  "key_path", "db_name", "db_user", "db_host", "db_port")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS profiles (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL UNIQUE,
    ssh_host    TEXT NOT NULL,
    ssh_port    INTEGER NOT NULL DEFAULT 22,
    ssh_user    TEXT NOT NULL,
    auth_method TEXT NOT NULL DEFAULT 'password',
    key_path    TEXT NOT NULL DEFAULT '',
    db_name     TEXT NOT NULL,
    db_user     TEXT NOT NULL,
    db_host     TEXT NOT NULL DEFAULT '127.0.0.1',
    db_port     INTEGER NOT NULL DEFAULT 5432,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS backups (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    profile_id   INTEGER,
    profile_name TEXT NOT NULL,
    db_name      TEXT NOT NULL,
    filename     TEXT NOT NULL,
    local_path   TEXT NOT NULL,
    remote_path  TEXT NOT NULL DEFAULT '',
    format       TEXT NOT NULL,
    size_bytes   INTEGER NOT NULL DEFAULT 0,
    status       TEXT NOT NULL DEFAULT 'success',
    created_at   TEXT NOT NULL,
    duration     REAL NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS activity_log (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    ts      TEXT NOT NULL,
    level   TEXT NOT NULL,
    message TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class Repository:
    def __init__(self, path=DB_PATH):
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.executescript(_SCHEMA)
            self._conn.commit()

    def close(self):
        with self._lock:
            self._conn.close()

    # -------------------------------------------------------------- profiles
    def list_profiles(self):
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM profiles ORDER BY name COLLATE NOCASE").fetchall()
        return [dict(row) for row in rows]

    def get_profile(self, profile_id):
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM profiles WHERE id=?", (profile_id,)).fetchone()
        return dict(row) if row else None

    def save_profile(self, payload, profile_id=None):
        data = {field: payload.get(field, "") for field in PROFILE_FIELDS}
        data["ssh_port"] = int(data["ssh_port"] or 22)
        data["db_port"] = int(data["db_port"] or 5432)
        values = [data[field] for field in PROFILE_FIELDS]
        try:
            with self._lock:
                if profile_id is None:
                    cursor = self._conn.execute(
                        f"INSERT INTO profiles ({', '.join(PROFILE_FIELDS)}, "
                        "created_at, updated_at) VALUES "
                        f"({', '.join('?' for _ in PROFILE_FIELDS)}, ?, ?)",
                        values + [_now(), _now()])
                    profile_id = cursor.lastrowid
                else:
                    assignments = ", ".join(f"{field}=?" for field in PROFILE_FIELDS)
                    self._conn.execute(
                        f"UPDATE profiles SET {assignments}, updated_at=? WHERE id=?",
                        values + [_now(), profile_id])
                self._conn.commit()
        except sqlite3.IntegrityError:
            raise ValueError(f"A profile named '{data['name']}' already exists.")
        return profile_id

    def delete_profile(self, profile_id):
        with self._lock:
            self._conn.execute("DELETE FROM profiles WHERE id=?", (profile_id,))
            self._conn.commit()

    # --------------------------------------------------------------- backups
    def add_backup(self, meta):
        with self._lock:
            cursor = self._conn.execute(
                "INSERT INTO backups (profile_id, profile_name, db_name, filename, "
                "local_path, remote_path, format, size_bytes, status, created_at, "
                "duration) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (meta["profile_id"], meta["profile_name"], meta["db_name"],
                 meta["filename"], meta["local_path"], meta["remote_path"],
                 meta["format"], meta["size_bytes"], meta["status"],
                 meta["created_at"], meta["duration"]))
            self._conn.commit()
        return cursor.lastrowid

    def list_backups(self, search="", limit=500):
        query = "SELECT * FROM backups"
        params = []
        if search:
            query += " WHERE filename LIKE ? OR db_name LIKE ? OR profile_name LIKE ?"
            needle = f"%{search}%"
            params = [needle, needle, needle]
        query += " ORDER BY id DESC LIMIT ?"
        params.append(limit)
        with self._lock:
            rows = self._conn.execute(query, params).fetchall()
        return [dict(row) for row in rows]

    def get_backup(self, backup_id):
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM backups WHERE id=?", (backup_id,)).fetchone()
        return dict(row) if row else None

    def backup_stats(self):
        with self._lock:
            totals = self._conn.execute(
                "SELECT COUNT(*) AS c, COALESCE(SUM(size_bytes), 0) AS s "
                "FROM backups WHERE status='success'").fetchone()
            last = self._conn.execute(
                "SELECT * FROM backups ORDER BY id DESC LIMIT 1").fetchone()
        return {"count": totals["c"], "total_size": totals["s"],
                "last": dict(last) if last else None}

    def enforce_retention(self, keep):
        """Delete DB rows beyond the newest `keep` successes; return removed rows."""
        if keep <= 0:
            return []
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, local_path, filename FROM backups "
                "WHERE status='success' ORDER BY id DESC LIMIT -1 OFFSET ?",
                (keep,)).fetchall()
            removed = [dict(row) for row in rows]
            if removed:
                self._conn.executemany(
                    "DELETE FROM backups WHERE id=?",
                    [(row["id"],) for row in removed])
                self._conn.commit()
        return removed

    # -------------------------------------------------------------- activity
    def add_activity(self, level, message):
        with self._lock:
            self._conn.execute(
                "INSERT INTO activity_log (ts, level, message) VALUES (?, ?, ?)",
                (_now(), level, message))
            self._conn.execute(
                "DELETE FROM activity_log WHERE id NOT IN "
                "(SELECT id FROM activity_log ORDER BY id DESC LIMIT 1000)")
            self._conn.commit()

    def recent_activity(self, limit=8):
        with self._lock:
            rows = self._conn.execute(
                "SELECT ts, level, message FROM activity_log "
                "ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [dict(row) for row in reversed(rows)]

    # -------------------------------------------------------------- settings
    def get_settings(self):
        merged = dict(DEFAULT_SETTINGS)
        with self._lock:
            rows = self._conn.execute("SELECT key, value FROM settings").fetchall()
        for row in rows:
            merged[row["key"]] = row["value"]
        return merged

    def save_settings(self, mapping):
        with self._lock:
            self._conn.executemany(
                "INSERT INTO settings (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                [(str(key), str(value)) for key, value in mapping.items()])
            self._conn.commit()