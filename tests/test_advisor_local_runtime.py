"""Advisor runtime contracts: local planner is preferred; failures are explicit and never trigger production."""
import httpx
import pytest

from app.services import advisor


def test_advisor_uses_configured_local_planner(monkeypatch):
    monkeypatch.setattr(advisor.copy_agent, "_cfg", lambda: {
        "base_url": "http://127.0.0.1:1234/v1", "model": "local-planner"
    })
    loaded = []
    monkeypatch.setattr(advisor.lmstudio_manager, "restore_for_ai_stage", lambda stage: loaded.append(stage))
    calls = []
    def fake_post(url, **kwargs):
        calls.append((url, kwargs))
        return httpx.Response(200, json={
            "choices": [{"message": {"role": "assistant", "content": "Proponuję 3 posty tygodniowo."}}],
            "usage": {"prompt_tokens": 12, "completion_tokens": 20, "total_tokens": 32},
        }, request=httpx.Request("POST", url))
    monkeypatch.setattr(advisor.httpx, "post", fake_post)
    monkeypatch.setattr(advisor, "generate_reply", lambda **kwargs: pytest.fail("OpenAI fallback invoked"))

    answer, usage, model = advisor._generate_advice(
        "System context", [{"role": "user", "content": "Zaplanuj grudzień"}]
    )
    assert answer == "Proponuję 3 posty tygodniowo."
    assert usage["total_tokens"] == 32
    assert model == "local-planner"
    assert loaded == ["plan"]
    assert calls[0][0] == "http://127.0.0.1:1234/v1/chat/completions"
    assert calls[0][1]["json"]["messages"][0] == {"role": "system", "content": "System context"}


def test_advisor_reports_local_connection_failure_without_cloud_fallback(monkeypatch):
    monkeypatch.setattr(advisor.copy_agent, "_cfg", lambda: {
        "base_url": "http://127.0.0.1:1234/v1", "model": "local-planner"
    })
    monkeypatch.setattr(advisor.lmstudio_manager, "restore_for_ai_stage", lambda stage: None)
    def fail_post(url, **kwargs):
        raise httpx.ConnectError("Connection refused", request=httpx.Request("POST", url))
    monkeypatch.setattr(advisor.httpx, "post", fail_post)
    monkeypatch.setattr(advisor, "generate_reply", lambda **kwargs: pytest.fail("Silent cloud fallback"))

    with pytest.raises(RuntimeError, match="Nie można połączyć się z LM Studio"):
        advisor._generate_advice("Rules", [{"role": "user", "content": "Hej"}])


def test_advisor_allows_existing_openai_when_no_local_planner_configured(monkeypatch):
    monkeypatch.setattr(advisor.copy_agent, "_cfg", lambda: {
        "base_url": "http://127.0.0.1:1234/v1", "model": ""
    })
    monkeypatch.setattr(advisor, "api_status", lambda: {"connected": True, "model": "cloud-copy"})
    monkeypatch.setattr(advisor, "generate_reply", lambda **kwargs: ("Odpowiedź", {"total_tokens": 7}))
    answer, usage, model = advisor._generate_advice("Rules", [{"role": "user", "content": "Hej"}])
    assert (answer, usage["total_tokens"], model) == ("Odpowiedź", 7, "cloud-copy")


def test_advisor_requires_model_configuration_when_no_provider(monkeypatch):
    monkeypatch.setattr(advisor.copy_agent, "_cfg", lambda: {"base_url": "", "model": ""})
    monkeypatch.setattr(advisor, "api_status", lambda: {"connected": False, "model": ""})
    with pytest.raises(RuntimeError, match="CONTENT_OS_PLANNER_MODEL"):
        advisor._generate_advice("Rules", [{"role": "user", "content": "Hej"}])
