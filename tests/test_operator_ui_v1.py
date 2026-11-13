"""Operator UI v1 acceptance: readable product shell and scalable Library contracts."""
from io import BytesIO
from pathlib import Path

import pytest
from fastapi import UploadFile
from PIL import Image
from sqlalchemy import select

from app import main
from app.models import Asset, Post, PostAsset
from test_content_runs import setup


def test_operator_ui_static_contract():
    root = Path(__file__).resolve().parents[1]
    dashboard = (root / "app/templates/dashboard.html").read_text(encoding="utf-8")
    operator = (root / "app/static/operator-ui.js").read_text(encoding="utf-8")
    styles = (root / "app/static/operator-ui.css").read_text(encoding="utf-8")
    shell = (root / "app/static/ui-shell.js").read_text(encoding="utf-8")
    command = dashboard[dashboard.index('<section id="commandView"'):dashboard.index('<section id="campaignsView"')]

    assert 'data-view="brand"' in dashboard
    assert '/static/operator-ui.css' in dashboard and '/static/operator-ui.js' in dashboard
    assert 'id="brandView"' in dashboard
    production = dashboard[dashboard.index('<section id="contentView"'):dashboard.index('<section id="calendarView"')] if '<section id="calendarView"' in dashboard[dashboard.index('<section id="contentView"'):] else dashboard[dashboard.index('<section id="contentView"'):]
    assert 'id="ccAdvisorHistory"' in command and 'id="ccAdvisorInput"' in command
    assert 'id="ccOpenProduction"' in command and 'cc-quick-starts' in command
    assert 'id="ccBrief"' not in command and 'cc-workspace' not in command and 'cc-continuations' not in command
    assert 'id="ccBrief"' in production and 'cc-workspace' in production and 'cc-continuations' in production
    assert 'developer-only' in production
    assert 'Widok dewelopera' in dashboard
    assert "document.querySelector('#settingsAdvanced [data-operator-dev-toggle]')" in operator
    assert 'operatorBell' in operator
    assert 'contentos.ui.scale' in operator
    assert 'choosePickContext' in operator
    assert 'libraryLocalUploadBtn' in operator
    assert 'loadLibraryPage' in operator
    assert '--ui-body:15px' in styles and '--ui-meta:12px' in styles
    assert "document.querySelectorAll('.nav').forEach(n=>n.addEventListener('click',()=>setTimeout(()=>syncPremiumShell(true)" not in shell


def test_library_browse_is_paginated_searchable_and_contextual(setup):
    db, _, context = setup
    for i in range(75):
        db.add(Asset(
            profile_id="p", source="local_folder", path=f"/tmp/extra-{i}.jpg",
            filename=f"extra-{i}.jpg", content_hash=f"extra-{i}", media_type="image",
            ai_score=80 + (i % 20), visual_rubric_id="SOCIAL_COVER" if i % 2 == 0 else "GENERAL_PHOTO",
            tags='{"vision":{"subject":"editorial food"}}',
        ))
    db.commit()

    page1 = main.browse_library("p", page=1, page_size=60, search="", media_type="all",
        source="all", analysis="all", min_quality=None, rubric_id="", sort="newest",
        db=db, context=context)
    page2 = main.browse_library("p", page=2, page_size=60, search="", media_type="all",
        source="all", analysis="all", min_quality=None, rubric_id="", sort="newest",
        db=db, context=context)
    assert page1["total"] == 95 and len(page1["items"]) == 60
    assert page2["page"] == 2 and len(page2["items"]) == 35

    social = main.browse_library("p", page=1, page_size=60, search="editorial", media_type="image",
        source="local", analysis="ready", min_quality=None, rubric_id="SOCIAL_COVER", sort="quality",
        db=db, context=context)
    assert social["total"] > 0
    assert all(row["visual_rubric_id"] == "SOCIAL_COVER" for row in social["items"])


def test_asset_usage_is_contextual_not_required_in_library_cards(setup):
    db, _, context = setup
    asset = db.scalar(select(Asset).where(Asset.profile_id == "p"))
    post = Post(profile_id="p", title="Used once", status="PUBLISHED")
    db.add(post); db.flush()
    db.add(PostAsset(post_id=post.id, asset_id=asset.id)); db.commit()

    usage = main.asset_usage_summary(asset.id, db=db, context=context)
    assert usage["post_use_count"] == 1
    assert usage["last_used_at"]

    app_js = (Path(__file__).resolve().parents[1] / "app/static/app.js").read_text(encoding="utf-8")
    assert "To zdjęcie było już wykorzystane" in app_js
    assert "Użycia: '+usage" not in app_js


def test_local_upload_stays_inside_profile_managed_folder(setup, tmp_path, monkeypatch):
    db, _, context = setup
    profile = main.workspace_scope.require_profile(db, context, "p")
    profile.media_folder = "food-profile"
    db.commit()
    monkeypatch.setenv("CONTENT_OS_MEDIA_ROOT", str(tmp_path / "media"))

    buf = BytesIO()
    Image.new("RGB", (12, 12), (120, 30, 40)).save(buf, format="PNG")
    buf.seek(0)
    upload = UploadFile(filename="avatar.png", file=buf)
    result = main.upload_profile_media("p", [upload], db=db, context=context)

    assert result["added"] == 1 and result["assets"]
    asset = db.get(Asset, result["assets"][0]["id"])
    assert asset.source == "local_upload"
    assert Path(asset.path).resolve().is_relative_to((tmp_path / "media" / "food-profile").resolve())
    assert result["assets"][0]["preview_url"] == f"/api/assets/{asset.id}/preview"


def test_library_browse_and_upload_reject_foreign_profile(setup, tmp_path, monkeypatch):
    db, _, context = setup
    monkeypatch.setenv("CONTENT_OS_MEDIA_ROOT", str(tmp_path / "media"))
    with pytest.raises(Exception):
        main.browse_library("other", page=1, page_size=60, search="", media_type="all",
            source="all", analysis="all", min_quality=None, rubric_id="", sort="newest",
            db=db, context=context)

    buf = BytesIO()
    Image.new("RGB", (8, 8), (10, 20, 30)).save(buf, format="PNG")
    buf.seek(0)
    upload = UploadFile(filename="foreign.png", file=buf)
    with __import__("pytest").raises(Exception):
        main.upload_profile_media("other", [upload], db=db, context=context)


def test_facebook_history_readiness_blocks_auto_sync_without_connection(setup):
    db, _, context = setup
    status = main.facebook_history_status("p", db=db, context=context)
    assert status["ready"] is False
    assert "anality" in status["reason"].lower() or "facebook" in status["reason"].lower() or "strony" in status["reason"].lower()
