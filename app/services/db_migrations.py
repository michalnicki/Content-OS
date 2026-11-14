from __future__ import annotations
from datetime import datetime, timezone
from uuid import uuid4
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

def _daily_distribution(conn):
    import json
    from zoneinfo import ZoneInfo
    if "review_state" not in _column_names(conn, "posts"):
        conn.execute(text("ALTER TABLE posts ADD COLUMN review_state VARCHAR(32) DEFAULT 'IN_REVIEW'"))
    conn.execute(text("""UPDATE posts SET review_state=CASE
        WHEN status IN ('APPROVED','SCHEDULED','PUBLISHING','PUBLISHED','ANALYZED','PUBLISH_UNKNOWN') THEN 'APPROVED'
        WHEN status='REJECTED' THEN 'REJECTED' WHEN status='ARCHIVED' THEN 'ARCHIVED' ELSE 'IN_REVIEW' END"""))
    # Never bind historical posts to today's selected account. Preserve IDs and
    # legacy attempts verbatim; unproven remote state must be reconciled first.
    posts = conn.execute(text("SELECT * FROM posts")).mappings().all()
    for post in posts:
        try: platforms = json.loads(post["platforms"] or "[]")
        except (TypeError, ValueError): platforms = []
        platforms = platforms if isinstance(platforms, list) else []
        for platform in {x for x in platforms if isinstance(x, str) and x}:
            attempt = conn.execute(text("SELECT * FROM publication_attempts WHERE post_id=:p AND platform=:f"),
                                   {"p": post["id"], "f": platform}).mappings().first()
            try: result = json.loads(attempt["result_json"] or "{}") if attempt else {}
            except (TypeError, ValueError): result = {}
            result = result if isinstance(result, dict) else {}
            nested = result.get("result") or {}
            nested = nested if isinstance(nested, dict) else {}
            remote = result.get("remote_post_id") or result.get("external_id") or nested.get("post_id") or nested.get("id") or ""
            if not remote and platform == "facebook" and str(post["external_id"] or "").startswith("meta-scheduled:"):
                remote = post["external_id"].split(":", 1)[1]
            state = "LOCAL_PLANNED" if post["publish_at"] else "UNSCHEDULED"
            if attempt and attempt["status"] in {"REMOTE_SCHEDULED", "REMOTE_CALL_STARTED", "UNKNOWN"}:
                state = "UNKNOWN"
            elif attempt and attempt["status"] == "SUCCEEDED": state = "PUBLISHED"
            elif attempt and attempt["status"] == "CANCELLED": state = "CANCELLED"
            elif post["status"] in {"PUBLISHED", "ANALYZED"}: state = "PUBLISHED"
            elif post["status"] in {"PUBLISHING", "PUBLISH_UNKNOWN"}: state = "UNKNOWN"
            intended_at = post["publish_at"]
            if intended_at:
                original_time = datetime.fromisoformat(str(intended_at))
                policy = conn.execute(text("SELECT audience_timezone,timezone FROM profile_policies WHERE profile_id=:p"),
                                      {"p": post["profile_id"]}).mappings().first()
                zone = (policy["audience_timezone"] or policy["timezone"]) if policy else "Europe/Warsaw"
                if original_time.tzinfo is None:
                    original_time = original_time.replace(tzinfo=ZoneInfo(zone))
                intended_at = original_time.astimezone(timezone.utc).replace(tzinfo=None)
            conn.execute(text("""INSERT INTO post_distributions
                (post_id,profile_id,platform,account_id,remote_id,state,intended_at,permalink,error,version)
                VALUES (:p,:profile,:platform,:account,:remote,:state,:at,'',:error,0)"""),
                {"p": post["id"], "profile": post["profile_id"], "platform": platform,
                 "account": result.get("page_id") or "", "remote": str(remote), "state": state,
                 "at": intended_at, "error": "Historical destination requires reconciliation" if state == "UNKNOWN" else ""})
            if attempt:
                conn.execute(text("""INSERT INTO publication_operations
                    (distribution_id,operation_key,operation,outcome,fingerprint,remote_id,detail_json,created_at)
                    SELECT id,:key,'MIGRATE',:outcome,'',:remote,:detail,CURRENT_TIMESTAMP
                    FROM post_distributions WHERE post_id=:p AND platform=:platform"""),
                    {"key": "legacy-" + str(attempt["id"]), "outcome": state, "remote": str(remote),
                     "detail": json.dumps({"legacy_attempt_id": attempt["id"], "legacy_status": attempt["status"]}),
                     "p": post["id"], "platform": platform})


def _content_run_request(conn):
    if "request_key" not in _column_names(conn, "content_sessions"):
        conn.execute(text("ALTER TABLE content_sessions ADD COLUMN request_key VARCHAR(120)"))
    conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS uq_session_request ON content_sessions(profile_id, request_key)"))


def _asset_intelligence_queue(conn):
    cols=_column_names(conn,"assets")
    additions={
        "index_status":"VARCHAR(32) DEFAULT 'PENDING'",
        "index_attempts":"INTEGER DEFAULT 0",
        "index_error":"TEXT DEFAULT ''",
        "index_not_before":"DATETIME",
        "indexed_at":"DATETIME",
    }
    for name,definition in additions.items():
        if name not in cols:
            conn.execute(text(f"ALTER TABLE assets ADD COLUMN {name} {definition}"))
    conn.execute(text("""
        UPDATE assets
        SET index_status=CASE
            WHEN ai_score IS NOT NULL THEN 'DONE'
            ELSE 'PENDING'
        END
    """))
    conn.execute(text("UPDATE assets SET index_attempts=0 WHERE index_attempts IS NULL"))
    conn.execute(text("UPDATE assets SET index_error='' WHERE index_error IS NULL"))
    conn.execute(text("CREATE INDEX IF NOT EXISTS ix_assets_index_status ON assets(index_status)"))
    conn.execute(text("CREATE INDEX IF NOT EXISTS ix_assets_index_not_before ON assets(index_not_before)"))


def _review_internal_schedule(conn):
    if "scheduling_error" not in _column_names(conn,"editorial_slots"):
        conn.execute(text("ALTER TABLE editorial_slots ADD COLUMN scheduling_error TEXT NOT NULL DEFAULT ''"))


def _production_artifacts(conn):
    from ..models import ContentItem, ProductionArtifact, ArtifactAsset, ArtifactEvent
    for model in (ContentItem,ProductionArtifact,ArtifactAsset,ArtifactEvent):
        model.__table__.create(bind=conn,checkfirst=True)


def _identity_character_library(conn):
    from ..models import IdentityProfile, IdentityReference, IdentityAvailability, ProfileIdentityDefault, IdentityRevision
    for model in (IdentityProfile,IdentityReference,IdentityAvailability,ProfileIdentityDefault,IdentityRevision):
        model.__table__.create(bind=conn,checkfirst=True)
    columns=_column_names(conn,"production_artifacts")
    if "identity_profile_id" not in columns:
        conn.execute(text("ALTER TABLE production_artifacts ADD COLUMN identity_profile_id INTEGER REFERENCES identity_profiles(id)"))
    if "identity_revision" not in columns:
        conn.execute(text("ALTER TABLE production_artifacts ADD COLUMN identity_revision INTEGER"))
    conn.execute(text("CREATE INDEX IF NOT EXISTS ix_production_artifacts_identity_profile_id ON production_artifacts(identity_profile_id)"))


def _visual_intelligence_v2(conn):
    from ..models import VisualRubric, AssetVisualEvaluation
    from . import visual_rubrics
    for model in (VisualRubric, AssetVisualEvaluation):
        model.__table__.create(bind=conn,checkfirst=True)
    if 'visual_rubric_id' not in _column_names(conn,'assets'):
        conn.execute(text("ALTER TABLE assets ADD COLUMN visual_rubric_id VARCHAR(64)"))
    import json
    for definition in visual_rubrics.RUBRICS.values():
        conn.execute(text('''INSERT INTO visual_rubrics(rubric_id,version,definition_hash,definition_json,active,created_at)
            SELECT :key,:version,:hash,:definition,1,CURRENT_TIMESTAMP
            WHERE NOT EXISTS (SELECT 1 FROM visual_rubrics WHERE rubric_id=:key AND version=:version)'''),
            dict(key=definition['rubric_id'],version=definition['version'],hash=visual_rubrics.digest(definition),definition=json.dumps(definition)))


def _multi_profile_orchestration(conn):
    from ..models import ProfileRelationship
    ProfileRelationship.__table__.create(bind=conn,checkfirst=True)
    columns=_column_names(conn,'content_sessions')
    for name,definition in {'request_workspace_id':'VARCHAR(64) REFERENCES workspaces(id)',
                            'parent_session_id':'INTEGER REFERENCES content_sessions(id)'}.items():
        if name not in columns:conn.execute(text(f'ALTER TABLE content_sessions ADD COLUMN {name} {definition}'))
    conn.execute(text('CREATE UNIQUE INDEX IF NOT EXISTS uq_session_workspace_request ON content_sessions(request_workspace_id,request_key)'))
    conn.execute(text('CREATE UNIQUE INDEX IF NOT EXISTS uq_session_parent_profile ON content_sessions(parent_session_id,profile_id)'))
    conn.execute(text('CREATE INDEX IF NOT EXISTS ix_content_sessions_parent_session_id ON content_sessions(parent_session_id)'))


def _brand_identity_workspace(conn):
    columns=_column_names(conn,"brand_kits")
    additions={
        "visual_direction":"TEXT DEFAULT ''",
        "content_pillars_json":"TEXT DEFAULT '[]'",
        "target_audience":"TEXT DEFAULT ''",
        "reference_asset_ids_json":"TEXT DEFAULT '[]'",
    }
    for name,definition in additions.items():
        if name not in columns:
            conn.execute(text(f"ALTER TABLE brand_kits ADD COLUMN {name} {definition}"))


def _advisor_chat_scope(conn):
    columns=_column_names(conn,"chat_messages")
    if "channel" not in columns:
        conn.execute(text("ALTER TABLE chat_messages ADD COLUMN channel VARCHAR(24) NOT NULL DEFAULT 'chat'"))
    if "actor_user_id" not in columns:
        conn.execute(text("ALTER TABLE chat_messages ADD COLUMN actor_user_id VARCHAR(64) REFERENCES users(id)"))
    conn.execute(text("CREATE INDEX IF NOT EXISTS ix_chat_messages_channel ON chat_messages(channel)"))
    conn.execute(text("CREATE INDEX IF NOT EXISTS ix_chat_messages_actor_user_id ON chat_messages(actor_user_id)"))


def _advisor_threads(conn):
    conn.execute(text("""CREATE TABLE IF NOT EXISTS advisor_threads (
        id VARCHAR(36) PRIMARY KEY,
        profile_id VARCHAR(64) NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        actor_user_id VARCHAR(64) NOT NULL REFERENCES users(id),
        title VARCHAR(140) NOT NULL,
        created_at DATETIME,
        updated_at DATETIME
    )"""))
    if "advisor_thread_id" not in _column_names(conn, "chat_messages"):
        conn.execute(text("ALTER TABLE chat_messages ADD COLUMN advisor_thread_id VARCHAR(36) REFERENCES advisor_threads(id)"))
    conn.execute(text("CREATE INDEX IF NOT EXISTS ix_chat_messages_advisor_thread_id ON chat_messages(advisor_thread_id)"))
    conn.execute(text("CREATE INDEX IF NOT EXISTS ix_advisor_threads_profile_id ON advisor_threads(profile_id)"))
    conn.execute(text("CREATE INDEX IF NOT EXISTS ix_advisor_threads_actor_user_id ON advisor_threads(actor_user_id)"))
    # Preserve older advisor conversations as one retrievable thread per actor/profile.
    pairs=conn.execute(text("""SELECT profile_id, actor_user_id FROM chat_messages
        WHERE channel='advisor' AND actor_user_id IS NOT NULL AND advisor_thread_id IS NULL
        GROUP BY profile_id, actor_user_id""")).all()
    for profile_id, actor_user_id in pairs:
        thread_id=str(uuid4())
        first=conn.execute(text("""SELECT content,created_at FROM chat_messages
            WHERE channel='advisor' AND profile_id=:p AND actor_user_id=:u
              AND advisor_thread_id IS NULL ORDER BY id LIMIT 1"""),
            {"p":profile_id,"u":actor_user_id}).first()
        title=str(first[0] if first else "Poprzednia rozmowa").strip()[:110] or "Poprzednia rozmowa"
        now=datetime.utcnow()
        conn.execute(text("""INSERT INTO advisor_threads
            (id, profile_id, actor_user_id, title, created_at, updated_at)
            VALUES (:id,:p,:u,:title,:now,:now)"""),
            {"id":thread_id,"p":profile_id,"u":actor_user_id,"title":title,"now":now})
        conn.execute(text("""UPDATE chat_messages SET advisor_thread_id=:id
            WHERE channel='advisor' AND profile_id=:p AND actor_user_id=:u
              AND advisor_thread_id IS NULL"""),
            {"id":thread_id,"p":profile_id,"u":actor_user_id})


def _video_projects(conn):
    from ..models import VideoProject
    VideoProject.__table__.create(bind=conn, checkfirst=True)


def _reconcile_video_projects_and_advisor_threads(conn):
    """Repair either historical meaning of v17 without changing its ledger row."""
    _video_projects(conn)
    _advisor_threads(conn)


def _video_project_history(conn):
    from ..models import VideoProjectHistory
    VideoProjectHistory.__table__.create(bind=conn, checkfirst=True)


MIGRATIONS: list[Migration] = [
    (1, "baseline_autonomous_content_os", _baseline),
    (2, "creator_business_foundation", _creator_business_foundation),
    (3, "workspace_tenant_foundation", _workspace_tenant_foundation),
    (4, "provider_connection_foundation", _provider_connection_foundation),
    (5, "backend_v2_campaign_foundation", _backend_v2_campaign_foundation),
    (6, "provider_workspace_scope_hardening", _provider_workspace_scope_hardening),
    (7, "daily_distribution", _daily_distribution),
    (8, "content_run_request", _content_run_request),
    (9, "asset_intelligence_queue", _asset_intelligence_queue),
    (10, "review_internal_schedule", _review_internal_schedule),
    (11,"production_artifacts",_production_artifacts),
    (12,"identity_character_library",_identity_character_library),
    (13,"visual_intelligence_v2",_visual_intelligence_v2),
    (14,"multi_profile_orchestration",_multi_profile_orchestration),
    (15,"brand_identity_workspace",_brand_identity_workspace),
    (16,"advisor_chat_scope",_advisor_chat_scope),
    (17,"advisor_threads",_advisor_threads),
    (18,"reconcile_video_projects_and_advisor_threads",_reconcile_video_projects_and_advisor_threads),
    (19,"video_project_persistent_undo_redo",_video_project_history),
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
