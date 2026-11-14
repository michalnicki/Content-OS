from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.database import Base, SessionLocal, engine
from app.main import app
from app.models import AuditEvent, BrandKit, OAuthSession, Profile, ProfilePolicy, ProviderConnection, Workspace, WorkspaceMember


def cleanup(workspace_id: str) -> None:
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        profile_ids=list(db.scalars(select(Profile.id).where(Profile.workspace_id==workspace_id)))
        if profile_ids:
            db.query(OAuthSession).filter(OAuthSession.profile_id.in_(profile_ids)).delete(synchronize_session=False)
            db.query(ProviderConnection).filter(ProviderConnection.profile_id.in_(profile_ids)).delete(synchronize_session=False)
            db.query(BrandKit).filter(BrandKit.profile_id.in_(profile_ids)).delete(synchronize_session=False)
            db.query(ProfilePolicy).filter(ProfilePolicy.profile_id.in_(profile_ids)).delete(synchronize_session=False)
            db.query(Profile).filter(Profile.id.in_(profile_ids)).delete(synchronize_session=False)
        db.query(AuditEvent).filter(AuditEvent.workspace_id==workspace_id).delete(synchronize_session=False)
        db.query(WorkspaceMember).filter(WorkspaceMember.workspace_id==workspace_id).delete(synchronize_session=False)
        db.query(Workspace).filter(Workspace.id==workspace_id).delete(synchronize_session=False)
        db.commit()


def authorize(client: TestClient, headers: dict[str,str], url: str) -> dict:
    redirect=client.get(url,headers=headers,follow_redirects=False)
    assert redirect.status_code==303,redirect.text
    # External OAuth redirects do not preserve Content OS workspace headers.
    callback=client.get(redirect.headers["location"])
    assert callback.status_code==200,callback.text
    return callback.json()


def test_brand_and_resource_picker_onboarding():
    workspace_id=""
    try:
        with TestClient(app) as client:
            ws=client.post("/api/onboarding/workspaces",json={"name":"Onboarding V2"}).json()
            workspace_id=ws["id"]
            headers={"X-Workspace-ID":workspace_id}

            profile=client.post("/api/onboarding/profiles",headers=headers,json={
                "name":"Food Benchmark","profile_type":"brand",
                "description":"Generated food content benchmark",
            })
            assert profile.status_code==201,profile.text
            profile_id=profile.json()["id"]

            suggestion=client.post("/api/brand-kit/suggest",headers=headers,json={
                "category":"Gastronomia","name":"Food Benchmark","description":"food",
            })
            assert suggestion.status_code==200,suggestion.text
            kit=suggestion.json()
            assert kit["heading_font"]
            assert kit["primary_color"].startswith("#")

            saved=client.put(f"/api/profiles/{profile_id}/brand-kit",headers=headers,json={
                **{k:v for k,v in kit.items() if k!="profile_id"},
                "source":"suggested",
            })
            assert saved.status_code==200,saved.text
            assert saved.json()["category"]=="Gastronomia"

            started=client.post("/api/provider-connections/connect",headers=headers,json={
                "profile_id":profile_id,
                "provider":"facebook",
                "capabilities":["analytics","publish"],
            })
            assert started.status_code==200,started.text
            connected=authorize(client,headers,started.json()["authorization_url"])
            assert connected["status"]=="connected"

            resources=client.get(
                f"/api/provider-connections/{connected['id']}/resources",headers=headers
            )
            assert resources.status_code==200,resources.text
            rows=resources.json()
            assert len(rows)>=2
            assert all(x["resource_type"]=="facebook_page" for x in rows)

            chosen=rows[0]
            selected=client.post(
                f"/api/provider-connections/{connected['id']}/resource",
                headers=headers,
                json={"resource_id":chosen["id"],"resource_type":chosen["resource_type"]},
            )
            assert selected.status_code==200,selected.text
            data=selected.json()
            assert data["external_account_id"]==chosen["id"]
            assert data["external_account_label"]==chosen["label"]
            assert data["metadata"]["selected_resource_id"]==chosen["id"]
    finally:
        if workspace_id:
            cleanup(workspace_id)
