"""Durable evaluation evidence inside existing Asset Intelligence, not a QA gate."""
from __future__ import annotations

import json
import os
from PIL import __version__ as PILLOW_VERSION

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from ..models import Asset, AssetVisualEvaluation, ArtifactAsset, ProductionArtifact, Profile, VisualRubric
from . import ai_quality, visual_rubrics as rubrics, workspace_scope


def _json(raw):
    try:value=json.loads(raw or '{}')
    except (ValueError,TypeError):return {}
    return value if isinstance(value,dict) else {}


def ensure_rubric(db, definition):
    key=(definition['rubric_id'],definition['version'])
    row=db.get(VisualRubric,key)
    fingerprint=rubrics.digest(definition)
    if row:
        if row.definition_hash != fingerprint:raise ValueError('Rubric changed without a version bump')
        if not row.active:raise ValueError('Visual rubric is inactive')
        return row
    row=VisualRubric(rubric_id=key[0],version=key[1],definition_hash=fingerprint,
                     definition_json=json.dumps(definition,ensure_ascii=False),active=True)
    try:
        with db.begin_nested():db.add(row);db.flush()
    except IntegrityError:
        row=db.get(VisualRubric,key)
        if not row or row.definition_hash != fingerprint or not row.active:raise ValueError('Rubric definition conflict')
    return row


def inputs(db, asset, profile_description=None, rubric_id=None):
    profile=db.scalar(select(Profile).where(Profile.id==asset.profile_id).execution_options(populate_existing=True))
    if not profile or not profile.workspace_id:raise ValueError('Asset profile has no Workspace')
    definition=rubrics.definition(rubric_id or asset.visual_rubric_id or 'GENERAL_PHOTO')
    tags=_json(asset.tags)
    production=[];requirements=[];style_evidence=[]
    # Explicit same-profile lineage only. Never match by filename or pull foreign briefs.
    rows=db.scalars(select(ProductionArtifact).join(ArtifactAsset,ArtifactAsset.artifact_id==ProductionArtifact.id)
        .where(ArtifactAsset.asset_id==asset.id,ProductionArtifact.workspace_id==profile.workspace_id,
               ProductionArtifact.profile_id==profile.id).order_by(ProductionArtifact.id.desc()).limit(8).execution_options(populate_existing=True)).all()
    for row in rows:
        payload=_json(row.payload_json)
        spec=_json(row.production_spec_json)
        production.append(dict(id=row.id,title=row.title,payload=payload,production_spec=spec))
        for guidance in (payload.get('style_guidance'),(spec.get('identity_snapshot') or {}).get('appearance_guidance')):
            if isinstance(guidance,str) and guidance.strip():style_evidence.append(guidance)
        for index,req in enumerate(payload.get('requirements',[]) if isinstance(payload.get('requirements'),list) else []):
            if isinstance(req,str) and req.strip():requirements.append(dict(id=f'{row.id}-{index}',text=req))
    generation=tags.get('generation') if isinstance(tags.get('generation'),dict) else {}
    composition=generation.get('prompt_composition') if isinstance(generation.get('prompt_composition'),dict) else {}
    for key in ('style_conditioning','identity_conditioning'):
        if isinstance(composition.get(key),str) and composition[key].strip():style_evidence.append(composition[key])
    context=dict(profile=dict(id=profile.id,description=profile.description if profile_description is None else profile_description,
                              tone=profile.tone_prompt),
                 production=production,requirements=requirements,style_evidence=style_evidence,generation=generation,
                 source_meta=tags.get('source_meta') if isinstance(tags.get('source_meta'),dict) else {})
    model=dict(id=os.getenv('CONTENT_OS_VISION_MODEL','').strip(),
               version=os.getenv('CONTENT_OS_VISION_MODEL_VERSION','unspecified').strip() or 'unspecified')
    model['endpoint_hash']=rubrics.digest([os.getenv('CONTENT_OS_VISION_BASE_URL','http://127.0.0.1:1234/v1'),os.getenv('LM_STUDIO_NATIVE_BASE_URL','')])
    dependency=dict(evaluation_version=rubrics.VERSION,asset_id=asset.id,asset_hash=asset.content_hash,
                    path=asset.path,source=asset.source,media_type=asset.media_type,workspace_id=profile.workspace_id,
                    rubric=definition,model=model,decoder_version=PILLOW_VERSION,
                    profile_state=[profile.description,profile.tone_prompt],context=context)
    return definition,context,model,rubrics.digest(dependency)


def current(db, asset, profile_description=None, rubric_id=None):
    definition,context,model,key=inputs(db,asset,profile_description,rubric_id)
    profile=db.get(Profile,asset.profile_id)
    return db.scalar(select(AssetVisualEvaluation).join(VisualRubric).where(VisualRubric.active.is_(True),
        VisualRubric.definition_hash==rubrics.digest(definition),AssetVisualEvaluation.workspace_id==profile.workspace_id,
        AssetVisualEvaluation.profile_id==profile.id,AssetVisualEvaluation.asset_id==asset.id,
        AssetVisualEvaluation.fingerprint==key))


def definitions(db):
    values=[]
    for key in rubrics.RUBRICS:
        value=rubrics.definition(key)
        row=db.get(VisualRubric,(key,value['version']))
        if row:value['active']=row.active
        values.append(value)
    return values


def serialize(row, *, is_current=False):
    return dict(id=row.id,asset_id=row.asset_id,asset_hash=row.asset_hash,profile_id=row.profile_id,
        rubric_id=row.rubric_id,rubric_version=row.rubric_version,evaluation_version=row.evaluation_version,
        model_id=row.model_id,model_version=row.model_version,fingerprint=row.fingerprint,
        current=is_current,compatibility_score=row.compatibility_score,created_at=row.created_at.isoformat(),
        result=json.loads(row.result_json),measured_technical=json.loads(row.compatibility_json).get('technical'),
        provenance=json.loads(row.provenance_json))


def detail(db, context, asset_id):
    asset=workspace_scope.require_asset(db,context,asset_id)
    selected=asset.visual_rubric_id or 'GENERAL_PHOTO'
    matched=current(db,asset) if asset.media_type=='image' else None
    history=db.scalars(select(AssetVisualEvaluation).where(AssetVisualEvaluation.workspace_id==context.workspace_id,
        AssetVisualEvaluation.profile_id==asset.profile_id,AssetVisualEvaluation.asset_id==asset.id)
        .order_by(AssetVisualEvaluation.created_at.desc(),AssetVisualEvaluation.id.desc()).limit(20)).all()
    latest=matched or (history[0] if history else None)
    return dict(asset_id=asset.id,selected_rubric_id=selected,index_status=asset.index_status,index_error=asset.index_error,
        supported=asset.media_type=='image',temporal_analysis='NOT_IMPLEMENTED',identity_validation='NOT_VALIDATED',
        evaluation=serialize(latest,is_current=bool(matched and latest.id==matched.id)) if latest else None,
        history=[serialize(row,is_current=bool(matched and row.id==matched.id)) for row in history])


def request(db, context, asset_id, rubric_id):
    workspace_scope.require_role(context,workspace_scope.MUTATING_ROLES)
    asset=workspace_scope.require_asset(db,context,asset_id)
    if asset.media_type!='image':raise ValueError('Visual Intelligence v2 currently evaluates still images only')
    definition=rubrics.definition(rubric_id)
    ensure_rubric(db,definition)
    if asset.index_status=='INDEXING':raise ValueError('Asset analysis is in progress; wait for its receipt')
    matched=current(db,asset,rubric_id=rubric_id)
    if matched:
        asset.visual_rubric_id=rubric_id
        apply_result(asset,_assessment(matched))
        db.commit()
        return dict(asset_id=asset.id,queued=False,cached=True,evaluation_id=matched.id)
    if asset.index_status in {'PENDING','RETRY'} and asset.visual_rubric_id==rubric_id:
        return dict(asset_id=asset.id,queued=True,cached=False)
    if not os.getenv('CONTENT_OS_VISION_MODEL','').strip():raise ValueError('Configure the local Vision model before requesting a visual evaluation')
    from . import library_indexer
    asset.visual_rubric_id=rubric_id
    library_indexer.enqueue_asset(asset,force=True)
    db.commit()
    return dict(asset_id=asset.id,queued=True,cached=False)


def _assessment(row, cached=True):
    value=json.loads(row.compatibility_json)
    return dict(**value,visual_evaluation=serialize(row,is_current=True),cached=cached)


def assess(db,asset,profile_description=None,use_vision=True,*,rubric_id=None):
    if not use_vision:return ai_quality.assess(asset,profile_description or '',use_vision=False)
    definition,context,model,key=inputs(db,asset,profile_description,rubric_id)
    ensure_rubric(db,definition)
    cached=current(db,asset,profile_description,rubric_id)
    if cached:return _assessment(cached)
    result=ai_quality.assess(asset,context['profile']['description'],use_vision=True,evaluation_context=context,rubric=definition)
    structured=result.get('visual_result')
    if structured is None:
        # Compatibility adapters may still provide v1 evidence. Never fabricate a v2 receipt.
        return result
    structured=rubrics.validate(structured,context,definition)
    db.refresh(asset)
    if inputs(db,asset,profile_description,rubric_id)[3]!=key:
        raise ValueError('Visual evaluation inputs changed during assessment; retry current inputs')
    score=rubrics.compatibility_score(structured,definition)
    compatibility={k:v for k,v in result.items() if k not in {'visual_result','overall_score'}}
    compatibility['overall_score']=score
    profile=db.get(Profile,asset.profile_id)
    provenance=dict(source_type='INTERNAL',evaluator='local_vision',analysis_source=result.get('analysis_source'),
                    rubric_hash=rubrics.digest(definition),identity_validation='NOT_VALIDATED',
                    model_version_source='operator_config',model_build_verified=False)
    provenance.update(result.get('assessment_provenance',{}))
    row=AssetVisualEvaluation(workspace_id=profile.workspace_id,profile_id=asset.profile_id,asset_id=asset.id,
        asset_hash=asset.content_hash,rubric_id=definition['rubric_id'],rubric_version=definition['version'],
        evaluation_version=rubrics.VERSION,model_id=provenance.get('model_id',model['id']),model_version=provenance.get('model_version',model['version']),fingerprint=key,
        context_json=json.dumps(context,ensure_ascii=False),result_json=json.dumps(structured,ensure_ascii=False),
        compatibility_json=json.dumps(compatibility,ensure_ascii=False),compatibility_score=score,
        provenance_json=json.dumps(provenance))
    try:
        with db.begin_nested():db.add(row);db.flush()
    except IntegrityError:
        row=current(db,asset,profile_description,rubric_id)
        if not row:raise
    return _assessment(row,cached=False)


def apply_result(asset,result):
    asset.tags=ai_quality.merge_quality_tags(asset,result)
    asset.ai_score=result['overall_score']
    asset.status='AI_REVIEWED'
    from . import library_indexer
    library_indexer.mark_done(asset)


def has_current_or_legacy(db,asset,profile_description=''):
    tags=_json(asset.tags)
    if tags.get('visual_intelligence') or asset.visual_rubric_id:
        return current(db,asset,profile_description) is not None
    # No mass invalidation of the existing v1 library.
    return asset.ai_score is not None and isinstance(tags.get('vision'),dict)
