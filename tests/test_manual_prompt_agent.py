"""Normal generation cannot bypass the LM or inherit another request's prompt."""
import json
from unittest.mock import Mock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.database import Base, SessionLocal
from app.main import app
from app.models import AuditEvent, BrandKit, Profile, ProfilePolicy
from app.services import comfy_engine, prompt_agent


@pytest.fixture
def db():
    engine=create_engine('sqlite://')
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add(Profile(id='food',name='Food',description='Culinary',tone_prompt='Natural'))
        db.add(BrandKit(profile_id='food',brand_voice='Warm restaurant light'))
        db.commit()
        yield db


def response(positive):
    result=Mock()
    result.json.return_value={'output':[{'type':'message','content':json.dumps({
        'session_title':'Test session',
        'items':[{'key':'shot-01','positive':positive,'negative':'no text','seed_hint':None,'notes':''}],
        'global_negative':'artifacts'})}]}
    return result


def test_fresh_brief_is_authoritative_and_profile_semantics_are_excluded(db, monkeypatch):
    monkeypatch.setenv('CONTENT_OS_PLANNER_MODEL','local-model')
    with patch.object(prompt_agent.httpx,'post',side_effect=[response('approved visual A'),response('approved visual B')]) as lm, \
         patch.object(comfy_engine.comfyui_api,'queue_prompt',side_effect=[{'prompt_id':'a'},{'prompt_id':'b'}]) as queue, \
         patch('app.services.lmstudio_manager.restore_for_ai_stage') as restore, \
         patch('app.services.lmstudio_manager.unload_managed') as unload:
        a=prompt_agent.generate_manual(db,'food','Brief A: pasta','post',client_id='a')
        b=prompt_agent.generate_manual(db,'food','Brief B: cake','square',client_id='b')
    first, second=[call.kwargs['json'] for call in lm.call_args_list]
    assert first['reasoning']==second['reasoning']=='off'
    assert first['store'] is second['store'] is False
    context=json.loads(second['input'])
    assert context['slot']['user_brief']=='Brief B: cake'
    assert context['profile']['manual_mode'] is True
    assert context['profile']['id']=='food'
    assert 'description' not in context['profile']
    assert 'brand_kit' not in context['profile']
    assert 'tone' not in context['profile']
    assert 'Culinary' not in json.dumps(second)
    assert 'Warm restaurant light' not in json.dumps(second)
    assert 'Brief A' not in json.dumps(second)
    workflow_b=json.dumps(queue.call_args_list[1].args[0])
    assert 'approved visual B' in workflow_b and 'approved visual A' not in workflow_b and 'Brief B' not in workflow_b
    debug=b['generation_debug']
    assert debug['user_brief']=='Brief B: cake'
    assert debug['final_positive_prompt']=='approved visual B'
    assert debug['final_negative_prompt']=='artifacts, no text'
    assert debug['prompt_agent_model']=='local-model'
    assert debug['prompt_agent_version']==prompt_agent.PROMPT_AGENT_VERSION
    assert debug['workflow']==prompt_agent.MANUAL_WORKFLOW
    assert debug['seed'] != a['generation_debug']['seed']
    assert debug['settings']['inputs']['BATCH_SIZE']==1
    assert restore.call_count == 2
    assert all(call.args == ('plan',) for call in restore.call_args_list)
    assert unload.call_count == 2



def test_manual_snow_brief_does_not_receive_food_profile_semantics(db, monkeypatch):
    monkeypatch.setenv('CONTENT_OS_PLANNER_MODEL','local-model')
    with patch.object(prompt_agent.httpx,'post',return_value=response('snowy forest at dusk')) as lm, \
         patch.object(comfy_engine.comfyui_api,'queue_prompt',return_value={'prompt_id':'snow'}), \
         patch('app.services.lmstudio_manager.restore_for_ai_stage'), \
         patch('app.services.lmstudio_manager.unload_managed'):
        prompt_agent.generate_manual(db,'food','samotny zasniezony las, blekitna godzina','landscape',client_id='snow')

    payload=lm.call_args.kwargs['json']
    request=json.loads(payload['input'])
    assert request['slot']['user_brief']=='samotny zasniezony las, blekitna godzina'
    assert request['profile']=={'id':'food','fixed_identity':False,'manual_mode':True}
    system=payload['system_prompt']
    assert 'absolute source of truth' in system
    assert 'restaurant' not in json.dumps(request).lower()
    assert 'culinary' not in json.dumps(request).lower()


@pytest.mark.parametrize('failure',['unavailable','invalid'])
def test_no_lm_or_invalid_result_never_submits_to_comfy(db, monkeypatch, failure):
    monkeypatch.setenv('CONTENT_OS_PLANNER_MODEL','' if failure=='unavailable' else 'local')
    with patch.object(prompt_agent.httpx,'post',return_value=response({'arbitrary':'graph'})), \
         patch.object(comfy_engine,'submit') as submit:
        with pytest.raises(RuntimeError,match='Prompt Agent'):
            prompt_agent.generate_manual(db,'food','Brief cake','post',client_id='x')
        submit.assert_not_called()



def test_prompt_agent_uses_native_fast_path_and_auth(db, monkeypatch):
    monkeypatch.setenv('CONTENT_OS_PLANNER_MODEL','local-model')
    monkeypatch.setenv('CONTENT_OS_PLANNER_BASE_URL','http://127.0.0.1:1234/v1')
    monkeypatch.delenv('LM_STUDIO_NATIVE_BASE_URL',raising=False)
    monkeypatch.setenv('LM_STUDIO_API_TOKEN','secret-token')
    with patch.object(prompt_agent.httpx,'post',return_value=response('approved visual')) as lm, \
         patch.object(comfy_engine.comfyui_api,'queue_prompt',return_value={'prompt_id':'schema-test'}), \
         patch('app.services.lmstudio_manager.restore_for_ai_stage'), \
         patch('app.services.lmstudio_manager.unload_managed'):
        prompt_agent.generate_manual(db,'food','Brief cake','post',client_id='x')

    call=lm.call_args
    assert call.args[0]=='http://127.0.0.1:1234/api/v1/chat'
    assert call.kwargs['headers']['Authorization']=='Bearer secret-token'
    payload=call.kwargs['json']
    assert payload['reasoning']=='off'
    assert payload['store'] is False
    assert payload['context_length']==8192
    assert payload['max_output_tokens']==900
    assert 'Brief cake' in payload['input']
    assert 'response_format' not in payload


def test_prompt_agent_error_keeps_real_cause(db, monkeypatch):
    monkeypatch.setenv('CONTENT_OS_PLANNER_MODEL','local-model')
    failure=prompt_agent.httpx.TimeoutException('timed out')
    with patch.object(prompt_agent.httpx,'post',side_effect=failure), \
         patch.object(comfy_engine,'submit') as submit, \
         patch('app.services.lmstudio_manager.restore_for_ai_stage'):
        with pytest.raises(RuntimeError,match='timed out'):
            prompt_agent.generate_manual(db,'food','Brief cake','post',client_id='x')
    submit.assert_not_called()

def test_normal_api_rejects_raw_prompt_bypass_and_stores_metadata(monkeypatch):
    monkeypatch.setenv('CONTENT_OS_PLANNER_MODEL','local')
    profile_id = "manual-prompt-test"
    with TestClient(app) as client:
        with SessionLocal() as session:
            profile = session.get(Profile, profile_id)
            if not profile:
                session.add(Profile(
                    id=profile_id,
                    workspace_id="default_workspace",
                    name="Manual Prompt Test",
                    profile_type="brand",
                    description="Test profile",
                    tone_prompt="Natural",
                    media_folder="",
                    active=True,
                ))
            policy = session.get(ProfilePolicy, profile_id)
            if not policy:
                session.add(ProfilePolicy(
                    profile_id=profile_id,
                    generation_mode="existing_media",
                ))
            else:
                policy.generation_mode = "existing_media"
            session.commit()

        endpoint = f"/api/profiles/{profile_id}/comfy/generate"
        with patch.object(comfy_engine,'submit') as submit:
            for payload in [
                {'positive_prompt':'raw brief','template_id':'modelka'},
                {'user_brief':'brief','positive_prompt':'bypass'},
                {'user_brief':'brief','inputs':{'CFG':20}},
                {'user_brief':'brief','seed':5},
            ]:
                assert client.post(endpoint,json=payload).status_code==422
            submit.assert_not_called()
        with patch.object(prompt_agent.httpx,'post',return_value=response('final restaurant image')), \
             patch.object(comfy_engine.comfyui_api,'queue_prompt',return_value={'prompt_id':'daily-prompt-test'}):
            result=client.post(endpoint,json={'user_brief':'Pasta at dinner','format':'square'})
        assert result.status_code==200,result.text
        with SessionLocal() as session:
            rows=session.scalars(select(AuditEvent).where(AuditEvent.entity_id=='daily-prompt-test')).all()
            detail=json.loads(rows[-1].detail_json)
            assert detail['user_brief']=='Pasta at dinner'
            assert detail['final_positive_prompt']=='final restaurant image'
            assert detail['prompt_agent_model']=='local'
            assert detail['context_sources']==['user_brief']
            for row in rows:
                session.delete(row)
            policy = session.get(ProfilePolicy, profile_id)
            if policy:
                session.delete(policy)
            profile = session.get(Profile, profile_id)
            if profile:
                session.delete(profile)
            session.commit()
