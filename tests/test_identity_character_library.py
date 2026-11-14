import json
from datetime import datetime

import pytest
from sqlalchemy import select

from app.models import (Asset, ContentSession, EditorialSlot, IdentityAvailability, IdentityProfile,
                        IdentityReference, IdentityRevision, Post, ProductionArtifact, Profile,
                        ProfileIdentityDefault, ReviewOption)
from app.services import content_runs, identities, production_artifacts as production, quality_orchestrator
from app.services.tenancy import TenantAccessDenied, TenantContext
from test_content_runs import setup, drain
from test_production_artifacts import model, final_artifact


def character(db,ctx,slug='kasia',**values):
    base=dict(slug=slug,display_name='Kasia AI',identity_type='FICTIONAL_AI',classification='SYNTHETIC',
              visual_authorization='NOT_REQUIRED',voice_authorization='NOT_REQUIRED',commercial_use='ALLOWED',initial_profile_id='p')
    base.update(values)
    return identities.create(db,ctx,identities.CreateIdentity(**base))


def edit(db,ctx,row,**changes):
    values={k:v for k,v in identities.definition(db,row).items() if k in identities.Definition.model_fields}
    values.update(changes)
    return identities.edit(db,ctx,row,identities.EditIdentity(revision=row.revision,**values))


def artifact(db,ctx,identity_id=None,**spec):
    return production.create(db,ctx,production.ArtifactCreate(profile_id='p',artifact_key=spec.pop('key','script'),artifact_type='SCRIPT',title='Recipe Reel',payload={'text':'Show ingredients and prepare dinner.'},production_spec=production.ProductionSpec(identity_profile_id=identity_id,**spec)))


def run_request(identity_id=None,key='reels',**spec):
    return content_runs.RunRequest(target_profile_ids=['p'],brief='Prepare 5 Reel scripts using Kasia',target_count=5,output_type='SCRIPT',request_key=key,production_spec=production.ProductionSpec(identity_profile_id=identity_id,**spec))


def test_fictional_and_authorized_real_identity_are_durable_and_not_provider_validated(setup):
    db,factory,ctx=setup
    synthetic=character(db,ctx)
    real=character(db,ctx,'owner',display_name='Owner',identity_type='OWNER',classification='REAL',visual_authorization='AUTHORIZED',voice_authorization='PENDING')
    assert identities.selectable(db,'w','p',real.id).id==real.id
    result=identities.serialize(db,synthetic)
    assert result['readiness']['validation']=='NOT_VALIDATED'
    assert result['readiness']['image']=='NOT_CONFIGURED'
    assert result['selection_blockers']==[]
    ids=synthetic.id,real.id
    assert character(db,ctx).id==synthetic.id
    db.close();db=factory()
    assert db.get(IdentityProfile,ids[1]).visual_authorization=='AUTHORIZED'
    assert db.get(IdentityAvailability,(ids[0],'p'))
    assert db.get(IdentityRevision,(ids[0],1))
    db.close()


@pytest.mark.parametrize('changes',[
    {'classification':'REAL','visual_authorization':'PENDING','voice_authorization':'PENDING'},
    {'visual_authorization':'REVOKED'}, {'voice_authorization':'REVOKED'}, {'active':False},
    {'commercial_use':'PROHIBITED'}, {'commercial_use':'PENDING'}])
def test_unavailable_or_unauthorized_identity_cannot_start_production(setup,changes):
    db,_,ctx=setup
    row=character(db,ctx,**changes)
    with pytest.raises(ValueError):artifact(db,ctx,row.id)
    with pytest.raises(ValueError):content_runs.create(db,ctx,run_request(row.id))
    with pytest.raises(ValueError):identities.set_default(db,ctx,'p',row.id)
    assert db.scalar(select(ProductionArtifact)) is None
    assert db.scalar(select(ContentSession)) is None


def test_real_identity_not_required_consent_is_rejected_without_inferring_from_type(setup):
    db,_,ctx=setup
    with pytest.raises(ValueError):character(db,ctx,classification='REAL')
    # OWNER is a label, not an authorization grant.
    row=character(db,ctx,identity_type='OWNER',classification='REAL',visual_authorization='PENDING',voice_authorization='PENDING')
    with pytest.raises(ValueError):artifact(db,ctx,row.id)


def test_reference_roles_idempotency_removal_history_and_foreign_asset(setup):
    db,_,ctx=setup
    row=character(db,ctx)
    request=identities.ReferenceRequest(revision=row.revision,role='MASTER_IDENTITY',priority=3)
    identities.attach(db,ctx,row,1,request)
    rev=row.revision
    identities.attach(db,ctx,row,1,request)
    assert row.revision==rev
    assert identities.serialize(db,row)['portrait_url']=='/api/assets/1/preview'
    original_tags=db.get(Asset,1).tags
    identities.attach(db,ctx,row,1,identities.ReferenceRequest(revision=rev,role='FACE'))
    assert len(identities.references(db,row))==2
    foreign=Asset(profile_id='other',path='foreign.png',filename='foreign.png',content_hash='foreign',media_type='image')
    db.add(foreign);db.commit()
    with pytest.raises(TenantAccessDenied):identities.attach(db,ctx,row,foreign.id,identities.ReferenceRequest(revision=row.revision))
    identities.detach(db,ctx,row,1,'MASTER_IDENTITY',identities.RevisionRequest(revision=row.revision))
    rev=row.revision
    identities.detach(db,ctx,row,1,'MASTER_IDENTITY',identities.RevisionRequest(revision=1))
    assert row.revision==rev and db.get(Asset,1).tags==original_tags
    assert db.get(IdentityRevision,(row.id,2)).definition_json


def test_profile_availability_explicit_default_isolation_and_overrides(setup):
    db,_,ctx=setup
    db.add(Profile(id='second',workspace_id='w',name='Second'));db.commit()
    one=character(db,ctx)
    two=character(db,ctx,'second-character',initial_profile_id=None)
    with pytest.raises(ValueError):artifact(db,ctx,two.id)
    req=identities.RevisionRequest(revision=two.revision)
    identities.allow_profile(db,ctx,two,'p',req)
    rev=two.revision
    identities.allow_profile(db,ctx,two,'p',req)
    assert two.revision==rev
    with pytest.raises(TenantAccessDenied):identities.allow_profile(db,ctx,two,'other',req)
    identities.set_default(db,ctx,'p',one.id)
    default=artifact(db,ctx,key='default')
    assert default.identity_profile_id==one.id
    assert json.loads(default.production_spec_json)['identity_mode']=='PROFILE_DEFAULT'
    explicit=artifact(db,ctx,two.id,key='explicit')
    assert explicit.identity_profile_id==two.id
    assert artifact(db,ctx,key='none',identity_mode='NONE').identity_profile_id is None
    assert identities.bind(db,'w','second',production.ProductionSpec().model_dump())['identity_profile_id'] is None
    with pytest.raises(ValueError):identities.selectable(db,'w','second',one.id)
    identities.allow_profile(db,ctx,one,'p',identities.RevisionRequest(revision=one.revision),False)
    assert db.get(ProfileIdentityDefault,'p') is None
    assert default.identity_profile_id==one.id  # Historical link survives removal.


def test_run_binding_replay_and_history_survive_default_and_identity_changes(setup,monkeypatch):
    db,factory,ctx=setup;model(monkeypatch)
    one=character(db,ctx)
    two=character(db,ctx,'other-character')
    identities.set_default(db,ctx,'p',one.id)
    request=run_request()
    run=content_runs.create(db,ctx,request)
    original_revision=one.revision
    edit(db,ctx,one,appearance_guidance='Updated wardrobe',generation_config={'image':{'adapter_id':'portrait-adapter','version':'v2'}})
    identities.set_default(db,ctx,'p',two.id)
    assert content_runs.create(db,ctx,request).id==run.id
    with pytest.raises(ValueError):content_runs.create(db,ctx,run_request(two.id))
    drain(db)
    rows=db.scalars(select(ProductionArtifact)).all()
    assert len(rows)==5
    assert all(row.identity_profile_id==one.id and row.identity_revision==original_revision for row in rows)
    assert all(json.loads(row.production_spec_json)['identity_snapshot']['appearance_guidance']=='' for row in rows)
    rid=run.id;ids=[row.id for row in rows]
    db.close();db=factory();content_runs.recover(db);drain(db)
    assert [row.id for row in db.scalars(select(ProductionArtifact)).all()]==ids
    assert content_runs.create(db,ctx,request).id==rid
    assert db.scalar(select(Post)) is None
    assert db.scalar(select(ReviewOption)) is None
    db.close()


def test_revocation_blocks_pending_run_and_new_work_but_preserves_historical_artifacts(setup,monkeypatch):
    db,_,ctx=setup;model(monkeypatch)
    identity=character(db,ctx)
    row=artifact(db,ctx,identity.id)
    request=run_request(identity.id)
    run=content_runs.create(db,ctx,request)
    edit(db,ctx,identity,visual_authorization='REVOKED')
    assert production.serialize(db,row)['identity']['selection_blockers']==['REVOKED','VISUAL_AUTHORIZATION_REQUIRED']
    assert content_runs.create(db,ctx,request).id==run.id
    assert production.create(db,ctx,production.ArtifactCreate(profile_id='p',artifact_key='script',artifact_type='SCRIPT',title='Replay')).id==row.id
    with pytest.raises(ValueError):production.transition(db,ctx,row,production.ArtifactTransition(status='READY_FOR_APPROVAL',revision=row.revision))
    drain(db)
    assert run.status=='ERROR'
    assert len(db.scalars(select(ProductionArtifact)).all())==1


def test_revision_conflicts_snapshots_and_asset_identity_provenance(setup):
    db,_,ctx=setup
    row=character(db,ctx)
    artifact_row=artifact(db,ctx,row.id)
    original=json.loads(artifact_row.production_spec_json)
    old=row.revision
    edit(db,ctx,row,generation_config={'image':{'adapter_id':'adapter-key','version':'v3','base_model':'base-v1','trigger_token':'character-token','workflow_key':'approved-still','strength':0.7},'voice':{'voice_reference':'voice-profile','provider_type':'future-provider','version':'v1','languages':['pl']}})
    assert row.revision==old+1
    stale=identities.EditIdentity(**{k:v for k,v in identities.definition(db,row).items() if k in identities.Definition.model_fields},revision=old)
    with pytest.raises(ValueError):identities.edit(db,ctx,row,stale.model_copy(update={'display_name':'Stale edit'}))
    assert artifact_row.identity_revision==old
    assert json.loads(artifact_row.production_spec_json)==original
    newest=artifact(db,ctx,row.id,key='newer')
    provenance=identities.asset_provenance(json.loads(newest.production_spec_json),'image')
    assert provenance['adapter']['version']=='v3' and provenance['identity_revision']==row.revision
    assert provenance['validation']=='NOT_VALIDATED'
    assert identities.serialize(db,row)['readiness']['image']=='CONFIGURED'
    assert identities.serialize(db,row)['readiness']['voice']=='CONFIGURED'
    # Unknown credential fields cannot become generation config.
    with pytest.raises(ValueError):identities.GenerationConfig.model_validate({'voice':{'voice_reference':'v','version':'1','provider_type':'p','api_key':'secret'}})


def test_legacy_refs_remain_unresolved_and_cannot_forge_canonical_snapshots(setup):
    db,_,ctx=setup
    identity=character(db,ctx)
    legacy={'id':'old-avatar','workspace_id':'w','version':4}
    row=artifact(db,ctx,key='legacy',identity_ref=legacy)
    assert row.identity_profile_id is None
    assert json.loads(row.production_spec_json)['identity_ref']==legacy
    forged=artifact(db,ctx,identity.id,key='forged',identity_revision=999,identity_snapshot={'display_name':'Forged','visual_authorization':'AUTHORIZED'})
    assert forged.identity_revision==identity.revision
    assert production.serialize(db,forged)['identity']['display_name']=='Kasia AI'
    with pytest.raises(ValueError):artifact(db,ctx,key='auto',identity_mode='AUTO')


def test_identity_qa_key_invalidates_reference_revision_source_and_renderer_inputs(setup):
    db,_,ctx=setup
    identity=character(db,ctx)
    row=artifact(db,ctx,identity.id)
    spec=json.loads(row.production_spec_json)
    session=ContentSession(profile_id='p',kind='content_run');db.add(session);db.flush()
    slot=EditorialSlot(profile_id='p',session_id=session.id,theme='food',media_query='food',format='photo',slot_key='qa',scheduled_for=datetime.utcnow(),creative_brief_json=json.dumps({'production_spec':spec}))
    db.add(slot);db.commit()
    asset=db.get(Asset,1)
    def key():return quality_orchestrator._receipt_key(slot,asset,'food',db)
    previous=key()
    identities.attach(db,ctx,identity,2,identities.ReferenceRequest(revision=identity.revision,role='FACE'))
    assert key()!=previous;previous=key()
    db.get(Asset,2).content_hash='changed-reference';db.commit()
    assert key()!=previous;previous=key()
    edit(db,ctx,identity,generation_config={'image':{'adapter_id':'new','version':'v2'}})
    assert key()!=previous;previous=key()
    spec['renderer_version']='changed-workflow'
    slot.creative_brief_json=json.dumps({'production_spec':spec});db.commit()
    assert key()!=previous;previous=key()
    asset.content_hash='changed-source';db.commit()
    assert key()!=previous


def test_workspace_api_isolation_for_identity_assets_profiles_defaults_and_selection(setup,monkeypatch):
    from fastapi.testclient import TestClient
    from app import main
    from app.models import User, Workspace, WorkspaceMember
    db,factory,ctx=setup
    model(monkeypatch)
    db.add_all([User(id='u',email='u@example.invalid',display_name='U'),User(id='v',email='v@example.invalid',display_name='V'),Workspace(id='w',name='W',slug='w'),Workspace(id='other',name='Other',slug='other')]);db.flush()
    db.add(WorkspaceMember(user_id='u',workspace_id='w',role='owner'));db.commit()
    foreign_context=TenantContext(user_id='v',workspace_id='other',role='owner')
    own=character(db,ctx)
    foreign=character(db,foreign_context,'foreign',initial_profile_id='other')
    foreign_asset=Asset(profile_id='other',path='foreign.png',filename='foreign.png',content_hash='foreign',media_type='image')
    db.add(foreign_asset);db.commit()
    monkeypatch.setenv('CONTENT_OS_PIPELINE_WORKER_ENABLED','false');monkeypatch.setenv('CONTENT_OS_META_RECONCILE_ENABLED','false')
    monkeypatch.setattr(main,'SessionLocal',factory);monkeypatch.setattr(main,'configured_fake_identity',lambda:('u','w'))
    def dependency():
        with factory() as session:yield session
    main.app.dependency_overrides[main.get_db]=dependency
    try:
        with TestClient(main.app,raise_server_exceptions=False) as client:
            assert [x['id'] for x in client.get('/api/identities').json()]==[own.id]
            assert client.get('/api/identities?profile_id=other').status_code==404
            assert client.get(f'/api/identities/{foreign.id}').status_code==404
            update={k:v for k,v in identities.definition(db,own).items() if k in identities.Definition.model_fields}
            update['revision']=own.revision
            assert client.patch(f'/api/identities/{foreign.id}',json=update).status_code==404
            assert client.post(f'/api/identities/{foreign.id}/references/1',json={'revision':1}).status_code==404
            assert client.post(f'/api/identities/{own.id}/references/{foreign_asset.id}',json={'revision':own.revision}).status_code==404
            assert client.put(f'/api/identities/{own.id}/profiles/other',json={'revision':own.revision}).status_code==404
            assert client.put('/api/profiles/p/default-identity',json={'identity_profile_id':foreign.id}).status_code==404
            payload=production.ArtifactCreate(profile_id='p',artifact_key='forbidden',artifact_type='SCRIPT',title='Do not create',production_spec=production.ProductionSpec(identity_profile_id=foreign.id)).model_dump(mode='json')
            assert client.post('/api/production/artifacts',json=payload).status_code==404
            assert client.post('/api/content-runs',json=run_request(foreign.id).model_dump(mode='json')).status_code==404
            assert client.post('/api/identities',json=identities.CreateIdentity(slug='wrong-profile',display_name='No',identity_type='OWNER',classification='REAL',initial_profile_id='other').model_dump(mode='json')).status_code==404
            # Full healthy HTTP lifecycle, default selection and replay.
            req=identities.CreateIdentity(slug='api-character',display_name='API Character',identity_type='FICTIONAL_AI',classification='SYNTHETIC',visual_authorization='NOT_REQUIRED',voice_authorization='NOT_REQUIRED',commercial_use='ALLOWED',initial_profile_id='p').model_dump(mode='json')
            created=client.post('/api/identities',json=req)
            assert created.status_code==200,created.text
            body=created.json();iid=body['id']
            assert client.post('/api/identities',json=req).json()['id']==iid
            reference={'revision':body['revision'],'role':'FACE','priority':0}
            attached=client.post(f'/api/identities/{iid}/references/1',json=reference).json()
            assert client.post(f'/api/identities/{iid}/references/1',json=reference).json()['revision']==attached['revision']
            assert client.get(f'/api/identities/{iid}').json()['history'][-1]['definition']['references'][0]['asset_id']==1
            assert client.put('/api/profiles/p/default-identity',json={'identity_profile_id':iid}).status_code==200
            payload['artifact_key']='healthy';payload['production_spec']={'identity_mode':'PROFILE_DEFAULT'}
            artifact_response=client.post('/api/production/artifacts',json=payload)
            assert artifact_response.status_code==200,artifact_response.text
            assert artifact_response.json()['identity']['display_name']=='API Character'
            request=run_request(iid,key='api-identity-run').model_dump(mode='json')
            run=client.post('/api/content-runs',json=request)
            assert run.status_code==200,run.text
            drain(db)
            result=client.get('/api/content-runs/'+str(run.json()['id'])).json()
            assert result['artifact_count']==5 and result['identity_selection']['identity_profile_id']==iid
            assert client.post('/api/content-runs',json=request).json()['id']==run.json()['id']
            assert client.request('DELETE',f'/api/identities/{iid}/references/1/FACE',json={'revision':attached['revision']}).status_code==200
    finally:main.app.dependency_overrides.clear()


def test_additive_migration_12_preserves_legacy_production_json_and_all_existing_tables(tmp_path):
    from sqlalchemy import create_engine, text
    from sqlalchemy.orm import Session
    from app.database import Base
    from app.services import db_migrations
    engine=create_engine(f"sqlite:///{tmp_path / 'pre-identity.db'}")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add(Profile(id='legacy',workspace_id='w',name='Legacy'))
        db.add(Post(profile_id='legacy',caption='Preserve post',status='DRAFT'));db.commit()
    legacy_spec=json.dumps({'identity_ref':{'id':'legacy-avatar','workspace_id':'w'},'renderer':'old-renderer'})
    with engine.begin() as conn:
        # Actual pre-12 shape, not merely a migration ledger over already-new columns.
        conn.execute(text('DROP TABLE production_artifacts'))
        conn.execute(text('CREATE TABLE production_artifacts (id INTEGER PRIMARY KEY,production_spec_json TEXT)'))
        conn.execute(text('INSERT INTO production_artifacts VALUES (7,:spec)'),{'spec':legacy_spec})
        for table in ('identity_revisions','profile_identity_defaults','identity_availability','identity_references','identity_profiles'):
            conn.execute(text('DROP TABLE '+table))
        conn.execute(text('CREATE TABLE schema_migrations (version INTEGER PRIMARY KEY,name TEXT,applied_at TEXT)'))
        for n in range(1,12):conn.execute(text("INSERT INTO schema_migrations VALUES (:n,'existing','now')"),{'n':n})
    assert db_migrations.apply(engine)['applied']==[12,13,14,15,16,17,18,19]
    assert db_migrations.apply(engine)['applied']==[]
    with engine.connect() as conn:
        row=conn.execute(text('SELECT production_spec_json,identity_profile_id,identity_revision FROM production_artifacts WHERE id=7')).one()
        assert tuple(row)==(legacy_spec,None,None)
        assert conn.execute(text('SELECT caption FROM posts')).scalar_one()=='Preserve post'
        assert conn.execute(text('SELECT name FROM profiles')).scalar_one()=='Legacy'
    engine.dispose()


def test_identity_artifact_final_media_qa_review_and_approval_uses_existing_boundary(setup):
    from app.models import ProfilePolicy
    from app.services import review_service, meta_api
    db,_,ctx=setup
    identity=character(db,ctx)
    identities.set_default(db,ctx,'p',identity.id)
    db.get(ProfilePolicy,'p').publishing_enabled=False;db.commit()
    _,final=final_artifact(db,ctx)
    assert final.identity_profile_id==identity.id
    production.handoff(db,ctx,final,production.ReviewHandoff(platform='instagram'));drain(db)
    assert final.status=='REVIEW'
    assert db.scalar(select(Post)) is None
    option=db.scalar(select(ReviewOption).where(ReviewOption.slot_id==final.slot_id))
    result=review_service.approve_option(db,option.id)
    assert review_service.approve_option(db,option.id)['post_id']==result['post_id']
    assert len(db.scalars(select(Post)).all())==1
    assert json.loads(final.production_spec_json)['identity_snapshot']['display_name']=='Kasia AI'
    meta_api._request.assert_not_called()


def test_revocation_during_final_qa_blocks_queued_work_without_erasing_history(setup):
    db,_,ctx=setup
    identity=character(db,ctx)
    identities.set_default(db,ctx,'p',identity.id)
    source,final=final_artifact(db,ctx)
    production.handoff(db,ctx,final,production.ReviewHandoff(platform='instagram'))
    edit(db,ctx,identity,visual_authorization='REVOKED')
    drain(db)
    assert final.status=='BLOCKED' and 'REVOKED' in final.blocker
    assert production.serialize(db,source)['identity']['display_name']=='Kasia AI'
    assert db.scalar(select(Post)) is None
    assert db.scalar(select(ReviewOption)) is None


def test_new_review_approval_requires_current_identity_authorization_and_qa_inputs(setup):
    from app.services import review_service
    db,_,ctx=setup
    identity=character(db,ctx)
    identities.set_default(db,ctx,'p',identity.id)
    _,final=final_artifact(db,ctx)
    production.handoff(db,ctx,final,production.ReviewHandoff(platform='instagram'));drain(db)
    option=db.scalar(select(ReviewOption).where(ReviewOption.slot_id==final.slot_id))
    edit(db,ctx,identity,appearance_guidance='Changed definition')
    with pytest.raises(ValueError,match='fresh QA'):review_service.approve_option(db,option.id)
    edit(db,ctx,identity,active=False)
    with pytest.raises(ValueError,match='DISABLED'):review_service.approve_option(db,option.id)
    assert db.scalar(select(Post)) is None
    assert production.serialize(db,final)['identity_revision']==1


def test_production_transition_rechecks_authorization_after_claim(setup,monkeypatch):
    db,_,ctx=setup
    identity=character(db,ctx)
    row=artifact(db,ctx,identity.id)
    original=production._claim
    def revoke_before_write(session,artifact_row,revision):
        edit(db,ctx,identity,visual_authorization='REVOKED')
        original(session,artifact_row,revision)
    monkeypatch.setattr(production,'_claim',revoke_before_write)
    with pytest.raises(ValueError,match='REVOKED'):
        production.transition(db,ctx,row,production.ArtifactTransition(status='READY_FOR_APPROVAL',revision=row.revision))
    db.refresh(row)
    assert row.status=='DRAFT' and row.revision==1
    assert db.scalar(select(Post)) is None
