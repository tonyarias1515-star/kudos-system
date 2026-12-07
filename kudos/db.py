"""Database helpers (SQLite)."""

import sqlite3
from pathlib import Path

import click
from flask import current_app, g
from werkzeug.security import generate_password_hash

SEED_USERS = [
    # username, display name, is_admin
    ("admin", "Admin User", 1),
    ("aroha", "Aroha Ngata", 0),
    ("ben", "Ben Carter", 0),
    ("chen", "Chen Wei", 0),
    ("divya", "Divya Patel", 0),
]
DEMO_PASSWORD = "password123"


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(_exc=None) -> None:
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db(seed: bool = True) -> None:
    db = get_db()
    schema = Path(__file__).with_name("schema.sql").read_text()
    db.executescript(schema)
    if seed:
        db.executemany(
            "INSERT INTO users (username, display_name, password_hash, is_admin) "
            "VALUES (?, ?, ?, ?)",
            [
                (u, name, generate_password_hash(DEMO_PASSWORD), admin)
                for u, name, admin in SEED_USERS
            ],
        )
    db.commit()


@click.command("init-db")
def init_db_command() -> None:
    """Drop and recreate the tables, then add demo users."""
    init_db()
    click.echo(f"Database initialised. Demo password for all users: {DEMO_PASSWORD}")


def init_app(app) -> None:
    app.teardown_appcontext(close_db)
    app.cli.add_command(init_db_command)
