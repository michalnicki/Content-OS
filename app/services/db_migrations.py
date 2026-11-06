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

def _workspace_tenant_foundation(conn):
    # Metadata creates the new tenant tables first. Preserve and backfill every
    # existing profile in place; preview_demo is the only preview tenant row.
    profile_cols = _column_names(conn, "profiles")
    if "workspace_id" not in profile_cols:
        conn.execute(text("ALTER TABLE profiles ADD COLUMN workspace_id VARCHAR(64)"))

    conn.execute(text("""
        INSERT INTO users(id,email,display_name,active,created_at)
        SELECT 'default_user','local-user@content-os.invalid','Local Content OS User',1,CURRENT_TIMESTAMP
        WHERE NOT EXISTS (SELECT 1 FROM users WHERE id='default_user')
    """))
    conn.execute(text("""
        INSERT INTO workspaces(id,name,slug,kind,active,created_at)
        SELECT 'default_workspace','Default Workspace','default-workspace','default',1,CURRENT_TIMESTAMP
        WHERE NOT EXISTS (SELECT 1 FROM workspaces WHERE id='default_workspace')
    """))
    conn.execute(text("""
        INSERT INTO workspace_members(workspace_id,user_id,role,active,created_at)
        SELECT 'default_workspace','default_user','owner',1,CURRENT_TIMESTAMP
        WHERE NOT EXISTS (
            SELECT 1 FROM workspace_members
            WHERE workspace_id='default_workspace' AND user_id='default_user'
        )
    """))

    preview_exists = conn.execute(text(
        "SELECT 1 FROM profiles WHERE id='preview_demo' LIMIT 1"
    )).first()
    if preview_exists:
        conn.execute(text("""
            INSERT INTO users(id,email,display_name,active,created_at)
            SELECT 'preview_user','preview-user@content-os.invalid','Render Preview User',1,CURRENT_TIMESTAMP
            WHERE NOT EXISTS (SELECT 1 FROM users WHERE id='preview_user')
        """))
        conn.execute(text("""
            INSERT INTO workspaces(id,name,slug,kind,active,created_at)
            SELECT 'preview_workspace','Preview Workspace','preview-workspace','preview',1,CURRENT_TIMESTAMP
            WHERE NOT EXISTS (SELECT 1 FROM workspaces WHERE id='preview_workspace')
        """))
        conn.execute(text("""
            INSERT INTO workspace_members(workspace_id,user_id,role,active,created_at)
            SELECT 'preview_workspace','preview_user','owner',1,CURRENT_TIMESTAMP
            WHERE NOT EXISTS (
                SELECT 1 FROM workspace_members
                WHERE workspace_id='preview_workspace' AND user_id='preview_user'
            )
        """))
        conn.execute(text(
            "UPDATE profiles SET workspace_id='preview_workspace' WHERE id='preview_demo'"
        ))

    conn.execute(text("""
        UPDATE profiles SET workspace_id='default_workspace'
        WHERE (workspace_id IS NULL OR workspace_id='') AND id<>'preview_demo'
    """))
    unassigned = conn.execute(text(
        "SELECT COUNT(*) FROM profiles WHERE workspace_id IS NULL OR workspace_id=''"
    )).scalar_one()
    if unassigned:
        raise RuntimeError(f"Workspace migration left {unassigned} profiles unassigned")
    conn.execute(text(
        "CREATE INDEX IF NOT EXISTS ix_profiles_workspace_id ON profiles(workspace_id)"
    ))

def _provider_connection_foundation(conn):
    # SQLAlchemy metadata creates these tables before migrations run. This
    # migration records the durable C2 boundary and adds lookup indexes safely.
    tables = {
        str(row[0]) for row in conn.execute(text(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )).fetchall()
    }
    missing = {"provider_connections", "oauth_sessions"} - tables
    if missing:
        raise RuntimeError(f"Provider connection schema missing tables: {sorted(missing)}")
    conn.execute(text(
        "CREATE INDEX IF NOT EXISTS ix_provider_connections_workspace_profile "
        "ON provider_connections(workspace_id, profile_id)"
    ))
    conn.execute(text(
        "CREATE INDEX IF NOT EXISTS ix_oauth_sessions_tenant_state "
        "ON oauth_sessions(workspace_id, actor_user_id, state_digest)"
    ))


def _backend_v2_campaign_foundation(conn):
    """Add V2 links without rewriting or assigning historical content."""
    additions = {
        "posts": {"campaign_id": "INTEGER"},
        "content_sessions": {"campaign_id": "INTEGER"},
        "editorial_slots": {"campaign_id": "INTEGER"},
        # ad_campaigns already has an external-ad campaign identity, so use an
        # unambiguous link to the new Content OS Campaign container.
        "ad_campaigns": {"content_campaign_id": "INTEGER"},
        "ad_creatives": {"content_campaign_id": "INTEGER"},
        "ad_recommendations": {"campaign_id": "INTEGER"},
        "provider_connections": {
            "connection_type": "VARCHAR(64) DEFAULT 'social'",
            "granted_scopes_json": "TEXT DEFAULT '[]'",
            "expires_at": "DATETIME",
            "last_verified_at": "DATETIME",
            "metadata_json": "TEXT DEFAULT '{}'",
        },
    }
    for table, columns in additions.items():
        existing = _column_names(conn, table)
        for name, definition in columns.items():
            if name not in existing:
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {definition}"))
    for table, column in [
        ("posts", "campaign_id"), ("content_sessions", "campaign_id"),
        ("editorial_slots", "campaign_id"), ("ad_campaigns", "content_campaign_id"),
        ("ad_creatives", "content_campaign_id"), ("ad_recommendations", "campaign_id"),
    ]:
        conn.execute(text(f"CREATE INDEX IF NOT EXISTS ix_{table}_{column} ON {table}({column})"))
    conn.execute(text(
        "CREATE INDEX IF NOT EXISTS ix_campaigns_workspace_profile ON campaigns(workspace_id, profile_id)"
    ))

def _generation_template_foundation(conn):
    profile_cols=_column_names(conn,"profile_policies")
    if "generation_template_id" not in profile_cols:
        conn.execute(text("ALTER TABLE profile_policies ADD COLUMN generation_template_id VARCHAR(80) DEFAULT ''"))
    # Kulinarny is the project's generated-content benchmark. Older seeds
    # incorrectly classified it as existing-media; migrate that legacy value.
    conn.execute(text("""
        UPDATE profile_policies
        SET generation_mode='comfy_template',
            generation_template_id=COALESCE(generation_template_id,'')
        WHERE profile_id='kulinarny'
          AND generation_mode='existing_media'
    """))


def _provider_workspace_scope_hardening(conn):
    # SQLite cannot alter NULL/UNIQUE constraints. Rebuild only these two
    # additive integration tables, copying every existing row verbatim.
    # Rebuild the dependent table first. With SQLite foreign_keys=ON, dropping
    # the old parent before preserving its children may cascade OAuth sessions.
    conn.execute(text("ALTER TABLE oauth_sessions RENAME TO oauth_sessions_v5"))
    conn.execute(text("ALTER TABLE provider_connections RENAME TO provider_connections_v5"))
    conn.execute(text("""CREATE TABLE provider_connections (
      id INTEGER PRIMARY KEY, workspace_id VARCHAR(64) NOT NULL, profile_id VARCHAR(64), provider VARCHAR(64) NOT NULL,
      connection_type VARCHAR(64) DEFAULT 'social', status VARCHAR(32) NOT NULL, external_account_id VARCHAR(250) DEFAULT '', external_account_label VARCHAR(250) DEFAULT '', capabilities_json TEXT DEFAULT '[]', granted_scopes_json TEXT DEFAULT '[]', token_reference VARCHAR(500) DEFAULT '', token_type VARCHAR(64) DEFAULT '', token_issued_at DATETIME, token_expires_at DATETIME, expires_at DATETIME, refresh_supported BOOLEAN DEFAULT 0, connected_at DATETIME, disconnected_at DATETIME, last_error TEXT DEFAULT '', health VARCHAR(32) DEFAULT 'unknown', health_checked_at DATETIME, last_verified_at DATETIME, metadata_json TEXT DEFAULT '{}', created_at DATETIME, updated_at DATETIME,
      FOREIGN KEY(workspace_id) REFERENCES workspaces(id) ON DELETE CASCADE, FOREIGN KEY(profile_id) REFERENCES profiles(id) ON DELETE CASCADE,
      UNIQUE(workspace_id, profile_id, provider, connection_type, external_account_id))"""))
    cols="id,workspace_id,profile_id,provider,connection_type,status,external_account_id,external_account_label,capabilities_json,granted_scopes_json,token_reference,token_type,token_issued_at,token_expires_at,expires_at,refresh_supported,connected_at,disconnected_at,last_error,health,health_checked_at,last_verified_at,metadata_json,created_at,updated_at"
    conn.execute(text(f"INSERT INTO provider_connections({cols}) SELECT {cols} FROM provider_connections_v5"))
    conn.execute(text("""CREATE TABLE oauth_sessions (
      id VARCHAR(64) PRIMARY KEY, state_digest VARCHAR(64) UNIQUE NOT NULL, actor_user_id VARCHAR(64) NOT NULL, workspace_id VARCHAR(64) NOT NULL, profile_id VARCHAR(64), connection_id INTEGER NOT NULL, provider VARCHAR(64) NOT NULL, requested_capabilities_json TEXT DEFAULT '[]', status VARCHAR(32) NOT NULL, expires_at DATETIME NOT NULL, used_at DATETIME, last_error TEXT DEFAULT '', created_at DATETIME,
      FOREIGN KEY(actor_user_id) REFERENCES users(id) ON DELETE CASCADE, FOREIGN KEY(workspace_id) REFERENCES workspaces(id) ON DELETE CASCADE, FOREIGN KEY(profile_id) REFERENCES profiles(id) ON DELETE CASCADE, FOREIGN KEY(connection_id) REFERENCES provider_connections(id) ON DELETE CASCADE)"""))
    cols="id,state_digest,actor_user_id,workspace_id,profile_id,connection_id,provider,requested_capabilities_json,status,expires_at,used_at,last_error,created_at"
    conn.execute(text(f"INSERT INTO oauth_sessions({cols}) SELECT {cols} FROM oauth_sessions_v5"))
    # Child first, then parent: no cascade can delete preserved sessions.
    conn.execute(text("DROP TABLE oauth_sessions_v5"))
    conn.execute(text("DROP TABLE provider_connections_v5"))
    conn.execute(text("CREATE INDEX IF NOT EXISTS ix_provider_connections_workspace_profile ON provider_connections(workspace_id, profile_id)"))
    conn.execute(text("CREATE INDEX IF NOT EXISTS ix_provider_connections_workspace_id ON provider_connections(workspace_id)"))
    conn.execute(text("CREATE INDEX IF NOT EXISTS ix_provider_connections_profile_id ON provider_connections(profile_id)"))
    conn.execute(text("CREATE INDEX IF NOT EXISTS ix_provider_connections_provider ON provider_connections(provider)"))
    conn.execute(text("CREATE INDEX IF NOT EXISTS ix_provider_connections_status ON provider_connections(status)"))
    # The table-level UNIQUE above does not collapse NULL profile_id values in
    # SQLite/PostgreSQL. Keep workspace-scoped connection identity unique too.
    conn.execute(text(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_provider_connection_workspace_identity "
        "ON provider_connections(workspace_id, provider, connection_type, external_account_id) "
        "WHERE profile_id IS NULL"
    ))
    # Rebuilds drop ORM-created indexes with the legacy table. Restore the full
    # lookup surface expected by OAuth callbacks and lifecycle queries.
    conn.execute(text("CREATE INDEX IF NOT EXISTS ix_oauth_sessions_tenant_state ON oauth_sessions(workspace_id, actor_user_id, state_digest)"))
    conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ix_oauth_sessions_state_digest ON oauth_sessions(state_digest)"))
    conn.execute(text("CREATE INDEX IF NOT EXISTS ix_oauth_sessions_actor_user_id ON oauth_sessions(actor_user_id)"))
    conn.execute(text("CREATE INDEX IF NOT EXISTS ix_oauth_sessions_workspace_id ON oauth_sessions(workspace_id)"))
    conn.execute(text("CREATE INDEX IF NOT EXISTS ix_oauth_sessions_profile_id ON oauth_sessions(profile_id)"))
    conn.execute(text("CREATE INDEX IF NOT EXISTS ix_oauth_sessions_connection_id ON oauth_sessions(connection_id)"))
    conn.execute(text("CREATE INDEX IF NOT EXISTS ix_oauth_sessions_status ON oauth_sessions(status)"))
    conn.execute(text("CREATE INDEX IF NOT EXISTS ix_oauth_sessions_expires_at ON oauth_sessions(expires_at)"))

MIGRATIONS: list[Migration] = [
    (1, "baseline_autonomous_content_os", _baseline),
    (2, "creator_business_foundation", _creator_business_foundation),
    (3, "workspace_tenant_foundation", _workspace_tenant_foundation),
    (4, "provider_connection_foundation", _provider_connection_foundation),
    (5, "backend_v2_campaign_foundation", _backend_v2_campaign_foundation),
    (6, "provider_workspace_scope_hardening", _provider_workspace_scope_hardening),
    (7, "generation_template_foundation", _generation_template_foundation),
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
