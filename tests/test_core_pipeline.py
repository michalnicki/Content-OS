from __future__ import annotations
import json
import unittest
from collections import Counter
from datetime import datetime, timedelta
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import AdCampaign, AdCreative, AdGroup, Asset, BusinessEvent, Campaign, ContentSession, EditorialSlot, PerformanceSnapshot, PipelineJob, Post, PostAsset, Profile, ProfilePolicy, ReviewOption
from app.services import ads_service, autonomy, calendar_service, media_intelligence, review_service, session_planner, strategy_engine
from app.research.topics import build_topics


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

    def test_ai_creator_reel_is_capability_gated_until_video_pipeline_exists(self):
        policy=self.db.get(ProfilePolicy,"test")
        policy.generation_mode="fixed_comfy_workflow"
        policy.allowed_formats_json=json.dumps(["photo","carousel","reel"])
        self.db.add(policy);self.db.commit()
        session=ContentSession(profile_id="test",status="NEW")
        self.db.add(session);self.db.commit();self.db.refresh(session)
        fake_strategy={
            "profile_id":"test","generated_at":datetime.utcnow().isoformat(),"horizon_days":30,
            "frequency":{"posts_per_week":3.0,"target_posts":6,"confidence":"low","basis":{},"weekly_targets":[3,3,3,3,3]},
            "allocation":{"proven":0,"adjacent":4,"experiments":2},
            "formats":{"mix":{"photo":0.1,"carousel":0.1,"reel":0.8},"confidence":"low","performance":[]},
            "timing":{"slots":[],"confidence":"low"},
            "themes":[{"theme":"creator lifestyle","performance_score":0.0,"performance_confidence":0.0,
                       "market_score":1.0,"market_confidence":0.5,"priority_score":2.0,
                       "events":[],"sources":[]}],
            "policy":{},
        }
        with patch("app.services.session_planner.build_strategy",return_value=fake_strategy), \
             patch.dict("os.environ",{"CONTENT_OS_AI_CREATOR_REEL_PIPELINE_ENABLED":""}):
            plan=session_planner.build_session_plan(self.db,session,30)
        self.assertIn("reel",plan["policy"]["allowed_formats"])
        self.assertNotIn("reel",plan["policy"]["production_formats"])
        self.assertTrue(all(x["format"]!="reel" for x in plan["slots"]))

    def test_media_ranking_executes_and_matches_visual_metadata(self):
        session=ContentSession(profile_id="test",status="PLANNED")
        self.db.add(session);self.db.flush()
        slot=EditorialSlot(
            session_id=session.id,profile_id="test",slot_key="media",status="PLANNED",
            scheduled_for=datetime.now()+timedelta(days=1),theme="wedding",media_query="wedding couple",
            format="photo"
        )
        self.db.add(slot)
        self.db.add_all([
            Asset(
                profile_id="test",source="local_folder",path="/tmp/a.jpg",filename="a.jpg",
                media_type="image",content_hash="a",status="AI_REVIEWED",ai_score=91,
                tags=json.dumps({"vision":{"subject":"wedding couple outdoors","tags":["wedding","couple","outdoor"],"issues":[],"suggested_formats":["photo"]}})
            ),
            Asset(
                profile_id="test",source="local_folder",path="/tmp/b.jpg",filename="b.jpg",
                media_type="image",content_hash="b",status="AI_REVIEWED",ai_score=95,
                tags=json.dumps({"vision":{"subject":"sports car at night","tags":["car","automotive","night"],"issues":[],"suggested_formats":["photo"]}})
            ),
        ])
        self.db.commit()
        ranked=media_intelligence.rank_assets(self.db,slot)
        self.assertEqual(ranked[0]["filename"],"a.jpg")
        self.assertIn("semantic_relevance",ranked[0])

    def test_reel_slot_selects_video_not_image(self):
        session=ContentSession(profile_id="test",status="PLANNED")
        self.db.add(session);self.db.flush()
        slot=EditorialSlot(
            session_id=session.id,profile_id="test",slot_key="reel",status="PLANNED",
            scheduled_for=datetime.now()+timedelta(days=1),theme="automotive",media_query="sports car",
            format="reel"
        )
        self.db.add(slot)
        self.db.add_all([
            Asset(
                profile_id="test",source="local_folder",path="/tmp/photo.jpg",filename="photo.jpg",
                media_type="image",content_hash="photo",status="AI_REVIEWED",ai_score=99,
                tags=json.dumps({"vision":{"subject":"sports car","tags":["car"],"issues":[],"suggested_formats":["photo"]}})
            ),
            Asset(
                profile_id="test",source="local_folder",path="/tmp/reel.mp4",filename="reel.mp4",
                media_type="video",content_hash="video",status="AI_REVIEWED",ai_score=82,
                tags=json.dumps({"vision":{"subject":"sports car driving","tags":["car","driving"],"issues":[],"suggested_formats":["reel"]}})
            ),
        ])
        self.db.commit()
        ranked=media_intelligence.rank_assets(self.db,slot)
        self.assertTrue(ranked)
        self.assertEqual(ranked[0]["filename"],"reel.mp4")

    def test_research_topics_include_proven_historical_themes(self):
        now=datetime.utcnow()
        self.db.add_all([
            PerformanceSnapshot(profile_id="test",platform="instagram",external_content_id="t1",theme="wedding",format="photo",captured_at=now,views=100),
            PerformanceSnapshot(profile_id="test",platform="instagram",external_content_id="t2",theme="wedding",format="photo",captured_at=now,views=120),
            PerformanceSnapshot(profile_id="test",platform="instagram",external_content_id="t3",theme="automotive",format="photo",captured_at=now,views=90),
        ])
        self.db.commit()
        profile=self.db.get(Profile,"test")
        topics=build_topics(self.db,profile,12)
        self.assertIn("wedding",topics)
        self.assertIn("automotive",topics)

    def test_autonomous_vertical_slice_reaches_human_review(self):
        policy=self.db.get(ProfilePolicy,"test")
        policy.allowed_formats_json=json.dumps(["photo"])
        policy.daily_post_cap=1
        self.db.add(policy)
        self.db.add_all([
            Asset(
                profile_id="test",source="local_folder",path="/tmp/w1.jpg",filename="w1.jpg",
                media_type="image",content_hash="w1",status="AI_REVIEWED",ai_score=93,
                tags=json.dumps({"vision":{"subject":"wedding couple outdoors","tags":["wedding","couple"],"issues":[],"suggested_formats":["photo"]}})
            ),
            Asset(
                profile_id="test",source="local_folder",path="/tmp/w2.jpg",filename="w2.jpg",
                media_type="image",content_hash="w2",status="AI_REVIEWED",ai_score=89,
                tags=json.dumps({"vision":{"subject":"wedding portrait","tags":["wedding","portrait"],"issues":[],"suggested_formats":["photo"]}})
            ),
            Asset(
                profile_id="test",source="local_folder",path="/tmp/w3.jpg",filename="w3.jpg",
                media_type="image",content_hash="w3",status="AI_REVIEWED",ai_score=86,
                tags=json.dumps({"vision":{"subject":"wedding ceremony detail","tags":["wedding","ceremony"],"issues":[],"suggested_formats":["photo"]}})
            ),
        ])
        self.db.commit()
        fake_strategy={
            "profile_id":"test","generated_at":datetime.utcnow().isoformat(),"horizon_days":30,
            "frequency":{"posts_per_week":1.0,"target_posts":1,"confidence":"medium","basis":{}},
            "allocation":{"proven":1,"adjacent":0,"experiments":0},
            "formats":{"mix":{"photo":1.0},"confidence":"medium","performance":[]},
            "timing":{"slots":[],"confidence":"low"},
            "themes":[
                {"theme":"wedding","performance_score":9.0,"performance_confidence":0.8,
                 "market_score":0.0,"market_confidence":0.0,"priority_score":9.0,
                 "events":[],"sources":[]}
            ],
            "policy":{},
        }
        def fake_copy(db,slot):
            options=db.query(ReviewOption).filter(
                ReviewOption.slot_id==slot.id,
                ReviewOption.status=="COPY_PENDING"
            ).all()
            for option in options:
                option.caption="Test caption"
                option.status="READY"
                db.add(option)
            slot.status="WAITING_FOR_HUMAN"
            db.add(slot);db.commit()
            return {"slot_id":slot.id,"updated":len(options),"option_ids":[x.id for x in options]}
        session=autonomy.create_cycle(self.db,"test","CI vertical slice")
        with patch("app.services.job_runner._run_research",return_value={"ok":True}), \
             patch("app.services.job_runner.strategy_engine.build_strategy",return_value=fake_strategy), \
             patch("app.services.session_planner.build_strategy",return_value=fake_strategy), \
             patch("app.services.job_runner.creative_planner.enrich_session",return_value={"updated":1,"missing_slot_ids":[]}), \
             patch("app.services.job_runner.library_indexer.process_batch",return_value={"processed":0,"remaining_estimate":0,"errors":[]}), \
             patch("app.services.job_runner.copy_agent.write_slot_copy",side_effect=fake_copy):
            for _ in range(20):
                autonomy.tick(self.db)
                self.db.refresh(session)
                if session.status=="WAITING_FOR_HUMAN":
                    break
        self.db.refresh(session)
        self.assertEqual(session.status,"WAITING_FOR_HUMAN")
        slot=self.db.query(EditorialSlot).filter(EditorialSlot.session_id==session.id).one()
        self.assertEqual(slot.status,"WAITING_FOR_HUMAN")
        options=self.db.query(ReviewOption).filter(ReviewOption.slot_id==slot.id,ReviewOption.status=="READY").all()
        self.assertGreaterEqual(len(options),1)
        self.assertLessEqual(len(options),3)
        self.assertTrue(all(x.caption=="Test caption" for x in options))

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

    def test_modify_review_option_updates_copy_and_feedback(self):
        session=ContentSession(profile_id="test",status="WAITING_FOR_HUMAN")
        self.db.add(session);self.db.flush()
        slot=EditorialSlot(
            session_id=session.id,profile_id="test",slot_key="edit",status="WAITING_FOR_HUMAN",
            scheduled_for=datetime.now()+timedelta(days=1),theme="wedding"
        )
        self.db.add(slot);self.db.flush()
        option=ReviewOption(
            slot_id=slot.id,profile_id="test",option_no=1,status="READY",
            asset_ids_json="[]",caption="Old copy",score=0.8
        )
        self.db.add(option);self.db.commit()
        result=review_service.modify_option(self.db,option.id,"New copy","manual correction")
        self.assertEqual(result["caption"],"New copy")
        self.db.refresh(option)
        self.assertEqual(option.caption,"New copy")
        from app.models import ReviewFeedback
        feedback=self.db.query(ReviewFeedback).filter(
            ReviewFeedback.option_id==option.id,
            ReviewFeedback.action=="MODIFY"
        ).one()
        self.assertEqual(feedback.note,"manual correction")

    def test_calendar_reschedule_keeps_slot_and_post_in_sync(self):
        from app.models import Post
        session=ContentSession(profile_id="test",status="WAITING_FOR_HUMAN")
        self.db.add(session);self.db.flush()
        original=datetime.now()+timedelta(days=2)
        post=Post(
            profile_id="test",title="Scheduled",format="photo",category="test",
            caption="copy",platforms='["instagram"]',status="SCHEDULED",publish_at=original
        )
        self.db.add(post);self.db.flush()
        slot=EditorialSlot(
            session_id=session.id,profile_id="test",slot_key="drag",status="SCHEDULED",
            scheduled_for=original,theme="scheduled",format="photo",platform="instagram",
            post_id=post.id
        )
        self.db.add(slot);self.db.commit()
        moved=original+timedelta(days=3)
        result=calendar_service.reschedule_slot(self.db,slot.id,moved)
        self.assertEqual(result["id"],slot.id)
        self.db.refresh(slot);self.db.refresh(post)
        self.assertEqual(slot.scheduled_for,moved)
        self.assertEqual(post.publish_at,moved)

    def test_ads_recommendation_materializes_safe_local_draft(self):
        asset=Asset(
            profile_id="test",source="local_folder",path="/tmp/ad.jpg",filename="ad.jpg",
            media_type="image",content_hash="ad-safe",status="AI_REVIEWED",ai_score=92,
            tags=json.dumps({"vision":{"subject":"gym lifestyle portrait","tags":["gym","portrait"],"issues":[]}})
        )
        self.db.add(asset);self.db.flush()
        post=Post(
            profile_id="test",title="Gym test",format="photo",category="gym",
            content_tier="SFW_ACQUISITION",caption="Training day",
            platforms='["instagram"]',status="PUBLISHED",published_at=datetime.utcnow()
        )
        self.db.add(post);self.db.flush()
        self.db.add(PostAsset(post_id=post.id,asset_id=asset.id,position=0))
        self.db.add(PerformanceSnapshot(
            profile_id="test",platform="instagram",external_content_id="ad-org-1",
            post_id=post.id,theme="gym",format="photo",captured_at=datetime.utcnow(),
            views=12000,saves=180,shares=90,follows=40
        ))
        self.db.add(BusinessEvent(
            profile_id="test",post_id=post.id,platform="instagram",
            event_type="REVENUE",content_tier="SFW_ACQUISITION",
            quantity=1,amount=35.0,currency="USD"
        ))
        self.db.commit()
        result=ads_service.generate_recommendations(self.db,"test",30,10,"meta")
        self.assertEqual(len(result["created"]),1)
        recs=ads_service.list_recommendations(self.db,"test","PENDING")
        self.assertEqual(len(recs),1)
        approved=ads_service.decide_recommendation(self.db,recs[0]["id"],"APPROVE")
        self.assertEqual(approved["status"],"APPROVED")
        self.assertIsNotNone(approved["campaign_id"])
        self.assertIsNotNone(approved["creative_id"])
        campaign=self.db.get(AdCampaign,approved["campaign_id"])
        creative=self.db.get(AdCreative,approved["creative_id"])
        group=self.db.get(AdGroup,approved["group_id"])
        self.assertEqual(campaign.status,"DRAFT")
        self.assertEqual(group.status,"DRAFT")
        self.assertEqual(creative.ad_safe_status,"SAFE")
        self.assertEqual(creative.post_id,post.id)
        self.assertEqual(approved["external_action"],"NOT_EXECUTED")

    def test_ads_policy_gate_blocks_premium_creator_tier(self):
        asset=Asset(
            profile_id="test",source="local_folder",path="/tmp/premium.jpg",filename="premium.jpg",
            media_type="image",content_hash="premium",status="AI_REVIEWED",ai_score=90,
            tags=json.dumps({"vision":{"subject":"portrait","tags":["portrait"],"issues":[]}})
        )
        self.db.add(asset);self.db.flush()
        post=Post(
            profile_id="test",title="Premium",format="photo",category="creator",
            content_tier="PPV",caption="Premium post",platforms='["instagram"]',
            status="PUBLISHED",published_at=datetime.utcnow()
        )
        self.db.add(post);self.db.flush()
        self.db.add(PostAsset(post_id=post.id,asset_id=asset.id,position=0))
        self.db.add(PerformanceSnapshot(
            profile_id="test",platform="instagram",external_content_id="premium-1",
            post_id=post.id,theme="creator",format="photo",captured_at=datetime.utcnow(),
            views=50000,saves=500,shares=250
        ))
        self.db.commit()
        gate=ads_service.policy_gate(self.db,"test",post,asset,post.caption,content_tier=post.content_tier)
        self.assertFalse(gate["ad_safe"])
        self.assertTrue(any("content_tier:PPV" in x for x in gate["reasons"]))
        result=ads_service.generate_recommendations(self.db,"test",30,10,"meta")
        self.assertEqual(result["created"],[])

    def test_ai_creator_revision_feedback_creates_generation_pipeline(self):
        policy=self.db.get(ProfilePolicy,"test")
        policy.generation_mode="fixed_comfy_workflow"
        self.db.add(policy)
        campaign=Campaign(
            workspace_id="default_workspace",profile_id="test",name="Revision campaign"
        )
        self.db.add(campaign);self.db.flush()
        session=ContentSession(
            profile_id="test",campaign_id=campaign.id,status="WAITING_FOR_HUMAN"
        )
        self.db.add(session);self.db.flush()
        slot=EditorialSlot(
            session_id=session.id,profile_id="test",campaign_id=campaign.id,
            slot_key="rev-source",status="WAITING_FOR_HUMAN",
            scheduled_for=datetime.now()+timedelta(days=2),theme="gym mirror",format="photo",
            platform="instagram",content_tier="SFW_ACQUISITION",
            creative_brief_json=json.dumps({"visual_concept":"mirror selfie in gym"})
        )
        self.db.add(slot);self.db.flush()
        option=ReviewOption(
            slot_id=slot.id,profile_id="test",option_no=1,status="READY",
            asset_ids_json="[]",caption="source",score=0.9
        )
        self.db.add(option);self.db.commit()
        result=review_service.feedback_action(self.db,option.id,"MORE_LIKE_THIS")
        self.assertTrue(result["revision"]["created"])
        revision_session=self.db.get(ContentSession,result["revision"]["session_id"])
        self.assertEqual(revision_session.kind,"revision")
        self.assertEqual(revision_session.campaign_id,campaign.id)
        revision_slot=self.db.get(EditorialSlot,result["revision"]["slot_id"])
        self.assertEqual(revision_slot.campaign_id,campaign.id)
        self.assertEqual(revision_slot.content_tier,"SFW_ACQUISITION")
        self.assertEqual(revision_slot.status,"MEDIA_QUEUED")
        jobs=self.db.query(PipelineJob).filter(PipelineJob.session_id==revision_session.id).order_by(PipelineJob.priority).all()
        self.assertEqual([x.job_type for x in jobs],["MEDIA_SELECT_OR_GENERATE","QUALITY","COPY","REVIEW"])

    def test_approve_preserves_content_tier_on_post(self):
        from app.models import Post
        session=ContentSession(profile_id="test",status="WAITING_FOR_HUMAN")
        self.db.add(session);self.db.flush()
        slot=EditorialSlot(
            session_id=session.id,profile_id="test",slot_key="tier",status="WAITING_FOR_HUMAN",
            scheduled_for=datetime.now()+timedelta(days=2),theme="creator",format="photo",
            platform="instagram",content_tier="SFW_ACQUISITION"
        )
        self.db.add(slot);self.db.flush()
        option=ReviewOption(
            slot_id=slot.id,profile_id="test",option_no=1,status="READY",
            asset_ids_json="[]",caption="caption",score=0.9
        )
        self.db.add(option);self.db.commit()
        result=review_service.approve_option(self.db,option.id)
        post=self.db.get(Post,result["post_id"])
        self.assertEqual(post.content_tier,"SFW_ACQUISITION")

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
