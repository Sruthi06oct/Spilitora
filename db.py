"""SQLite connection, initialization, and first-run demonstration data."""

import sqlite3
from pathlib import Path

from flask import current_app, g


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(_error=None) -> None:
    connection = g.pop("db", None)
    if connection is not None:
        connection.close()


def init_db(app) -> None:
    schema = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")
    with app.app_context():
        db = get_db()
        db.executescript(schema)
        settlement_columns = {
            row["name"] for row in db.execute("PRAGMA table_info(settlements)")
        }
        if "is_confirmed" not in settlement_columns:
            db.execute(
                """ALTER TABLE settlements
                   ADD COLUMN is_confirmed INTEGER NOT NULL DEFAULT 0
                   CHECK(is_confirmed IN (0, 1))"""
            )
        expense_columns = {row["name"] for row in db.execute("PRAGMA table_info(expenses)")}
        for column, definition in (
            ("receipt_data", "BLOB"),
            ("receipt_mimetype", "TEXT"),
            ("receipt_filename", "TEXT"),
        ):
            if column not in expense_columns:
                db.execute(f"ALTER TABLE expenses ADD COLUMN {column} {definition}")
        if db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
            _seed_demo(db)
        db.commit()
    app.teardown_appcontext(close_db)


def _seed_demo(db: sqlite3.Connection) -> None:
    """Create a small sample group once, without resetting existing data."""
    db.executemany("INSERT INTO users(name) VALUES (?)", [("Aarav",), ("Mira",), ("Kabir",)])
    ids = {row["name"]: row["id"] for row in db.execute("SELECT id, name FROM users ORDER BY id")}
    cursor = db.execute(
        "INSERT INTO groups(name, description) VALUES (?, ?)",
        ("Weekend Foodies", "Shared meals, tracked simply."),
    )
    group_id = cursor.lastrowid
    db.executemany(
        "INSERT INTO group_members(group_id, user_id) VALUES (?, ?)",
        [(group_id, user_id) for user_id in ids.values()],
    )
    db.execute("INSERT INTO budgets(group_id, amount_paise) VALUES (?, ?)", (group_id, 150000))
    cursor = db.execute(
        "INSERT INTO expenses(group_id, title, category, payer_id, amount_paise, split_method) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (group_id, "Sunday brunch", "Dining", ids["Mira"], 125000, "equal"),
    )
    expense_id = cursor.lastrowid
    portions = [41667, 41667, 41666]
    db.executemany(
        "INSERT INTO splits(expense_id, user_id, amount_paise) VALUES (?, ?, ?)",
        [(expense_id, user_id, amount) for user_id, amount in zip(ids.values(), portions)],
    )


def rows_as_dicts(rows) -> list[dict]:
    return [dict(row) for row in rows]
