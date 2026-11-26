"""Database connection helpers (SQLite)."""
import sqlite3
from flask import current_app, g
from werkzeug.security import generate_password_hash

from .helpers import now


def get_db():
    """One connection per request, reused until the request ends."""
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(e=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    """Create the tables (if missing) and make sure one admin account exists."""
    db = get_db()
    with current_app.open_resource("schema.sql") as f:
        db.executescript(f.read().decode("utf-8"))
    admin_email = current_app.config["ADMIN_EMAIL"]
    exists = db.execute("SELECT 1 FROM users WHERE role = 'admin' LIMIT 1").fetchone()
    if not exists:
        db.execute(
            "INSERT INTO users (name, email, password_hash, role, created_at) VALUES (?, ?, ?, 'admin', ?)",
            ("Civic Authority", admin_email,
             generate_password_hash(current_app.config["ADMIN_PASSWORD"], method="pbkdf2:sha256"), now()),
        )
        db.commit()
