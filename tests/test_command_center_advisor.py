"""Critical adviser remains tenant-scoped, auditable and non-executing."""
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select, text

from app.models import (
    AuditEvent, ChatMessage, ContentSession, EditorialSlot, PipelineJob, Post, Profile,
    PublicationAttempt, PublicationOperation, ReviewOption,
)
from app.services import advisor, db_migrations
from test_content_runs import setup
from test_multi_profile_orchestration import env


def _mock_provider(monkeypatch):
    monkeypatch.setattr(advisor.copy_agent, "_cfg", lambda: {"base_url": "", "model": ""})
    monkeypatch.setattr(advisor, "api_status", lambda: {"connected": True, "model": "test-advisor"})
    seen = []
    def llm(*, instructions, messages):
        seen.append((instructions,messages))
        return "Warto zmienić mechanikę i mierzyć jakość udziału, nie tylko zasięg.", {
            "input_tokens": 10, "output_tokens": 12
        }
    monkeypatch.setattr(advisor, "generate_reply", llm)
    return seen


def test_migration_16_to_19_preserves_legacy_chat_and_is_idempotent():
    engine = create_engine("sqlite://")
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE users (id VARCHAR(64) PRIMARY KEY)"))
        conn.execute(text("CREATE TABLE profiles (id VARCHAR(64) PRIMARY KEY)"))
        conn.execute(text("""
            CREATE TABLE chat_messages (
                id INTEGER PRIMARY KEY,
                profile_id VARCHAR(64) NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
                role VARCHAR(20) NOT NULL,
                content TEXT NOT NULL,
                model VARCHAR(100) DEFAULT '',
                input_tokens INTEGER,
                output_tokens INTEGER,
                created_at DATETIME
            )
        """))
        conn.execute(text(
            "CREATE TABLE schema_migrations (version INTEGER PRIMARY KEY, name VARCHAR(120), applied_at DATETIME)"
        ))
        conn.execute(text("INSERT INTO profiles (id) VALUES ('legacy-profile')"))
        conn.execute(text(
            "INSERT INTO chat_messages (id, profile_id, role, content) VALUES (7, 'legacy-profile', 'user', 'legacy')"
        ))
        for version in range(1, 16):
            conn.execute(
                text("INSERT INTO schema_migrations (version, name) VALUES (:version, :name)"),
                {"version": version, "name": f"legacy_{version}"},
            )

    assert db_migrations.apply(engine)["applied"] == [16, 17, 18, 19]
    assert db_migrations.apply(engine)["applied"] == []

    with engine.begin() as conn:
        columns = {row[1] for row in conn.execute(text("PRAGMA table_info(chat_messages)"))}
        row = conn.execute(text(
            "SELECT id, profile_id, content, channel, actor_user_id FROM chat_messages WHERE id = 7"
        )).one()
        foreign_keys = {
            (foreign_key[3], foreign_key[2], foreign_key[4])
            for foreign_key in conn.execute(text("PRAGMA foreign_key_list(chat_messages)"))
        }
    assert {"channel", "actor_user_id"}.issubset(columns)
    assert tuple(row) == (7, "legacy-profile", "legacy", "chat", None)
    assert ("actor_user_id", "users", "id") in foreign_keys
    assert ("profile_id", "profiles", "id") in foreign_keys


def test_policy_violation_is_explicit_and_audited_without_execution(env, monkeypatch):
    db, _, ctx, *_ = env
    history = _mock_provider(monkeypatch)
    result = advisor.reply(db, ctx, "p",
        "Na Facebooku zrób konkurs, każdy musi oznaczyć 20 znajomych żeby wziąć udział")
    assert result["warnings"][0]["severity"] == "policy_violation"
    assert result["warnings"][0]["code"] == "FACEBOOK_PROMOTION_FRIEND_TAGGING"
    assert "niezgodne" in result["warnings"][0]["message"].lower()
    assert "Nie wolno" in result["warnings"][0]["message"]
    assert history and "Wykryte ostrzeżenia" in history[0][0]
    assert [msg.role for msg in advisor.history(db, ctx, "p")] == ["user", "assistant"]
    audit = db.scalar(select(AuditEvent).where(AuditEvent.action == "advisor.warning"))
    assert audit and audit.workspace_id == "w" and audit.actor_user_id == "u"
    assert db.scalar(select(func.count(ContentSession.id))) == 0
    assert db.scalar(select(func.count(PipelineJob.id))) == 0
    assert db.scalar(select(func.count(Post.id))) == 0
    assert db.scalar(select(func.count(EditorialSlot.id))) == 0
    assert db.scalar(select(func.count(ReviewOption.id))) == 0
    assert db.scalar(select(func.count(PublicationAttempt.id))) == 0
    assert db.scalar(select(func.count(PublicationOperation.id))) == 0


def test_unknown_platform_is_a_verification_not_certain_facebook_violation():
    warnings = advisor.classify("Zrób konkurs, trzeba oznaczyć 20 znajomych, żeby wziąć udział")
    assert warnings and warnings[0]["severity"] == "needs_verification"
    assert advisor.classify("Na Facebooku organizujemy webinar bez konkursu") == []
    assert advisor.classify("Zaproponuj opis dania na Instagram") == []


def test_history_is_isolated_by_actor_profile_and_channel(env, monkeypatch):
    db, _, ctx, *_ = env
    _mock_provider(monkeypatch)
    db.add_all([
        ChatMessage(profile_id="p", channel="chat", role="user", content="Legacy chat"),
        ChatMessage(profile_id="p", actor_user_id="other-user", channel="advisor",
                    role="user", content="Private other actor"),
        ChatMessage(profile_id="other", actor_user_id="u", channel="advisor",
                    role="user", content="Foreign profile"),
    ])
    db.commit()
    advisor.reply(db, ctx, "p", "Czy to naprawdę dobra kampania?")
    visible = advisor.history(db, ctx, "p")
    assert len(visible) == 2
    assert "Legacy chat" not in [x.content for x in visible]
    assert "Private other actor" not in [x.content for x in visible]
    from app.services.tenancy import TenantAccessDenied
    import pytest
    with pytest.raises(TenantAccessDenied):
        advisor.history(db, ctx, "other")


def test_model_missing_does_not_store_messages(env, monkeypatch):
    db, _, ctx, *_ = env
    monkeypatch.setattr(advisor.copy_agent, "_cfg", lambda: {"base_url": "", "model": ""})
    monkeypatch.setattr(advisor, "api_status", lambda: {"connected": False, "model": "missing"})
    import pytest
    with pytest.raises(RuntimeError, match="Nie skonfigurowano modelu rozmowy"):
        advisor.reply(db, ctx, "p", "Co powinniśmy stworzyć?")
    assert db.scalar(select(func.count(ChatMessage.id))) == 0


def test_model_failure_is_not_fabricated_or_partially_persisted(env, monkeypatch):
    db, _, ctx, *_ = env
    _mock_provider(monkeypatch)
    def fail(**kwargs):
        raise RuntimeError("Provider failure")
    monkeypatch.setattr(advisor, "generate_reply", fail)
    import pytest
    with pytest.raises(RuntimeError, match="Provider failure"):
        advisor.reply(db, ctx, "p", "Wymyśl aktualny trend")
    assert db.scalar(select(func.count(ChatMessage.id))) == 0


def test_api_tenant_guard_and_no_run_creation(env, monkeypatch):
    from app import main
    db, factory, ctx, *_ = env
    _mock_provider(monkeypatch)
    monkeypatch.setattr(main, "SessionLocal", factory)
    monkeypatch.setattr(main, "configured_fake_identity", lambda: ("u", "w"))
    monkeypatch.setenv("CONTENT_OS_PIPELINE_WORKER_ENABLED", "false")
    monkeypatch.setenv("CONTENT_OS_META_RECONCILE_ENABLED", "false")
    def dependency():
        with factory() as session:
            yield session
    main.app.dependency_overrides[main.get_db] = dependency
    try:
        with TestClient(main.app, raise_server_exceptions=False) as client:
            assert client.get("/api/workspaces/other/advisor/p").status_code == 404
            assert client.get("/api/workspaces/w/advisor/other").status_code == 404
            result = client.post("/api/workspaces/w/advisor/p",
                json={"message": "Zaproponuj pomysł do analizy"}).json()
            assert result["assistant_message"]["role"] == "assistant"
            assert len(client.get("/api/workspaces/w/advisor/p").json()) == 2
            assert db.scalar(select(func.count(ContentSession.id))) == 0
    finally:
        main.app.dependency_overrides.clear()


def test_stream_reply_emits_real_steps_and_persists_only_after_completion(env, monkeypatch):
    db, _, ctx, *_ = env
    monkeypatch.setattr(advisor.copy_agent, "_cfg", lambda: {
        "base_url": "http://127.0.0.1:1234/v1", "model": "local-planner"
    })
    def simulated_stream(instructions, messages):
        assert messages[-1]["content"] == "Zaplanuj grudniowe posty"
        yield {"type": "delta", "text": "Plan "}
        yield {"type": "delta", "text": "na grudzień"}
    monkeypatch.setattr(advisor, "_local_stream", simulated_stream)
    stream = advisor.stream_reply(db, ctx, "p", "Zaplanuj grudniowe posty")
    first = next(stream)
    assert first["stage"] == "context"
    assert db.scalar(select(func.count(ChatMessage.id))) == 0
    events = [first, *stream]
    assert [x["type"] for x in events] == [
        "status", "status", "delta", "delta", "status", "complete"
    ]
    assert events[-1]["content"] == "Plan na grudzień"
    assert [x.role for x in advisor.history(db, ctx, "p")] == ["user", "assistant"]
    assert db.scalar(select(func.count(ContentSession.id))) == 0
    assert db.scalar(select(func.count(PublicationAttempt.id))) == 0


def test_stream_reply_failed_model_does_not_persist_partial_chat(env, monkeypatch):
    import pytest
    db, _, ctx, *_ = env
    monkeypatch.setattr(advisor.copy_agent, "_cfg", lambda: {
        "base_url": "http://127.0.0.1:1234/v1", "model": "local-planner"
    })
    def partial_stream(instructions, messages):
        yield {"type": "delta", "text": "Fragment"}
        raise RuntimeError("Model offline")
    monkeypatch.setattr(advisor, "_local_stream", partial_stream)
    stream = advisor.stream_reply(db, ctx, "p", "Zaplanuj grudzień")
    assert next(stream)["type"] == "status"
    assert next(stream)["type"] == "status"
    assert next(stream)["text"] == "Fragment"
    with pytest.raises(RuntimeError, match="Model offline"):
        next(stream)
    assert db.scalar(select(func.count(ChatMessage.id))) == 0
    assert db.scalar(select(func.count(ContentSession.id))) == 0



def test_thread_history_is_isolated_and_resume_keeps_only_selected_context(env, monkeypatch):
    db, _, ctx, *_ = env
    _mock_provider(monkeypatch)
    first=advisor.create_thread(db,ctx,"p")
    second=advisor.create_thread(db,ctx,"p")
    result=advisor.reply(db,ctx,"p","Opisz grudniową kampanię",first.id)
    assert len(advisor.thread_history(db,ctx,"p",first.id))==2
    assert advisor.thread_history(db,ctx,"p",second.id)==[]
    assert "grudniową" in advisor.thread(db,ctx,"p",first.id).title
    assert result["assistant_message"].advisor_thread_id==first.id
    advisor.reply(db,ctx,"p","Teraz drugi projekt",second.id)
    assert len(advisor.thread_history(db,ctx,"p",first.id))==2
    assert len(advisor.thread_history(db,ctx,"p",second.id))==2
    assert len(advisor.threads(db,ctx,"p"))==2
    renamed=advisor.rename_thread(db,ctx,"p",second.id,"Nowa seria kulinarna")
    assert renamed.title=="Nowa seria kulinarna"
    from app.services.tenancy import TenantAccessDenied
    import pytest
    with pytest.raises(TenantAccessDenied):
        advisor.thread(db,ctx,"other",first.id)


def test_thread_scope_prevents_cross_actor_access(env):
    from app.services.tenancy import TenantAccessDenied
    from app.models import User
    import pytest
    db, _, ctx, *_ = env
    thread=advisor.create_thread(db,ctx,"p")
    other=type("OtherContext",(),{"user_id":"other-user","workspace_id":ctx.workspace_id,"role":ctx.role})()
    with pytest.raises(TenantAccessDenied):
        advisor.thread(db,other,"p",thread.id)


def test_native_lmstudio_progress_and_answer_are_real_and_reasoning_is_not_exposed(monkeypatch):
    import json
    monkeypatch.setattr(advisor.copy_agent,"_cfg",lambda:{
        "base_url":"http://127.0.0.1:1234/v1","model":"bionic-test"
    })
    monkeypatch.setenv("LM_STUDIO_NATIVE_BASE_URL","http://127.0.0.1:1234")
    mock_events=[
        {"type":"chat.start"},
        {"type":"model_load.start"},
        {"type":"model_load.progress","progress":0.5},
        {"type":"prompt_processing.start"},
        {"type":"reasoning.delta","content":"PRIVATE_INTERNAL_REASONING"},
        {"type":"message.delta","content":"Proponuję 4 posty."},
        {"type":"chat.end","stats":{"input_tokens":14,"total_output_tokens":21}},
    ]
    captured=[]
    class FakeResponse:
        status_code=200
        def __enter__(self):return self
        def __exit__(self,*args):return False
        def raise_for_status(self):pass
        def iter_lines(self):
            for item in mock_events:
                yield "event: "+item["type"]
                yield "data: "+json.dumps(item)
    def mock_stream(method,url,**kwargs):
        captured.append((url,kwargs))
        return FakeResponse()
    monkeypatch.setattr(advisor.httpx,"stream",mock_stream)
    events=list(advisor._local_stream("Follow profile policy",[{"role":"user","content":"Święta"}]))
    assert [e["type"] for e in events]==["status","status","status","delta","usage"]
    assert events[-2]["text"]=="Proponuję 4 posty."
    assert "PRIVATE_INTERNAL_REASONING" not in str(events)
    assert captured[0][0].endswith("/api/v1/chat")
    assert captured[0][1]["json"]["reasoning"]=="off"
    assert captured[0][1]["json"]["store"] is False
    assert captured[0][1]["timeout"].read>=240
