"""Controlled identity inputs for ONE trusted Comfy template. No graph construction/routing."""
from __future__ import annotations

import copy
import hashlib
import json
import os
import re
from pathlib import Path

from ..ingest import sha256_file
from ..models import Asset, IdentityRevision, Profile
from . import ai_quality, comfy_engine, comfyui_api, identities

VERSION = 1
_KEY = re.compile(r'^[A-Za-z0-9_-][A-Za-z0-9_.-]{0,119}$')


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False).encode()).hexdigest()


def _binding(db, artifact):
    spec=json.loads(artifact.production_spec_json)
    snapshot=spec.get('identity_snapshot')
    if not artifact.identity_profile_id or not snapshot or spec.get('identity_revision')!=artifact.identity_revision or spec.get('identity_profile_id')!=artifact.identity_profile_id:
        raise ValueError('Select a canonical frozen Identity before still generation')
    if snapshot.get('revision')!=artifact.identity_revision or snapshot.get('id')!=artifact.identity_profile_id or snapshot.get('workspace_id')!=artifact.workspace_id:
        raise ValueError('Invalid frozen identity ownership')
    if not db.get(IdentityRevision,(artifact.identity_profile_id,artifact.identity_revision)):
        raise ValueError('Frozen identity revision is unavailable')
    identities.check_binding(db,artifact.workspace_id,artifact.profile_id,spec)
    return spec


def _reference_rows(db,workspace_id,snapshot):
    rows=[]
    for ref in snapshot.get('references',[]):
        from sqlalchemy import select
        asset=db.scalar(select(Asset).where(Asset.id==ref['asset_id']).execution_options(populate_existing=True))
        profile=db.get(Profile,asset.profile_id) if asset else None
        if not profile or profile.workspace_id!=workspace_id or asset.content_hash!=ref['content_hash']:
            raise ValueError('Frozen reference pack changed or is outside Workspace; derive a new brief')
        rows.append((ref,asset))
    return sorted(rows,key=lambda pair:(['MASTER_IDENTITY','FACE','FULL_BODY','BODY','STYLE','OUTFIT','REFERENCE'].index(pair[0]['role']),pair[0]['priority'],pair[0]['asset_id']))


def _hook(workflow,token,class_type,input_name):
    if not isinstance(token,str) or not re.fullmatch(r'IDENTITY_[A-Z_]+',token):
        raise ValueError('Workflow identity mapping has an invalid named slot')
    expected='{{'+token+'}}'
    occurrences=[]
    for node in workflow.values():
        if not isinstance(node,dict):continue
        for name,value in (node.get('inputs') or {}).items():
            if value==expected:occurrences.append((node.get('class_type'),name))
    if not occurrences or any(c!=class_type or name not in input_name for c,name in occurrences):
        raise ValueError('Workflow incompatible: identity hook must target approved '+class_type+' inputs')
    return token


def _connected_hook(workflow,token):
    # Validate an existing data dependency; never add or reconnect nodes.
    ancestors=set()
    def visit(node_id):
        node_id=str(node_id)
        if node_id in ancestors:return
        ancestors.add(node_id)
        node=workflow.get(node_id,{})
        for value in (node.get('inputs') or {}).values():
            if isinstance(value,list) and len(value)==2 and isinstance(value[1],int):visit(value[0])
    for node in workflow.values():
        if isinstance(node,dict) and node.get('class_type')=='SaveImage':
            link=(node.get('inputs') or {}).get('images')
            if isinstance(link,list) and len(link)==2:visit(link[0])
    hooked={str(key) for key,node in workflow.items() if '{{'+token+'}}' in (node.get('inputs') or {}).values()}
    if not hooked or not hooked.issubset(ancestors):raise ValueError('Identity hook is disconnected from the fixed SaveImage output')


def prepare(db,artifact,*,discover=True):
    spec=_binding(db,artifact)
    image=(spec['identity_snapshot'].get('generation_config') or {}).get('image')
    if not image:raise ValueError('Image adapter is not configured')
    if image.get('provider_type','local') not in {'local','comfyui'}:raise ValueError('Only local fixed Comfy still execution is supported')
    adapter_id=image['adapter_id']
    if not _KEY.fullmatch(adapter_id) or '..' in adapter_id:raise ValueError('Adapter ID must be an opaque key, not a filesystem path')
    if image.get('model_reference'):raise ValueError('Client model paths/references are not executable; configure the trusted adapter registry')
    template_id=os.getenv('CONTENT_OS_IDENTITY_STILL_TEMPLATE_ID','').strip()
    registry_file=os.getenv('CONTENT_OS_IDENTITY_IMAGE_ADAPTERS_FILE','').strip()
    if not template_id or not registry_file:raise ValueError('Configure the approved fixed identity workflow and trusted adapter registry')
    if image.get('workflow_key') and image['workflow_key']!=template_id:raise ValueError('Identity workflow incompatible with the approved fixed template')
    try:
        path=comfy_engine._template_path(template_id)
        workflow=comfy_engine._load(path)
        meta=comfy_engine._metadata(path)
        resource=json.loads(Path(registry_file).read_text(encoding='utf-8'))[adapter_id]
    except (OSError,KeyError,ValueError) as exc:raise ValueError('Approved workflow or trusted adapter resource is missing/invalid') from exc
    if not isinstance(resource,dict):raise ValueError('Trusted adapter resource must be an object')
    if set(resource)-{'workspace_id','version','base_model','lora_name'}:raise ValueError('Trusted adapter registry contains unsupported fields; never store credentials there')
    if resource.get('workspace_id')!=artifact.workspace_id:raise ValueError('Adapter resource is not permitted in this Workspace')
    if any(not isinstance(node,dict) or not isinstance(node.get('inputs'),dict) or not isinstance(node.get('class_type'),str) for node in workflow.values()):
        raise ValueError('Approved workflow must use valid Comfy API node objects')
    for node in workflow.values():
        text=node['inputs'].get('text')
        if node['class_type']=='CLIPTextEncode' and isinstance(text,str) and text.strip() and '{{POSITIVE_PROMPT}}' not in text and '{{NEGATIVE_PROMPT}}' not in text:
            raise ValueError('Fixed prompt text would hide conditioning; map each nonempty CLIP text input explicitly')
    mapping=meta.get('identity_inputs') or {}
    if not isinstance(mapping,dict):raise ValueError('Workflow identity mapping must be an object')
    if mapping.get('version')!=VERSION or not mapping.get('base_model'):raise ValueError('Workflow incompatible: identity_inputs v1 mapping is required')
    if resource.get('version')!=image['version']:raise ValueError('Frozen adapter version is not available in trusted configuration')
    if not image.get('base_model') or image['base_model']!=resource.get('base_model') or image['base_model']!=mapping['base_model']:
        raise ValueError('Identity / adapter / fixed workflow base model mismatch')
    name=resource.get('lora_name','')
    if not isinstance(name,str) or not name or name.startswith(('/','\\')) or ':' in name or any(p in {'.','..'} for p in name.replace('\\','/').split('/')):
        raise ValueError('Trusted adapter resource has an unsafe model name')
    if image.get('strength',1)<=0:raise ValueError('Identity adapter strength must be greater than zero')
    lora_slot=_hook(workflow,mapping.get('lora_name'),'LoraLoader',{'lora_name'})
    weight_slot=_hook(workflow,mapping.get('lora_strength'),'LoraLoader',{'strength_model','strength_clip'})
    if lora_slot==weight_slot:raise ValueError('Workflow identity slots must be distinct')
    # A fixed template must not retain another persona's constant conditioning.
    for node in workflow.values():
        kind=node['class_type'];values=node['inputs']
        if 'lora' in kind.lower() and kind!='LoraLoader':raise ValueError('Unsupported identity adapter node; use the explicit v1 LoraLoader contract')
        if kind=='LoraLoader' and values.get('lora_name')!='{{'+lora_slot+'}}':raise ValueError('Unmapped static LoRA conditioning is not permitted')
        if kind=='LoadImage' and (not mapping.get('reference_image') or values.get('image')!='{{'+mapping['reference_image']+'}}'):
            raise ValueError('Unmapped static reference conditioning is not permitted')
    _connected_hook(workflow,lora_slot)
    if discover:
        try:advertised=comfy_engine._choice_list(comfyui_api.object_info('LoraLoader'),'LoraLoader','lora_name')
        except Exception as exc:raise ValueError('ComfyUI model discovery unavailable; start/configure the local worker') from exc
        if name not in advertised:raise ValueError('Adapter missing from ComfyUI model discovery')
    references=_reference_rows(db,artifact.workspace_id,spec['identity_snapshot'])
    selected=[]
    reference_slot=mapping.get('reference_image')
    if reference_slot:
        _hook(workflow,reference_slot,'LoadImage',{'image'})
        if reference_slot in {lora_slot,weight_slot}:raise ValueError('Identity reference slot must be distinct')
        _connected_hook(workflow,reference_slot)
        selected=next(([dict(ref, input_sha256=sha256_file(ai_quality.resolve_image(asset)))] for ref,asset in references if asset.media_type=='image'),[])
        if not selected:raise ValueError('Reference pack missing an image required by this fixed workflow')
    defaults=copy.deepcopy(meta.get('defaults') or {})
    if not isinstance(defaults,dict):raise ValueError('Approved workflow defaults must be an object')
    if any(k in defaults for k in ('POSITIVE_PROMPT','NEGATIVE_PROMPT','SEED','FILENAME_PREFIX')):
        raise ValueError('Workflow defaults cannot override prompt/seed inputs')
    defaults.update({lora_slot:name,weight_slot:float(image.get('strength',1))})
    if reference_slot:defaults[reference_slot]='pending-reference-upload.png'
    probe=comfy_engine.render_template(template_id,positive_prompt='preflight',negative_prompt='',seed=1,
        filename_prefix='content_os/preflight',width=1024,height=1024,inputs=defaults,_frozen_template=workflow)
    for node in probe.values():
        inputs=node.get('inputs',{}) if isinstance(node,dict) else {}
        if 'batch_size' in inputs and inputs['batch_size']!=1:raise ValueError('Identity still workflow must produce one image per request')
        if all(isinstance(inputs.get(k),(float,int)) for k in ('width','height')):
            if max(inputs['width'],inputs['height'])>1536 or inputs['width']*inputs['height']>1600000:raise ValueError('Identity still workflow exceeds local image limits')
    return dict(version=VERSION,production_spec=spec,template_id=template_id,template=workflow,
                workflow_hash=digest(workflow),mapping=mapping,inputs=defaults,
                adapter=dict(id=adapter_id,**resource),used_references=selected,
                reference_conditioning='SUPPORTED' if reference_slot else 'UNSUPPORTED',
                width=1024,height=1024,identity_validation='NOT_VALIDATED')


def validate_references(db,workspace_id,plan):
    rows=_reference_rows(db,workspace_id,plan['production_spec']['identity_snapshot'])
    assets={asset.id:asset for _,asset in rows}
    for reference in plan['used_references']:
        if sha256_file(ai_quality.resolve_image(assets[reference['asset_id']]))!=reference['input_sha256']:
            raise ValueError('Frozen reference file bytes changed; generation cannot reuse this dependency')


def compose(plan,semantic,negative,style=""):
    snapshot=plan['production_spec']['identity_snapshot']
    image=snapshot['generation_config']['image']
    conditioning=' '.join(x.strip() for x in (image.get('trigger_token',''),snapshot.get('appearance_guidance','')) if x and x.strip())
    if not isinstance(style,str):raise ValueError('Brief style_guidance must be text')
    style=style.strip()
    positive=semantic.strip()+ ('\nIdentity conditioning: '+conditioning if conditioning else '')+('\nStyle conditioning: '+style if style else '')
    return dict(semantic_content=semantic.strip(),identity_conditioning=conditioning,
                style_conditioning=style,negative_constraints=negative,
                final_positive_prompt=positive,final_negative_prompt=negative,composition_version=VERSION)


def submit(plan,prompts,seed,prefix,client_id):
    return comfy_engine.submit(plan['template_id'],positive_prompt=prompts['final_positive_prompt'],
        negative_prompt=prompts['final_negative_prompt'],seed=seed,filename_prefix=prefix,
        width=plan['width'],height=plan['height'],inputs=plan['inputs'],client_id=client_id,
        manual_limits=True,_frozen_template=plan['template'])
