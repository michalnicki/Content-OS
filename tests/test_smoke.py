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
