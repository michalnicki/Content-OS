from datetime import datetime

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database import Base
from app.models import Profile
from app.research import engine
from app.research.base import Signal


class _FakeProvider:
    key = "fake_trends"

    def available(self):
        return True

    def collect(self, topics, region="PL", limit=20):
        return [
            Signal(
                source=self.key,
                signal_type="trend",
                topic="AI video",
                summary="fake",
                region=region,
                score=80.0,
                confidence=0.8,
                observed_at=datetime.utcnow(),
                raw={"test": True},
            )
        ]


def test_collect_research_reports_created_rows_by_provider(monkeypatch):
    db_engine = create_engine("sqlite://")
    Base.metadata.create_all(db_engine)
    db = Session(db_engine)
    db.add(Profile(id="profile", workspace_id="default_workspace", name="Profile", profile_type="brand"))
    db.commit()

    monkeypatch.setattr(engine, "PROVIDERS", [_FakeProvider()])
    result = engine.collect_research(db, "profile", ["AI video"], "PL", 20)

    assert result["created"] == 1
    assert result["created_by_provider"] == {"fake_trends": 1}
    assert result["errors"] == []
