from fastapi.testclient import TestClient
from app.main import app

def test_health():
    with TestClient(app) as client:
        r = client.get('/api/health')
        assert r.status_code == 200
        assert r.json()['ok'] is True

def test_profiles():
    with TestClient(app) as client:
        r = client.get('/api/profiles')
        assert r.status_code == 200
        ids = {p['id'] for p in r.json()}
        assert {'michal','modelka','kulinarny','publicystyka'} <= ids

def test_integrations():
    with TestClient(app) as client:
        r = client.get('/api/integrations')
        assert r.status_code == 200
        keys = {x['key'] for x in r.json()}
        assert {'openai','google_drive','meta','tiktok','telegram','r2','comfyui'} <= keys


def test_calendar_and_selected_quality_routes_exist():
    with TestClient(app) as client:
        calendar = client.get('/api/calendar/michal')
        assert calendar.status_code == 200
        selected = client.post('/api/quality/profile/michal/selected?use_vision=false', json=[])
        assert selected.status_code == 400
        assert 'No assets selected' in selected.text


def test_modelka_policy_is_global_creator_ready():
    with TestClient(app) as client:
        r=client.get('/api/profiles/modelka/policy')
        assert r.status_code==200
        p=r.json()
        assert p['language']=='en'
        assert p['region']=='US'
        assert p['operator_timezone']=='Europe/Warsaw'
        assert p['audience_timezone']=='America/New_York'
        assert 'reel' in p['allowed_formats']

def test_creator_business_and_reference_endpoints():
    with TestClient(app) as client:
        ref=client.post('/api/references/modelka',json={
            'source_url':'https://example.com/reference',
            'reference_type':'pose',
            'description':'standing mirror pose in a gym',
            'tags':['gym','mirror','standing'],
            'license_usage':'reference-only'
        })
        assert ref.status_code==200
        found=client.get('/api/references/modelka?q=gym%20mirror')
        assert found.status_code==200
        assert any(x['reference_type']=='pose' for x in found.json())

        event=client.post('/api/business/modelka/events',json={
            'event_type':'LINK_CLICK','platform':'instagram',
            'content_tier':'SFW_ACQUISITION','quantity':3
        })
        assert event.status_code==200
        analytics=client.get('/api/analytics/modelka?days=90')
        assert analytics.status_code==200
        assert analytics.json()['business']['funnel']['LINK_CLICK']>=3


def test_frontend_product_shell_regressions():
    from pathlib import Path
    root=Path(__file__).resolve().parents[1]
    app_js=(root/"app"/"static"/"app.js").read_text(encoding="utf-8")
    styles=(root/"app"/"static"/"styles.css").read_text(encoding="utf-8")
    assert "$$$(" not in app_js
    assert "--accent:var(--accent)" not in styles.replace(" ","")
    import re
    assert re.search(r"(^|[}\s])main\{display:flex;align-items:center;gap:16px;border:1px solid #24302a", styles) is None
    assert ".system-overview-main{display:flex;align-items:center;gap:16px;border:1px solid var(--border-default);background:var(--surface-panel)" in styles
    assert ".system-overview-.system-overview-main" not in styles
    shell=(root/"app"/"static"/"app-shell.css").read_text(encoding="utf-8")
    dashboard=(root/"app"/"templates"/"dashboard.html").read_text(encoding="utf-8")
    assert 'class="app-shell"' in dashboard
    assert ".app-shell{" in shell and "grid-template-columns:15.5rem minmax(0,1fr)" in shell
    assert ".app-main{" in shell and ".app-mobile-nav" in shell
    assert ".shell{display:grid!important" not in styles
    # AppShell now exclusively owns the retired shell and navigation styles.
    assert ".shell{" not in styles and ".sidebar{" not in styles
    assert ".topbar{" not in styles and ".mobile-nav{" not in styles
    assert ".profile-switcher{" not in styles
    assert ".app-context-actions .view-actions.active{" in shell
    # Older calendar generations must no longer own the migrated calendar grid.
    calendar_css=(root/"app"/"static"/"calendar.css").read_text(encoding="utf-8")
    assert "/* Visual calendar */" not in styles
    assert "/* Calendar V1 media cards */" not in styles
    assert "/* Calendar hierarchy */" not in styles
    assert "/* Calendar drag & drop */" not in styles
    assert ".calendar-modal .calendar-detail-media{" in calendar_css
    assert "#calendarView .calendar-item[draggable=\"true\"]" in calendar_css

    visuals_js=(root/"app"/"static"/"visuals.js").read_text(encoding="utf-8")
    calendar_css=(root/"app"/"static"/"calendar.css").read_text(encoding="utf-8")
    assert visuals_js.count('<details class="calendar-more-details">') == 2
    assert "items.slice(2).map(x=>renderCalendarItem(x,false))" in visuals_js
    assert "items.slice(5).map(x=>renderCalendarItem(x,true))" in visuals_js
    assert "const seenCalendarItems=new Set()" in visuals_js
    assert "if(seenCalendarItems.has(key))return false" in visuals_js
    assert "#calendarView .calendar-more-details > summary" in calendar_css

    library_css=(root/"app"/"static"/"library.css").read_text(encoding="utf-8")
    interactions=(root/"app"/"static"/"ui-interactions.css").read_text(encoding="utf-8")
    assert ".library-v2-grid.list-view" not in styles
    assert ".library-hero{" not in styles
    assert ".library-tabs{" not in styles
    assert ".library-workspace{" not in styles
    assert ".media-card-visual{" not in styles

    assert ".library-media-card:hover{" not in styles
    assert ".library-media-card:hover{" not in interactions
    assert ".library-media-card .media-select{" not in interactions
    assert ".library-media-card .media-select{" in library_css

    operator_js=(root/"app"/"static"/"operator-ui.js").read_text(encoding="utf-8")
    assert "contentos:library-filters-changed" in app_js
    assert "contentos:library-filters-changed" in operator_js
    assert "$('#librarySearchInput')?.addEventListener('input'" not in operator_js



def test_critical_product_ui_layer_is_loaded_last():
    from pathlib import Path
    root=Path(__file__).resolve().parents[1]
    html=(root/"app"/"templates"/"dashboard.html").read_text(encoding="utf-8")
    app_js=(root/"app"/"static"/"app.js").read_text(encoding="utf-8")
    critical=(root/"app"/"static"/"product-ui.css").read_text(encoding="utf-8")
    import re
    assert re.search(r"(?<!\$)\$\('\[data-theme-choice\]'\)\.forEach", app_js) is None
    assert "document.querySelectorAll('[data-theme-choice]').forEach" in app_js
    assert 'product-ui.css?v=20261031-ads1' in html
    assert html.index('review.css?v=') < html.index('product-ui.css?v=')
    shell=(root/"app"/"static"/"app-shell.css").read_text(encoding="utf-8")
    assert ".app-shell{" in shell and ".app-mobile-nav" in shell
    assert ".shell>main>.view.active" not in critical
    assert ".mobile-nav{display:none!important}" not in critical
    assert ".ads-kpis" in critical and ".onboarding-resource-list" in critical


def test_ads_control_plane_endpoints():
    with TestClient(app) as client:
        policy=client.get('/api/ads/modelka/policy')
        assert policy.status_code==200
        body=policy.json()
        assert body['mode']=='RECOMMEND'
        assert body['external_writes_enabled'] is False
        assert body['ad_safe_required'] is True

        summary=client.get('/api/ads/modelka/summary?days=30')
        assert summary.status_code==200
        data=summary.json()
        assert 'metrics' in data
        assert 'pending_recommendations' in data
        assert data['external_connectors']['meta']=='not_connected'

        updated=client.patch('/api/ads/modelka/policy',json={
            'mode':'APPROVE',
            'max_daily_budget':60,
            'max_test_daily_budget':15,
            'max_daily_increase_pct':25,
            'allowed_platforms':['meta','tiktok'],
            'ad_safe_required':True,
            'external_writes_enabled':True
        })
        assert updated.status_code==200
        saved=updated.json()
        assert saved['mode']=='APPROVE'
        assert saved['external_writes_enabled'] is False
        assert saved['max_test_daily_budget']==15


def test_no_single_selector_collection_methods():
    from pathlib import Path
    import re
    root=Path(__file__).resolve().parents[1]
    app_js=(root/"app"/"static"/"app.js").read_text(encoding="utf-8")
    bad=re.findall(r"(?<!\$)\$\([^;\n]+\)\.(?:forEach|filter|map)",app_js)
    assert bad==[], bad


def test_trend_engine_endpoint_and_ui_binding():
    from pathlib import Path
    with TestClient(app) as client:
        response=client.get('/api/research/michal/trends?window_days=30&limit=12')
        assert response.status_code==200
        body=response.json()
        assert body['profile_id']=='michal'
        assert 'items' in body
        assert 'generated_at' in body

    root=Path(__file__).resolve().parents[1]
    app_js=(root/'app'/'static'/'app.js').read_text(encoding='utf-8')
    visuals=(root/'app'/'static'/'visuals.js').read_text(encoding='utf-8')
    html=(root/'app'/'templates'/'dashboard.html').read_text(encoding='utf-8')
    assert '/api/research/${state.profileId}/trends?window_days=30&limit=12' in app_js
    assert 'state.trends=trends' in app_js
    assert "const trends=(state.trends?.items||[]).slice(0,8)" in visuals
    assert 'Trendy teraz' in html
    assert 'Trend Radar AI' not in html
