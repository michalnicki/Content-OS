from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app


def test_manual_research_collect_uses_query_planner():
    with patch("app.main.build_topics", return_value=["content creation", "social media trends"]) as planner, \
         patch("app.main.collect_research", return_value={"profile_id":"michal","created":0,"errors":[],"providers":[]}) as collect:
        with TestClient(app) as client:
            response = client.post("/api/research/michal/collect?region=PL&limit_per_provider=5")

    assert response.status_code == 200
    body = response.json()
    assert body["topics"] == ["content creation", "social media trends"]
    planner.assert_called_once()
    args = collect.call_args.args
    assert args[1] == "michal"
    assert args[2] == ["content creation", "social media trends"]
    assert args[3] == "PL"
    assert args[4] == 5


def test_explicit_topics_bypass_query_planner():
    with patch("app.main.build_topics") as planner, \
         patch("app.main.collect_research", return_value={"profile_id":"michal","created":0,"errors":[],"providers":[]}) as collect:
        with TestClient(app) as client:
            response = client.post("/api/research/michal/collect?topics=ai%20video&topics=creator%20economy")

    assert response.status_code == 200
    planner.assert_not_called()
    assert response.json()["topics"] == ["ai video", "creator economy"]
    assert collect.call_args.args[2] == ["ai video", "creator economy"]
