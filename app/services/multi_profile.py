"""Bounded coordination evidence; execution stays in existing profile-owned sessions."""
from __future__ import annotations
import json
import re
import unicodedata
from datetime import datetime,timedelta,timezone
from sqlalchemy import select,or_
from sqlalchemy.orm import aliased
from ..models import (Asset,BrandKit,ContentSession,EditorialSlot,PipelineJob,Post,PostDistribution,Profile,ProfileRelationship,ProductionArtifact)
from . import profile_policy,profile_relationships,workspace_scope
from .time_utils import local_now,zone

GROUP='content_run_group'
EXCLUDED={'CANCELLED','REVIEW_REJECTED','REJECTED','ERROR','ARCHIVED'}


def tokens(text):
    text=unicodedata.normalize('NFKD',str(text).casefold())
    return {x for x in re.findall(r'[a-z0-9]+',''.join(c for c in text if not unicodedata.combining(c))) if len(x)>2}


def _topic_match(text,topics):
    return any(tokens(topic) and tokens(topic).issubset(tokens(text)) for topic in topics)


def brand_context(db,pid):
    row=db.get(BrandKit,pid)
    return dict(profile_id=pid,category=row.category,tagline=row.tagline,brand_voice=row.brand_voice) if row else dict(profile_id=pid)


def _timezone(db,pid):
    policy=profile_policy.get(db,pid)
    return (policy.audience_timezone or policy.timezone) if policy else 'Europe/Warsaw'


def _utc(db,pid,moment):
    return moment.replace(tzinfo=zone(_timezone(db,pid))).astimezone(timezone.utc).replace(tzinfo=None)


def calendar(db,pid,start,end,limit=100):
    posts=db.scalars(select(Post).where(Post.profile_id==pid,Post.publish_at>=start,Post.publish_at<end,
        Post.status.notin_(EXCLUDED),Post.review_state.notin_(['ARCHIVED','REJECTED'])).order_by(Post.publish_at,Post.id).limit(limit+1)).all()
    slots=db.scalars(select(EditorialSlot).where(EditorialSlot.profile_id==pid,EditorialSlot.scheduled_for>=start,
        EditorialSlot.scheduled_for<end,EditorialSlot.post_id.is_(None),EditorialSlot.status.notin_(EXCLUDED))
        .order_by(EditorialSlot.scheduled_for,EditorialSlot.id).limit(limit+1)).all()
    tz=zone(_timezone(db,pid))
    utc=lambda moment:moment.replace(tzinfo=tz).astimezone(timezone.utc).replace(tzinfo=None).isoformat()
    distributions={}
    for post_id,state,intended in db.execute(select(PostDistribution.post_id,PostDistribution.state,PostDistribution.intended_at).where(
        PostDistribution.profile_id==pid,PostDistribution.post_id.in_([p.id for p in posts])).limit((limit+1)*4)):
        distributions.setdefault(post_id,[]).append(dict(state=state,intended_at=intended.isoformat() if intended else None))
    values=[dict(kind='post',id=p.id,profile_id=pid,scheduled_for=p.publish_at.isoformat(),scheduled_utc=utc(p.publish_at),theme=p.category or p.title,format=p.format,status=p.status,
        review_state=p.review_state,distribution_states=distributions.get(p.id,[])) for p in posts]
    values += [dict(kind='slot',id=s.id,profile_id=pid,scheduled_for=s.scheduled_for.isoformat(),scheduled_utc=utc(s.scheduled_for),theme=s.theme,format=s.format,status=s.status) for s in slots]
    values.sort(key=lambda x:(x['scheduled_utc'],x['kind'],x['id']))
    return dict(profile_id=pid,timezone=_timezone(db,pid),items=values[:limit],truncated=len(values)>limit)


def _active(db,workspace_id,target_ids):
    source,target=aliased(Profile),aliased(Profile)
    return db.scalars(select(ProfileRelationship).join(source,source.id==ProfileRelationship.source_profile_id)
        .join(target,target.id==ProfileRelationship.target_profile_id).where(ProfileRelationship.workspace_id==workspace_id,
            ProfileRelationship.enabled.is_(True),or_(ProfileRelationship.source_profile_id.in_(target_ids),ProfileRelationship.target_profile_id.in_(target_ids)),source.workspace_id==workspace_id,target.workspace_id==workspace_id,
            source.active.is_(True),target.active.is_(True)).order_by(ProfileRelationship.id).limit(101)).all()


def _assets(db,pid):
    rows=db.scalars(select(Asset).where(Asset.profile_id==pid,Asset.ai_score>=55,Asset.media_type.in_(['image','video']),Asset.status.notin_(['REJECTED','ERROR']))
        .order_by(Asset.ai_score.desc(),Asset.id).limit(100)).all()
    out=[]
    for asset in rows:
        try:data=json.loads(asset.tags or '{}')
        except (ValueError,TypeError):continue
        vision=data.get('vision') if isinstance(data,dict) else None
        if not isinstance(vision,dict):continue
        out.append(dict(kind='asset',id=asset.id,profile_id=pid,content_hash=asset.content_hash,
                        topic=str(vision.get('subject') or '')+' '+' '.join(str(t) for t in vision.get('tags',[])),media_type=asset.media_type))
    return out


def snapshot(db,context,request,profiles):
    relationships=_active(db,context.workspace_id,[profile.id for profile in profiles])
    warnings=[]
    if len(relationships)>100:raise ValueError('Too many enabled relationships for bounded coordination; narrow the configuration')
    entries={}
    for profile in profiles:
        start=datetime.fromisoformat(request.start_date.isoformat()) if request.start_date else (local_now(_timezone(db,profile.id))+timedelta(days=1)).replace(hour=0,minute=0,second=0,microsecond=0)
        end=start+timedelta(days=request.horizon_days)
        own=calendar(db,profile.id,start,end,500)
        policy=profile_policy.get(db,profile.id);cap=max(1,int(policy.daily_post_cap if policy else 3))
        occupied={}
        for item in own['items']:
            day=item['scheduled_for'][:10];occupied[day]=occupied.get(day,0)+1
        capacity=0 if own['truncated'] else sum(max(0,cap-occupied.get((start+timedelta(days=d)).date().isoformat(),0)) for d in range(request.horizon_days))
        related=[]
        for relation in relationships:
            if relation.source_profile_id!=profile.id or not relation.calendar_context_enabled:continue
            # Convert the target planning window into the sibling's local wall clock.
            sibling=relation.target_profile_id
            begin=_utc(db,profile.id,start).replace(tzinfo=timezone.utc).astimezone(zone(_timezone(db,sibling))).replace(tzinfo=None)
            finish=_utc(db,profile.id,end).replace(tzinfo=timezone.utc).astimezone(zone(_timezone(db,sibling))).replace(tzinfo=None)
            evidence=calendar(db,sibling,begin,finish)
            related.append(dict(relationship=profile_relationships.snapshot(relation),calendar=evidence))
            if evidence['truncated']:warnings.append(dict(profile_id=profile.id,code='CALENDAR_CONTEXT_TRUNCATED',related_profile_id=sibling))
        entries[profile.id]=dict(profile_id=profile.id,start_date=start.date().isoformat(),horizon_days=request.horizon_days,
            daily_cap=cap,calendar_capacity=capacity,own_calendar=own,calendar_context=related)
    allocation={p.id:0 for p in profiles}
    order=sorted(allocation,key=lambda pid:(-entries[pid]['calendar_capacity'],pid))
    for _ in range(request.target_count):
        available=[pid for pid in order if allocation[pid]<entries[pid]['calendar_capacity'] or request.output_type!='SOCIAL_POST_CANDIDATE']
        if not available:break
        pid=min(available,key=lambda pid:(allocation[pid],order.index(pid)))
        allocation[pid]+=1
    if len(profiles)==1:allocation[profiles[0].id]=request.target_count
    opportunities=[]
    for relation in relationships:
        if relation.target_profile_id not in allocation or not allocation[relation.target_profile_id] or relation.overlap=='NONE':continue
        source=relation.source_profile_id;target=relation.target_profile_id
        sources=_assets(db,source)
        artifacts=db.scalars(select(ProductionArtifact).where(ProductionArtifact.workspace_id==context.workspace_id,
            ProductionArtifact.profile_id==source,ProductionArtifact.status.in_(['APPROVED','TO_PRODUCE','REVIEW']))
            .order_by(ProductionArtifact.id.desc()).limit(20)).all()
        sources += [dict(kind='artifact',id=a.id,profile_id=source,topic=a.title,artifact_type=a.artifact_type,content_item_id=a.content_item_id,revision=a.revision) for a in artifacts]
        for candidate in sources:
            topic=candidate['topic'];allowed=json.loads(relation.allowed_topics_json);blocked=json.loads(relation.blocked_topics_json)
            if _topic_match(topic,blocked) or (allowed and not _topic_match(topic,allowed)):continue
            if not tokens(topic)&tokens(request.brief):continue
            target_profile=db.get(Profile,target)
            target_brand=brand_context(db,target)
            if not allowed and not tokens(topic)&tokens(target_profile.description+' '+target_brand.get('category','')+' '+target_brand.get('tagline','')):continue
            if candidate['kind']=='artifact' and request.output_type!=candidate['artifact_type']:continue
            if candidate['kind']=='asset' and request.output_type!='SOCIAL_POST_CANDIDATE':continue
            if candidate['kind']=='asset':
                formats=profile_policy.allowed_formats(db,target)
                if candidate['media_type']=='video' and 'reel' not in formats:continue
                if candidate['media_type']=='image' and not {'photo','carousel'}&set(formats):continue
            for mode in json.loads(relation.reuse_modes_json):
                if mode=='SEPARATE_PRODUCTION':continue
                if candidate['kind']=='artifact' and mode!='DERIVATIVE_EDIT':continue
                if mode=='NATIVE_COLLAB' and not relation.native_collaboration:continue
                if mode=='SAME_ASSET_SAME_MESSAGE' and relation.overlap!='STRONG':continue
                if mode=='SAME_ASSET_SAME_MESSAGE':
                    a,b=db.get(Profile,source),db.get(Profile,target)
                    source_brand={k:v for k,v in brand_context(db,source).items() if k!='profile_id'}
                    target_message={k:v for k,v in target_brand.items() if k!='profile_id'}
                    source_policy=profile_policy.get(db,source);target_policy=profile_policy.get(db,target)
                    language_a=source_policy.language if source_policy else 'pl';language_b=target_policy.language if target_policy else 'pl'
                    if a.description!=b.description or a.tone_prompt!=b.tone_prompt or source_brand!=target_message or language_a!=language_b:continue
                opportunities.append(dict(source_profile_id=source,target_profile_id=target,relationship=profile_relationships.snapshot(relation),
                    mode=mode,source=candidate,status='PLANNING_ONLY',supported_now=False,
                    blocker='CAPABILITY_NOT_IMPLEMENTED' if mode=='NATIVE_COLLAB' else 'PROFILE_OWNED_MATERIALIZATION_NOT_IMPLEMENTED' if mode.startswith('SAME_ASSET') else 'DERIVATIVE_PRODUCTION_REQUIRED',
                    rationale='Explicit permitted topic overlap; target-profile fit, media rights and QA still require verification.',
                    message_adaptation_required=mode!='SAME_ASSET_SAME_MESSAGE',message_review_required=True,
                    incremental_production='TARGET_COPY_AND_QA' if mode.startswith('SAME_ASSET') else 'REQUIRES_PRODUCTION',
                    target_brand=brand_context(db,target)))
                if len(opportunities)>=60:break
            if len(opportunities)>=60:break
        if len(opportunities)>=60:
            warnings.append(dict(code='REUSE_EVIDENCE_TRUNCATED'));break
    workload={}
    for pid,count in allocation.items():
        own_media=min(count,len([a for a in _assets(db,pid) if tokens(a['topic'])&tokens(request.brief)])) if request.output_type=='SOCIAL_POST_CANDIDATE' else 0
        potential=min(count,len({(x['source']['kind'],x['source']['id']) for x in opportunities if x['target_profile_id']==pid}))
        workload[pid]=dict(allocated=count,own_library_outputs=own_media,new_production_required=max(0,count-own_media),
            potential_reuse_outputs=potential,executable_cross_profile_reuse=0,avoided_new_production=0,
            potential_avoided_new_production=min(potential,max(0,count-own_media)),
            estimate_basis='Bounded semantic inventory: own outputs are an upper bound; QA and multi-asset formats may require more production.')
    return dict(version=1,allocation=allocation,profiles=entries,reuse_opportunities=opportunities,workload=workload,
        requested_total=request.target_count,allocated_total=sum(allocation.values()),unallocated_count=request.target_count-sum(allocation.values()),
        calendar_feasible=sum(allocation.values())==request.target_count and all(allocation[pid]<=entries[pid]['calendar_capacity'] for pid in allocation) if request.output_type=='SOCIAL_POST_CANDIDATE' else True,media_feasibility='REQUIRES_QA_AND_PRODUCTION_VERIFICATION',
        warnings=warnings,observed_at=datetime.utcnow().isoformat())


def relationship_current(db,snapshot,workspace_id,permission=None):
    row=db.scalar(select(ProfileRelationship).where(ProfileRelationship.id==snapshot['id'],ProfileRelationship.workspace_id==workspace_id)
                  .execution_options(populate_existing=True))
    return bool(row and row.enabled and row.revision==snapshot['revision'] and
        (permission!='calendar' or row.calendar_context_enabled) and
        all(db.get(Profile,pid) and db.get(Profile,pid).workspace_id==workspace_id and db.get(Profile,pid).active for pid in (row.source_profile_id,row.target_profile_id)))


def evidence(db,session):
    request=json.loads(session.context_json or '{}')
    root=db.get(ContentSession,session.parent_session_id) if session.parent_session_id else session
    data=json.loads(root.context_json or '{}').get('_coordination')
    return data,(data or {}).get('profiles',{}).get(session.profile_id),request


def coordinate_plan(db,session,plan):
    data,entry,request=evidence(db,session)
    if not entry:return plan
    start=datetime.fromisoformat(entry['start_date']);end=start+timedelta(days=entry['horizon_days'])
    related=[];warnings=[]
    for context in entry['calendar_context']:
        relation=context['relationship']
        if not relationship_current(db,relation,request['workspace_id'],'calendar'):
            warnings.append(dict(code='RELATIONSHIP_CHANGED',relationship_id=relation['id']));continue
        # Re-read bounded permitted occupancy, including sibling plans committed earlier.
        sibling=context['calendar']['profile_id']
        begin=_utc(db,session.profile_id,start).replace(tzinfo=timezone.utc).astimezone(zone(_timezone(db,sibling))).replace(tzinfo=None)
        finish=_utc(db,session.profile_id,end).replace(tzinfo=timezone.utc).astimezone(zone(_timezone(db,sibling))).replace(tzinfo=None)
        related += [dict(item,relationship_id=relation['id']) for item in calendar(db,sibling,begin,finish)['items']]
    occupied={}
    own_items=calendar(db,session.profile_id,start,end,500)['items']
    for item in own_items:
        day=item['scheduled_for'][:10];occupied[day]=occupied.get(day,0)+1
    stored=[]
    tz=zone(_timezone(db,session.profile_id))
    def conflicts(moment,theme):
        utc=moment.replace(tzinfo=tz).astimezone(timezone.utc).replace(tzinfo=None)
        own=[dict(item,code='OWN_TIMING_COLLISION') for item in own_items if abs((utc-datetime.fromisoformat(item['scheduled_utc'])).total_seconds())<3600]
        return own+[dict(item,code='TIMING_COLLISION' if abs((utc-datetime.fromisoformat(item['scheduled_utc'])).total_seconds())<3600 else 'TOPIC_TIMING_OVERLAP')
                for item in related if abs((utc-datetime.fromisoformat(item['scheduled_utc'])).total_seconds())<3600 or
                (tokens(theme) and len(tokens(theme)&tokens(item['theme']))/max(1,len(tokens(theme)|tokens(item['theme'])))>=.65 and abs((utc-datetime.fromisoformat(item['scheduled_utc'])).total_seconds())<86400)]
    for slot in plan['slots']:
        original=datetime.fromisoformat(slot['scheduled_for']);clashes=conflicts(original,slot['theme'])
        chosen=original
        if clashes or occupied.get(original.date().isoformat(),0)>=entry['daily_cap']:
            from itertools import chain
            candidates=(original+timedelta(hours=h) for h in chain(range(1,entry['horizon_days']*24+1),range(-1,-entry['horizon_days']*24-1,-1)))
            chosen=next((t for t in candidates if start<=t<end and 7<=t.hour<=22 and occupied.get(t.date().isoformat(),0)<entry['daily_cap'] and not conflicts(t,slot['theme'])),None)
        if chosen is None:
            warnings.append(dict(code='COORDINATION_GAP',slot_key=slot['slot_key'],conflicts=clashes));continue
        occupied[chosen.date().isoformat()]=occupied.get(chosen.date().isoformat(),0)+1
        if clashes:warnings.append(dict(code='COORDINATION_ADJUSTED',slot_key=slot['slot_key'],original=original.isoformat(),suggested=chosen.isoformat(),conflicts=clashes))
        slot['scheduled_for']=chosen.isoformat()
        slot['creative_brief']['coordination']=dict(approval_required=True,calendar_considered=[c['calendar']['profile_id'] for c in entry['calendar_context'] if relationship_current(db,c['relationship'],request['workspace_id'],'calendar')],
            reuse_execution='NOT_IMPLEMENTED',target_brand=brand_context(db,session.profile_id))
        stored.append(slot)
    plan['slots']=stored;plan['coordination_warnings']=warnings
    return plan


def children(db,row):
    owner=db.get(Profile,row.profile_id)
    return db.scalars(select(ContentSession).join(Profile).where(ContentSession.parent_session_id==row.id,
        Profile.workspace_id==owner.workspace_id).order_by(ContentSession.profile_id)).all()


def _group_status(rows,data):
    statuses={row.status for row in rows}
    if 'RUNNING' in statuses:return 'RUNNING'
    if 'QUEUED' in statuses or 'PLANNED' in statuses or 'STRATEGY_READY' in statuses:return 'QUEUED'
    if 'WAITING_EXTERNAL' in statuses:return 'WAITING_EXTERNAL'
    if 'PAUSED' in statuses:return 'PAUSED'
    if 'WAITING_FOR_HUMAN' in statuses:return 'WAITING_FOR_HUMAN'
    if 'ERROR' in statuses or 'COMPLETED_WITH_GAPS' in statuses or data['unallocated_count']:return 'COMPLETED_WITH_GAPS'
    if statuses=={'CANCELLED'}:return 'CANCELLED'
    return 'DONE'


def refresh_group(db,row):
    if row.status in {'PAUSED','CANCELLED'}:return row
    data=json.loads(row.context_json)['_coordination']
    row.status=_group_status(children(db,row),data)
    db.commit();return row


def describe_group(db,row):
    from . import content_runs
    request=json.loads(row.context_json);data=request['_coordination']
    breakdown={child.profile_id:content_runs.describe(db,child) for child in children(db,row)}
    per_profile=[]
    for pid,count in data['allocation'].items():
        child=breakdown.get(pid)
        per_profile.append(dict(profile_id=pid,allocated=count,run_id=child['id'] if child else None,
            progress=child,workload=data['workload'][pid]))
    values=list(breakdown.values())
    counters={key:sum(v.get(key,0) for v in values) for key in ('artifact_count','total_slots','completed_slots','processing_slots','waiting_slots','failed_slots','media_ready','qa_passed','qa_failed','copy_ready','failed_count')}
    opportunities=[dict(item,eligible_now=relationship_current(db,item['relationship'],request['workspace_id'])) for item in data['reuse_opportunities']]
    return dict(**counters,id=row.id,session_id=row.id,workspace_id=request['workspace_id'],target_profile_ids=request['target_profile_ids'],
        brief=row.goal,output_type=request['output_type'],status=row.status if row.status in {'PAUSED','CANCELLED'} else _group_status(children(db,row),data),current_stage=next((v['current_stage'] for v in values if not v.get('automation_complete',False)), 'REVIEW'),
        requested_count=request['target_count'],allocation=data['allocation'],per_profile=per_profile,
        planned_count=sum(v['planned_count'] for v in values),review_ready=sum(v['review_ready'] for v in values),
        gap_count=data['unallocated_count']+sum(v['gap_count'] for v in values),
        partially_failed=bool(any(v['review_ready'] for v in values) and any(v.get('failed_count',0) or v['gap_count'] for v in values)),
        automation_complete=all(v.get('automation_complete',all(j['status'] in {'DONE','FAILED','CANCELLED'} for j in v['jobs'])) for v in values),
        reuse_opportunities=opportunities,coordination=data,
        reuse_decisions=[dict(profile_id=pid,mode='SEPARATE_PRODUCTION',supported_now=True,rationale='Execute the owning Profile pipeline; cross-profile materialization remains planning-only.',workload=data['workload'][pid]) for pid in data['allocation']],
        blockers=[dict(profile_id=pid,error=e['error']) for pid,v in breakdown.items() for e in v['errors'] if e.get('error')]+([dict(code='CALENDAR_CAPACITY_GAP',count=data['unallocated_count'])] if data['unallocated_count'] else []),
        jobs=[dict(j,profile_id=pid) for pid,v in breakdown.items() for j in v['jobs']],
        errors=[dict(e,profile_id=pid) for pid,v in breakdown.items() for e in v['errors']],
        calendar_warnings=data['warnings']+[dict(w,profile_id=child.profile_id) for child in children(db,row) for w in json.loads(child.plan_json).get('coordination_warnings',[])],
        review_ids=[i for v in values for i in v.get('review_ids',[])],slot_ids=[i for v in values for i in v.get('slot_ids',[])],
        production_artifact_ids=[i for v in values for i in v.get('production_artifact_ids',[])],
        artifact_ids=sorted({i for v in values for i in v.get('artifact_ids',[])}),created_at=row.created_at,updated_at=row.updated_at)


def control_group(db,row,action):
    from sqlalchemy import exists,update
    from . import job_queue
    rows=children(db,row);ids=[row.id]+[child.id for child in rows]
    if action=='resume' and row.status=='CANCELLED':raise ValueError('Cancelled runs cannot resume')
    if action=='pause' and row.status=='CANCELLED':return
    if action not in {'pause','resume','cancel'}:raise ValueError('Unknown Content Run action')
    state={'pause':'PAUSED','resume':'QUEUED','cancel':'CANCELLED'}[action]
    changed=db.execute(update(ContentSession).where(ContentSession.id==row.id,
        ~exists().where(PipelineJob.session_id.in_(ids),PipelineJob.status=='RUNNING')).values(status=state)).rowcount
    if not changed:db.rollback();raise ValueError('Stage is running; retry control after it completes')
    if row.status=='CANCELLED' and action=='pause':state='CANCELLED'
    db.execute(update(ContentSession).where(ContentSession.id.in_(ids),ContentSession.status!='CANCELLED').values(status=state))
    if action=='cancel':
        db.execute(update(PipelineJob).where(PipelineJob.session_id.in_(ids),PipelineJob.status.in_(['PENDING','WAITING_EXTERNAL'])).values(status='CANCELLED'))
    db.commit()
    if action=='resume':
        for child in rows:job_queue.refresh_session_status(db,child)
        refresh_group(db,row)


def validate_child(db,session,job):
    if not session.parent_session_id:return
    parent=db.get(ContentSession,session.parent_session_id)
    profile=db.get(Profile,session.profile_id)
    if not parent or parent.kind!=GROUP or not profile or not profile.active:raise ValueError('Invalid/inactive profile execution')
    request=json.loads(parent.context_json)
    owner=db.get(Profile,parent.profile_id)
    child=json.loads(session.context_json)
    if (not owner or owner.workspace_id!=request['workspace_id'] or parent.request_workspace_id!=request['workspace_id'] or profile.workspace_id!=request['workspace_id'] or profile.id not in request['target_profile_ids'] or
        child['target_profile_ids']!=[profile.id] or child['workspace_id']!=request['workspace_id'] or
        child['target_count']!=request['_coordination']['allocation'].get(profile.id) or job.profile_id!=profile.id):
        raise ValueError('Child Content Run ownership/allocation contract changed')
    if parent.status in {'PAUSED','CANCELLED'}:raise ValueError('Coordinating Content Run is paused/cancelled')
