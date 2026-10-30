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
