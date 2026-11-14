"""Directional, explicit same-Workspace coordination permissions."""
from __future__ import annotations
import json
from typing import Literal
from pydantic import BaseModel,ConfigDict,Field,field_validator
from sqlalchemy import select,update
from ..models import AuditEvent,ProfileRelationship
from . import workspace_scope

Mode=Literal['NATIVE_COLLAB','SAME_ASSET_SAME_MESSAGE','SAME_ASSET_VARIANT_COPY','DERIVATIVE_EDIT','SEPARATE_PRODUCTION']

class Settings(BaseModel):
    model_config=ConfigDict(extra='forbid')
    enabled:bool=False
    calendar_context_enabled:bool=False
    overlap:Literal['NONE','WEAK','PARTIAL','STRONG']='NONE'
    reuse_modes:list[Mode]=Field(default_factory=list,max_length=5)
    allowed_topics:list[str]=Field(default_factory=list,max_length=20)
    blocked_topics:list[str]=Field(default_factory=list,max_length=20)
    native_collaboration:bool=False
    notes:str=Field(default='',max_length=1500)

    @field_validator('reuse_modes','allowed_topics','blocked_topics')
    @classmethod
    def normalize(cls,values):
        if any(not x.strip() or len(x)>120 for x in values):raise ValueError('Invalid relationship topic/mode')
        return sorted(set(x.strip() for x in values))

class Create(Settings):
    source_profile_id:str
    target_profile_id:str

class Edit(Settings):
    revision:int=Field(ge=1)


def snapshot(row):
    return dict(id=row.id,workspace_id=row.workspace_id,source_profile_id=row.source_profile_id,target_profile_id=row.target_profile_id,
        enabled=row.enabled,calendar_context_enabled=row.calendar_context_enabled,overlap=row.overlap,
        reuse_modes=json.loads(row.reuse_modes_json),allowed_topics=json.loads(row.allowed_topics_json),
        blocked_topics=json.loads(row.blocked_topics_json),native_collaboration=row.native_collaboration,
        notes=row.notes,revision=row.revision)


def get(db,context,relationship_id):
    row=db.scalar(select(ProfileRelationship).where(ProfileRelationship.id==relationship_id,ProfileRelationship.workspace_id==context.workspace_id))
    if not row:raise workspace_scope.TenantAccessDenied('Relationship is outside Workspace')
    return row


def _owners(db,context,source,target):
    if source==target:raise ValueError('Self-relationships are not allowed')
    for pid in (source,target):workspace_scope.require_profile(db,context,pid)


def _values(request):
    data=request.model_dump(include=set(Settings.model_fields),exclude_unset=isinstance(request,Edit))
    for key in ('reuse_modes','allowed_topics','blocked_topics'):
        if key in data:data[key+'_json']=json.dumps(data.pop(key))
    return data


def create(db,context,request):
    workspace_scope.require_role(context,workspace_scope.MUTATING_ROLES)
    _owners(db,context,request.source_profile_id,request.target_profile_id)
    row=db.scalar(select(ProfileRelationship).where(ProfileRelationship.workspace_id==context.workspace_id,
        ProfileRelationship.source_profile_id==request.source_profile_id,ProfileRelationship.target_profile_id==request.target_profile_id))
    values=_values(request)
    if row:
        if any(getattr(row,key)!=value for key,value in values.items()):raise ValueError('Relationship already exists; edit with its revision')
        return row
    row=ProfileRelationship(workspace_id=context.workspace_id,source_profile_id=request.source_profile_id,target_profile_id=request.target_profile_id,**values)
    db.add(row);db.flush()
    workspace_scope.record_audit(db,context,action='relationship.created',entity_type='profile_relationship',entity_id=str(row.id),detail=snapshot(row))
    db.commit();return row


def edit(db,context,row,request):
    workspace_scope.require_role(context,workspace_scope.MUTATING_ROLES)
    row=get(db,context,row.id)
    _owners(db,context,row.source_profile_id,row.target_profile_id)
    values=_values(request)
    if row.revision!=request.revision:raise ValueError('Stale relationship revision')
    if all(getattr(row,k)==v for k,v in values.items()):return row
    changed=db.execute(update(ProfileRelationship).where(ProfileRelationship.id==row.id,ProfileRelationship.revision==request.revision)
        .values(**values,revision=ProfileRelationship.revision+1)).rowcount
    if not changed:raise ValueError('Stale relationship revision')
    db.refresh(row)
    workspace_scope.record_audit(db,context,action='relationship.updated',entity_type='profile_relationship',entity_id=str(row.id),detail=snapshot(row))
    db.commit();return row


def detail(db,context,row):
    row=get(db,context,row.id)
    events=db.scalars(select(AuditEvent).where(AuditEvent.workspace_id==context.workspace_id,
        AuditEvent.entity_type=='profile_relationship',AuditEvent.entity_id==str(row.id)).order_by(AuditEvent.id).limit(100)).all()
    return dict(**snapshot(row),created_at=row.created_at,updated_at=row.updated_at,
                history=[dict(id=e.id,actor=e.actor_user_id,action=e.action,detail=json.loads(e.detail_json),created_at=e.created_at) for e in events])
