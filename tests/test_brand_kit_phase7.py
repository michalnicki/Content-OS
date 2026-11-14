from fastapi.testclient import TestClient

from app.main import app


def test_brand_kit_phase7_strategy_fields_round_trip():
    with TestClient(app) as client:
        profiles=client.get("/api/profiles")
        assert profiles.status_code==200 and profiles.json()
        profile_id=profiles.json()[0]["id"]
        assets=client.get(f"/api/assets?profile_id={profile_id}")
        assert assets.status_code==200
        reference_ids=[row["id"] for row in assets.json()[:2]]
        current=client.get(f"/api/profiles/{profile_id}/brand-kit")
        assert current.status_code==200
        payload=current.json()
        payload.update({
            "visual_direction":"Editorial, warm light, tactile materials.",
            "content_pillars":["Education","Behind the scenes","Customer stories"],
            "target_audience":"People who value practical expertise and premium craft.",
            "reference_asset_ids":reference_ids,
            "source":"manual",
        })
        saved=client.put(f"/api/profiles/{profile_id}/brand-kit",json=payload)
        assert saved.status_code==200,saved.text
        body=saved.json()
        assert body["visual_direction"].startswith("Editorial")
        assert body["content_pillars"]==["Education","Behind the scenes","Customer stories"]
        assert body["target_audience"].startswith("People who value")
        assert body["reference_asset_ids"]==reference_ids
