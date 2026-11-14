"""Migration 18 reconciles both historical meanings of version 17 safely."""
from datetime import datetime

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.database import Base
from app.models import (
    AdvisorThread,
    ChatMessage,
    ContentItem,
    Profile,
    VideoProject,
    User,
    VideoProjectHistory,
    Workspace,
    WorkspaceMember,
)
from app.services import db_migrations


def _engine(tmp_path, name):
    engine = create_engine(f"sqlite:///{tmp_path / name}")
    Base.metadata.create_all(engine, tables=[
        table for table in Base.metadata.sorted_tables
        if table is not VideoProjectHistory.__table__
    ])
    with Session(engine) as db:
        db.add_all([
            User(id="u", email="u@example.invalid", display_name="U"),
            Workspace(id="w", name="W", slug="w", kind="default"),
        ])
        db.flush()
        db.add(WorkspaceMember(workspace_id="w", user_id="u", role="owner"))
        db.add(Profile(id="p", workspace_id="w", name="P"))
        db.flush()
        item = ContentItem(
            workspace_id="w", profile_id="p", item_key="item", title="Item"
        )
        db.add(item)
        db.commit()
        item_id = item.id
    return engine, item_id


def _ledger(engine, v17_name):
    with engine.begin() as conn:
        conn.execute(text(
            "CREATE TABLE schema_migrations (version INTEGER PRIMARY KEY, "
            "name TEXT NOT NULL, applied_at TEXT NOT NULL)"
        ))
        for version in range(1, 17):
            conn.execute(text(
                "INSERT INTO schema_migrations VALUES (:version,:name,:applied_at)"
            ), {
                "version": version,
                "name": f"legacy-{version}",
                "applied_at": f"original-{version}",
            })
        conn.execute(text(
            "INSERT INTO schema_migrations VALUES (17,:name,'original-v17')"
        ), {"name": v17_name})


def _assert_v19(engine, expected_v17_name, expected_v17_applied_at=None):
    with engine.connect() as conn:
        history = conn.execute(text(
            "SELECT version,name,applied_at FROM schema_migrations ORDER BY version"
        )).all()
        assert len(history) == 19
        assert tuple(history[-3][:2]) == (17, expected_v17_name)
        if expected_v17_applied_at is not None:
            assert history[-3][2] == expected_v17_applied_at
        assert history[-3][2]
        assert tuple(history[-2][:2]) == (
            18, "reconcile_video_projects_and_advisor_threads"
        )
        assert tuple(history[-1][:2]) == (
            19, "video_project_persistent_undo_redo"
        )
        tables = {row[0] for row in conn.execute(text(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ))}
        assert {"video_projects", "advisor_threads", "video_project_history"}.issubset(tables)
        columns = {row[1] for row in conn.execute(text("PRAGMA table_info(chat_messages)"))}
        assert "advisor_thread_id" in columns
        indexes = {row[1] for row in conn.execute(text("PRAGMA index_list(chat_messages)"))}
        assert "ix_chat_messages_advisor_thread_id" in indexes
        assert conn.execute(text("PRAGMA foreign_key_check")).fetchall() == []


def test_reconciles_database_where_v17_was_video_projects(tmp_path):
    engine, item_id = _engine(tmp_path, "v17-video.db")
    with Session(engine) as db:
        db.add(VideoProject(
            workspace_id="w", profile_id="p", content_item_id=item_id,
            title="Keep project", document_json='{"tracks":[]}', revision=4,
            created_by="u",
        ))
        db.commit()
    with engine.begin() as conn:
        conn.execute(text("DROP TABLE chat_messages"))
        conn.execute(text("""
            CREATE TABLE chat_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                profile_id VARCHAR(64) NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
                role VARCHAR(20) NOT NULL,
                channel VARCHAR(24) NOT NULL DEFAULT 'chat',
                actor_user_id VARCHAR(64) REFERENCES users(id),
                content TEXT NOT NULL,
                model VARCHAR(100) DEFAULT '',
                input_tokens INTEGER,
                output_tokens INTEGER,
                created_at DATETIME
            )
        """))
        conn.execute(text("""
            INSERT INTO chat_messages(id,profile_id,role,channel,actor_user_id,content)
            VALUES (1,'p','user','advisor','u','First preserved message'),
                   (2,'p','assistant','advisor','u','Second preserved message')
        """))
        conn.execute(text("DROP TABLE advisor_threads"))
    _ledger(engine, "video_projects_v1")

    assert db_migrations.apply(engine)["applied"] == [18, 19]
    _assert_v19(engine, "video_projects_v1", "original-v17")
    with engine.connect() as conn:
        project = conn.execute(text(
            "SELECT title,document_json,revision FROM video_projects"
        )).one()
        messages = conn.execute(text(
            "SELECT id,content,advisor_thread_id FROM chat_messages ORDER BY id"
        )).all()
        threads = conn.execute(text(
            "SELECT id,title FROM advisor_threads"
        )).all()
    assert tuple(project) == ("Keep project", '{"tracks":[]}', 4)
    assert [row[1] for row in messages] == ["First preserved message", "Second preserved message"]
    assert len(threads) == 1
    assert all(row[2] == threads[0][0] for row in messages)
    assert "First preserved message" in threads[0][1]

    assert db_migrations.apply(engine)["applied"] == []
    with engine.connect() as conn:
        assert conn.execute(text("SELECT COUNT(*) FROM advisor_threads")).scalar_one() == 1
        assert conn.execute(text("SELECT COUNT(*) FROM video_projects")).scalar_one() == 1
        assert conn.execute(text("SELECT COUNT(*) FROM chat_messages")).scalar_one() == 2
    engine.dispose()


def test_reconciles_database_where_v17_was_advisor_threads(tmp_path):
    engine, _ = _engine(tmp_path, "v17-advisor.db")
    with Session(engine) as db:
        thread = AdvisorThread(
            id="thread-existing", profile_id="p", actor_user_id="u",
            title="Existing thread", created_at=datetime(2026, 1, 1),
            updated_at=datetime(2026, 1, 1),
        )
        db.add(thread)
        db.flush()
        message = ChatMessage(
            profile_id="p", role="user", channel="advisor", actor_user_id="u",
            advisor_thread_id=thread.id, content="Existing message",
        )
        db.add(message)
        db.commit()
        message_id = message.id
    with engine.begin() as conn:
        conn.execute(text("DROP TABLE video_projects"))
    _ledger(engine, "advisor_threads")

    assert db_migrations.apply(engine)["applied"] == [18, 19]
    _assert_v19(engine, "advisor_threads", "original-v17")
    with engine.connect() as conn:
        assert conn.execute(text("SELECT id,title FROM advisor_threads")).one() == (
            "thread-existing", "Existing thread"
        )
        assert conn.execute(text(
            "SELECT advisor_thread_id,content FROM chat_messages WHERE id=:id"
        ), {"id": message_id}).one() == ("thread-existing", "Existing message")
    assert db_migrations.apply(engine)["applied"] == []
    with engine.connect() as conn:
        assert conn.execute(text("SELECT COUNT(*) FROM advisor_threads")).scalar_one() == 1
        assert conn.execute(text("SELECT COUNT(*) FROM chat_messages")).scalar_one() == 1
    engine.dispose()


def test_fresh_database_applies_through_v19_idempotently(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'fresh.db'}")
    Base.metadata.create_all(engine, tables=[
        table for table in Base.metadata.sorted_tables
        if table is not VideoProjectHistory.__table__
    ])

    result = db_migrations.apply(engine)

    assert result["latest"] == 19
    assert result["applied"] == list(range(1, 20))
    _assert_v19(engine, "advisor_threads")
    assert db_migrations.apply(engine)["applied"] == []
    with engine.connect() as conn:
        assert conn.execute(text("SELECT COUNT(*) FROM advisor_threads")).scalar_one() == 0
        assert conn.execute(text("SELECT COUNT(*) FROM video_projects")).scalar_one() == 0
    engine.dispose()
