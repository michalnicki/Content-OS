from __future__ import annotations
from datetime import datetime, timezone
from typing import Callable

from sqlalchemy import Engine, text

Migration = tuple[int, str, Callable]

def _baseline(conn):
    # Current schema is created by SQLAlchemy metadata. Future migrations can
    # ALTER existing tables here without deleting the user's local database.
    return None

MIGRATIONS: list[Migration] = [
    (1, "baseline_autonomous_content_os", _baseline),
]

def apply(engine:Engine)->dict:
    applied=[]
    with engine.begin() as conn:
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                applied_at TEXT NOT NULL
            )
        """))
        rows=conn.execute(text("SELECT version FROM schema_migrations")).fetchall()
        existing={int(row[0]) for row in rows}
        for version,name,fn in MIGRATIONS:
            if version in existing:
                continue
            fn(conn)
            conn.execute(
                text("INSERT INTO schema_migrations(version,name,applied_at) VALUES (:v,:n,:t)"),
                {"v":version,"n":name,"t":datetime.now(timezone.utc).isoformat()},
            )
            applied.append(version)
    return {"latest":max((x[0] for x in MIGRATIONS),default=0),"applied":applied}

def status(engine:Engine)->dict:
    with engine.begin() as conn:
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                applied_at TEXT NOT NULL
            )
        """))
        rows=conn.execute(text(
            "SELECT version,name,applied_at FROM schema_migrations ORDER BY version"
        )).mappings().all()
    latest=max((x[0] for x in MIGRATIONS),default=0)
    current=max((int(x["version"]) for x in rows),default=0)
    return {"current":current,"latest":latest,"up_to_date":current>=latest,"history":[dict(x) for x in rows]}
