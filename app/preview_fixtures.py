"""Cloud-safe, deterministic demo fixtures for the isolated preview environment."""
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .models import (
    AdCreative, AdPerformanceSnapshot, AdPolicy, AdRecommendation, Asset, ContentSession,
    EditorialSlot, OAuthSession, PerformanceSnapshot, Post, PostAsset, Profile,
    ProfilePolicy, ProviderConnection, ReviewOption, SlotAsset,
)
from .services.tenancy import PREVIEW_WORKSPACE_ID, ensure_preview_tenant

PREVIEW_PROFILE_ID = "preview_demo"
FIXTURE_SOURCE = "preview_fixture"
FIXTURE_MARKER = "DEMO_FIXTURE:"
FIXTURE_SLOT_PREFIX = "preview-fixture-"
FIXTURE_SESSION_KIND = "preview_fixture"
FIXTURE_MEDIA_DIR = Path(__file__).resolve().parent / "static" / "demo-fixtures"
PREVIEW_DESCRIPTION = (
    "Isolated Render preview fixture — bundled original media and a "
    "credential-free demo provider; no customer data."
)


def enabled() -> bool:
    return os.getenv("CONTENT_OS_DEMO_FIXTURES_ENABLED", "").strip().lower() in {"1", "true", "yes"}


def _fixture_start() -> datetime:
    # Stable for a given reset while keeping the calendar useful in every month.
    now = datetime.utcnow().replace(second=0, microsecond=0)
    return now.replace(hour=15, minute=0)


def _fixture_hash(filename: str) -> str:
    return hashlib.sha256(f"{FIXTURE_SOURCE}:{filename}".encode()).hexdigest()


def _ensure_preview_connection(db: Session) -> None:
    if db.scalar(select(ProviderConnection.id).where(
        ProviderConnection.profile_id == PREVIEW_PROFILE_ID,
        ProviderConnection.provider == "fake",
    )):
        return
    now = datetime.utcnow()
    db.add(ProviderConnection(
        workspace_id=PREVIEW_WORKSPACE_ID,
        profile_id=PREVIEW_PROFILE_ID,
        provider="fake",
        status="connected",
        external_account_id="fake-account-preview_demo",
        external_account_label="Demo Instagram · Studio North",
        capabilities_json=json.dumps(["analytics", "publish", "ads_read"]),
        token_reference="fake-vault://preview/preview_demo",
        token_type="fake_reference",
        token_issued_at=now,
        token_expires_at=now + timedelta(days=30),
        refresh_supported=True,
        connected_at=now,
        health="healthy",
        health_checked_at=now,
    ))


def reset_preview_fixtures(db: Session) -> None:
    """Remove only rows owned by this fixture namespace; never touch real profile data."""
    fixture_posts = select(Post.id).where(
        Post.profile_id == PREVIEW_PROFILE_ID,
        Post.title.startswith(FIXTURE_MARKER),
    )
    fixture_slots = select(EditorialSlot.id).where(
        EditorialSlot.profile_id == PREVIEW_PROFILE_ID,
        EditorialSlot.slot_key.startswith(FIXTURE_SLOT_PREFIX),
    )
    db.execute(delete(PostAsset).where(PostAsset.post_id.in_(fixture_posts)))
    db.execute(delete(ReviewOption).where(ReviewOption.slot_id.in_(fixture_slots)))
    db.execute(delete(SlotAsset).where(SlotAsset.slot_id.in_(fixture_slots)))
    db.execute(delete(EditorialSlot).where(EditorialSlot.id.in_(fixture_slots)))
    db.execute(delete(ContentSession).where(
        ContentSession.profile_id == PREVIEW_PROFILE_ID,
        ContentSession.kind == FIXTURE_SESSION_KIND,
    ))
    db.execute(delete(Post).where(Post.id.in_(fixture_posts)))
    db.execute(delete(PerformanceSnapshot).where(
        PerformanceSnapshot.profile_id == PREVIEW_PROFILE_ID,
        PerformanceSnapshot.external_content_id.startswith("preview-fixture-"),
    ))
    db.execute(delete(AdPerformanceSnapshot).where(
        AdPerformanceSnapshot.profile_id == PREVIEW_PROFILE_ID,
        AdPerformanceSnapshot.raw_json.contains(FIXTURE_MARKER),
    ))
    db.execute(delete(AdRecommendation).where(
        AdRecommendation.profile_id == PREVIEW_PROFILE_ID,
        AdRecommendation.rationale.startswith(FIXTURE_MARKER),
    ))
    db.execute(delete(AdCreative).where(
        AdCreative.profile_id == PREVIEW_PROFILE_ID,
        AdCreative.copy.startswith(FIXTURE_MARKER),
    ))
    db.execute(delete(Asset).where(
        Asset.profile_id == PREVIEW_PROFILE_ID,
        Asset.source == FIXTURE_SOURCE,
    ))
    db.execute(delete(OAuthSession).where(OAuthSession.profile_id == PREVIEW_PROFILE_ID))
    db.execute(delete(ProviderConnection).where(ProviderConnection.profile_id == PREVIEW_PROFILE_ID))
    db.execute(delete(AdPolicy).where(AdPolicy.profile_id == PREVIEW_PROFILE_ID))
    db.execute(delete(ProfilePolicy).where(ProfilePolicy.profile_id == PREVIEW_PROFILE_ID))
    db.execute(delete(Profile).where(Profile.id == PREVIEW_PROFILE_ID))
    db.commit()


def seed_preview_fixtures(db: Session, *, force: bool = False) -> bool:
    if not force and not enabled():
        return False

    ensure_preview_tenant(db)
    db.flush()

    existing = db.scalar(select(Asset.id).where(
        Asset.profile_id == PREVIEW_PROFILE_ID,
        Asset.source == FIXTURE_SOURCE,
    ).limit(1))
    if existing:
        profile = db.get(Profile, PREVIEW_PROFILE_ID)
        if profile:
            profile.description = PREVIEW_DESCRIPTION
        _ensure_preview_connection(db)
        db.commit()
        return False

    profile = db.get(Profile, PREVIEW_PROFILE_ID)
    if not profile:
        profile = Profile(
            id=PREVIEW_PROFILE_ID,
            workspace_id=PREVIEW_WORKSPACE_ID,
            name="Demo · Studio North",
            profile_type="preview_fixture",
            description=PREVIEW_DESCRIPTION,
            media_folder="preview-fixtures",
            tone_prompt="Repository-safe demo content only. No real account or customer data.",
            active=True,
        )
        db.add(profile)
        db.flush()
    if not db.get(ProfilePolicy, PREVIEW_PROFILE_ID):
        db.add(ProfilePolicy(
            profile_id=PREVIEW_PROFILE_ID,
            autonomy_enabled=False,
            analytics_enabled=True,
            publishing_enabled=False,
        ))
    _ensure_preview_connection(db)

    media = [
        ("studio-vase.png", "Editorial still life", 0.94, ["still-life", "warm", "editorial"]),
        ("pasta-table.png", "Food editorial", 0.91, ["food", "pasta", "editorial"]),
    ]
    assets = []
    for filename, subject, score, tags in media:
        path = FIXTURE_MEDIA_DIR / filename
        if not path.is_file():
            raise RuntimeError(f"Bundled preview fixture media is missing: {path}")
        asset = Asset(
            profile_id=PREVIEW_PROFILE_ID,
            source=FIXTURE_SOURCE,
            path=str(path),
            filename=filename,
            media_type="image",
            content_hash=_fixture_hash(filename),
            status="AI_REVIEWED",
            ai_score=score,
            tags=json.dumps({"fixture": True, "vision": {"subject": subject, "tags": tags}}),
        )
        db.add(asset)
        assets.append(asset)
    db.flush()

    start = _fixture_start()
    posts = [
        Post(
            profile_id=PREVIEW_PROFILE_ID,
            title=f"{FIXTURE_MARKER} Warm studio notes",
            format="photo",
            category="editorial",
            content_tier="STANDARD",
            caption="A quiet studio study in color, texture and rhythm. #creativeprocess",
            platforms=json.dumps(["instagram"]),
            status="SCHEDULED",
            publish_at=start,
        ),
        Post(
            profile_id=PREVIEW_PROFILE_ID,
            title=f"{FIXTURE_MARKER} Sunday table",
            format="carousel",
            category="food",
            content_tier="STANDARD",
            caption="A simple table, a bright plate, and a reason to slow down.",
            platforms=json.dumps(["instagram"]),
            status="PUBLISHED",
            publish_at=start - timedelta(days=6),
            published_at=start - timedelta(days=6),
        ),
    ]
    db.add_all(posts)
    db.flush()
    db.add_all([
        PostAsset(post_id=posts[0].id, asset_id=assets[0].id, position=0),
        PostAsset(post_id=posts[1].id, asset_id=assets[1].id, position=0),
    ])

    session = ContentSession(
        profile_id=PREVIEW_PROFILE_ID,
        kind=FIXTURE_SESSION_KIND,
        status="WAITING_FOR_HUMAN",
        goal="Preview fixture editorial cycle",
        plan_json=json.dumps({"fixture": True}),
    )
    db.add(session)
    db.flush()
    review_slot = EditorialSlot(
        session_id=session.id,
        profile_id=PREVIEW_PROFILE_ID,
        slot_key=f"{FIXTURE_SLOT_PREFIX}review",
        status="WAITING_FOR_HUMAN",
        scheduled_for=start + timedelta(days=3),
        theme="Color-led studio ritual",
        lane="proven",
        format="photo",
        platform="instagram",
        objective="saves",
        content_tier="STANDARD",
        rationale="DEMO FIXTURE: a media-backed review card with three deterministic options.",
        media_query="bundled preview fixture",
        strategy_score=0.92,
    )
    scheduled_slot = EditorialSlot(
        session_id=session.id,
        profile_id=PREVIEW_PROFILE_ID,
        slot_key=f"{FIXTURE_SLOT_PREFIX}scheduled",
        status="SCHEDULED",
        scheduled_for=start,
        theme="Warm studio notes",
        lane="proven",
        format="photo",
        platform="instagram",
        objective="reach",
        content_tier="STANDARD",
        rationale="DEMO FIXTURE: scheduled calendar item.",
        media_query="bundled preview fixture",
        post_id=posts[0].id,
        strategy_score=0.88,
    )
    db.add_all([review_slot, scheduled_slot])
    db.flush()
    db.add_all([
        ReviewOption(
            slot_id=review_slot.id, profile_id=PREVIEW_PROFILE_ID, option_no=1,
            asset_ids_json=json.dumps([assets[0].id]),
            caption="A quiet studio study in color, texture and rhythm. What small ritual helps you reset?",
            rationale="Warm palette and clean composition support a save-oriented post.",
            score=0.94,
        ),
        ReviewOption(
            slot_id=review_slot.id, profile_id=PREVIEW_PROFILE_ID, option_no=2,
            asset_ids_json=json.dumps([assets[1].id]),
            caption="Simple food, considered details, a little more room to breathe.",
            rationale="Food editorial alternative for a lighter, conversational caption.",
            score=0.89,
        ),
        ReviewOption(
            slot_id=review_slot.id, profile_id=PREVIEW_PROFILE_ID, option_no=3,
            asset_ids_json=json.dumps([assets[0].id, assets[1].id]),
            caption="Two frames, one mood: intentional color and everyday calm.",
            rationale="Carousel option demonstrates multi-asset review media.",
            score=0.87,
        ),
    ])

    db.add_all([
        PerformanceSnapshot(
            profile_id=PREVIEW_PROFILE_ID, platform="instagram",
            external_content_id="preview-fixture-studio", post_id=posts[0].id,
            theme="editorial", format="photo", published_at=start - timedelta(days=14),
            captured_at=start - timedelta(days=1), views=12840, reach=9480, likes=846,
            comments=76, shares=122, saves=468, follows=91,
            raw_json=json.dumps({"fixture": True}),
        ),
        PerformanceSnapshot(
            profile_id=PREVIEW_PROFILE_ID, platform="instagram",
            external_content_id="preview-fixture-food", post_id=posts[1].id,
            theme="food", format="carousel", published_at=start - timedelta(days=21),
            captured_at=start - timedelta(days=1), views=9340, reach=7020, likes=624,
            comments=58, shares=103, saves=391, follows=64,
            raw_json=json.dumps({"fixture": True}),
        ),
    ])
    if not db.get(AdPolicy, PREVIEW_PROFILE_ID):
        db.add(AdPolicy(
            profile_id=PREVIEW_PROFILE_ID, enabled=True, mode="RECOMMEND",
            external_writes_enabled=False, currency="USD", max_daily_budget=50,
            max_test_daily_budget=15, max_daily_increase_pct=20, ad_safe_required=True,
        ))
    creative = AdCreative(
        profile_id=PREVIEW_PROFILE_ID, post_id=posts[0].id, asset_id=assets[0].id,
        platform="meta", content_tier="STANDARD", status="DRAFT", ad_safe_status="SAFE",
        policy_gate_json=json.dumps({"fixture": True, "reasons": ["Standard tier", "Bundled fixture media"]}),
        copy=f"{FIXTURE_MARKER} Promote the warm studio editorial to a bounded test.",
        cta="LEARN_MORE", landing_url="https://example.invalid/preview-fixture",
    )
    db.add(creative)
    db.flush()
    db.add_all([
        AdPerformanceSnapshot(
            profile_id=PREVIEW_PROFILE_ID, platform="meta", creative_id=creative.id,
            captured_at=start - timedelta(days=1), impressions=18400, clicks=552,
            spend=96.60, conversions=31, revenue=284.00, currency="USD",
            raw_json=json.dumps({"fixture": FIXTURE_MARKER}),
        ),
        AdRecommendation(
            profile_id=PREVIEW_PROFILE_ID, platform="meta", post_id=posts[0].id,
            creative_id=creative.id, recommendation_type="TEST_CREATIVE", status="PENDING",
            score=0.86,
            rationale=f"{FIXTURE_MARKER} Strong organic saves justify a small human-approved test; connector writes remain disabled.",
            proposed_json=json.dumps({"daily_budget": 15, "duration_days": 3, "objective": "TRAFFIC"}),
            evidence_json=json.dumps({"theme": "editorial", "views": 12840, "saves": 468, "shares": 122, "revenue_usd": 284}),
        ),
    ])
    db.commit()
    return True


def reseed_preview_fixtures(db: Session) -> None:
    reset_preview_fixtures(db)
    seed_preview_fixtures(db, force=True)
