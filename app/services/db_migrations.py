from __future__ import annotations
from datetime import datetime, timezone
from typing import Callable

from sqlalchemy import Engine, text

Migration = tuple[int, str, Callable]

def _baseline(conn):
    # Current schema is created by SQLAlchemy metadata. Future migrations can
    # ALTER existing tables here without deleting the user's local database.
    return None

def _column_names(conn, table:str)->set[str]:
    try:
        rows=conn.execute(text(f"PRAGMA table_info({table})")).fetchall()
        return {str(row[1]) for row in rows}
    except Exception:
        return set()

def _creator_business_foundation(conn):
    profile_cols=_column_names(conn,"profile_policies")
    if "operator_timezone" not in profile_cols:
        conn.execute(text("ALTER TABLE profile_policies ADD COLUMN operator_timezone VARCHAR(64) DEFAULT 'Europe/Warsaw'"))
    if "audience_timezone" not in profile_cols:
        conn.execute(text("ALTER TABLE profile_policies ADD COLUMN audience_timezone VARCHAR(64) DEFAULT 'Europe/Warsaw'"))

    post_cols=_column_names(conn,"posts")
    if "content_tier" not in post_cols:
        conn.execute(text("ALTER TABLE posts ADD COLUMN content_tier VARCHAR(32) DEFAULT 'STANDARD'"))

    slot_cols=_column_names(conn,"editorial_slots")
    if "content_tier" not in slot_cols:
        conn.execute(text("ALTER TABLE editorial_slots ADD COLUMN content_tier VARCHAR(32) DEFAULT 'STANDARD'"))

    conn.execute(text("""
        UPDATE profile_policies
        SET region='US',
            language='en',
            timezone='America/New_York',
            operator_timezone='Europe/Warsaw',
            audience_timezone='America/New_York',
            allowed_formats_json='["photo","carousel","reel"]'
        WHERE profile_id='modelka'
    """))

MIGRATIONS: list[Migration] = [
    (1, "baseline_autonomous_content_os", _baseline),
    (2, "creator_business_foundation", _creator_business_foundation),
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
