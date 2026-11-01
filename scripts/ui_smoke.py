#!/usr/bin/env python3
from __future__ import annotations
import os
import subprocess
import sys
import time
import urllib.request

from playwright.sync_api import sync_playwright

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

def advance_onboarding(page):
    page.locator("[data-onboarding-next]").click()

def open_onboarding_to_connections(page):
    page.locator("#configureIntegrationsBtn").click()
    page.locator("#onboardingModal").wait_for(state="visible")
    assert "App ID" not in page.locator("#onboardingRoot").inner_text()
    assert "App Secret" not in page.locator("#onboardingRoot").inner_text()
    advance_onboarding(page)  # workspace
    page.locator("#onboardingTitle").get_by_text("Profil", exact=True).wait_for(state="visible")
    advance_onboarding(page)  # existing preview profile
    page.locator("#onboardingTitle").get_by_text("Zakres", exact=True).wait_for(state="visible")
    page.locator(".onboarding-capability input[value='ads_read']").check()
    page.locator(".onboarding-capability input[value='ads_write']").check()
    advance_onboarding(page)  # business capabilities -> connections
    page.locator("#onboardingTitle").get_by_text("Konta", exact=True).wait_for(state="visible")
    page.locator(".onboarding-connection").filter(has_text="Instagram").first.wait_for(state="visible")

def connect_or_verify(page, provider):
    button=page.locator(f"[data-connect-provider='{provider}']")
    if button.count() and button.is_enabled():
        button.click()
    label=provider.title() if provider != "ads" else "Ads"
    card=page.locator(".onboarding-connection").filter(has_text=label).first
    # The card remains a stable, business-labelled surface after a successful callback.
    card.wait_for(state="visible")
    card.get_by_text("Połączone", exact=True).wait_for(state="visible")
    assert "Połączone" in card.inner_text()

env=os.environ.copy()
env.update({
    "PYTHONPATH":".",
    "DATABASE_URL":"sqlite:///./codex_ui_smoke.db",
    "CONTENT_OS_AUTONOMY_ENABLED":"false",
    "CONTENT_OS_AUTOPUBLISH_ENABLED":"false",
    "CONTENT_OS_BACKGROUND_INDEX_ENABLED":"false",
    "CONTENT_OS_MASTER_ARCHIVE_ENABLED":"false",
    "CONTENT_OS_DEMO_FIXTURES_ENABLED":"true",
    "CONTENT_OS_FAKE_PROVIDER_ENABLED":"true",
    "CONTENT_OS_FAKE_USER_ID":"preview_user",
    "CONTENT_OS_FAKE_WORKSPACE_ID":"preview_workspace",
})
# Keep the browser scenario deterministic even if a prior interrupted smoke
# left a preview-only connection in CONNECTING state.
subprocess.run(
    [sys.executable,"scripts/reseed_preview.py"], env=env, check=True,
    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
)
proc=subprocess.Popen(
    [sys.executable,"-m","uvicorn","app.main:app","--host","127.0.0.1","--port",str(PORT)],
    env=env,
    stdout=subprocess.DEVNULL,
    stderr=subprocess.DEVNULL,
)
try:
    wait_for_server()
    with sync_playwright() as p:
        browser=p.chromium.launch()

        # Desktop regression checks, including a loaded repository-safe fixture image.
        page=browser.new_page(viewport={"width":1440,"height":1000})
        console_errors=[]
        page.on("console",lambda msg: console_errors.append(msg.text) if msg.type=="error" else None)
        page.goto(BASE,wait_until="networkidle")
        page.locator(".sidebar").wait_for(state="visible")
        assert page.locator(".mobile-nav").evaluate("el => getComputedStyle(el).display")=="none"
        main_box=page.locator(".shell > main").bounding_box()
        sidebar_box=page.locator(".sidebar").bounding_box()
        assert main_box and sidebar_box
        assert main_box["width"]>900, main_box
        assert main_box["x"]>=sidebar_box["width"]-2, (main_box,sidebar_box)
        assert page.locator("[data-view='dashboard']").first.is_visible()
        assert page.locator("[data-theme-choice='soft-ember']").count()>=1
        assert page.locator("#profileSelect").input_value() == "preview_demo"
        assert_rendered_image(page, "#activeReviewCard img")
        page.screenshot(path="artifacts/ui-desktop-review.png",full_page=True)
        page.locator("[data-view='library']").first.click()
        page.locator("#libraryView").wait_for(state="visible")
        lib_box=page.locator("#libraryView").bounding_box()
        assert lib_box and lib_box["width"]>900, lib_box
        assert_rendered_image(page, "#assetGrid img")
        page.locator("[data-view='calendar']").first.click()
        page.locator("#calendarView").wait_for(state="visible")
        assert "Warm studio notes" in page.locator("#calendarView").inner_text()
        page.locator("[data-view='analytics']").first.click()
        page.locator("#analyticsView").wait_for(state="visible")
        assert "12" in page.locator("#analyticsView").inner_text()
        page.locator("[data-view='ads']").first.click()
        page.locator("#adsView").wait_for(state="visible")
        assert "TEST_CREATIVE" in page.locator("#adsView").inner_text()
        page.locator("[data-view='settings']").first.click()
        page.locator("#settingsView").wait_for(state="visible")
        page.locator("[data-system-target='connections']").click()
        provider_grid=page.locator("#providerConnectionsGrid")
        provider_grid.wait_for(state="visible")
        assert "Demo Instagram" in provider_grid.inner_text()
        assert "Połączone" in provider_grid.inner_text()
        open_onboarding_to_connections(page)
        for provider in ("instagram", "facebook", "ads"):
            connect_or_verify(page, provider)
        assert "Instagram" in page.locator("#onboardingRoot").inner_text()
        assert "Facebook" in page.locator("#onboardingRoot").inner_text()
        assert "Ads" in page.locator("#onboardingRoot").inner_text()
        advance_onboarding(page)
        page.locator("#onboardingRoot").get_by_text("GOTOWOŚĆ", exact=True).wait_for(state="visible")
        assert "GOTOWOŚĆ" in page.locator("#onboardingRoot").inner_text()
        assert page.locator("#onboardingRoot").locator("text=Połączone").count() >= 3
        page.screenshot(path="artifacts/ui-desktop-onboarding.png",full_page=True)
        advance_onboarding(page)
        assert page.locator("#onboardingModal").is_hidden()
        assert page.locator("#dashboardView").is_visible()
        page.locator("[data-view='settings']").first.click()
        page.locator("[data-system-target='connections']").click()
        page.locator("#configureIntegrationsBtn").click()
        page.locator("#onboardingModal").wait_for(state="visible")
        page.locator("#onboardingClose").click()
        assert not console_errors, console_errors
        page.screenshot(path="artifacts/ui-desktop.png",full_page=True)

        # Mobile regression checks include the same actual image, not just layout dimensions.
        mobile=browser.new_page(viewport={"width":390,"height":844})
        mobile_errors=[]
        mobile.on("console",lambda msg: mobile_errors.append(msg.text) if msg.type=="error" else None)
        mobile.goto(BASE,wait_until="networkidle")
        assert mobile.locator(".sidebar").evaluate("el => getComputedStyle(el).display")=="none"
        assert mobile.locator(".mobile-nav").evaluate("el => getComputedStyle(el).display")!="none"
        assert mobile.locator(".mobile-nav [data-view='dashboard']").is_visible()
        assert_rendered_image(mobile, "#activeReviewCard img")
        mobile.screenshot(path="artifacts/ui-mobile-review.png",full_page=True)
        mobile.locator(".mobile-nav [data-view='analytics']").click()
        mobile.locator("#analyticsView").wait_for(state="visible")
        main_mobile=mobile.locator(".shell > main").bounding_box()
        assert main_mobile and main_mobile["width"]>=350, main_mobile
        mobile.locator(".mobile-nav [data-view='settings']").click()
        mobile.locator("#settingsView").wait_for(state="visible")
        mobile.locator("[data-system-target='connections']").click()
        mobile_provider_grid=mobile.locator("#providerConnectionsGrid")
        mobile_provider_grid.wait_for(state="visible")
        assert "Demo Instagram" in mobile_provider_grid.inner_text()
        assert "Połączone" in mobile_provider_grid.inner_text()
        open_onboarding_to_connections(mobile)
        for provider in ("instagram", "facebook", "ads"):
            connect_or_verify(mobile, provider)
        advance_onboarding(mobile)
        mobile.locator("#onboardingRoot").get_by_text("GOTOWOŚĆ", exact=True).wait_for(state="visible")
        assert "GOTOWOŚĆ" in mobile.locator("#onboardingRoot").inner_text()
        mobile.screenshot(path="artifacts/ui-mobile-onboarding.png",full_page=True)
        advance_onboarding(mobile)
        assert mobile.locator("#onboardingModal").is_hidden()
        assert not mobile_errors, mobile_errors
        mobile.screenshot(path="artifacts/ui-mobile.png",full_page=True)

        browser.close()
finally:
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()
