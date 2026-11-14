#!/usr/bin/env python3
from __future__ import annotations
from datetime import datetime, timedelta
import os
import json
import re
import subprocess
import sys
import time
import uuid
import urllib.request

from playwright.sync_api import sync_playwright, expect

os.makedirs("artifacts",exist_ok=True)
PORT=int(os.getenv("PORT","8000"))
BASE=f"http://127.0.0.1:{PORT}"

def wait_for_server(timeout=25):
    deadline=time.time()+timeout
    while time.time()<deadline:
        try:
            with urllib.request.urlopen(BASE+"/api/health",timeout=1) as r:
                if r.status==200:
                    return
        except Exception:
            time.sleep(.4)
    raise RuntimeError("Preview server did not become healthy")

def assert_rendered_image(page, selector):
    image=page.locator(selector).first
    image.wait_for(state="visible")
    assert image.evaluate("el => el.complete && el.naturalWidth > 0 && el.naturalHeight > 0"), selector

env=os.environ.copy()
env.update({
    "PYTHONPATH":".",
    "DATABASE_URL":"sqlite:///./codex_ui_smoke.db",
    "CONTENT_OS_AUTONOMY_ENABLED":"false",
    "CONTENT_OS_PIPELINE_WORKER_ENABLED":"false",
    "CONTENT_OS_AUTOPUBLISH_ENABLED":"false",
    "CONTENT_OS_BACKGROUND_INDEX_ENABLED":"false",
    "CONTENT_OS_MASTER_ARCHIVE_ENABLED":"false",
    "CONTENT_OS_DEMO_FIXTURES_ENABLED":"true",
    "CONTENT_OS_FAKE_PROVIDER_ENABLED":"true",
    "CONTENT_OS_VISION_MODEL":"ui-fixture-vision",
    "CONTENT_OS_VISION_MODEL_VERSION":"ui-fixture-v1",
    "CONTENT_OS_IDENTITY_STILL_TEMPLATE_ID":"",
    "CONTENT_OS_IDENTITY_IMAGE_ADAPTERS_FILE":"",
    "CONTENT_OS_FAKE_USER_ID":"preview_user",
    "CONTENT_OS_FAKE_WORKSPACE_ID":"preview_workspace",
})
proc=subprocess.Popen(
    [sys.executable,"-m","uvicorn","app.main:app","--host","127.0.0.1","--port",str(PORT)],
    env=env,
    stdout=subprocess.DEVNULL,
    stderr=subprocess.DEVNULL,
)
try:
    wait_for_server()
    # Render real persisted v2 receipts with controlled evidence; never call a workstation model.
    visual_asset_id=int(subprocess.check_output([sys.executable,'-c', '''
import json
from pathlib import Path
from unittest.mock import patch
from sqlalchemy import select
from app import main  # Apply the same .env/bootstrap path as the preview server.
from app.database import SessionLocal
from app.models import Asset
from app.services import ai_quality, visual_intelligence
fixture=json.loads(Path('tests/fixtures/visual_intelligence_v2.json').read_text())
vision=dict(subject='UI fixture: editorial media',tags=['editorial'],composition_score=88.,aesthetic_score=88.,publishability_score=88.,issues=[],suggested_formats=['photo'],visual_evaluation=fixture)
with SessionLocal() as db:
    assets=db.scalars(select(Asset).where(Asset.profile_id=='preview_demo',Asset.media_type=='image').order_by(Asset.id)).all()
    for asset in assets:
        with patch.object(ai_quality,'vision_quality',return_value=dict(vision)):
            result=visual_intelligence.assess(db,asset)
        visual_intelligence.apply_result(asset,result);db.commit()
    print(assets[-1].id)
'''],env=env,text=True).strip())
    video_fixture=json.loads(subprocess.check_output([sys.executable,'-c', '''
import json,uuid
from app import main
from app.database import SessionLocal
from app.models import Asset,ContentItem,Profile
key='video-ui-'+uuid.uuid4().hex
with SessionLocal() as db:
    profile=db.get(Profile,'preview_demo')
    asset=Asset(profile_id=profile.id,source='local_folder',path=f'/media/{key}.mp4',filename=f'{key}.mp4',media_type='video',content_hash=key)
    db.add(asset);db.flush()
    item=ContentItem(workspace_id=profile.workspace_id,profile_id=profile.id,item_key=key,title='Video Studio UI smoke')
    db.add(item);db.commit()
    print(json.dumps({'asset_id':asset.id,'content_item_id':item.id,'profile_id':profile.id}))
'''],env=env,text=True).strip())
    with sync_playwright() as p:
        browser=p.chromium.launch()

        # Desktop regression checks, including a loaded repository-safe fixture image.
        page=browser.new_page(viewport={"width":1440,"height":1000})
        console_errors=[]
        page.on("console",lambda msg: console_errors.append(msg.text) if msg.type=="error" else None)
        page.on('pageerror',lambda error:console_errors.append(str(error)))
        page.goto(BASE,wait_until="networkidle")
        page.locator(".app-sidebar").wait_for(state="visible")
        assert page.locator(".app-mobile-nav").evaluate("el => getComputedStyle(el).display")=="none"
        main_box=page.locator(".app-main").bounding_box()
        sidebar_box=page.locator(".app-sidebar").bounding_box()
        assert main_box and sidebar_box
        assert main_box["width"]>900, main_box
        assert main_box["x"]>=sidebar_box["width"]-2, (main_box,sidebar_box)
        assert page.locator("[data-view='dashboard']").first.is_visible()
        assert page.locator("[data-theme-choice='soft-ember']").count()>=1
        assert page.locator("[data-theme-choice='studio-violet']").count()==1
        assert page.locator("html").get_attribute("data-theme")=="studio-violet"
        assert page.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--accent').trim()")=="#7352e8"
        assert page.evaluate("getComputedStyle(document.querySelector('.app-shell')).backgroundColor")=="rgb(247, 246, 252)"
        assert page.evaluate("getComputedStyle(document.querySelector('.app-sidebar')).backgroundColor")=="rgb(255, 255, 255)"
        assert page.locator("#editProfileBtn").is_visible()
        assert page.locator("#editProfileBtn").evaluate("el=>getComputedStyle(el,'::after').content") in ('none','normal')
        assert page.locator(".app-sidebar-footer .system-pill strong").evaluate("el=>getComputedStyle(el).color")=="rgb(33, 27, 54)"
        assert page.locator("#profileSelect").bounding_box()["x"]+page.locator("#profileSelect").bounding_box()["width"]<=page.locator("#editProfileBtn").bounding_box()["x"]+2
        page.evaluate("applyTheme('soft-ember')")
        assert page.locator("html").get_attribute("data-theme")=="soft-ember"
        page.evaluate("applyTheme('studio-violet')")
        assert page.locator("#profileSelect").input_value() == "preview_demo"
        assert_rendered_image(page, "#activeReviewCard img")
        page.screenshot(path="artifacts/ui-desktop-review.png",full_page=True)
        assert page.locator("#createPostBtn").is_visible()
        # Existing out-of-round modules remain reachable; unfinished modules require Developer View.
        expect(page.locator(".app-nav-more > summary")).to_be_visible()
        page.locator(".app-nav-more > summary").click()
        expect(page.locator(".app-nav-more [data-view='ads']")).to_be_visible()
        page.locator(".app-nav-more [data-view='ads']").click()
        # Navigation clicks must update the view and browser route in one transition.
        expect(page.locator("#adsView")).to_have_class(re.compile(r"\bactive\b"))
        expect(page).to_have_url(f"{BASE}/#/ads")
        page.locator("#adsView").wait_for(state="visible")
        expect(page.locator("#adsView")).to_contain_text("TEST_CREATIVE")
        assert not page.locator(".app-nav-developer [data-view='campaigns']").is_visible()
        integrations_nav=page.locator(".app-nav [data-route='integrations']")
        settings_nav=page.locator(".app-nav [data-route='settings']")
        integrations_nav.click()
        expect(page).to_have_url(f"{BASE}/#/integrations")
        expect(page.locator("[data-system-target='connections']")).to_have_class("active")
        expect(page.locator("#settingsView")).to_have_class(re.compile(r"\bintegrations-mode\b"))
        expect(page.locator("#viewTitle")).to_have_text("Integrations")
        expect(page.locator("#integrationsTitle")).to_have_text("Połączenia")
        assert integrations_nav.evaluate("el => el.classList.contains('active')")
        assert not settings_nav.evaluate("el => el.classList.contains('active')")
        page.reload(wait_until="networkidle")
        expect(page).to_have_url(f"{BASE}/#/integrations")
        expect(page.locator("[data-system-target='connections']")).to_have_class("active")
        assert integrations_nav.evaluate("el => el.classList.contains('active')")
        assert not settings_nav.evaluate("el => el.classList.contains('active')")
        settings_nav.click()
        expect(page).to_have_url(f"{BASE}/#/settings")
        expect(page.locator("[data-system-target='overview']")).to_have_class("active")
        assert settings_nav.evaluate("el => el.classList.contains('active')")
        assert not integrations_nav.evaluate("el => el.classList.contains('active')")
        page.go_back(wait_until="networkidle")
        expect(page).to_have_url(f"{BASE}/#/integrations")
        expect(page.locator("[data-system-target='connections']")).to_have_class("active")
        assert integrations_nav.evaluate("el => el.classList.contains('active')")
        assert not settings_nav.evaluate("el => el.classList.contains('active')")
        page.go_forward(wait_until="networkidle")
        expect(page).to_have_url(f"{BASE}/#/settings")
        expect(page.locator("[data-system-target='overview']")).to_have_class("active")
        assert settings_nav.evaluate("el => el.classList.contains('active')")
        assert not integrations_nav.evaluate("el => el.classList.contains('active')")
        expect(page.locator("#settingsAppearance")).to_be_visible()
        page.locator('[data-settings-category-select="updates"]').click()
        expect(page.locator("#settingsUpdates")).to_be_visible()
        expect(page.locator("#applyUpdateBtn")).to_be_visible()
        page.locator('[data-settings-category-select="policy"]').click()
        expect(page.locator("#settingsPolicy")).to_be_visible()
        expect(page.locator("#policySaveBtn")).to_be_visible()
        page.locator('[data-settings-category-select="advanced"]').click()
        expect(page.locator("#settingsAdvanced")).to_be_visible()
        page.locator("#settingsAdvanced [data-operator-dev-toggle]").check()
        video_document={
            "schema_version":1,
            "canvas":{"width":1080,"height":1920,"fps_num":30000,"fps_den":1001},
            "tracks":[
                {"id":"picture","type":"VIDEO","clips":[
                    {"id":"ui-first","asset_id":video_fixture["asset_id"],"start_frame":0,"duration_frames":30,"source_in_us":0,"source_out_us":1001000},
                    {"id":"ui-second","asset_id":video_fixture["asset_id"],"start_frame":90,"duration_frames":30,"source_in_us":0,"source_out_us":1001000},
                    {"id":"ui-third","asset_id":video_fixture["asset_id"],"start_frame":150,"duration_frames":30,"source_in_us":0,"source_out_us":1001000},
                ]},
                {"id":"sound","type":"AUDIO","clips":[
                    {"id":"ui-audio-overlap","asset_id":video_fixture["asset_id"],"start_frame":10,"duration_frames":20,"source_in_us":0,"source_out_us":667333},
                    {"id":"ui-audio","asset_id":video_fixture["asset_id"],"start_frame":30,"duration_frames":30,"source_in_us":0,"source_out_us":1001000},
                    {"id":"ui-audio-late","asset_id":video_fixture["asset_id"],"start_frame":120,"duration_frames":30,"source_in_us":0,"source_out_us":1001000},
                ]},
                {"id":"captions","type":"CAPTION","captions":[
                    {"id":"ui-caption","start_frame":15,"end_frame":45,"text":"Caption over the gap"},
                    {"id":"ui-caption-late","start_frame":120,"end_frame":135,"text":"Later caption"},
                ]},
            ],
        }
        video_created=page.request.post(BASE+"/api/video/projects",data={
            "profile_id":video_fixture["profile_id"],"content_item_id":video_fixture["content_item_id"],
            "title":"Video Studio UI smoke","document":video_document,
        })
        assert video_created.ok,video_created.text()
        video_project=video_created.json()
        video_saved=page.request.put(BASE+f"/api/video/projects/{video_project['id']}",data={
            "revision":video_project["revision"],"title":"Video Studio UI smoke edited","document":video_document,
        })
        assert video_saved.ok,video_saved.text()
        page.evaluate("switchView('video')")
        page.locator("#videoView").wait_for(state="visible")
        page.locator("#videoProjectDeveloper > summary").click()
        page.locator("#videoProjectId").fill(str(video_project["id"]))
        page.locator("#videoProjectOpenForm button[type='submit']").click()
        expect(page.locator("#videoProjectStatus")).to_contain_text("załadowany")
        expect(page.locator(".video-project-heading h3")).to_have_text("Video Studio UI smoke edited")
        assert page.locator(".video-timeline-track").count()==3
        positions=page.locator(".video-timeline-item").evaluate_all("items=>items.map(el=>({type:el.dataset.type,left:parseFloat(el.style.left),width:parseFloat(el.style.width)}))")
        video_items=[item for item in positions if item["type"]=="VIDEO"]
        assert len(video_items)>=3 and video_items[1]["left"]>video_items[0]["left"]+video_items[0]["width"]
        assert any(item["type"]=="AUDIO" for item in positions)
        assert "Caption over the gap" in page.locator(".video-timeline-track").last.inner_text()
        ruler=page.locator(".video-timeline-ruler")
        ruler.click(position={"x":min(200,ruler.bounding_box()["width"]-2),"y":10})
        assert int(ruler.get_attribute("aria-valuenow"))>0
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        page.screenshot(path="artifacts/video-studio-1440.png",full_page=True)
        page.locator("#videoUndo").click()
        expect(page.locator(".video-project-heading h3")).to_have_text("Video Studio UI smoke")
        page.locator("#videoRedo").click()
        expect(page.locator(".video-project-heading h3")).to_have_text("Video Studio UI smoke edited")
        concurrent=page.request.get(BASE+f"/api/video/projects/{video_project['id']}").json()
        external=page.request.put(BASE+f"/api/video/projects/{video_project['id']}",data={
            "revision":concurrent["revision"],"title":"Concurrent Video Studio edit","document":video_document,
        })
        assert external.ok,external.text()
        page.locator("#videoUndo").click()
        expect(page.locator("#videoProjectStatus")).to_contain_text("zmienił się w innym miejscu")
        expect(page.locator(".video-project-heading h3")).to_have_text("Concurrent Video Studio edit")
        page.locator("#videoProjectId").fill("999999")
        page.locator("#videoProjectOpenForm button[type='submit']").click()
        expect(page.locator("#videoProjectStatus")).to_contain_text("Nie ")
        page.locator("#videoProjectId").fill(str(video_project["id"]))
        page.locator("#videoProjectOpenForm button[type='submit']").click()
        expect(page.locator("#videoProjectStatus")).to_contain_text("załadowany")
        operation_requests=[]
        page.on("request",lambda request: operation_requests.append(json.loads(request.post_data)) if request.url.endswith("/operations") and request.method=="POST" else None)
        first_clip=page.locator('[data-clip-id="ui-first"]')
        loaded_revision=page.request.get(BASE+f"/api/video/projects/{video_project['id']}").json()["revision"]
        first_clip.click()
        expect(page.locator('[data-clip-id="ui-first"]')).to_have_attribute("aria-pressed","true")
        expect(page.locator("#videoClipSelectionTitle")).to_be_visible()
        expect(page.locator(".video-clip-facts")).to_contain_text("Wideo 1")
        assert page.request.get(BASE+f"/api/video/projects/{video_project['id']}").json()["revision"]==loaded_revision
        drag_clip=page.locator('[data-clip-id="ui-first"]')
        snap_toggle=page.locator("#videoSnapToggle")
        expect(snap_toggle).to_have_attribute("aria-pressed","true")
        snap_toggle.click()
        expect(snap_toggle).to_have_attribute("aria-pressed","false")
        drag_box=drag_clip.bounding_box()
        page.mouse.move(drag_box["x"]+32,drag_box["y"]+15)
        page.mouse.down()
        page.mouse.move(drag_box["x"]+40.01,drag_box["y"]+15)
        page.mouse.up()
        expect(page.locator("#videoProjectStatus")).to_contain_text("Pozycja klipu zmieniona")
        assert operation_requests[-1]["operation"]=={"op":"move_clip","clip_id":"ui-first","start_frame":3}
        moved=page.request.get(BASE+f"/api/video/projects/{video_project['id']}").json()
        assert next(clip for track in moved["document"]["tracks"] for clip in track.get("clips",[]) if clip["id"]=="ui-first")["start_frame"]==3
        snap_toggle=page.locator("#videoSnapToggle")
        snap_toggle.click()
        expect(snap_toggle).to_have_attribute("aria-pressed","true")
        drag_clip=page.locator('[data-clip-id="ui-first"]')
        drag_box=drag_clip.bounding_box()
        page.mouse.move(drag_box["x"]+32,drag_box["y"]+15)
        page.mouse.down()
        page.mouse.move(drag_box["x"]+32+(58-3)*80*1001/30000,drag_box["y"]+15)
        assert page.locator(".video-snap-guide").count()==1, page.locator('[data-clip-id="ui-first"]').evaluate("el=>({start:el.dataset.previewStart,end:el.dataset.previewEnd,left:el.style.left})")
        page.mouse.up()
        expect(page.locator("#videoProjectStatus")).to_contain_text("Pozycja klipu zmieniona")
        assert operation_requests[-1]["operation"]=={"op":"move_clip","clip_id":"ui-first","start_frame":60}
        page.locator("#videoUndo").click()
        expect(page.locator("#videoProjectStatus")).to_contain_text("Zmiana cofnięta")
        drag_clip=page.locator('[data-clip-id="ui-first"]')
        drag_box=drag_clip.bounding_box()
        page.mouse.move(drag_box["x"]+32,drag_box["y"]+15)
        page.mouse.down()
        page.mouse.move(drag_box["x"]+32+(0-3)*80*1001/30000,drag_box["y"]+15)
        assert page.locator(".video-snap-guide").count()==1, page.locator('[data-clip-id="ui-first"]').evaluate("el=>({start:el.dataset.previewStart,end:el.dataset.previewEnd,left:el.style.left})")
        page.mouse.up()
        expect(page.locator("#videoProjectStatus")).to_contain_text("Pozycja klipu zmieniona")
        assert operation_requests[-1]["operation"]=={"op":"move_clip","clip_id":"ui-first","start_frame":0}
        page.locator("#videoUndo").click()
        expect(page.locator("#videoProjectStatus")).to_contain_text("Zmiana cofnięta")
        drag_clip=page.locator('[data-clip-id="ui-first"]')
        drag_box=drag_clip.bounding_box()
        page.mouse.move(drag_box["x"]+32,drag_box["y"]+15)
        page.mouse.down()
        page.mouse.move(drag_box["x"]+32+(122-3)*80*1001/30000,drag_box["y"]+15)
        assert page.locator(".video-snap-guide").count()==1
        page.mouse.up()
        expect(page.locator("#videoProjectStatus")).to_contain_text("Pozycja klipu zmieniona")
        assert operation_requests[-1]["operation"]=={"op":"move_clip","clip_id":"ui-first","start_frame":120}
        page.locator("#videoUndo").click()
        expect(page.locator("#videoProjectStatus")).to_contain_text("Zmiana cofnięta")
        moved=page.request.get(BASE+f"/api/video/projects/{video_project['id']}").json()
        page.locator('[data-clip-id="ui-first"]').click()
        expect(page.locator('[data-clip-id="ui-first"]')).to_have_attribute("aria-pressed","false")
        assert page.request.get(BASE+f"/api/video/projects/{video_project['id']}").json()["revision"]==moved["revision"]
        page.locator('[data-clip-id="ui-first"]').click()
        expect(page.locator('[data-clip-id="ui-first"]')).to_have_attribute("aria-pressed","true")
        page.locator("#videoUndo").click()
        expect(page.locator("#videoProjectStatus")).to_contain_text("Zmiana cofnięta")
        page.locator("#videoRedo").click()
        expect(page.locator("#videoProjectStatus")).to_contain_text("Zmiana ponowiona")
        page.locator("#videoUndo").click()
        expect(page.locator("#videoProjectStatus")).to_contain_text("Zmiana cofnięta")
        expect(page.locator('[data-clip-id="ui-first"]')).to_be_visible()
        collision_revision=page.request.get(BASE+f"/api/video/projects/{video_project['id']}").json()["revision"]
        drag_box=page.locator('[data-clip-id="ui-first"]').bounding_box()
        page.mouse.move(drag_box["x"]+32,drag_box["y"]+15)
        page.mouse.down()
        page.mouse.move(drag_box["x"]+272.24,drag_box["y"]+15)
        page.mouse.up()
        expect(page.locator("#videoProjectStatus")).to_contain_text("Wstawianie zablokowane")
        assert page.request.get(BASE+f"/api/video/projects/{video_project['id']}").json()["revision"]==collision_revision
        left_trim=page.locator('[data-clip-id="ui-second"]')
        left_trim.click()
        left_trim=page.locator('[data-clip-id="ui-second"]')
        trim_box=left_trim.bounding_box()
        page.mouse.move(trim_box["x"]+4,trim_box["y"]+15)
        page.mouse.down()
        page.mouse.move(trim_box["x"]+9.34,trim_box["y"]+15)
        page.mouse.up()
        expect(page.locator("#videoProjectStatus")).to_contain_text("Klip przycięty")
        assert operation_requests[-1]["operation"]=={"op":"trim_clip","clip_id":"ui-second","start_frame":92,"end_frame":120}
        page.locator("#videoUndo").click()
        expect(page.locator("#videoProjectStatus")).to_contain_text("Zmiana cofnięta")
        expect(page.locator('[data-clip-id="ui-second"]')).to_be_visible()
        right_trim=page.locator('[data-clip-id="ui-third"]')
        right_trim.click()
        expect(right_trim).to_have_attribute("aria-pressed","true")
        right_trim=page.locator('[data-clip-id="ui-third"]')
        trim_box=right_trim.bounding_box()
        page.mouse.move(trim_box["x"]+trim_box["width"]-4,trim_box["y"]+15)
        page.mouse.down()
        page.mouse.move(trim_box["x"]+trim_box["width"]-9.34,trim_box["y"]+15)
        page.mouse.up()
        expect(page.locator("#videoProjectStatus")).to_contain_text("Klip przycięty")
        assert operation_requests[-1]["operation"]=={"op":"trim_clip","clip_id":"ui-third","start_frame":150,"end_frame":178}
        page.locator("#videoUndo").click()
        expect(page.locator('[data-clip-id="ui-third"]')).to_be_visible()
        page.locator("#videoTrimClip").locator("xpath=..").locator("input[name='start_frame']").fill("179")
        page.locator("#videoTrimClip").locator("xpath=..").locator("input[name='end_frame']").fill("180")
        page.locator("#videoTrimClip").click()
        expect(page.locator("#videoProjectStatus")).to_contain_text("Klip przycięty")
        assert operation_requests[-1]["operation"]=={"op":"trim_clip","clip_id":"ui-third","start_frame":179,"end_frame":180}
        page.locator("#videoUndo").click()
        expect(page.locator("#videoProjectStatus")).to_contain_text("Zmiana cofnięta")
        expect(page.locator('[data-clip-id="ui-third"]')).to_be_visible()
        revision_before_drag_cancel=page.request.get(BASE+f"/api/video/projects/{video_project['id']}").json()["revision"]
        request_count_before_drag_cancel=len(operation_requests)
        drag_clip=page.locator('[data-clip-id="ui-first"]')
        drag_box=drag_clip.bounding_box()
        page.mouse.move(drag_box["x"]+32,drag_box["y"]+15)
        page.mouse.down()
        page.mouse.move(drag_box["x"]+48,drag_box["y"]+15)
        page.keyboard.press("Escape")
        page.mouse.up()
        assert len(operation_requests)==request_count_before_drag_cancel
        assert page.request.get(BASE+f"/api/video/projects/{video_project['id']}").json()["revision"]==revision_before_drag_cancel
        workspace_revision=page.request.get(BASE+f"/api/video/projects/{video_project['id']}").json()["revision"]
        workspace_request_count=len(operation_requests)
        drag_clip=page.locator('[data-clip-id="ui-first"]')
        drag_box=drag_clip.bounding_box()
        page.mouse.move(drag_box["x"]+32,drag_box["y"]+15)
        page.mouse.down()
        page.mouse.move(drag_box["x"]+48,drag_box["y"]+15)
        page.evaluate("document.dispatchEvent(new CustomEvent('contentos:workspacechange'))")
        page.mouse.up()
        assert len(operation_requests)==workspace_request_count
        assert page.request.get(BASE+f"/api/video/projects/{video_project['id']}").json()["revision"]==workspace_revision
        expect(page.locator(".video-studio-empty")).to_be_visible()
        page.locator("#videoProjectId").fill(str(video_project["id"]))
        page.locator("#videoProjectOpenForm button[type='submit']").click()
        expect(page.locator("#videoProjectStatus")).to_contain_text("załadowany")
        page.locator('[data-clip-id="ui-first"]').click()
        page.locator("#videoMoveStartFrame").fill("4")
        page.locator("#videoMoveClip").click()
        expect(page.locator("#videoProjectStatus")).to_contain_text("Pozycja klipu zmieniona")
        assert operation_requests[-1]["operation"]=={"op":"move_clip","clip_id":"ui-first","start_frame":4}
        page.locator("#videoUndo").click()
        expect(page.locator("#videoProjectStatus")).to_contain_text("Zmiana cofnięta")
        page.keyboard.press("Escape")
        page.locator('[data-clip-id="ui-first"]').click()
        expect(page.locator('[data-clip-id="ui-first"]')).to_have_attribute("aria-pressed","true")
        page.locator('[data-clip-id="ui-first"]').click()
        expect(page.locator('[data-clip-id="ui-first"]')).to_have_attribute("aria-pressed","false")
        assert page.locator("#videoClipSelectionTitle").count()==0
        first_clip=page.locator('[data-clip-id="ui-first"]')
        first_clip.focus()
        page.keyboard.press("Enter")
        expect(page.locator('[data-clip-id="ui-first"]')).to_have_attribute("aria-pressed","true")
        ruler=page.locator(".video-timeline-ruler")
        ruler.focus()
        page.keyboard.press("Home")
        assert page.locator("#videoSplitClip").is_disabled()
        for _ in range(30): page.keyboard.press("ArrowRight")
        assert ruler.get_attribute("aria-valuenow")=="30"
        assert page.locator("#videoSplitClip").is_disabled()
        boundary_split_count=len(operation_requests)
        page.keyboard.press("s")
        expect(page.locator("#videoProjectStatus")).to_contain_text("do pod")
        assert len(operation_requests)==boundary_split_count
        for _ in range(15): page.keyboard.press("ArrowLeft")
        assert ruler.get_attribute("aria-valuenow")=="15"
        expect(page.locator("#videoSplitClip")).to_be_enabled()
        page.keyboard.press("Escape")
        ruler.focus()
        page.keyboard.press("Home")
        for _ in range(5): page.keyboard.press("ArrowRight")
        auto_split_count=len(operation_requests)
        page.keyboard.press("s")
        expect(page.locator("#videoProjectStatus")).to_contain_text("Klip podzielony")
        assert len(operation_requests)==auto_split_count+1
        assert operation_requests[-1]["operation"]["clip_id"]=="ui-first" and operation_requests[-1]["operation"]["split_frame"]==5
        page.locator("#videoUndo").click()
        expect(page.locator("#videoProjectStatus")).to_contain_text("Zmiana cofnięta")
        page.keyboard.press("Escape")
        ruler=page.locator(".video-timeline-ruler")
        ruler.focus()
        page.keyboard.press("Home")
        for _ in range(15): page.keyboard.press("ArrowRight")
        ambiguous_count=len(operation_requests)
        page.keyboard.press("s")
        expect(page.locator("#videoProjectStatus")).to_contain_text("Wybierz konkretny klip pod głowicą")
        assert len(operation_requests)==ambiguous_count
        page.locator('[data-clip-id="ui-third"]').click()
        page.keyboard.press("s")
        expect(page.locator("#videoProjectStatus")).to_contain_text("Wybierz konkretny klip pod głowicą")
        assert len(operation_requests)==ambiguous_count
        page.locator('[data-clip-id="ui-first"]').click()
        ruler=page.locator(".video-timeline-ruler")
        ruler.focus()
        page.keyboard.press("Home")
        for _ in range(5): page.keyboard.press("ArrowRight")
        selected_split_count=len(operation_requests)
        page.keyboard.press("s")
        expect(page.locator("#videoProjectStatus")).to_contain_text("Klip podzielony")
        assert len(operation_requests)==selected_split_count+1
        assert operation_requests[-1]["operation"]["clip_id"]=="ui-first" and operation_requests[-1]["operation"]["split_frame"]==5
        page.locator("#videoUndo").click()
        expect(page.locator("#videoProjectStatus")).to_contain_text("Zmiana cofnięta")
        before_stale_selection_split=page.request.get(BASE+f"/api/video/projects/{video_project['id']}").json()
        ruler=page.locator(".video-timeline-ruler")
        ruler.focus()
        page.keyboard.press("Home")
        for _ in range(160): page.keyboard.press("ArrowRight")
        stale_selection_split_count=len(operation_requests)
        page.keyboard.press("s")
        expect(page.locator("#videoProjectStatus")).to_contain_text("Klip podzielony")
        assert len(operation_requests)==stale_selection_split_count+1
        assert operation_requests[-1]["operation"]["clip_id"]=="ui-third" and operation_requests[-1]["operation"]["split_frame"]==160
        after_stale_selection_split=page.request.get(BASE+f"/api/video/projects/{video_project['id']}").json()
        split_third_id=operation_requests[-1]["operation"]["new_clip_id"]
        split_third_clips=[clip for track in after_stale_selection_split["document"]["tracks"] for clip in track.get("clips",[]) if clip["id"] in {"ui-third",split_third_id}]
        assert sorted((clip["id"],clip["start_frame"],clip["duration_frames"]) for clip in split_third_clips)==sorted([("ui-third",150,10),(split_third_id,160,20)])
        assert next(clip for track in after_stale_selection_split["document"]["tracks"] for clip in track.get("clips",[]) if clip["id"]=="ui-first")["duration_frames"]==30
        page.locator("#videoUndo").click()
        expect(page.locator("#videoProjectStatus")).to_contain_text("Zmiana cofnięta")
        assert page.request.get(BASE+f"/api/video/projects/{video_project['id']}").json()["document"]==before_stale_selection_split["document"]
        page.locator("#videoRedo").click()
        expect(page.locator("#videoProjectStatus")).to_contain_text("Zmiana ponowiona")
        page.locator("#videoUndo").click()
        expect(page.locator("#videoProjectStatus")).to_contain_text("Zmiana cofnięta")
        ruler=page.locator(".video-timeline-ruler")
        ruler.focus()
        page.keyboard.press("Home")
        for _ in range(15): page.keyboard.press("ArrowRight")
        for _ in range(15): page.keyboard.press("ArrowLeft")
        for _ in range(15): page.keyboard.press("ArrowRight")
        page.locator('[data-clip-id="ui-first"]').click()
        expect(page.locator("#videoSplitClip")).to_be_enabled()
        page.screenshot(path="artifacts/video-studio-1440.png",full_page=True)
        page.locator("#videoSplitClip").click()
        expect(page.locator("#videoProjectStatus")).to_contain_text("Klip podzielony")
        assert operation_requests[-1]["operation"]["op"]=="split_clip"
        assert operation_requests[-1]["operation"]["clip_id"]=="ui-first"
        assert operation_requests[-1]["operation"]["split_frame"]==15
        assert operation_requests[-1]["operation"]["new_clip_id"].startswith("clip-")
        split_new_clip_id=operation_requests[-1]["operation"]["new_clip_id"]
        assert page.locator('[data-clip-id="ui-first"]').get_attribute("aria-pressed")=="true"
        after_split=page.request.get(BASE+f"/api/video/projects/{video_project['id']}").json()
        split_clips=[clip for track in after_split["document"]["tracks"] for clip in track.get("clips",[]) if clip["id"] in {"ui-first",operation_requests[-1]["operation"]["new_clip_id"]}]
        assert sorted((clip["id"],clip["start_frame"],clip["duration_frames"]) for clip in split_clips)==sorted([("ui-first",0,15),(operation_requests[-1]["operation"]["new_clip_id"],15,15)])
        page.locator("#videoUndo").click()
        expect(page.locator("#videoProjectStatus")).to_contain_text("Zmiana cofnięta")
        page.locator("#videoRedo").click()
        expect(page.locator("#videoProjectStatus")).to_contain_text("Zmiana ponowiona")
        page.locator('[data-clip-id="ui-second"]').click()
        page.locator("#videoDeleteClip").click()
        expect(page.locator("#videoProjectStatus")).to_contain_text("Klip usunięty")
        after_delete=page.request.get(BASE+f"/api/video/projects/{video_project['id']}").json()["document"]["tracks"]
        assert next(clip for track in after_delete if track["type"]=="VIDEO" for clip in track["clips"] if clip["id"]=="ui-third")["start_frame"]==150
        assert next(clip for track in after_delete if track["type"]=="AUDIO" for clip in track["clips"] if clip["id"]=="ui-audio-late")["start_frame"]==120
        assert next(caption for track in after_delete if track["type"]=="CAPTION" for caption in track["captions"] if caption["id"]=="ui-caption-late")["start_frame"]==120
        page.locator("#videoUndo").click()
        expect(page.locator('[data-clip-id="ui-second"]')).to_be_visible()
        page.locator('[data-clip-id="ui-second"]').click()
        page.once("dialog",lambda dialog:dialog.accept())
        page.locator("#videoRippleDeleteClip").click()
        expect(page.locator("#videoProjectStatus")).to_contain_text("Ripple Delete wykonany")
        after_ripple=page.request.get(BASE+f"/api/video/projects/{video_project['id']}").json()["document"]["tracks"]
        assert not any(clip["id"]=="ui-second" for track in after_ripple for clip in track.get("clips",[]))
        assert next(clip for track in after_ripple if track["type"]=="VIDEO" for clip in track["clips"] if clip["id"]=="ui-third")["start_frame"]==120
        assert next(clip for track in after_ripple if track["type"]=="AUDIO" for clip in track["clips"] if clip["id"]=="ui-audio-late")["start_frame"]==90
        assert next(caption for track in after_ripple if track["type"]=="CAPTION" for caption in track["captions"] if caption["id"]=="ui-caption-late")["start_frame"]==90
        page.locator("#videoUndo").click()
        expect(page.locator('[data-clip-id="ui-second"]')).to_be_visible()
        page.locator("#videoRedo").click()
        page.locator("#videoUndo").click()
        expect(page.locator("#videoProjectStatus")).to_contain_text("Zmiana cofnięta")
        ripple_probe=page.locator(f'[data-clip-id="{split_new_clip_id}"]')
        if ripple_probe.get_attribute("aria-pressed")!="true":
            ripple_probe.click()
        expect(ripple_probe).to_have_attribute("aria-pressed","true")
        expect(page.locator("#videoRippleDeleteClip")).to_be_visible()
        revision_before_rejected_ripple=page.request.get(BASE+f"/api/video/projects/{video_project['id']}").json()["revision"]
        page.once("dialog",lambda dialog:dialog.accept())
        page.locator("#videoRippleDeleteClip").click()
        expect(page.locator("#videoProjectStatus")).to_contain_text("Ripple Delete zablokowany")
        assert page.request.get(BASE+f"/api/video/projects/{video_project['id']}").json()["revision"]==revision_before_rejected_ripple
        stale_project=page.request.get(BASE+f"/api/video/projects/{video_project['id']}").json()
        concurrent_update=page.request.put(BASE+f"/api/video/projects/{video_project['id']}",data={
            "revision":stale_project["revision"],"title":"Concurrent clip edit","document":stale_project["document"],
        })
        assert concurrent_update.ok,concurrent_update.text()
        stale_action_count=len(operation_requests)
        page.keyboard.press("Delete")
        expect(page.locator("#videoProjectStatus")).to_contain_text("Projekt zmienił się w innym miejscu")
        expect(page.locator(".video-project-heading h3")).to_have_text("Concurrent clip edit")
        assert len(operation_requests)==stale_action_count+1
        assert page.locator(f'[data-clip-id="{split_new_clip_id}"]').get_attribute("aria-pressed")=="true"
        assert any(clip["id"]=="ui-first" for track in page.request.get(BASE+f"/api/video/projects/{video_project['id']}").json()["document"]["tracks"] for clip in track.get("clips",[]))
        expect(page.locator("#videoShortcutHelp summary")).to_be_visible()
        assert page.locator("#videoShortcutHelp kbd").count()>=12
        assert page.locator(".video-timeline-ruler").get_attribute("aria-valuenow")=="15"
        page.keyboard.press("ArrowRight")
        assert page.locator(".video-timeline-ruler").get_attribute("aria-valuenow")=="16"
        page.keyboard.press("Shift+ArrowRight")
        assert page.locator(".video-timeline-ruler").get_attribute("aria-valuenow")=="46"
        page.keyboard.press("Shift+ArrowLeft")
        assert page.locator(".video-timeline-ruler").get_attribute("aria-valuenow")=="16"
        page.keyboard.press("ArrowLeft")
        assert page.locator(".video-timeline-ruler").get_attribute("aria-valuenow")=="15"
        keyboard_request_count=len(operation_requests)
        page.keyboard.press("s")
        expect(page.locator("#videoProjectStatus")).to_contain_text("Klip podzielony")
        assert len(operation_requests)==keyboard_request_count+1
        assert operation_requests[-1]["operation"]["clip_id"]=="ui-audio-overlap" and operation_requests[-1]["operation"]["split_frame"]==15
        page.locator("#videoUndo").click()
        expect(page.locator("#videoProjectStatus")).to_contain_text("Zmiana cofnięta")
        page.keyboard.press("Escape")
        keyboard_request_count=len(operation_requests)
        page.locator(".video-timeline-ruler").focus()
        for _ in range(15): page.keyboard.press("ArrowRight")
        assert page.locator(".video-timeline-ruler").get_attribute("aria-valuenow")=="30"
        page.keyboard.press("s")
        assert len(operation_requests)==keyboard_request_count
        for _ in range(14): page.keyboard.press("ArrowLeft")
        assert page.locator(".video-timeline-ruler").get_attribute("aria-valuenow")=="16"
        page.locator(f'[data-clip-id="{split_new_clip_id}"]').click()
        page.keyboard.press("s")
        expect(page.locator("#videoProjectStatus")).to_contain_text("Klip podzielony")
        assert operation_requests[-1]["operation"]["op"]=="split_clip" and operation_requests[-1]["operation"]["clip_id"]==split_new_clip_id and operation_requests[-1]["operation"]["split_frame"]==16
        keyboard_split_id=operation_requests[-1]["operation"]["new_clip_id"]
        assert any(clip["id"]==keyboard_split_id for track in page.request.get(BASE+f"/api/video/projects/{video_project['id']}").json()["document"]["tracks"] for clip in track.get("clips",[]))
        page.keyboard.press("Control+z")
        expect(page.locator("#videoProjectStatus")).to_contain_text("Zmiana cofnięta")
        assert not any(clip["id"]==keyboard_split_id for track in page.request.get(BASE+f"/api/video/projects/{video_project['id']}").json()["document"]["tracks"] for clip in track.get("clips",[]))
        page.keyboard.press("Control+Shift+z")
        expect(page.locator("#videoProjectStatus")).to_contain_text("Zmiana ponowiona")
        assert any(clip["id"]==keyboard_split_id for track in page.request.get(BASE+f"/api/video/projects/{video_project['id']}").json()["document"]["tracks"] for clip in track.get("clips",[]))
        page.keyboard.press("Meta+z")
        expect(page.locator("#videoProjectStatus")).to_contain_text("Zmiana cofnięta")
        page.keyboard.press("Meta+Shift+z")
        expect(page.locator("#videoProjectStatus")).to_contain_text("Zmiana ponowiona")
        page.keyboard.press("Delete")
        expect(page.locator("#videoProjectStatus")).to_contain_text("Klip usunięty")
        assert operation_requests[-1]["operation"]=={"op":"delete_clip","clip_id":split_new_clip_id}
        page.keyboard.press("Control+z")
        expect(page.locator(f'[data-clip-id="{split_new_clip_id}"]')).to_be_visible()
        page.locator('[data-clip-id="ui-second"]').click()
        ripple_dialog_messages=[]
        page.once("dialog",lambda dialog:(ripple_dialog_messages.append(dialog.message),dialog.accept()))
        page.keyboard.press("Shift+Delete")
        expect(page.locator("#videoProjectStatus")).to_contain_text("Ripple Delete wykonany")
        assert ripple_dialog_messages and "Ripple Delete" in ripple_dialog_messages[0]
        assert operation_requests[-1]["operation"]=={"op":"ripple_delete","clip_id":"ui-second"}
        page.keyboard.press("Control+z")
        expect(page.locator('[data-clip-id="ui-second"]')).to_be_visible()
        page.locator('[data-clip-id="ui-second"]').click()
        cancel_revision=page.request.get(BASE+f"/api/video/projects/{video_project['id']}").json()["revision"]
        cancel_request_count=len(operation_requests)
        page.once("dialog",lambda dialog:dialog.dismiss())
        page.keyboard.press("Shift+Delete")
        assert len(operation_requests)==cancel_request_count
        assert page.request.get(BASE+f"/api/video/projects/{video_project['id']}").json()["revision"]==cancel_revision
        page.keyboard.press("Escape")
        assert page.locator("#videoClipSelectionTitle").count()==0
        ruler=page.locator(".video-timeline-ruler")
        ruler.focus()
        page.keyboard.press("Home")
        keyboard_request_count=len(operation_requests)
        page.keyboard.press("s")
        expect(page.locator("#videoProjectStatus")).to_contain_text("do pod")
        page.keyboard.press("Delete")
        page.keyboard.press("Shift+Delete")
        assert len(operation_requests)==keyboard_request_count
        page.locator('[data-clip-id="ui-first"]').click()
        ruler=page.locator(".video-timeline-ruler")
        ruler.click(position={"x":21,"y":10})
        probe_frame=int(ruler.get_attribute("aria-valuenow"))
        page.evaluate("""() => { const dialog=document.createElement('div'); dialog.id='video-hotkey-dialog'; dialog.setAttribute('role','dialog'); dialog.setAttribute('aria-modal','true'); dialog.style.cssText='position:fixed;inset:10px;z-index:99999;background:white'; document.body.append(dialog); }""")
        keyboard_request_count=len(operation_requests)
        page.keyboard.press("s")
        page.keyboard.press("ArrowRight")
        assert len(operation_requests)==keyboard_request_count
        assert ruler.get_attribute("aria-valuenow")==str(probe_frame)
        page.locator("#video-hotkey-dialog").evaluate("el=>el.remove()")
        page.keyboard.press("Alt+s")
        assert len(operation_requests)==keyboard_request_count
        for tag in ("input","textarea","select","[contenteditable]"):
            page.evaluate("""tag => { const el=tag==='[contenteditable]'?document.createElement('div'):document.createElement(tag); el.id='video-hotkey-input'; if(tag==='[contenteditable]') el.setAttribute('contenteditable','true'); if(tag==='select'){ const option=document.createElement('option');option.value='x';option.textContent='x';el.append(option); } el.style.cssText='position:fixed;left:0;top:0;z-index:99999'; document.body.append(el);el.focus(); }""",tag)
            page.keyboard.press("s")
            page.keyboard.press("Delete")
            page.keyboard.press("ArrowRight")
            page.keyboard.press("Control+z")
            assert len(operation_requests)==keyboard_request_count
            page.locator("#video-hotkey-input").evaluate("el=>el.remove()")
        page.locator("#videoProjectId").fill("999999")
        page.locator("#videoProjectOpenForm button[type='submit']").click()
        expect(page.locator("#videoProjectStatus")).to_contain_text("Nie ")
        keyboard_request_count=len(operation_requests)
        page.keyboard.press("s")
        page.keyboard.press("Delete")
        page.keyboard.press("Shift+Delete")
        page.keyboard.press("Control+z")
        assert len(operation_requests)==keyboard_request_count
        page.locator("#videoProjectId").fill(str(video_project["id"]))
        page.locator("#videoProjectOpenForm button[type='submit']").click()
        expect(page.locator("#videoProjectStatus")).to_contain_text("załadowany")
        page.locator("[data-view='command']").first.click()
        keyboard_request_count=len(operation_requests)
        page.keyboard.press("s")
        page.keyboard.press("Delete")
        page.keyboard.press("Shift+Delete")
        page.keyboard.press("Control+z")
        assert len(operation_requests)==keyboard_request_count
        page.evaluate("switchView('video')")
        expect(page.locator("#videoProjectStatus")).to_contain_text("załadowany")
        insert_document={"schema_version":1,"canvas":{"width":1080,"height":1920,"fps_num":30000,"fps_den":1001},
            "tracks":[{"id":"insert-video","type":"VIDEO","clips":[
                {"id":"insert-a","asset_id":video_fixture["asset_id"],"start_frame":0,"duration_frames":30,"source_in_us":0,"source_out_us":1001000},
                {"id":"insert-b","asset_id":video_fixture["asset_id"],"start_frame":60,"duration_frames":30,"source_in_us":1001000,"source_out_us":2002000},
                {"id":"insert-c","asset_id":video_fixture["asset_id"],"start_frame":120,"duration_frames":30,"source_in_us":2002000,"source_out_us":3003000},
                {"id":"insert-long","asset_id":video_fixture["asset_id"],"start_frame":200,"duration_frames":120,"source_in_us":0,"source_out_us":4004000},
            ]},{"id":"insert-audio","type":"AUDIO"},{"id":"insert-captions","type":"CAPTION"}]}
        insert_response=page.request.post(BASE+"/api/video/projects",data={"profile_id":video_fixture["profile_id"],
            "content_item_id":video_fixture["content_item_id"],"title":"Video insert smoke","document":insert_document})
        assert insert_response.ok,insert_response.text()
        insert_project=insert_response.json()
        page.locator("#videoProjectId").fill(str(insert_project["id"]))
        page.locator("#videoProjectOpenForm button[type='submit']").click()
        expect(page.locator("#videoProjectStatus")).to_contain_text("Projekt")
        def drag_video_clip_to_start(clip_id, desired_start, grab_fraction=0.5):
            clip=page.locator(f'[data-clip-id="{clip_id}"]')
            bounds=clip.bounding_box()
            start=int(clip.get_attribute("data-frame-start"))
            duration=int(clip.get_attribute("data-frame-end"))-start
            pixel_per_frame=bounds["width"]/duration
            grab_x=bounds["x"]+bounds["width"]*grab_fraction
            page.mouse.move(grab_x,bounds["y"]+15)
            page.mouse.down()
            drop_x=grab_x+(desired_start-start)*pixel_per_frame
            drop_y=bounds["y"]+15
            page.mouse.move(drop_x,drop_y)
            return drop_x,drop_y
        before_count=len(operation_requests)
        drop_x,drop_y=drag_video_clip_to_start("insert-a",45,0.15)
        expect(page.locator(".video-insert-guide")).to_be_visible()
        expect(page.locator(".video-insert-guide")).to_have_attribute("data-label","Wstaw przed klipem")
        assert "video-insert-target" in page.locator('[data-clip-id="insert-b"]').get_attribute("class").split()
        assert page.locator('[data-clip-id="insert-a"]').evaluate("el=>Number.parseFloat(getComputedStyle(el).opacity)")<0.7
        page.mouse.move(drop_x+(96-45)*(page.locator('[data-clip-id="insert-a"]').bounding_box()["width"]/30),drop_y)
        expect(page.locator(".video-insert-guide")).to_have_count(0)
        page.mouse.move(drop_x,drop_y)
        expect(page.locator(".video-insert-guide")).to_be_visible()
        page.screenshot(path="artifacts/video-studio-insert-preview-1440.png",full_page=True)
        page.mouse.up()
        expect(page.locator("#videoProjectStatus")).to_contain_text("Klip wstawiony")
        assert len(operation_requests)==before_count+1
        assert operation_requests[-1]["operation"]=={"op":"insert_clip","clip_id":"insert-a","target_clip_id":"insert-b","position":"before"}
        inserted=page.request.get(BASE+f"/api/video/projects/{insert_project['id']}").json()
        assert {clip["id"]:clip["start_frame"] for clip in inserted["document"]["tracks"][0]["clips"]}=={"insert-a":30,"insert-b":60,"insert-c":120,"insert-long":200}
        page.locator("#videoUndo").click()
        expect(page.locator("#videoProjectStatus")).to_contain_text("Zmiana")
        before_count=len(operation_requests)
        drag_video_clip_to_start("insert-a",45,0.85)
        expect(page.locator(".video-insert-guide")).to_be_visible()
        page.mouse.up()
        expect(page.locator("#videoProjectStatus")).to_contain_text("Klip wstawiony")
        assert operation_requests[-1]["operation"]=={"op":"insert_clip","clip_id":"insert-a","target_clip_id":"insert-b","position":"before"}
        assert len(operation_requests)==before_count+1
        page.locator("#videoUndo").click()
        expect(page.locator("#videoProjectStatus")).to_contain_text("Zmiana")
        page.locator("#videoRedo").click()
        expect(page.locator("#videoProjectStatus")).to_contain_text("Zmiana ponowiona")
        drag_video_clip_to_start("insert-a",135)
        expect(page.locator(".video-insert-guide")).to_be_visible()
        page.mouse.up()
        expect(page.locator("#videoProjectStatus")).to_contain_text("Klip wstawiony")
        assert operation_requests[-1]["operation"]=={"op":"insert_clip","clip_id":"insert-a","target_clip_id":"insert-c","position":"after"},operation_requests[-1]
        page.locator("#videoUndo").click()
        expect(page.locator("#videoProjectStatus")).to_contain_text("Zmiana")
        before_count=len(operation_requests)
        drag_video_clip_to_start("insert-a",135,0.15)
        expect(page.locator(".video-insert-guide")).to_be_visible()
        page.mouse.up()
        expect(page.locator("#videoProjectStatus")).to_contain_text("Klip wstawiony")
        after_left_grab=operation_requests[-1]["operation"]
        assert after_left_grab=={"op":"insert_clip","clip_id":"insert-a","target_clip_id":"insert-c","position":"after"}
        assert len(operation_requests)==before_count+1
        page.locator("#videoUndo").click()
        expect(page.locator("#videoProjectStatus")).to_contain_text("Zmiana")
        before_count=len(operation_requests)
        drag_video_clip_to_start("insert-a",135,0.85)
        expect(page.locator(".video-insert-guide")).to_be_visible()
        page.mouse.up()
        expect(page.locator("#videoProjectStatus")).to_contain_text("Klip wstawiony")
        assert operation_requests[-1]["operation"]==after_left_grab
        assert len(operation_requests)==before_count+1
        page.locator("#videoUndo").click()
        expect(page.locator("#videoProjectStatus")).to_contain_text("Zmiana")
        scroll=page.locator(".video-timeline-scroll")
        page.evaluate("() => { const el=document.querySelector('.video-timeline-scroll'); el.scrollLeft=Math.min(20,el.scrollWidth-el.clientWidth); }")
        assert scroll.evaluate("el=>el.scrollLeft>0")
        drag_video_clip_to_start("insert-b",105,0.25)
        expect(page.locator(".video-insert-guide")).to_be_visible()
        page.mouse.up()
        expect(page.locator("#videoProjectStatus")).to_contain_text("Klip wstawiony")
        assert operation_requests[-1]["operation"]=={"op":"insert_clip","clip_id":"insert-b","target_clip_id":"insert-c","position":"before"}
        page.locator("#videoUndo").click()
        expect(page.locator("#videoProjectStatus")).to_contain_text("Zmiana")
        page.evaluate("() => { document.querySelector('.video-timeline-scroll').scrollLeft=0; }")
        before_count=len(operation_requests)
        revision_before_ambiguous=page.request.get(BASE+f"/api/video/projects/{insert_project['id']}").json()["revision"]
        drag_video_clip_to_start("insert-long",40)
        expect(page.locator(".video-insert-ambiguity-guide")).to_be_visible()
        page.mouse.up()
        expect(page.locator("#videoProjectStatus")).to_contain_text("Nie ")
        assert len(operation_requests)==before_count
        assert page.request.get(BASE+f"/api/video/projects/{insert_project['id']}").json()["revision"]==revision_before_ambiguous
        before_count=len(operation_requests)
        drag_video_clip_to_start("insert-a",45)
        expect(page.locator(".video-insert-guide")).to_be_visible()
        page.keyboard.press("Escape")
        assert page.locator(".video-insert-guide").count()==0
        assert "video-insert-target" not in page.locator('[data-clip-id="insert-b"]').get_attribute("class").split()
        page.mouse.up()
        assert len(operation_requests)==before_count
        drag_video_clip_to_start("insert-a",340)
        page.mouse.up()
        expect(page.locator("#videoProjectStatus")).to_contain_text("Pozycja klipu zmieniona")
        assert operation_requests[-1]["operation"]=={"op":"move_clip","clip_id":"insert-a","start_frame":340}
        page.locator("#videoUndo").click()
        expect(page.locator("#videoProjectStatus")).to_contain_text("Zmiana")
        blocked_document=page.request.get(BASE+f"/api/video/projects/{insert_project['id']}").json()["document"]
        blocked_document["tracks"][1]["clips"]=[{"id":"insert-audio-item","asset_id":video_fixture["asset_id"],
            "start_frame":0,"duration_frames":30,"source_in_us":0,"source_out_us":1001000}]
        blocked_document["tracks"][2]["captions"]=[{"id":"insert-caption-item","start_frame":0,"end_frame":30,"text":"Sync"}]
        current_insert=page.request.get(BASE+f"/api/video/projects/{insert_project['id']}").json()
        updated_insert=page.request.put(BASE+f"/api/video/projects/{insert_project['id']}",data={"revision":current_insert["revision"],
            "title":current_insert["title"],"document":blocked_document})
        assert updated_insert.ok,updated_insert.text()
        page.locator("#videoProjectId").fill(str(insert_project["id"]))
        page.locator("#videoProjectOpenForm button[type='submit']").click()
        revision_before_blocked_insert=page.request.get(BASE+f"/api/video/projects/{insert_project['id']}").json()["revision"]
        drag_video_clip_to_start("insert-a",45)
        page.mouse.up()
        expect(page.locator("#videoProjectStatus")).to_contain_text("Wstawianie zablokowane")
        assert page.request.get(BASE+f"/api/video/projects/{insert_project['id']}").json()["revision"]==revision_before_blocked_insert
        page.locator("#videoProjectId").fill(str(video_project["id"]))
        page.locator("#videoProjectOpenForm button[type='submit']").click()
        expect(page.locator("#videoProjectStatus")).to_contain_text("Projekt")
        if os.getenv("VIDEO_STUDIO_ONLY") == "1":
            mobile=browser.new_page(viewport={"width":390,"height":844})
            mobile.add_init_script("localStorage.setItem('contentos.ui.developer','1')")
            mobile_errors=[]
            mobile.on("console",lambda msg: mobile_errors.append(msg.text) if msg.type=="error" else None)
            mobile.on('pageerror',lambda error:mobile_errors.append(str(error)))
            mobile.goto(BASE,wait_until="networkidle")
            mobile.locator("#mobileMoreBtn").click()
            mobile.locator("#mobileMorePanel [data-mobile-view='video']").click()
            mobile.locator("#videoProjectDeveloper > summary").click()
            mobile.locator("#videoProjectId").fill(str(video_project["id"]))
            mobile.locator("#videoProjectOpenForm button[type='submit']").click()
            expect(mobile.locator("#videoProjectStatus")).to_contain_text("załadowany")
            expect(mobile.locator(".video-project-heading h3")).to_have_text("Concurrent clip edit")
            mobile.locator('[data-clip-id="ui-first"]').focus()
            mobile.keyboard.press("Enter")
            expect(mobile.locator('[data-clip-id="ui-first"]')).to_have_attribute("aria-pressed","true")
            expect(mobile.locator("#videoClipSelectionTitle")).to_be_visible()
            expect(mobile.locator("#videoDeleteClip")).to_be_visible()
            assert mobile.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            assert mobile.locator(".video-timeline-scroll").evaluate("el=>el.scrollWidth>el.clientWidth")
            mobile.locator("#videoProjectDeveloper > summary").click()
            mobile.screenshot(path="artifacts/video-studio-390.png",full_page=True)
            unexpected_console=[error for error in console_errors if not any(status in error for status in ("409 (","404 (","422 ("))]
            assert not unexpected_console,unexpected_console
            assert not mobile_errors,mobile_errors
            browser.close()
            sys.exit(0)
        page.locator("[data-view='command']").first.click()
        page.screenshot(path="artifacts/settings-1440.png",full_page=True)
        page.locator(".app-nav-more > summary").click()
        expect(page.locator(".app-nav-developer [data-view='campaigns']")).to_be_visible()
        page.locator("[data-view='command']").first.click()
        page.locator("#commandView").wait_for(state="visible")
        expect(page.locator("#ccAdvisorInput")).to_be_visible()
        expect(page.locator("#ccOpenProduction")).to_be_visible()
        assert page.locator("#commandView .cc-workspace, #commandView .cc-continuations").count() == 0
        assert page.locator("#contentView #ccRuns").count() == 1
        assert "Black Friday" not in page.locator("#commandView").inner_text()
        page.locator("[data-cc-example='posts']").click()
        assert "pięciu postów" in page.locator("#ccAdvisorInput").input_value()
        assert page.locator("#ccBrief").input_value() == ""
        page.locator("#ccOpenProduction").click()
        expect(page.locator("#contentView")).to_be_visible()
        expect(page.locator("#ccProductionIntake")).to_have_attribute("open", "")
        expect(page.locator("#ccBrief")).to_be_visible()
        page.locator("[data-view='command']").first.click()
        expect(page.locator("#ccAdvisorInput")).to_be_visible()
        page.screenshot(path="artifacts/ui-desktop-showcase.png",full_page=True)
        for view, selector, text_value in (
            ("campaigns", "#campaignsView", "Kampania jako centrum pracy"),
            ("creative", "#creativeView", "Commercial Creative Studio"),
            ("video", "#videoView", "Video Studio"),
        ):
            page.locator(f"[data-view='{view}']").first.click()
            page.locator(selector).wait_for(state="visible")
            assert text_value in page.locator(selector).inner_text()
        page.locator("[data-view='brand']").first.click()
        page.locator("#brandView").wait_for(state="visible")
        expect(page.locator("#profileEditorTitle")).to_have_text("Tożsamość marki")
        expect(page.locator("#profileEditorProfileName")).not_to_have_text("—")
        expect(page.locator("#brandVoiceTitle")).to_have_text("Jak mówimy")
        expect(page.locator("#brandPillarsTitle")).to_have_text("O czym mówimy")
        expect(page.locator("#brandAudienceTitle")).to_have_text("Do kogo mówimy")
        assert page.locator("#brandView .stats").count()==0
        page.locator("#profileEditorVisualDirection").fill("Warm editorial photography, tactile materials, restrained styling.")
        page.locator("#profileEditorPillars").fill("Edukacja\nKulisy\nHistorie klientów")
        page.locator("#profileEditorAudience").fill("Osoby szukające praktycznej wiedzy i premium jakości.")
        ref=page.locator("#brandReferenceAssets [data-brand-reference]").first
        if ref.count(): ref.click()
        page.locator("#profileEditorSave").click()
        expect(page.locator("#profileEditorStatus")).to_contain_text("zapisany")
        brand_saved=page.request.get(BASE+"/api/profiles/preview_demo/brand-kit").json()
        assert brand_saved["content_pillars"]==["Edukacja","Kulisy","Historie klientów"]
        assert brand_saved["visual_direction"].startswith("Warm editorial")
        page.screenshot(path="artifacts/brand-1440.png",full_page=True)
        page.locator("[data-view='dashboard']").first.click()
        page.locator("#dashboardView").wait_for(state="visible")
        page.locator("[data-view='library']").first.click()
        page.locator("#libraryView").wait_for(state="visible")
        lib_box=page.locator("#libraryView").bounding_box()
        assert lib_box and lib_box["width"]>900, lib_box
        expect(page.locator("#assetGrid")).to_have_class(re.compile(r"\bgrid-view\b"))
        assert_rendered_image(page, "#assetGrid img")
        assert page.locator("#assetGrid .library-media-card").count() <= 60
        # Library owns selection positioning; legacy left/bottom CSS must not leak.
        expect(page.locator("#assetGrid .ui-library-load-in")).to_have_count(0)
        select_control=page.locator("#assetGrid .library-media-card .media-select").first
        # Check the canonical selection control after entry animation completes.
        # Both rectangles must be sampled in one layout frame.
        library_card=page.locator("#assetGrid .library-media-card").first
        library_card.evaluate("el => Promise.all(el.getAnimations().map(a => a.finished.catch(() => {})))")
        expect(select_control).to_have_css("position", "absolute")
        offsets=select_control.evaluate("""el => {
            const control=el.getBoundingClientRect();
            const card=el.closest('.library-media-card').getBoundingClientRect();
            return {right:card.right-control.right,top:control.top-card.top};
        }""")
        assert abs(offsets["right"]-8)<4 and abs(offsets["top"]-8)<4, offsets

        # A single UI owner updates local controls and requests one canonical paginated result.
        with page.expect_response(lambda r: "/api/library/" in r.url and "search=pasta" in r.url and r.status==200):
            page.locator("#librarySearchInput").fill("pasta")
        expect(page.locator("#assetGrid .library-media-card").first).to_contain_text("pasta")
        with page.expect_response(lambda r: "/api/library/" in r.url and "search=" in r.url and "search=pasta" not in r.url and r.status==200):
            page.locator("#librarySearchInput").fill("")
        expect(page.locator("#assetGrid .library-media-card")).to_have_count(2)

        page.locator("#libraryListView").click()
        expect(page.locator("#assetGrid")).to_have_class(re.compile(r"\bdense-view\b"))
        assert_rendered_image(page, "#assetGrid img")
        page.screenshot(path="artifacts/library-1440.png",full_page=True)
        page.locator("#libraryGridView").click()
        assert page.locator("#libraryGenerateBtn").is_visible()
        page.locator("#assetGrid .library-media-open").first.click()
        expect(page.locator('#libraryVisualEvaluation')).to_contain_text('GENERAL_PHOTO v1')
        expect(page.locator('#libraryVisualEvaluation')).to_contain_text('aktualna')
        expect(page.locator('#libraryVisualEvaluation')).to_contain_text('NOT_VALIDATED')
        page.locator('#libraryVisualEvaluation details').first.locator('summary').click()
        expect(page.locator('#libraryVisualEvaluation')).to_contain_text('Obserwacja nie jest automatycznie wadą.')
        page.screenshot(path='artifacts/visual-intelligence-1440.png',full_page=True)
        # One canonical detail-close function must also dismiss the focus-mode overlay.
        page.locator("#assetGrid .library-media-open").first.evaluate("element=>{element.click();element.click()}")
        expect(page.locator("#libraryDetailPane")).to_have_class(re.compile(r"\blibrary-focus-mode\b"))
        assert page.locator(".library-focus-backdrop").count() == 1
        page.evaluate("closeAssetDetail()")
        expect(page.locator("#libraryDetailPane")).not_to_have_class(re.compile(r"\blibrary-focus-mode\b"))
        assert page.locator(".library-focus-backdrop").count() == 0
        assert not page.evaluate("document.body.classList.contains('library-focus-open')")
        # Restore the selected asset before validating the post creation entrypoint.
        page.locator("#assetGrid .library-media-open").first.click()
        page.locator("#assetCreatePostBtn").wait_for(state="visible")
        page.once("dialog", lambda dialog: dialog.accept())
        page.locator("#assetCreatePostBtn").click()
        page.locator("#postComposerDialog").wait_for(state="visible")
        assert page.locator("#postComposerAsset").input_value() != ""
        assert page.locator("#postComposerCaption").input_value() == ""
        page.locator("#postComposerClose").click()
        page.locator("#libraryGenerateBtn").click()
        page.locator("#libraryGenerationMount .quick-image-card").wait_for(state="visible")
        backlog_asset=page.request.get(BASE+"/api/assets?profile_id=preview_demo").json()[0]["id"]
        backlog_created=page.request.post(BASE+"/api/posts",data={
            "profile_id":"preview_demo","title":"Calendar backlog smoke","caption":"Approved and waiting for a slot",
            "format":"photo","platforms":["facebook"],"asset_ids":[backlog_asset],
        })
        assert backlog_created.ok,backlog_created.text()
        backlog_post_id=backlog_created.json()["id"]
        backlog_approved=page.request.patch(BASE+f"/api/posts/{backlog_post_id}/status",data={"status":"APPROVED"})
        assert backlog_approved.ok,backlog_approved.text()
        assert backlog_approved.json()["publish_at"] is None
        page.evaluate("refresh()")
        page.locator("[data-view='calendar']").first.click()
        page.locator("#calendarView").wait_for(state="visible")
        expect(page.locator("#calendarView")).to_contain_text("Warm studio notes", timeout=10000)
        expect(page.locator("#calendarGrid")).to_have_class(re.compile(r"\bmode-7\b"))
        expect(page.locator("#calendarBacklogTitle")).to_have_text("Backlog")
        backlog_card=page.locator(f'[data-backlog-post-id="{backlog_post_id}"]')
        expect(backlog_card).to_be_visible()
        expect(backlog_card).to_contain_text("Calendar backlog smoke")
        backlog_card.click()
        expect(page.locator("#calendarModal")).to_have_class(re.compile(r"\bopen\b"))
        assert page.locator("#calendarPostDate").input_value()==""
        page.evaluate("closeCalendarDetail()")
        backlog_card.drag_to(page.locator("#calendarGrid [data-date]").first)
        expect(page.locator("#calendarModal")).to_have_class(re.compile(r"\bopen\b"))
        assert page.locator("#calendarPostDate").input_value()!=""
        assert page.request.get(BASE+f"/api/posts/{backlog_post_id}").json()["publish_at"] is None
        page.evaluate("closeCalendarDetail()")
        assert_rendered_image(page,"#calendarGrid .calendar-item img")
        # Migrated Calendar semantics must win over the old global rules.
        calendar_card=page.locator("#calendarGrid .calendar-item").first
        assert calendar_card.evaluate("el=>getComputedStyle(el).backgroundColor") == "rgb(247, 246, 252)"
        assert calendar_card.evaluate("el=>getComputedStyle(el).display") == "grid"

        assert page.locator("#terminarzTabs > .ui-segment-indicator, #calendarViewTabs > .ui-segment-indicator").count() == 0
        page.screenshot(path="artifacts/calendar-1440.png",full_page=True)
        # Inject only fixture API responses: a busy day must never hide plans behind inert text.
        fixture_day=(datetime.now().date()-timedelta(days=datetime.now().weekday())+timedelta(days=1))
        def add_busy_calendar_day(route):
            response=route.fetch()
            payload=response.json()
            if payload.get("month","")[:7]==fixture_day.strftime("%Y-%m"):
                payload["items"]=list(payload.get("items") or [])+[
                    {"kind":"slot","id":-1000-n,"post_id":None,
                     "at":fixture_day.isoformat()+"T12:00:00",
                     "theme":f"Planned fixture {n}","format":"photo",
                     "platform":"instagram","status":"PLANNED",
                     "objective":"","lane":"test"} for n in range(8)
                ]
            route.fulfill(response=response,json=payload)
        page.route("**/api/calendar/**",add_busy_calendar_day)
        page.locator('[data-calendar-mode="14"]').click()
        expect(page.locator("#calendarGrid")).to_have_class(re.compile(r"\bmode-14\b"))
        fortnight_overflow=page.locator("#calendarGrid .calendar-more-details").first
        expect(fortnight_overflow).to_be_visible()
        fortnight_overflow.locator("summary").click()
        assert page.locator("#postComposerDialog").is_hidden()
        expect(page.locator("#calendarGrid .calendar-item").filter(has_text="Planned fixture 7")).to_be_visible()
        page.locator('[data-calendar-mode="month"]').click()
        expect(page.locator("#calendarGrid")).to_have_class(re.compile(r"\bmode-month\b"))
        month_overflow=page.locator("#calendarGrid .calendar-more-details").first
        expect(month_overflow).to_be_visible()
        month_overflow.locator("summary").click()
        assert page.locator("#postComposerDialog").is_hidden()
        expect(page.locator("#calendarGrid .calendar-item").filter(has_text="Planned fixture 7")).to_be_visible()
        page.unroute("**/api/calendar/**",add_busy_calendar_day)
        page.locator('[data-calendar-mode="7"]').click()
        page.locator("#calendarGrid .calendar-add-slot").last.click()
        page.locator("#postComposerDialog").wait_for(state="visible")
        assert page.locator("#postComposerDate").input_value() != ""
        assert page.locator("#postComposerPublish").is_hidden()
        page.wait_for_load_state('networkidle')
        page.locator("#postComposerClose").click()
        expect(page.locator('#postComposerDialog')).to_be_hidden()
        page.locator("[data-view='analytics']").first.click()
        page.locator("#analyticsView").wait_for(state="visible")
        expect(page.locator("#analyticsContentHeading")).to_have_text("Najlepsze treści")
        expect(page.locator("#analyticsPlatformFilter")).to_be_visible()
        expect(page.locator("#analyticsContentRanking")).to_be_visible()
        expect(page.locator("#weeklyChart")).to_be_visible()
        page.screenshot(path="artifacts/analytics-1440.png",full_page=True)
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        expect(page.locator("#analyticsView")).to_contain_text("12")
        page.locator("[data-view='ads']").first.click()
        page.locator("#adsView").wait_for(state="visible")
        expect(page.locator("#adsView")).to_contain_text("TEST_CREATIVE")
        page.locator("[data-view='settings'][data-system-entry='connections']").click()
        page.locator("#settingsView").wait_for(state="visible")
        expect(page.locator("[data-system-target='connections']")).to_have_class("active")
        provider_grid=page.locator("#providerConnectionsGrid")
        provider_grid.wait_for(state="visible")
        expect(provider_grid).to_contain_text("Demo Instagram")
        assert "Połączone" in provider_grid.inner_text()
        provider_grid.locator(".integration-hub-open").first.click()
        expect(page.locator("#integrationDetail")).to_be_visible()
        expect(page.locator("#integrationsHub")).to_be_hidden()
        expect(page.locator("#integrationDetailTitle")).to_contain_text("Demo Instagram")
        assert "App Secret" not in page.locator("#integrationDetail").inner_text()
        page.screenshot(path="artifacts/integrations-detail-1440.png",full_page=True)
        page.locator("#integrationDetailBack").click()
        expect(page.locator("#integrationsHub")).to_be_visible()
        assert page.locator("#comfyEngineCard").count() == 0
        page.locator("#configureIntegrationsBtn").click()
        page.locator("#onboardingModal").wait_for(state="visible")
        onboarding_text=page.locator("#onboardingRoot").inner_text()
        assert "App ID" not in onboarding_text
        assert "App Secret" not in onboarding_text
        page.locator("#onboardingClose").click()
        assert not console_errors, console_errors
        page.screenshot(path="artifacts/ui-desktop.png",full_page=True)

        # Account-free presentation demo must render independently of fixture/API state.
        demo=browser.new_page(viewport={"width":1536,"height":960})
        demo_errors=[]
        demo.on("console",lambda msg: demo_errors.append(msg.text) if msg.type=="error" else None)
        demo.on('pageerror',lambda error:demo_errors.append(str(error)))
        demo.goto(BASE+"/demo",wait_until="networkidle")
        demo.locator("#commandView").wait_for(state="visible")
        assert "Command Center" in demo.locator("body").inner_text()
        assert "30 dni treści" in demo.locator("#campaignPrompt").input_value()
        demo.screenshot(path="artifacts/ui-demo-command.png",full_page=True)
        for view, selector, expected in (
            ("campaign","#campaignView","Plan 30 dni / Marka główna"),
            ("review","#reviewView","Jeśli Twoje treści wyglądają dobrze"),
            ("library","#libraryView","AI Culling"),
            ("analytics","#analyticsView","428 600"),
            ("video","#videoView","AI Edit"),
        ):
            demo.locator(f"[data-view='{view}']").click()
            demo.locator(selector).wait_for(state="visible")
            assert expected in demo.locator(selector).inner_text()
        assert not demo_errors, demo_errors

        # Mobile regression checks include the same actual image, not just layout dimensions.
        mobile=browser.new_page(viewport={"width":390,"height":844})
        mobile.add_init_script("localStorage.setItem('contentos.ui.developer','1')")
        mobile_errors=[]
        mobile.on("console",lambda msg: mobile_errors.append(msg.text) if msg.type=="error" else None)
        mobile.on('pageerror',lambda error:mobile_errors.append(str(error)))
        mobile.goto(BASE,wait_until="networkidle")
        assert mobile.locator(".app-sidebar").evaluate("el => getComputedStyle(el).display")=="none"
        assert mobile.locator(".app-mobile-nav").evaluate("el => getComputedStyle(el).display")!="none"
        assert mobile.locator(".app-mobile-nav [data-view='dashboard']").is_visible()
        mobile.locator(".app-mobile-nav [data-view='dashboard']").click()
        mobile.locator("#dashboardView").wait_for(state="visible")
        profile_bounds=mobile.locator("#profileSelect").bounding_box()
        create_bounds=mobile.locator("#createPostBtn").bounding_box()
        assert profile_bounds and profile_bounds["width"]>=120, profile_bounds
        assert create_bounds and create_bounds["width"]>=120, create_bounds
        assert mobile.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        mobile_review_image=mobile.locator("#activeReviewCard img").first
        assert mobile_review_image.count() == 1
        assert mobile_review_image.evaluate("el => el.complete && el.naturalWidth > 0 && el.naturalHeight > 0")
        mobile.screenshot(path="artifacts/ui-mobile-review.png",full_page=True)
        mobile.locator("#mobileMoreBtn").click()
        mobile.locator("#mobileMorePanel [data-mobile-view='video']").click()
        mobile.locator("#videoView").wait_for(state="visible")
        mobile.locator("#videoProjectDeveloper > summary").click()
        mobile.locator("#videoProjectId").fill(str(video_project["id"]))
        mobile.locator("#videoProjectOpenForm button[type='submit']").click()
        expect(mobile.locator("#videoProjectStatus")).to_contain_text("załadowany")
        expect(mobile.locator(".video-project-heading h3")).to_have_text("Concurrent Video Studio edit")
        assert mobile.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        assert mobile.locator(".video-timeline-scroll").evaluate("el=>el.scrollWidth>el.clientWidth")
        mobile.screenshot(path="artifacts/video-studio-390.png",full_page=True)
        mobile.locator(".app-mobile-nav [data-view='calendar']").click()
        mobile.locator("#calendarView").wait_for(state="visible")
        expect(mobile.locator("#calendarGrid")).to_have_class(re.compile(r"\bmode-7\b"))
        expect(mobile.locator("#calendarBacklog")).to_be_visible()
        expect(mobile.locator(f'[data-backlog-post-id="{backlog_post_id}"]')).to_be_visible()
        assert mobile.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        assert mobile.locator("#terminarzTabs > .ui-segment-indicator, #calendarViewTabs > .ui-segment-indicator").count() == 0
        mobile.screenshot(path="artifacts/calendar-390.png",full_page=True)
        mobile.locator(".app-mobile-nav [data-view='command']").click()
        mobile.locator("#commandView").wait_for(state="visible")
        expect(mobile.locator("#ccAdvisorInput")).to_be_visible()
        expect(mobile.locator("#ccOpenProduction")).to_be_visible()
        assert mobile.locator("#commandView .cc-workspace, #commandView .cc-continuations").count() == 0
        assert mobile.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        mobile.screenshot(path="artifacts/command-center-390.png",full_page=True)
        mobile.locator("#mobileMoreBtn").click()
        mobile.locator("#mobileMorePanel [data-mobile-view='analytics']").click()
        mobile.locator("#analyticsView").wait_for(state="visible")
        expect(mobile.locator("#analyticsContentHeading")).to_have_text("Najlepsze treści")
        expect(mobile.locator("#analyticsPlatformFilter")).to_be_visible()
        expect(mobile.locator("#analyticsContentRanking")).to_be_visible()
        expect(mobile.locator("#weeklyChart")).to_be_visible()
        mobile.screenshot(path="artifacts/analytics-390.png",full_page=True)
        assert mobile.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        expect(mobile.locator("#analyticsView")).to_contain_text("12")
        mobile.locator(".app-mobile-nav [data-view='library']").click()
        mobile.locator("#libraryView").wait_for(state="visible")
        assert_rendered_image(mobile,"#assetGrid img")
        mobile.locator("#libraryListView").click()
        expect(mobile.locator("#assetGrid")).to_have_class(re.compile(r"\bdense-view\b"))
        assert mobile.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        mobile.screenshot(path="artifacts/library-390.png",full_page=True)
        mobile.locator("#libraryGridView").click()
        main_mobile=mobile.locator(".app-main").bounding_box()
        assert main_mobile and main_mobile["width"]>=350, main_mobile
        assert mobile.locator(".app-mobile-nav [data-view='settings']").count()==0
        mobile.locator("#mobileMoreBtn").click()
        expect(mobile.locator("#mobileMorePanel [data-mobile-view='brand']")).to_be_visible()
        expect(mobile.locator("#mobileMorePanel [data-system-entry='connections']")).to_be_visible()
        mobile.locator("#mobileMorePanel [data-mobile-view='brand']").click()
        mobile.locator("#brandView").wait_for(state="visible")
        expect(mobile.locator("#profileEditorTitle")).to_have_text("Tożsamość marki")
        expect(mobile.locator("#profileEditorSaveBottom")).to_be_visible()
        assert mobile.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        mobile.screenshot(path="artifacts/brand-390.png",full_page=True)
        mobile.locator("#mobileMoreBtn").click()
        mobile.locator("#mobileMorePanel [data-system-entry='connections']").click()
        mobile.locator("#settingsView").wait_for(state="visible")
        expect(mobile.locator("[data-system-target='connections']")).to_have_class("active")
        mobile_provider_grid=mobile.locator("#providerConnectionsGrid")
        mobile_provider_grid.wait_for(state="visible")
        expect(mobile_provider_grid).to_contain_text("Demo Instagram")
        assert "Połączone" in mobile_provider_grid.inner_text()
        mobile_provider_grid.locator(".integration-hub-open").first.click()
        expect(mobile.locator("#integrationDetail")).to_be_visible()
        expect(mobile.locator("#integrationsHub")).to_be_hidden()
        assert mobile.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        mobile.screenshot(path="artifacts/integrations-detail-390.png",full_page=True)
        mobile.locator("#integrationDetailBack").click()
        expect(mobile.locator("#integrationsHub")).to_be_visible()
        assert mobile.locator("#comfyEngineCard").count() == 0
        mobile.locator("#mobileMoreBtn").click()
        mobile.locator("#mobileMorePanel [data-system-entry='overview']").click()
        expect(mobile.locator("#settingsAppearance")).to_be_visible()
        mobile.locator('[data-settings-category-select="advanced"]').click()
        expect(mobile.locator("#settingsAdvanced")).to_be_visible()
        mobile.locator("#settingsAdvanced [data-operator-dev-toggle]").check()
        assert mobile.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        mobile.screenshot(path="artifacts/settings-390.png",full_page=True)
        assert "developer-mode" in (mobile.locator("body").get_attribute("class") or "").split()
        mobile.locator("#mobileMoreBtn").click()
        expect(mobile.locator("#mobileMorePanel .app-mobile-more-dev [data-mobile-view='campaigns']")).to_be_visible()
        mobile.locator("#mobileMorePanel [data-mobile-close]").click()
        assert not mobile_errors, mobile_errors
        mobile.locator(".app-mobile-nav [data-view='dashboard']").click()
        mobile.locator("#dashboardView").wait_for(state="visible")
        mobile.screenshot(path="artifacts/ui-mobile.png",full_page=True)

        # Slice D: real feed, inline editing, carousel and durable manual decisions.
        for index,operator in enumerate((page,mobile)):
            operator.evaluate("switchView('dashboard')")
            images=[a['id'] for a in operator.request.get(BASE+'/api/assets?profile_id=preview_demo').json() if a['media_type']=='image'][:2]
            assert len(images)==2
            created=operator.request.post(BASE+'/api/posts',data={
                'profile_id':'preview_demo','title':'Review feed smoke','caption':'Before edit',
                'format':'carousel','platforms':['instagram'],'asset_ids':images,
                'publish_at':(datetime.now()+timedelta(days=4+index)).isoformat(),
            })
            assert created.ok,created.text()
            review_post_id=created.json()['id']
            operator.evaluate("refresh()")
            operator.evaluate("id => { reviewPosition=reviewItems.findIndex(g => g.manual_post_id===id);renderCurrentReview(); }",review_post_id)
            expect(operator.locator('#activeReviewCard')).to_have_count(1)
            expect(operator.locator('.review-queue-panel')).to_be_visible()
            expect(operator.locator('.review-queue-item')).to_have_count(2)
            expect(operator.locator('.review-queue-item.active')).to_have_count(1)
            expect(operator.locator('#activeReviewCard .review-card-media')).to_be_visible()
            expect(operator.locator('#activeReviewCard .review-action.edit')).to_contain_text('Edytuj copy')
            assert operator.locator('#dashboardView .review-shortcuts').count()==0
            expect(operator.locator('#activeReviewCard .review-copy-assist')).to_be_visible()
            expect(operator.locator('#activeReviewCard')).to_contain_text('Utworzono ręcznie')
            operator.locator('#activeReviewCard .review-media-nav.next').click()
            expect(operator.locator('#activeReviewCard .review-counter')).to_have_text('2 / 2')
            operator.locator('#activeReviewCard .review-action.edit').click()
            expect(operator.locator('#reviewCopyEditor')).to_be_focused()
            operator.locator('#reviewCopyEditor').fill('Accepted edited caption')
            operator.locator('#activeReviewCard .review-action.save').click()
            expect(operator.locator('#activeReviewCard .review-copy')).to_have_text('Accepted edited caption')
            operator.screenshot(path=f"artifacts/review-feed-{operator.viewport_size['width']}.png",full_page=True)
            operator.locator('#activeReviewCard .review-action.approve').click()
            operator.wait_for_function("!reviewBusy")
            saved=operator.request.get(BASE+f'/api/posts/{review_post_id}').json()
            assert saved['caption']=='Accepted edited caption' and saved['review_state']=='APPROVED'
            assert saved['publish_at']
            assert operator.request.post(BASE+f'/api/review/posts/{review_post_id}/approve').json()['post_id']==review_post_id
            assert not any(g.get('manual_post_id')==review_post_id for g in operator.request.get(BASE+'/api/review/preview_demo/feed').json()['items'])
            rejected=operator.request.post(BASE+'/api/posts',data={'profile_id':'preview_demo','title':'Reject feed smoke','caption':'Reject me','format':'text','platforms':['facebook']}).json()['id']
            operator.evaluate("refresh()")
            operator.evaluate("id => { reviewPosition=reviewItems.findIndex(g => g.manual_post_id===id);renderCurrentReview(); }",rejected)
            operator.locator('#activeReviewCard .review-action.decline').click()
            operator.wait_for_function("!reviewBusy")
            assert operator.request.get(BASE+f'/api/posts/{rejected}').json()['status']=='REJECTED'
            operator.reload(wait_until='networkidle')
            assert not any(g.get('manual_post_id') in (review_post_id,rejected) for g in operator.request.get(BASE+'/api/review/preview_demo/feed').json()['items'])

        # Slice E: production waits are persisted; no fake Post/Review before final QA.
        for operator in (page,mobile):
            operator.evaluate("switchView('dashboard')")
            operator.locator('#openProductionBoard').click()
            expect(operator.locator('#contentView')).to_be_visible()
            operator.locator('#productionBrief').fill('Warm studio ceramic vase — prepare the shoot with close-up and wide shots.')
            operator.locator('#productionType').select_option('SCRIPT')
            operator.locator('#productionCreate').click()
            expect(operator.locator('#productionMessage')).to_contain_text('Zapisano szkic')
            rows=operator.request.get(BASE+'/api/production/artifacts?profile_id=preview_demo').json()
            source=next(a for a in rows if a['status']=='DRAFT' and a['artifact_type']=='SCRIPT')
            draft=operator.locator(f'[data-artifact-id="{source["id"]}"]')
            draft.locator('summary').click()
            edited='Record the ceramic vase in warm light, with a close-up of the glaze.'
            draft.locator('[data-production-text]').fill(edited)
            operator.evaluate('loadProduction()')
            expect(draft.locator('[data-production-text]')).to_have_value(edited)
            draft.locator('[data-production-action="save"]').click()
            operator.wait_for_function('!productionBusy')
            assert operator.request.get(BASE+f'/api/production/artifacts/{source["id"]}').json()['payload']['text']==edited
            def production_transition(artifact_id,status):
                card=operator.locator(f'[data-artifact-id="{artifact_id}"]')
                if not card.locator('details').evaluate('el=>el.open'):card.locator('summary').click()
                card.locator('[data-production-status]').select_option(status)
                card.locator('[data-production-action="transition"]').click()
                operator.wait_for_function('!productionBusy')
                saved=operator.request.get(BASE+f'/api/production/artifacts/{artifact_id}').json()
                assert saved['status']==status,saved
            for status in ('READY_FOR_APPROVAL','APPROVED','TO_PRODUCE'):
                production_transition(source['id'],status)
            card=operator.locator(f'[data-artifact-id="{source["id"]}"]')
            card.locator('summary').click()
            card.locator('[data-production-action="derive"]').click()
            operator.wait_for_function('!productionBusy')
            rows=operator.request.get(BASE+'/api/production/artifacts?profile_id=preview_demo').json()
            final=next(a for a in rows if a.get('parent_id')==source['id'])
            assert final['artifact_type']=='FINAL_MEDIA'
            for status in ('READY_FOR_APPROVAL','APPROVED','TO_PRODUCE'):
                production_transition(final['id'],status)
            card=operator.locator(f'[data-artifact-id="{final["id"]}"]')
            card.locator('summary').click()
            asset_id=operator.request.get(BASE+'/api/assets?profile_id=preview_demo').json()[0]['id']
            card.locator('[data-production-asset]').select_option(str(asset_id))
            card.locator('[data-production-action="attach"]').click()
            operator.wait_for_function('!productionBusy')
            for status in ('MEDIA_RECEIVED','READY_FOR_REVIEW'):
                production_transition(final['id'],status)
            operator.screenshot(path=f"artifacts/production-board-{operator.viewport_size['width']}.png",full_page=True)
            card=operator.locator(f'[data-artifact-id="{final["id"]}"]')
            card.locator('summary').click()
            card.locator('[data-production-action="review"]').click()
            operator.wait_for_function('!productionBusy')
            final_state=operator.request.get(BASE+f'/api/production/artifacts/{final["id"]}').json()
            assert final_state['slot_id'] and final_state['status'] in ('QA_PENDING','BLOCKED','REVIEW')
            assert final_state['post_id'] is None
            assert operator.request.post(BASE+f'/api/production/artifacts/{final["id"]}/review',data={}).json()['slot_id']==final_state['slot_id']
            operator.reload(wait_until='networkidle')
            operator.evaluate("switchView('content')")
            expect(operator.locator(f'[data-artifact-id="{source["id"]}"]')).to_contain_text('SCRIPT')
            assert operator.evaluate('document.documentElement.scrollWidth <= window.innerWidth')

        # E2: real Character Library UI, references/defaults and durable artifact selection.
        for operator in (page,mobile):
            operator.evaluate("switchView('dashboard')")
            operator.locator('#openProductionBoard').click()
            expect(operator.locator('#contentView')).to_be_visible()
            operator.locator('#openCharacterLibrary').click()
            expect(operator.locator('#characterLibrary')).to_be_visible()
            operator.locator('#characterNew').click()
            form=operator.locator('#characterEditor')
            width=operator.viewport_size['width']
            name=f'Kasia AI smoke {width}'
            form.locator('[name="display_name"]').fill(name)
            form.locator('[name="slug"]').fill(f'kasia-{width}-{int(time.time()*1000)}')
            form.locator('details.character-rights > summary').click()
            form.locator('[name="commercial_use"]').select_option('ALLOWED')
            form.locator('[name="personality_guidance"]').fill('Calm, practical cooking demonstrations.')
            form.locator('[name="appearance_guidance"]').fill('Consistent warm studio wardrobe.')
            form.locator('details.developer-only > summary').click()
            form.locator('[name="imageConfig"]').fill('{"adapter_id":"configured-adapter","version":"v1","base_model":"future-compatible-model"}')
            form.locator('#characterSave').click()
            operator.wait_for_function('!characterBusy')
            expect(operator.locator('#characterMessage')).to_contain_text('Zapisano postać')
            iid=operator.evaluate('characterEditing.id')
            asset=operator.request.get(BASE+'/api/assets?profile_id=preview_demo').json()[0]['id']
            operator.locator('#characterAsset').select_option(str(asset))
            operator.locator('#characterReferenceRole').select_option('FACE')
            operator.locator('[data-character-action="attach"]').click()
            operator.wait_for_function('!characterBusy')
            detail=operator.request.get(BASE+f'/api/identities/{iid}').json()
            assert detail['references'][0]['asset_id']==asset
            assert detail['readiness']['image']=='CONFIGURED' and detail['readiness']['validation']=='NOT_VALIDATED'
            card=operator.locator(f'[data-character-id="{iid}"]')
            assert_rendered_image(operator,f'[data-character-id="{iid}"] img')
            card.locator('[data-character-action="default"]').click()
            operator.wait_for_function('!characterBusy')
            expect(operator.locator('#characterDefaultLabel')).to_contain_text(name)
            card.locator('[data-character-action="imageReadiness"]').click()
            operator.wait_for_function('!characterBusy')
            expect(card.locator('[data-character-image-readiness]')).to_contain_text('BLOCKED')
            operator.locator('#characterLibrary').screenshot(path=f'artifacts/character-library-{width}.png')
            operator.locator('#openCharacterLibrary').click()
            operator.locator('#productionIdentity').select_option('PROFILE_DEFAULT')
            operator.locator('#productionBrief').fill('Record a ceramic vase demonstration using the chosen character.')
            operator.locator('#productionCreate').click()
            operator.wait_for_function('!productionBusy')
            rows=operator.request.get(BASE+'/api/production/artifacts?profile_id=preview_demo').json()
            created=next(a for a in rows if a['identity_profile_id']==iid)
            assert created['identity']['display_name']==name
            revision=created['identity_revision']
            expect(operator.locator(f'[data-artifact-id="{created["id"]}"]')).to_contain_text(name)
            # E3 exposes the still action, but cloud previews never fake a local GPU/configuration.
            operator.locator('#productionType').select_option('PHOTO_BRIEF')
            operator.locator('#productionBrief').fill('food — photograph a seasonal dish with the selected identity.')
            operator.locator('#productionCreate').click()
            operator.wait_for_function('!productionBusy')
            photos=operator.request.get(BASE+'/api/production/artifacts?profile_id=preview_demo').json()
            photo=next(a for a in photos if a['artifact_type']=='PHOTO_BRIEF' and a['identity_profile_id']==iid)
            for status in ('READY_FOR_APPROVAL','APPROVED','TO_PRODUCE'):
                production_transition(photo['id'],status)
            photo_card=operator.locator(f'[data-artifact-id="{photo["id"]}"]')
            photo_card.locator('summary').click()
            expect(photo_card.locator('[data-production-action="generateStill"]')).to_be_visible()
            operator.evaluate('loadProduction()')
            assert photo_card.locator('details').evaluate('el=>el.open')
            unsupported=operator.request.post(BASE+f'/api/production/artifacts/{photo["id"]}/generate-still',data={})
            assert unsupported.status==409
            assert not operator.request.get(BASE+f'/api/production/artifacts/{photo["id"]}').json()['still_attempts']
            operator.screenshot(path=f'artifacts/identity-still-action-{width}.png',full_page=True)
            # Disable remains editable/auditable, but cannot be selected for new production.
            operator.locator('#openCharacterLibrary').click()
            operator.locator(f'[data-character-id="{iid}"] [data-character-action="edit"]').click()
            form.locator('[name="active"]').uncheck()
            form.locator('#characterSave').click()
            operator.wait_for_function('!characterBusy')
            expect(operator.locator(f'[data-character-id="{iid}"]')).to_contain_text('Wyłączona')
            historical=operator.request.get(BASE+f'/api/production/artifacts/{created["id"]}').json()
            assert historical['identity_revision']==revision and historical['identity']['active'] is False
            blocked=operator.request.post(BASE+'/api/production/artifacts',data={'profile_id':'preview_demo','artifact_key':f'blocked-{iid}','artifact_type':'SCRIPT','title':'Blocked new work','production_spec':{'identity_profile_id':iid}})
            assert blocked.status==409
            operator.locator('[data-character-action="clearDefault"]').click()
            operator.wait_for_function('!characterBusy')
            operator.locator('#openCharacterLibrary').click()
            operator.reload(wait_until='networkidle')
            operator.evaluate("switchView('content')")
            expect(operator.locator(f'[data-artifact-id="{created["id"]}"]')).to_contain_text(name)
            assert operator.evaluate('document.documentElement.scrollWidth <= window.innerWidth')

        # Daily workflow uses the real local API but never a provider write.
        for operator in (page, mobile):
            operator.evaluate("switchView('dashboard')")
            created=operator.request.post(BASE+"/api/posts",data={
                "profile_id":"preview_demo","title":"Daily workflow smoke","caption":"Pasta",
                "format":"text","platforms":["facebook"],
            })
            assert created.ok, created.text()
            post_id=created.json()["id"]
            operator.evaluate("refresh()")
            operator.wait_for_function("id => window.contentOS?.state?.posts?.some(p => p.id === id)", arg=post_id)
            operator.evaluate("id => openDailyPost(id)", post_id)
            expect(operator.locator("#dailyPostCopy")).to_be_visible()
            operator.locator("#dailyPostCopy").fill("Updated pasta recipe")
            operator.locator('[data-calendar-action="save"]').click()
            operator.wait_for_function("!document.getElementById('calendarModal').classList.contains('open')")
            assert operator.request.get(BASE+f"/api/posts/{post_id}").json()["caption"] == "Updated pasta recipe"
            operator.evaluate(f"openDailyPost({post_id})")
            operator.locator("#calendarPostDate").fill((datetime.now()+timedelta(days=2)).strftime("%Y-%m-%dT%H:%M"))
            operator.locator('[data-calendar-action="reschedule"]').click()
            operator.wait_for_function("!document.getElementById('calendarModal').classList.contains('open')")
            saved=operator.request.get(BASE+f"/api/posts/{post_id}").json()
            assert saved["distributions"][0]["state"] == "LOCAL_PLANNED"
            assert saved["review_state"] == "IN_REVIEW"
            operator.evaluate(f"openDailyPost({post_id})")
            expect(operator.locator("#dailyPostCopy")).to_be_visible()
            width=operator.viewport_size["width"]
            operator.screenshot(path=f"artifacts/daily-{width}-post.png",full_page=True)
            operator.locator('[data-calendar-action="duplicate"]').click()
            operator.wait_for_function("!document.getElementById('calendarModal').classList.contains('open')")
            operator.evaluate(f"openDailyPost({post_id})")
            operator.locator('[data-calendar-action="archive"]').click()
            operator.wait_for_function("!document.getElementById('calendarModal').classList.contains('open')")
            assert operator.request.get(BASE+f"/api/posts/{post_id}").json()["review_state"] == "ARCHIVED"
            operator.evaluate("switchView('library')")
            operator.evaluate('(id)=>openAssetDetail(id)',visual_asset_id)
            expect(operator.locator('#libraryVisualEvaluation')).to_contain_text('GENERAL_PHOTO v1')
            operator.locator('#libraryVisualEvaluation details').first.locator('summary').click()
            expect(operator.locator('#libraryVisualEvaluation')).to_contain_text('LIKELY_INTENTIONAL')
            # The production handoff above linked a new brief: old context is now historical.
            expect(operator.locator('#libraryVisualEvaluation')).to_contain_text('historyczna')
            operator.locator('#libraryEvaluateBtn').click()
            expect(operator.locator('#libraryVisualStatus')).to_contain_text('w kolejce')
            receipt=operator.request.get(BASE+f'/api/assets/{visual_asset_id}/visual-evaluation').json()
            assert receipt['index_status']=='PENDING' and not receipt['evaluation']['current']
            operator.locator('#libraryVisualEvaluation').scroll_into_view_if_needed()
            operator.screenshot(path=f'artifacts/visual-intelligence-{width}.png',full_page=True)
            operator.evaluate('closeAssetDetail()')
            operator.locator("#libraryGenerateBtn").click()
            expect(operator.locator("#quickImagePrompt")).to_be_visible()
            assert operator.locator("#quickImageModel").count() == 0
            operator.locator("#quickImagePrompt").fill("Carbonara, warm light, no text")
            operator.screenshot(path=f"artifacts/daily-{width}-brief.png",full_page=True)
            operator.evaluate("applyTheme('sage-berry')")
            assert operator.locator("html").get_attribute("data-theme") == "sage-berry"
            assert operator.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        assert not console_errors, console_errors
        assert not mobile_errors, mobile_errors

        from command_center_smoke import exercise
        exercise(browser,BASE,env)
        browser.close()
finally:
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()
