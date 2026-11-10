"""Identity definitions and production selection. No generation/provider execution."""
from __future__ import annotations

import hashlib
import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select, update

from ..models import (Asset, IdentityAvailability, IdentityProfile, IdentityReference,
                      IdentityRevision, Profile, ProfileIdentityDefault)
from . import workspace_scope

Authorization = Literal['NOT_REQUIRED', 'PENDING', 'AUTHORIZED', 'REVOKED']
ReferenceRole = Literal['FACE', 'BODY', 'FULL_BODY', 'STYLE', 'OUTFIT', 'MASTER_IDENTITY', 'REFERENCE']
SelectionMode = Literal['NONE', 'PROFILE_DEFAULT', 'EXPLICIT', 'AUTO']


class StrictModel(BaseModel):
    model_config = ConfigDict(extra='forbid')


class VisualConfig(StrictModel):
    adapter_id: str = Field(min_length=1, max_length=250)
    version: str = Field(min_length=1, max_length=120)
    provider_type: str = Field(default='local', max_length=80)
    base_model: str = Field(default='', max_length=250)
    trigger_token: str = Field(default='', max_length=250)
    workflow_key: str = Field(default='', max_length=120)
    model_reference: str = Field(default='', max_length=500)
    strength: float = Field(default=1, ge=0, le=2, allow_inf_nan=False)


class VoiceConfig(StrictModel):
    voice_reference: str = Field(min_length=1, max_length=250)
    provider_type: str = Field(min_length=1, max_length=80)
    version: str = Field(min_length=1, max_length=120)
    languages: list[str] = Field(default_factory=list, max_length=30)


class GenerationConfig(StrictModel):
    image: VisualConfig | None = None
    video: VisualConfig | None = None
    voice: VoiceConfig | None = None


class Definition(StrictModel):
    display_name: str = Field(min_length=1, max_length=150)
    description: str = Field(default='', max_length=6000)
    identity_type: Literal['OWNER', 'EMPLOYEE', 'LICENSED_TALENT', 'FICTIONAL_AI', 'VIRTUAL_CREATOR', 'BRAND_MASCOT']
    classification: Literal['REAL', 'SYNTHETIC']
    active: bool = True
    visual_authorization: Authorization = 'PENDING'
    voice_authorization: Authorization = 'PENDING'
    commercial_use: Literal['PENDING', 'ALLOWED', 'PROHIBITED'] = 'PENDING'
    default_language: str = Field(default='', max_length=32)
    personality_guidance: str = Field(default='', max_length=6000)
    appearance_guidance: str = Field(default='', max_length=6000)
    notes: str = Field(default='', max_length=6000)
    provenance: str = Field(default='operator', max_length=3000)
    generation_config: GenerationConfig = Field(default_factory=GenerationConfig)

    @model_validator(mode='after')
    def consent_classification(self):
        if not self.display_name.strip():
            raise ValueError('Display name must not be blank')
        if self.classification == 'REAL' and 'NOT_REQUIRED' in {self.visual_authorization, self.voice_authorization}:
            raise ValueError('Real people require explicit visual and voice authorization states')
        return self


class CreateIdentity(Definition):
    slug: str = Field(pattern=r'^[a-z0-9][a-z0-9_-]{0,119}$')
    initial_profile_id: str | None = None


class EditIdentity(Definition):
    revision: int = Field(ge=1)


class RevisionRequest(StrictModel):
    revision: int = Field(ge=1)


class ReferenceRequest(RevisionRequest):
    role: ReferenceRole = 'REFERENCE'
    priority: int = Field(default=0, ge=0, le=1000)


class DefaultRequest(StrictModel):
    identity_profile_id: int | None = None


def get(db, context, identity_id):
    row = db.scalar(select(IdentityProfile).where(IdentityProfile.id == identity_id,
                                                 IdentityProfile.workspace_id == context.workspace_id).execution_options(populate_existing=True))
    if not row:
        raise workspace_scope.TenantAccessDenied('Identity not found in active workspace')
    return row


def references(db, row):
    result = []
    links = db.scalars(select(IdentityReference).where(IdentityReference.identity_profile_id == row.id)
                      .order_by(IdentityReference.priority, IdentityReference.asset_id, IdentityReference.role)).all()
    for link in links:
        asset = db.execute(select(Asset.id,Asset.profile_id,Asset.filename,Asset.media_type,Asset.content_hash,Asset.source)
                           .join(Profile).where(Asset.id == link.asset_id,Profile.workspace_id == row.workspace_id)).mappings().first()
        if asset:
            result.append(dict(asset_id=asset['id'],role=link.role,priority=link.priority,
                               **{key:asset[key] for key in ('profile_id','filename','media_type','content_hash','source')}))
    return result


def definition(db, row):
    result = {name: getattr(row, name) for name in Definition.model_fields if name != 'generation_config'}
    result.update(id=row.id, workspace_id=row.workspace_id, slug=row.slug, revision=row.revision,
                  generation_config=json.loads(row.config_json), references=references(db, row),
                  allowed_profile_ids=list(db.scalars(select(IdentityAvailability.profile_id).where(
                      IdentityAvailability.identity_profile_id == row.id).order_by(IdentityAvailability.profile_id))))
    return result


def _snapshot(db, row, actor):
    db.flush()
    db.add(IdentityRevision(identity_profile_id=row.id, revision=row.revision,
                            definition_json=json.dumps(definition(db, row), ensure_ascii=False, sort_keys=True), actor_id=actor))


def _claim(db, row, revision):
    changed = db.execute(update(IdentityProfile).where(IdentityProfile.id == row.id,
                        IdentityProfile.revision == revision).values(revision=IdentityProfile.revision + 1)).rowcount
    if changed != 1:
        db.rollback()
        raise ValueError('Identity changed; refresh its revision')
    db.refresh(row)


def _assign(row, request):
    data = request.model_dump(include=set(Definition.model_fields))
    row.config_json = json.dumps(data.pop('generation_config'), ensure_ascii=False, sort_keys=True)
    for key, value in data.items():
        setattr(row, key, value)


def create(db, context, request):
    workspace_scope.require_role(context, workspace_scope.MUTATING_ROLES)
    if request.initial_profile_id:
        workspace_scope.require_profile(db, context, request.initial_profile_id)
    existing = db.scalar(select(IdentityProfile).where(IdentityProfile.workspace_id == context.workspace_id,
                                                      IdentityProfile.slug == request.slug))
    if existing:
        return existing  # Stable key never overwrites later edits.
    row = IdentityProfile(workspace_id=context.workspace_id, slug=request.slug)
    _assign(row, request)
    db.add(row); db.flush()
    if request.initial_profile_id:
        db.add(IdentityAvailability(identity_profile_id=row.id, profile_id=request.initial_profile_id))
    _snapshot(db, row, context.user_id)
    db.commit()
    return row


def edit(db, context, row, request):
    workspace_scope.require_role(context, workspace_scope.MUTATING_ROLES)
    current = definition(db, row)
    changed = any(current[k] != v for k, v in request.model_dump(include=set(Definition.model_fields)).items())
    if not changed:
        return row
    _claim(db, row, request.revision)
    _assign(row, request)
    _snapshot(db, row, context.user_id)
    db.commit()
    return row


def attach(db, context, row, asset_id, request):
    workspace_scope.require_role(context, workspace_scope.MUTATING_ROLES)
    asset = workspace_scope.require_asset(db, context, asset_id)
    if asset.media_type not in {'image', 'video'} or (request.role != 'REFERENCE' and asset.media_type != 'image'):
        raise ValueError('Visual reference roles require images; generic references may also use video')
    link = db.get(IdentityReference, (row.id, asset_id, request.role))
    if link and link.priority == request.priority:
        return row
    _claim(db, row, request.revision)
    if not link:
        link = IdentityReference(identity_profile_id=row.id, asset_id=asset_id, role=request.role)
        db.add(link)
    link.priority = request.priority
    _snapshot(db, row, context.user_id); db.commit()
    return row


def detach(db, context, row, asset_id, role, request):
    workspace_scope.require_role(context, workspace_scope.MUTATING_ROLES)
    link = db.get(IdentityReference, (row.id, asset_id, role))
    if not link:
        return row
    _claim(db, row, request.revision)
    db.delete(link)
    _snapshot(db, row, context.user_id); db.commit()
    return row


def allow_profile(db, context, row, profile_id, request, allow=True):
    workspace_scope.require_role(context, workspace_scope.MUTATING_ROLES)
    workspace_scope.require_profile(db, context, profile_id)
    link = db.get(IdentityAvailability, (row.id, profile_id))
    if bool(link) == allow:
        return row
    _claim(db, row, request.revision)
    if allow:
        db.add(IdentityAvailability(identity_profile_id=row.id, profile_id=profile_id))
    else:
        db.delete(link)
        default = db.get(ProfileIdentityDefault, profile_id)
        if default and default.identity_profile_id == row.id:
            db.delete(default)
    _snapshot(db, row, context.user_id); db.commit()
    return row


def blockers(row):
    reasons = []
    if not row.active:
        reasons.append('DISABLED')
    if row.visual_authorization == 'REVOKED' or row.voice_authorization == 'REVOKED':
        reasons.append('REVOKED')
    if row.visual_authorization not in ({'AUTHORIZED'} if row.classification == 'REAL' else {'AUTHORIZED', 'NOT_REQUIRED'}):
        reasons.append('VISUAL_AUTHORIZATION_REQUIRED')
    if row.commercial_use != 'ALLOWED':
        reasons.append('COMMERCIAL_USE_NOT_ALLOWED')
    return list(dict.fromkeys(reasons))


def selectable(db, workspace_id, profile_id, identity_id):
    from .tenancy import TenantContext
    context = TenantContext(user_id=None, workspace_id=workspace_id, role='viewer')
    workspace_scope.require_profile(db, context, profile_id)
    row = get(db, context, identity_id)
    if not db.scalar(select(IdentityAvailability.profile_id).where(IdentityAvailability.identity_profile_id==row.id,IdentityAvailability.profile_id==profile_id)):
        raise ValueError('Identity is not explicitly allowed for this Profile')
    reasons = blockers(row)
    if reasons:
        raise ValueError('Identity cannot start production: ' + ', '.join(reasons))
    return row


def default(db, context, profile_id):
    workspace_scope.require_profile(db, context, profile_id)
    row = db.get(ProfileIdentityDefault, profile_id)
    return dict(profile_id=profile_id, identity_profile_id=row.identity_profile_id if row else None)


def set_default(db, context, profile_id, identity_id):
    workspace_scope.require_role(context, workspace_scope.MUTATING_ROLES)
    workspace_scope.require_profile(db, context, profile_id)
    if identity_id is not None:
        get(db,context,identity_id)  # Reject foreign/missing IDs before writing even a provisional link.
    row = db.get(ProfileIdentityDefault, profile_id)
    if identity_id is None:
        if row: db.delete(row)
    elif not row:
        db.add(ProfileIdentityDefault(profile_id=profile_id, identity_profile_id=identity_id))
    else:
        row.identity_profile_id = identity_id
    db.flush()
    try:
        if identity_id is not None:selectable(db,context.workspace_id,profile_id,identity_id)
    except (ValueError,workspace_scope.TenantAccessDenied):
        db.rollback();raise
    db.commit()
    return default(db, context, profile_id)


def serialize(db, row):
    data = definition(db, row)
    refs = data['references']
    portrait = next((r for role in ('MASTER_IDENTITY', 'FACE', 'FULL_BODY', 'REFERENCE') for r in refs
                     if r['role'] == role and r['media_type'] == 'image'), None)
    data.update(created_at=row.created_at, updated_at=row.updated_at,
                portrait_url=f"/api/assets/{portrait['asset_id']}/preview" if portrait else None,
                selection_blockers=blockers(row),
                readiness=dict(references='CONFIGURED' if refs else 'NOT_CONFIGURED',
                               consent='READY' if not blockers(row) else 'BLOCKED',
                               **{k: 'CONFIGURED' if data['generation_config'].get(k) else 'NOT_CONFIGURED'
                                  for k in ('image', 'video', 'voice')}, validation='NOT_VALIDATED'))
    return data


def bind(db, workspace_id, profile_id, spec):
    """Resolve a NEW selection. Client snapshots/revisions never grant authorization."""
    result = dict(spec)
    mode = result.get('identity_mode', 'PROFILE_DEFAULT')
    identity_id = result.get('identity_profile_id')
    if mode == 'AUTO':
        raise ValueError('AUTO identity selection is reserved, not implemented')
    if mode == 'NONE' and identity_id is not None:
        raise ValueError('NONE identity selection cannot include an identity ID')
    if identity_id is not None:
        mode = 'EXPLICIT'
    elif mode == 'EXPLICIT':
        raise ValueError('Explicit identity selection requires an ID')
    elif mode == 'PROFILE_DEFAULT' and not result.get('identity_ref'):
        selected = db.get(ProfileIdentityDefault, profile_id)
        identity_id = selected.identity_profile_id if selected else None
    result.update(identity_mode=mode if identity_id is not None else 'NONE',
                  identity_profile_id=identity_id, identity_revision=None, identity_snapshot=None)
    if identity_id is not None:
        row = selectable(db, workspace_id, profile_id, identity_id)
        snapshot = definition(db, row)
        result.update(identity_revision=row.revision, identity_snapshot=snapshot)
    return result


def check_binding(db, workspace_id, profile_id, spec):
    if spec.get('identity_profile_id') is not None:
        selectable(db, workspace_id, profile_id, spec['identity_profile_id'])


def summary(db, row):
    if row.identity_profile_id is None:
        return None
    spec = json.loads(row.production_spec_json)
    frozen = spec.get('identity_snapshot') or {}
    current = db.scalar(select(IdentityProfile).where(IdentityProfile.id == row.identity_profile_id,
                                                    IdentityProfile.workspace_id == row.workspace_id))
    return dict(id=row.identity_profile_id, revision=row.identity_revision, display_name=frozen.get('display_name'),
                current_revision=current.revision if current else None, active=current.active if current else False,
                selection_blockers=blockers(current) if current else ['UNAVAILABLE'], validation='NOT_VALIDATED')


def asset_provenance(spec, capability):
    """Standard shape for a FUTURE writer at Asset.tags['generation']['identity']."""
    if capability not in {'image', 'video', 'voice'} or not spec.get('identity_profile_id') or not spec.get('identity_snapshot'):
        raise ValueError('A canonical frozen identity and generation capability are required')
    snapshot = spec['identity_snapshot']
    config = snapshot['generation_config'].get(capability)
    return dict(identity_profile_id=spec['identity_profile_id'], identity_revision=spec['identity_revision'],
                capability=capability, adapter=config,
                definition_hash=hashlib.sha256(json.dumps(snapshot, sort_keys=True).encode()).hexdigest(),
                reference_assets=[dict(asset_id=r['asset_id'], content_hash=r['content_hash'], role=r['role'])
                                  for r in snapshot['references']], validation='NOT_VALIDATED')


def qa_context(db, slot, asset):
    """Bind cache identity inputs without asserting visual similarity or running a provider."""
    try:brief = json.loads(slot.creative_brief_json or '{}')
    except (ValueError,TypeError):brief={}
    spec = brief.get('production_spec') or {} if isinstance(brief,dict) else {}
    try:tags = json.loads(asset.tags or '{}')
    except (ValueError,TypeError):tags={}
    generation = tags.get('generation', {}) if isinstance(tags, dict) else {}
    if not isinstance(generation,dict):generation={}
    provenance = generation.get('identity')
    if not isinstance(provenance,dict):provenance=None
    identity_id = spec.get('identity_profile_id') or (provenance or {}).get('identity_profile_id')
    if identity_id is None:
        return None  # Legacy receipt keys stay compatible.
    profile = db.get(Profile, slot.profile_id) if db else None
    current = db.scalar(select(IdentityProfile).where(IdentityProfile.id == identity_id,
                                                    IdentityProfile.workspace_id == profile.workspace_id).execution_options(populate_existing=True)) if profile else None
    return dict(selected=spec, generation=generation, current=definition(db, current) if current else 'UNAVAILABLE',
                identity_validation='NOT_VALIDATED')


def check_slot_binding(db, slot):
    brief=json.loads(slot.creative_brief_json or '{}')
    spec=brief.get('production_spec') or {} if isinstance(brief,dict) else {}
    if not spec.get('identity_profile_id'):
        return False
    profile=db.get(Profile,slot.profile_id)
    if not profile:
        raise ValueError('Identity production profile is unavailable')
    check_binding(db,profile.workspace_id,profile.id,spec)
    return True
