from __future__ import annotations
import json
import unittest
from collections import Counter
from datetime import datetime, timedelta
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import ContentSession, EditorialSlot, PerformanceSnapshot, Profile, ProfilePolicy, ReviewOption
from app.services import review_service, session_planner, strategy_engine


class ContentOSTestCase(unittest.TestCase):
    def setUp(self):
        self.engine=create_engine("sqlite:///:memory:",future=True)
        Base.metadata.create_all(self.engine)
        Session=sessionmaker(bind=self.engine,autoflush=False,autocommit=False,future=True)
        self.db=Session()
        self.db.add(Profile(
            id="test",name="Test",profile_type="personal_brand",
            description="photo video portfolio",tone_prompt="",media_folder=""
        ))
        self.db.flush()
        self.db.add(ProfilePolicy(
            profile_id="test",primary_platform="instagram",
            allowed_formats_json=json.dumps(["photo","carousel","reel"]),
            generation_mode="existing_media",region="PL",language="pl",timezone="Europe/Warsaw",
            autonomy_enabled=True,analytics_enabled=True,publishing_enabled=False,daily_post_cap=3
        ))
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def test_frequency_prefers_repeatable_weekly_winner(self):
        now=datetime.utcnow()
        monday=(now-timedelta(days=now.weekday())).replace(hour=18,minute=0,second=0,microsecond=0)
        # Two lower-output weeks at 3 posts/week.
        for weeks_ago in (5,4):
            base=monday-timedelta(weeks=weeks_ago)
            for i in range(3):
                self.db.add(PerformanceSnapshot(
                    profile_id="test",platform="instagram",external_content_id=f"low-{weeks_ago}-{i}",
                    theme="landscape",format="photo",published_at=base+timedelta(days=i),
                    captured_at=now,views=100,reach=80,likes=5,comments=1,shares=0,saves=1
                ))
        # Two stronger weeks at 5 posts/week.
        for weeks_ago in (3,2):
            base=monday-timedelta(weeks=weeks_ago)
            for i in range(5):
                self.db.add(PerformanceSnapshot(
                    profile_id="test",platform="instagram",external_content_id=f"high-{weeks_ago}-{i}",
                    theme="wedding",format="carousel",published_at=base+timedelta(days=i),
                    captured_at=now,views=1200,reach=900,likes=80,comments=10,shares=8,saves=14
                ))
        self.db.commit()
        result=strategy_engine.build_strategy(self.db,"test",30)
        self.assertEqual(result["frequency"]["posts_per_week"],5.0)
        self.assertGreater(result["frequency"]["target_posts"],15)
        self.assertEqual(result["themes"][0]["theme"],"wedding")

    def test_planner_allows_multiple_posts_per_day_and_mixes_formats(self):
        session=ContentSession(profile_id="test",status="NEW")
        self.db.add(session);self.db.commit();self.db.refresh(session)
        fake_strategy={
            "profile_id":"test","generated_at":datetime.utcnow().isoformat(),"horizon_days":30,
            "frequency":{"posts_per_week":14.0,"target_posts":60,"confidence":"medium","basis":{}},
            "allocation":{"proven":36,"adjacent":15,"experiments":9},
            "formats":{"mix":{"photo":0.4,"carousel":0.3,"reel":0.3},"confidence":"low","performance":[]},
            "timing":{"slots":[],"confidence":"low"},
            "themes":[
                {"theme":"wedding","performance_confidence":0.8,"market_score":0,"market_confidence":0,"priority_score":9,"events":[],"sources":[]},
                {"theme":"automotive","performance_confidence":0.2,"market_score":4,"market_confidence":0.5,"priority_score":6,"events":[],"sources":[]},
                {"theme":"landscape","performance_confidence":0.0,"market_score":2,"market_confidence":0.4,"priority_score":4,"events":[],"sources":[]},
            ],
            "policy":{},
        }
        with patch("app.services.session_planner.build_strategy",return_value=fake_strategy):
            plan=session_planner.build_session_plan(self.db,session,30)
        self.assertEqual(len(plan["slots"]),60)
        day_counts=Counter(x["scheduled_for"][:10] for x in plan["slots"])
        self.assertGreater(max(day_counts.values()),1)
        formats=Counter(x["format"] for x in plan["slots"])
        self.assertGreater(formats["photo"],0)
        self.assertGreater(formats["carousel"],0)
        self.assertGreater(formats["reel"],0)
        # Experiments should not be one terminal block.
        lanes=[x["lane"] for x in plan["slots"]]
        experiment_positions=[i for i,x in enumerate(lanes) if x=="experiment"]
        self.assertTrue(experiment_positions)
        self.assertLess(min(experiment_positions),len(lanes)//2)

    def test_last_rejected_review_option_closes_slot(self):
        session=ContentSession(profile_id="test",status="WAITING_FOR_HUMAN")
        self.db.add(session);self.db.flush()
        slot=EditorialSlot(
            session_id=session.id,profile_id="test",slot_key="x",status="WAITING_FOR_HUMAN",
            scheduled_for=datetime.now()+timedelta(days=1),theme="wedding"
        )
        self.db.add(slot);self.db.flush()
        option=ReviewOption(slot_id=slot.id,profile_id="test",option_no=1,status="READY",asset_ids_json="[]")
        self.db.add(option);self.db.commit()
        review_service.reject_option(self.db,option.id)
        self.db.refresh(slot)
        self.assertEqual(slot.status,"REVIEW_REJECTED")

    def test_approve_materializes_scheduled_post(self):
        session=ContentSession(profile_id="test",status="WAITING_FOR_HUMAN")
        self.db.add(session);self.db.flush()
        slot=EditorialSlot(
            session_id=session.id,profile_id="test",slot_key="y",status="WAITING_FOR_HUMAN",
            scheduled_for=datetime.now()+timedelta(days=2),theme="automotive",format="photo",platform="instagram"
        )
        self.db.add(slot);self.db.flush()
        option=ReviewOption(
            slot_id=slot.id,profile_id="test",option_no=1,status="READY",
            asset_ids_json="[]",caption="Gotowe copy",score=0.9
        )
        self.db.add(option);self.db.commit()
        result=review_service.approve_option(self.db,option.id)
        self.assertEqual(result["status"],"SCHEDULED")
        self.assertIsNotNone(result["post_id"])
        self.db.refresh(slot)
        self.assertEqual(slot.status,"SCHEDULED")


if __name__=="__main__":
    unittest.main()
