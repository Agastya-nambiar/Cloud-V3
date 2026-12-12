"""Small SQLite store suitable for the t3.small deployment."""
import os
import sqlite3
from pathlib import Path


DB_PATH = Path(os.getenv("GREENOPS_DB_PATH", "/tmp/greenops.db"))


def _connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("""CREATE TABLE IF NOT EXISTS deployments (
        deployment_id TEXT PRIMARY KEY, application_name TEXT NOT NULL,
        image TEXT NOT NULL, cpu_cores REAL NOT NULL, memory_mb INTEGER NOT NULL,
        status TEXT NOT NULL, created_at TEXT NOT NULL)""")
    connection.commit()
    return connection


def save_deployment(deployment: dict):
    with _connect() as db:
        db.execute("INSERT INTO deployments VALUES (?, ?, ?, ?, ?, ?, ?)", tuple(deployment.values()))


def get_deployments() -> list[dict]:
    with _connect() as db:
        return [dict(row) for row in db.execute("SELECT * FROM deployments ORDER BY created_at DESC")]


def get_deployment(deployment_id: str):
    with _connect() as db:
        row = db.execute("SELECT * FROM deployments WHERE deployment_id = ?", (deployment_id,)).fetchone()
        return dict(row) if row else None
