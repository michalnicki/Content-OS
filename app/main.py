from __future__ import annotations
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
import asyncio
import base64
import hmac
import os
import hashlib
import json
import mimetypes
import uuid
from pathlib import Path
from urllib.parse import urlencode

from fastapi import Depends, FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.routing import APIRoute
from sqlalchemy.exc import IntegrityError
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from .database import Base, SessionLocal, engine, get_db
from .ingest import SUPPORTED_EXTS, ingest_path, scan_profile_folder
from .models import Asset, AuditEvent, BusinessEvent, ChatMessage, ContentSession, EditorialSlot, PipelineJob, PipelineStatus, Post, PostAsset, Profile, ProfilePolicy, PublicationAttempt, ReferenceItem, ReviewOption
from .schemas import (
    AIStatusOut, AssetOut, ChatMessageOut, ChatReplyOut, ChatRequest, AdvisorMessageRequest, AdvisorReplyOut,
    OnboardingProfileCreate, OnboardingWorkspaceCreate, OverviewOut, PostCreate, PostOut,
    PostUpdate, ProfileCreate, ProfileOut, ProfileUpdate, WorkspaceOut,
    ProviderConnectRequest, ProviderConnectionOut, ProviderConnectStartOut, ProviderReconnectRequest,
    ScanResult, StatusUpdate, SlotScheduleUpdate, ProfilePolicyOut, ProfilePolicyUpdate, ReviewOptionEdit, BusinessEventCreate, ReferenceItemCreate, AdPolicyUpdate, AdRecommendationDecision, AdCreativeCreate, AdPerformanceCreate, CampaignCreate, CampaignOut, CampaignUpdate, ComfyGenerateRequest, ComfyCollectRequest, BrandKitUpdate, BrandKitOut, BrandSuggestionRequest, ProviderResourceSelectRequest, LibraryReviewCreate, ManualCopySuggestRequest, UpdateSettingsRequest
)
from .seed import seed
from .services.tenancy import TenantAccessDenied, TenantContext, configured_fake_identity, resolve_context
from .services import workspace_scope, production_artifacts, content_runs, library_indexer, identities, identity_stills, visual_intelligence, visual_rubrics, multi_profile, profile_relationships, video_projects
from .services.previews import thumbnail_for
from .services.openai_copy import api_status, build_instructions, generate_reply
from .services.integrations import all_statuses, test_one
from .services import google_drive_api, meta_api, ai_quality, job_queue, performance_ingest, strategy_engine, session_planner, media_bridge, job_runner, comfy_collector, comfy_engine, comfyui_api, quality_orchestrator, copy_agent, review_service, scheduler, analytics_service, calendar_service, autonomy, embedding_service, system_health, readiness, mobile_review, db_migrations, profile_policy, video_intelligence, bootstrap, storage_retention, master_archive, publication_service, reference_library, ads_service, provider_connections, campaigns, command_center, advisor, brand_kit, manual_copy, facebook_history, meta_scheduling, distribution_service, prompt_agent, update_service, library_service
from .providers import is_fake_provider
from .providers.base import ProviderAdapterError
from .research import assess_trends, collect_research, provider_statuses
from .research.topics import build_topics

BASE_DIR = Path(__file__).resolve().parent

TENANT_GUARD_PUBLIC_PATHS = {"/api/health"}

class TenantScopedRoute(APIRoute):
    """Apply workspace membership + ownership checks after routing resolved path params."""

    def get_route_handler(self):
        original = super().get_route_handler()

        async def guarded(request: Request):
            if request.url.path.startswith("/api/") and request.url.path not in TENANT_GUARD_PUBLIC_PATHS:
                user_id, configured_workspace_id = configured_fake_identity()
                requested_workspace_id = request.headers.get(
                    "X-Workspace-ID", configured_workspace_id
                ).strip()
                with SessionLocal() as tenant_db:
                    try:
                        context = resolve_context(
                            tenant_db,
                            user_id=user_id,
                            workspace_id=requested_workspace_id,
                        )
                        workspace_scope.validate_request_ownership(
                            tenant_db,
                            context,
                            path_params=request.path_params,
                            query_profile_id=request.query_params.get("profile_id"),
                        )
                    except TenantAccessDenied as exc:
                        raise HTTPException(status_code=404, detail="Resource not found") from exc
            return await original(request)

        return guarded


async def _scheduler_loop():
    interval=max(10,int(os.getenv("CONTENT_OS_SCHEDULER_INTERVAL_SECONDS","30") or "30"))
    while True:
        try:
            with SessionLocal() as db:
                await asyncio.to_thread(scheduler.run_due_once,db,10)
        except asyncio.CancelledError:
            raise
        except Exception:
            pass
        await asyncio.sleep(interval)

async def _meta_reconcile_loop():
    interval=max(30,int(os.getenv("CONTENT_OS_META_RECONCILE_INTERVAL_SECONDS","120") or "120"))
    while True:
        try:
            with SessionLocal() as db:
                await asyncio.to_thread(distribution_service.reconcile_known,db)
        except asyncio.CancelledError:
            raise
        except Exception:
            pass
        await asyncio.sleep(interval)

async def _autonomy_loop():
    interval=max(2,int(os.getenv("CONTENT_OS_AUTONOMY_INTERVAL_SECONDS","5") or "5"))
    replenish_every=max(30,int(os.getenv("CONTENT_OS_REPLENISH_CHECK_SECONDS","120") or "120"))
    intelligence_every=max(300,int(os.getenv("CONTENT_OS_INTELLIGENCE_REFRESH_SECONDS","21600") or "21600"))
    replenish_elapsed=replenish_every
    intelligence_elapsed=intelligence_every
    while True:
        try:
            with SessionLocal() as db:
                if replenish_elapsed>=replenish_every:
                    await asyncio.to_thread(autonomy.ensure_replenishment,db)
                    replenish_elapsed=0
                if autonomy.enabled() and intelligence_elapsed>=intelligence_every:
                    await asyncio.to_thread(autonomy.refresh_intelligence,db)
                    intelligence_elapsed=0
                await asyncio.to_thread(autonomy.tick,db,operator_only=not autonomy.enabled())
        except asyncio.CancelledError:
            raise
        except Exception:
            pass
        await asyncio.sleep(interval)
        replenish_elapsed+=interval
        intelligence_elapsed+=interval

async def _master_archive_loop():
    interval=max(30,int(os.getenv("CONTENT_OS_MASTER_ARCHIVE_INTERVAL_SECONDS","120") or "120"))
    while True:
        try:
            with SessionLocal() as db:
                await asyncio.to_thread(master_archive.archive_next,db,2)
        except asyncio.CancelledError:
            raise
        except Exception:
            pass
        await asyncio.sleep(interval)

async def _telegram_review_loop():
    interval=max(2,int(os.getenv("CONTENT_OS_TELEGRAM_REVIEW_INTERVAL_SECONDS","4") or "4"))
    while True:
        try:
            with SessionLocal() as db:
                await asyncio.to_thread(mobile_review.poll_callbacks,db,1)
                await asyncio.to_thread(mobile_review.send_next,db)
        except asyncio.CancelledError:
            raise
        except Exception:
            pass
        await asyncio.sleep(interval)

@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    db_migrations.apply(engine)
    with SessionLocal() as db:
        seed(db)
        publication_service.recover_interrupted(db)
        content_runs.recover(db)
        library_indexer.recover(db)
    tasks=[]
    if scheduler.enabled():
        tasks.append(asyncio.create_task(_scheduler_loop()))
    if os.getenv("CONTENT_OS_META_RECONCILE_ENABLED","true").strip().lower() in {"1","true","yes"}:
        tasks.append(asyncio.create_task(_meta_reconcile_loop()))
    if os.getenv("CONTENT_OS_PIPELINE_WORKER_ENABLED","true").lower() in {"1","true","yes"}:
        tasks.append(asyncio.create_task(_autonomy_loop()))
    if mobile_review.enabled():
        tasks.append(asyncio.create_task(_telegram_review_loop()))
    if master_archive.enabled():
        tasks.append(asyncio.create_task(_master_archive_loop()))
    try:
        yield
    finally:
        for task in tasks:
            task.cancel()
        for task in tasks:
            try:
                await task
            except asyncio.CancelledError:
                pass

app = FastAPI(title="Content OS", version="0.4.0-dev", lifespan=lifespan)
app.router.route_class = TenantScopedRoute


@app.middleware("http")
async def preview_basic_auth(request:Request,call_next):
    enabled=os.getenv("CONTENT_OS_PREVIEW_AUTH_ENABLED","").strip().lower() in {"1","true","yes"}
    if not enabled or request.url.path=="/api/health":
        return await call_next(request)
    expected_user=os.getenv("CONTENT_OS_PREVIEW_USER","")
    expected_password=os.getenv("CONTENT_OS_PREVIEW_PASSWORD","")
    if not expected_user or not expected_password:
        return JSONResponse({"detail":"Preview auth is enabled but credentials are not configured"},status_code=503)
    header=request.headers.get("authorization","")
    if header.lower().startswith("basic "):
        try:
            raw=base64.b64decode(header.split(" ",1)[1]).decode("utf-8")
            user,password=raw.split(":",1)
            if hmac.compare_digest(user,expected_user) and hmac.compare_digest(password,expected_password):
                return await call_next(request)
        except Exception:
            pass
    return Response(
        status_code=401,
        headers={"WWW-Authenticate":'Basic realm="Content OS Preview"'},
    )
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

@app.get("/", response_class=HTMLResponse)
def dashboard(request: Request):
    return templates.TemplateResponse(request=request, name="dashboard.html", context={})

@app.get("/demo", response_class=HTMLResponse)
def presentation_demo(request: Request):
    """Static, account-free product showcase. It never mutates production data."""
    return templates.TemplateResponse(request=request, name="demo.html", context={})


@app.get("/api/health")
def health():
    return {
        "ok": True,
        "version": "0.4.0-dev",
        "runtime_sha": update_service.RUNTIME_SHA,
        "time": datetime.utcnow().isoformat(),
    }


@app.get("/api/system/update")
def system_update_status(refresh_remote: bool = False):
    return update_service.status(refresh_remote=refresh_remote)


@app.patch("/api/system/update/settings")
def system_update_settings(payload: UpdateSettingsRequest):
    return update_service.set_settings(
        auto_update_on_start=payload.auto_update_on_start,
        background_auto_update=payload.background_auto_update,
    )


@app.post("/api/system/update/apply")
def system_update_apply():
    try:
        return update_service.launch_update()
    except RuntimeError as exc:
        raise HTTPException(409, str(exc)) from exc


def current_tenant(request: Request, db: Session = Depends(get_db)) -> TenantContext:
    user_id, configured_workspace_id = configured_fake_identity()
    requested_workspace_id = request.headers.get("X-Workspace-ID", configured_workspace_id).strip()
    try:
        return resolve_context(db, user_id=user_id, workspace_id=requested_workspace_id)
    except TenantAccessDenied as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc

@app.get("/api/profiles", response_model=list[ProfileOut])
def list_profiles(
    db: Session = Depends(get_db),
    context: TenantContext = Depends(current_tenant),
):
    return workspace_scope.list_profiles(db, context)


@app.get("/api/onboarding/workspaces", response_model=list[WorkspaceOut])
def onboarding_workspaces(
    db: Session = Depends(get_db), context: TenantContext = Depends(current_tenant),
):
    return workspace_scope.list_actor_workspaces(db, context)


@app.post("/api/onboarding/workspaces", response_model=WorkspaceOut, status_code=201)
def onboarding_create_workspace(
    payload: OnboardingWorkspaceCreate,
    db: Session = Depends(get_db), context: TenantContext = Depends(current_tenant),
):
    try:
        return workspace_scope.create_workspace(db, context, name=payload.name)
    except (TenantAccessDenied, ValueError) as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/onboarding/profiles", response_model=ProfileOut, status_code=201)
def onboarding_create_profile(
    payload: OnboardingProfileCreate,
    db: Session = Depends(get_db), context: TenantContext = Depends(current_tenant),
):
    profile_id = f"profile_{uuid.uuid4().hex[:12]}"
    try:
        return workspace_scope.create_profile(
            db, context, id=profile_id, name=payload.name.strip(),
            profile_type=payload.profile_type, description=payload.description.strip(),
        )
    except (TenantAccessDenied, ValueError) as exc:
        raise HTTPException(400, str(exc)) from exc


@app.get("/api/profiles/{profile_id}/brand-kit", response_model=BrandKitOut)
def get_brand_kit(
    profile_id: str,
    db: Session = Depends(get_db),
    context: TenantContext = Depends(current_tenant),
):
    row=brand_kit.get(db,context,profile_id)
    return brand_kit.serialize(row,profile_id)


@app.put("/api/profiles/{profile_id}/brand-kit", response_model=BrandKitOut)
def update_brand_kit(
    profile_id: str,
    payload: BrandKitUpdate,
    db: Session = Depends(get_db),
    context: TenantContext = Depends(current_tenant),
):
    row=brand_kit.upsert(db,context,profile_id,payload.model_dump())
    return brand_kit.serialize(row,profile_id)


@app.post("/api/profiles/{profile_id}/copy/suggest")
def suggest_manual_post_copy(
    profile_id: str, payload: ManualCopySuggestRequest,
    db: Session = Depends(get_db),
    context: TenantContext = Depends(current_tenant),
):
    workspace_scope.require_profile(db, context, profile_id)
    workspace_scope.require_role(context, workspace_scope.MUTATING_ROLES)
    try:
        return manual_copy.suggest(
            db, profile_id, payload.topic, payload.existing_copy, payload.asset_id
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    except RuntimeError as exc:
        raise HTTPException(503, str(exc))


@app.post("/api/brand-kit/suggest", response_model=BrandKitOut)
def suggest_brand_kit(payload: BrandSuggestionRequest):
    return brand_kit.suggest(
        category=payload.category,name=payload.name,description=payload.description
    )


@app.get("/api/workspaces/{workspace_id}/command-center")
def workspace_command_center(
    workspace_id: str, db: Session = Depends(get_db), context: TenantContext = Depends(current_tenant),
):
    if workspace_id != context.workspace_id:
        raise HTTPException(404, "Workspace not found")
    return command_center.build(db, context)

@app.get("/api/workspaces/{workspace_id}/advisor/{profile_id}/threads")
def advisor_threads(workspace_id: str, profile_id: str,
                    db: Session=Depends(get_db), context: TenantContext=Depends(current_tenant)):
    if workspace_id!=context.workspace_id:
        raise HTTPException(404,"Workspace not found")
    return [{"id":x.id,"title":x.title,"created_at":x.created_at,
             "updated_at":x.updated_at} for x in advisor.threads(db,context,profile_id)]


@app.post("/api/workspaces/{workspace_id}/advisor/{profile_id}/threads")
def advisor_create_thread(workspace_id: str, profile_id: str,
                          db: Session=Depends(get_db), context: TenantContext=Depends(current_tenant)):
    if workspace_id!=context.workspace_id:
        raise HTTPException(404,"Workspace not found")
    x=advisor.create_thread(db,context,profile_id)
    return {"id":x.id,"title":x.title}


@app.patch("/api/workspaces/{workspace_id}/advisor/{profile_id}/threads/{thread_id}")
def advisor_rename_thread(workspace_id: str, profile_id: str, thread_id: str, payload: dict,
                          db: Session=Depends(get_db), context: TenantContext=Depends(current_tenant)):
    if workspace_id!=context.workspace_id:
        raise HTTPException(404,"Workspace not found")
    try:
        x=advisor.rename_thread(db,context,profile_id,thread_id,str(payload.get("title") or ""))
    except ValueError as exc:
        raise HTTPException(422,str(exc))
    return {"id":x.id,"title":x.title}


@app.get("/api/workspaces/{workspace_id}/advisor/{profile_id}/threads/{thread_id}")
def advisor_thread_history(workspace_id: str, profile_id: str, thread_id: str,
                           db: Session=Depends(get_db), context: TenantContext=Depends(current_tenant)):
    if workspace_id!=context.workspace_id:
        raise HTTPException(404,"Workspace not found")
    rows=advisor.thread_history(db,context,profile_id,thread_id)
    return [ChatMessageOut.model_validate(row) for row in rows]


@app.get("/api/workspaces/{workspace_id}/advisor/{profile_id}", response_model=list[ChatMessageOut])
def advisor_history(
    workspace_id: str, profile_id: str, limit: int = Query(60, ge=1, le=100),
    db: Session = Depends(get_db), context: TenantContext = Depends(current_tenant),
):
    if workspace_id != context.workspace_id:
        raise HTTPException(404, "Workspace not found")
    return advisor.history(db, context, profile_id, limit=limit)

@app.post("/api/workspaces/{workspace_id}/advisor/{profile_id}", response_model=AdvisorReplyOut)
def advisor_message(
    workspace_id: str, profile_id: str, payload: AdvisorMessageRequest,
    db: Session = Depends(get_db), context: TenantContext = Depends(current_tenant),
):
    if workspace_id != context.workspace_id:
        raise HTTPException(404, "Workspace not found")
    try:
        return advisor.reply(db, context, profile_id, payload.message)
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc


@app.post("/api/workspaces/{workspace_id}/advisor/{profile_id}/stream")
def advisor_message_stream(
    workspace_id: str, profile_id: str, payload: AdvisorMessageRequest,
    db: Session = Depends(get_db), context: TenantContext = Depends(current_tenant),
    thread_id: str | None = Query(None, max_length=36),
):
    if workspace_id != context.workspace_id:
        raise HTTPException(404, "Workspace not found")
    workspace_scope.require_role(context, workspace_scope.MUTATING_ROLES)
    workspace_scope.require_profile(db, context, profile_id)
    if thread_id:
        advisor.thread(db, context, profile_id, thread_id)

    def events():
        try:
            for event in advisor.stream_reply(db, context, profile_id, payload.message, thread_id):
                yield json.dumps(event, ensure_ascii=False) + "\n"
        except Exception as exc:
            detail = str(exc) if isinstance(exc, (RuntimeError, ValueError)) else "Model nie zakończył odpowiedzi. Sprawdź log Content OS."
            yield json.dumps({"type": "error", "message": detail}, ensure_ascii=False) + "\n"

    return StreamingResponse(events(), media_type="application/x-ndjson",
                             headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


@app.post("/api/workspaces/{workspace_id}/campaigns", response_model=CampaignOut, status_code=201)
def create_campaign(
    workspace_id: str, payload: CampaignCreate, db: Session = Depends(get_db), context: TenantContext = Depends(current_tenant),
):
    if workspace_id != context.workspace_id:
        raise HTTPException(404, "Workspace not found")
    try:
        return campaigns.serialize(campaigns.create_campaign(db, context, **payload.model_dump()))
    except workspace_scope.TenantAccessDenied as exc:
        raise HTTPException(404, "Profile not found") from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.get("/api/workspaces/{workspace_id}/campaigns", response_model=list[CampaignOut])
def list_campaigns(
    workspace_id: str, profile_id: str | None = None, db: Session = Depends(get_db), context: TenantContext = Depends(current_tenant),
):
    if workspace_id != context.workspace_id:
        raise HTTPException(404, "Workspace not found")
    try:
        return [campaigns.serialize(row) for row in campaigns.list_campaigns(db, context, profile_id=profile_id)]
    except workspace_scope.TenantAccessDenied as exc:
        raise HTTPException(404, "Profile not found") from exc


@app.get("/api/campaigns/{campaign_id}", response_model=CampaignOut)
def campaign_detail(campaign_id: int, db: Session = Depends(get_db), context: TenantContext = Depends(current_tenant)):
    row = campaigns.get_campaign(db, context, campaign_id)
    if not row:
        raise HTTPException(404, "Campaign not found")
    return campaigns.serialize(row)


@app.patch("/api/campaigns/{campaign_id}", response_model=CampaignOut)
def update_campaign(campaign_id: int, payload: CampaignUpdate, db: Session = Depends(get_db), context: TenantContext = Depends(current_tenant)):
    try:
        return campaigns.serialize(campaigns.update_campaign(db, context, campaign_id, **payload.model_dump(exclude_unset=True)))
    except workspace_scope.TenantAccessDenied as exc:
        raise HTTPException(404, "Campaign not found") from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/campaigns/{campaign_id}/archive", response_model=CampaignOut)
def archive_campaign(campaign_id: int, db: Session = Depends(get_db), context: TenantContext = Depends(current_tenant)):
    try:
        return campaigns.serialize(campaigns.update_campaign(db, context, campaign_id, status="ARCHIVED"))
    except workspace_scope.TenantAccessDenied as exc:
        raise HTTPException(404, "Campaign not found") from exc


@app.get("/api/campaigns/{campaign_id}/summary")
def campaign_summary(campaign_id: int, db: Session = Depends(get_db), context: TenantContext = Depends(current_tenant)):
    try:
        return campaigns.summary(db, context, campaign_id)
    except workspace_scope.TenantAccessDenied as exc:
        raise HTTPException(404, "Campaign not found") from exc

def serialize_post(post: Post) -> PostOut:
    assets = [link.asset for link in sorted(post.asset_links, key=lambda x: x.position)]
    try:
        platforms = json.loads(post.platforms or "[]")
    except json.JSONDecodeError:
        platforms = []
    return PostOut(
        id=post.id, profile_id=post.profile_id, campaign_id=post.campaign_id, title=post.title, format=post.format,
        category=post.category, content_tier=post.content_tier, caption=post.caption, platforms=platforms,
        status=post.status, publish_at=post.publish_at, published_at=post.published_at,
        created_at=post.created_at, assets=[AssetOut.model_validate(a) for a in assets],
        review_state=post.review_state,
        distributions=[distribution_service.serialize(x) for x in post.distributions],
        meta_scheduled=any(x.state == "REMOTE_SCHEDULED" for x in post.distributions),
    )

@app.post("/api/profiles", response_model=ProfileOut, status_code=201)
def create_profile(
    payload: ProfileCreate,
    db: Session = Depends(get_db),
    context: TenantContext = Depends(current_tenant),
):
    try:
        return workspace_scope.create_profile(db, context, **payload.model_dump())
    except TenantAccessDenied as exc:
        raise HTTPException(403, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc

@app.patch("/api/profiles/{profile_id}", response_model=ProfileOut)
def update_profile(
    profile_id: str,
    payload: ProfileUpdate,
    db: Session = Depends(get_db),
    context: TenantContext = Depends(current_tenant),
):
    try:
        changes = payload.model_dump(exclude_unset=True)
        changes = {
            key: value.strip() if isinstance(value, str) else value
            for key, value in changes.items()
        }
        return workspace_scope.update_profile(db, context, profile_id, **changes)
    except TenantAccessDenied as exc:
        raise HTTPException(404, "Profile not found") from exc

@app.get("/api/posts", response_model=list[PostOut])
def list_posts(profile_id: str | None = None, status: str | None = None, limit: int = Query(100, ge=1, le=500), db: Session = Depends(get_db), context: TenantContext = Depends(current_tenant)):
    stmt = select(Post).join(Profile).where(Profile.workspace_id == context.workspace_id).options(
        selectinload(Post.asset_links).selectinload(PostAsset.asset)
    ).order_by(Post.publish_at.is_(None), Post.publish_at, Post.created_at.desc()).limit(limit)
    if profile_id:
        stmt = stmt.where(Post.profile_id == profile_id)
    if status:
        stmt = stmt.where(Post.status == status)
    return [serialize_post(p) for p in db.scalars(stmt).unique().all()]

@app.get("/api/posts/{post_id}", response_model=PostOut)
def get_post_detail(
    post_id: int,
    db: Session = Depends(get_db),
    context: TenantContext = Depends(current_tenant),
):
    # A fresh, workspace-scoped read before a potentially external publish call.
    post = db.scalar(select(Post).join(Profile).where(
        Post.id == post_id, Profile.workspace_id == context.workspace_id,
    ).options(selectinload(Post.asset_links).selectinload(PostAsset.asset)))
    if not post:
        raise HTTPException(404, "Post not found")
    return serialize_post(post)

@app.post("/api/posts", response_model=PostOut)
def create_post(payload: PostCreate, db: Session = Depends(get_db), context: TenantContext = Depends(current_tenant)):
    workspace_scope.require_role(context, workspace_scope.MUTATING_ROLES)
    if not workspace_scope.get_profile(db, context, payload.profile_id):
        raise HTTPException(404, "Profile not found")
    if payload.campaign_id is not None:
        campaign = campaigns.get_campaign(db, context, payload.campaign_id)
        if not campaign or campaign.profile_id != payload.profile_id:
            raise HTTPException(404, "Campaign not found")
    post = Post(
        profile_id=payload.profile_id, campaign_id=payload.campaign_id, title=payload.title, format=payload.format,
        category=payload.category, content_tier=payload.content_tier, caption=payload.caption,
        platforms=json.dumps(payload.platforms, ensure_ascii=False),
        status=PipelineStatus.WAITING_FOR_HUMAN.value, publish_at=payload.publish_at
    )
    db.add(post)
    db.flush()
    for position, asset_id in enumerate(payload.asset_ids):
        asset = workspace_scope.get_asset(db, context, asset_id)
        if not asset or asset.profile_id != payload.profile_id:
            db.rollback()
            raise HTTPException(404, f"Asset {asset_id} not found in this profile")
        db.add(PostAsset(post_id=post.id, asset_id=asset_id, position=position))
    if distribution_service.facebook(post):
        distribution_service.ensure(db, post)
    db.commit()
    post = db.scalar(select(Post).where(Post.id == post.id).options(
        selectinload(Post.asset_links).selectinload(PostAsset.asset)
    ))
    return serialize_post(post)

@app.post("/api/posts/{post_id}/duplicate", response_model=PostOut)
def duplicate_post(post_id: int, db: Session = Depends(get_db), context: TenantContext = Depends(current_tenant)):
    workspace_scope.require_role(context, workspace_scope.MUTATING_ROLES)
    source = workspace_scope.get_post(db, context, post_id)
    if not source:
        raise HTTPException(404, "Post not found")
    clone = Post(profile_id=source.profile_id, campaign_id=source.campaign_id, title=source.title,
                 caption=source.caption, format=source.format, category=source.category,
                 content_tier=source.content_tier, platforms=source.platforms,
                 status="WAITING_FOR_HUMAN", review_state="IN_REVIEW")
    db.add(clone)
    db.flush()
    for link in source.asset_links:
        db.add(PostAsset(post_id=clone.id, asset_id=link.asset_id, position=link.position))
    db.commit()
    return serialize_post(clone)


@app.post("/api/posts/{post_id}/archive")
def archive_post(post_id: int, db: Session = Depends(get_db), context: TenantContext = Depends(current_tenant)):
    workspace_scope.require_role(context, workspace_scope.MUTATING_ROLES)
    post = workspace_scope.get_post(db, context, post_id)
    if not post:
        raise HTTPException(404, "Post not found")
    row = distribution_service.get(db, post)
    if row and row.state in {"REMOTE_SCHEDULED", "UNKNOWN", "PUBLISHING"}:
        raise HTTPException(409, "Anuluj lub synchronizuj publikację przed archiwizacją.")
    post.review_state, post.status = "ARCHIVED", "ARCHIVED"
    db.commit()
    return {"post_id": post.id, "status": post.status}


@app.patch("/api/posts/{post_id}", response_model=PostOut)
def update_post(post_id: int, payload: PostUpdate, db: Session = Depends(get_db), context: TenantContext = Depends(current_tenant)):
    post = workspace_scope.get_post(db, context, post_id)
    if not post:
        raise HTTPException(404, "Post not found")
    workspace_scope.require_role(context, workspace_scope.MUTATING_ROLES)
    row = distribution_service.get(db, post)
    if row and (row.remote_id or row.state in distribution_service.BLOCKED or row.state == "PUBLISHED"):
        raise HTTPException(409, "Ten post ma historię Meta. Zduplikuj go do edycji; termin zmień w Kalendarzu.")
    if payload.publish_at is not None and post.review_state == "APPROVED":
        raise HTTPException(409, "Użyj zmiany terminu w Kalendarzu.")
    post.review_state, post.status = "IN_REVIEW", "WAITING_FOR_HUMAN"
    if payload.title is not None:
        post.title = payload.title.strip()
    if payload.category is not None:
        post.category = payload.category.strip()
    if payload.content_tier is not None:
        post.content_tier = payload.content_tier
    if payload.caption is not None:
        post.caption = payload.caption
    if payload.platforms is not None:
        post.platforms = json.dumps(payload.platforms, ensure_ascii=False)
    if payload.publish_at is not None:
        post.publish_at = payload.publish_at
    db.commit()
    post = db.scalar(select(Post).where(Post.id == post_id).options(
        selectinload(Post.asset_links).selectinload(PostAsset.asset)
    ))
    return serialize_post(post)

@app.patch("/api/posts/{post_id}/status", response_model=PostOut)
def update_status(post_id: int, payload: StatusUpdate, db: Session = Depends(get_db), context: TenantContext = Depends(current_tenant)):
    workspace_scope.require_role(context, workspace_scope.MUTATING_ROLES)
    if payload.status not in {"APPROVED", "WAITING_FOR_HUMAN", "REJECTED", "SCHEDULED"}:
        raise HTTPException(409, "Provider state is read-only; use publication actions or reconciliation")
    post = workspace_scope.get_post(db, context, post_id)
    if not post:
        raise HTTPException(404, "Post not found")
    row = distribution_service.get(db, post)
    if row and (row.remote_id or row.state in distribution_service.BLOCKED):
        raise HTTPException(409, "Najpierw anuluj lub synchronizuj obiekt Meta.")
    post.review_state = {"APPROVED": "APPROVED", "SCHEDULED": "APPROVED",
                         "REJECTED": "REJECTED", "WAITING_FOR_HUMAN": "IN_REVIEW"}[payload.status]
    post.status = "APPROVED" if post.review_state == "APPROVED" else payload.status
    if distribution_service.facebook(post):
        row = distribution_service.ensure(db, post)
        row.state = "LOCAL_PLANNED" if post.publish_at else "UNSCHEDULED"
    db.commit()
    if post.review_state == "APPROVED" and post.publish_at and distribution_service.facebook(post):
        try:
            distribution_service.schedule(db, post)
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(502, str(exc)) from exc
    elif payload.status == "SCHEDULED" and not distribution_service.facebook(post):
        post.status = "SCHEDULED"
        db.commit()
    return serialize_post(post)


@app.get("/api/library/{profile_id}/browse")
def browse_library(
    profile_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(60, ge=12, le=200),
    search: str = Query("", max_length=200),
    media_type: str = Query("all"),
    source: str = Query("all"),
    analysis: str = Query("all"),
    min_quality: float | None = Query(None, ge=0, le=100),
    rubric_id: str = Query(""),
    sort: str = Query("newest"),
    db: Session = Depends(get_db),
    context: TenantContext = Depends(current_tenant),
):
    workspace_scope.require_profile(db, context, profile_id)
    filters = [Asset.profile_id == profile_id]
    q = search.strip()
    if q:
        pattern = "%" + q + "%"
        filters.append(or_(Asset.filename.ilike(pattern), Asset.tags.ilike(pattern), Asset.source.ilike(pattern)))
    if media_type in {"image", "video"}:
        filters.append(Asset.media_type == media_type)
    if source == "drive":
        filters.append(Asset.source.ilike("%google_drive%"))
    elif source == "generated":
        filters.append(Asset.source.ilike("%comfy%"))
    elif source == "local":
        filters.append(~Asset.source.ilike("%google_drive%"))
        filters.append(~Asset.source.ilike("%comfy%"))
    if analysis == "ready":
        filters.append(Asset.ai_score.is_not(None))
    elif analysis == "pending":
        filters.append(Asset.ai_score.is_(None))
    if min_quality is not None:
        filters.append(Asset.ai_score >= min_quality)
    if rubric_id in {"GENERAL_PHOTO", "SOCIAL_COVER", "AD_CREATIVE"}:
        filters.append(Asset.visual_rubric_id == rubric_id)
        filters.append(Asset.ai_score.is_not(None))
    total = db.scalar(select(func.count(Asset.id)).where(*filters)) or 0
    order = Asset.created_at.desc()
    if sort == "quality":
        order = Asset.ai_score.desc().nullslast()
    elif sort == "name":
        order = Asset.filename.asc()
    rows = db.scalars(
        select(Asset).where(*filters).order_by(order, Asset.id.desc())
        .offset((page - 1) * page_size).limit(page_size)
    ).all()
    return {
        "items": [AssetOut.model_validate(row).model_dump(mode="json") for row in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": max(1, (total + page_size - 1) // page_size),
    }


@app.get("/api/assets/{asset_id}/usage")
def asset_usage_summary(
    asset_id: int,
    db: Session = Depends(get_db),
    context: TenantContext = Depends(current_tenant),
):
    asset = workspace_scope.require_asset(db, context, asset_id)
    count = db.scalar(
        select(func.count(func.distinct(PostAsset.post_id))).where(PostAsset.asset_id == asset.id)
    ) or 0
    last = db.scalar(
        select(Post).join(PostAsset, PostAsset.post_id == Post.id)
        .where(PostAsset.asset_id == asset.id)
        .order_by(Post.created_at.desc(), Post.id.desc()).limit(1)
    )
    last_at = (last.publish_at or last.created_at).isoformat() if last else None
    return {"asset_id": asset.id, "post_use_count": count, "last_used_at": last_at}


@app.post("/api/ingest/{profile_id}/upload")
def upload_profile_media(
    profile_id: str,
    files: list[UploadFile] = File(...),
    db: Session = Depends(get_db),
    context: TenantContext = Depends(current_tenant),
):
    workspace_scope.require_role(context, workspace_scope.MUTATING_ROLES)
    profile = workspace_scope.require_profile(db, context, profile_id)
    media_root = Path(os.getenv("CONTENT_OS_MEDIA_ROOT", "./media")).resolve()
    profile_root = (media_root / (profile.media_folder or profile.id)).resolve()
    try:
        profile_root.relative_to(media_root)
    except ValueError as exc:
        raise HTTPException(400, "Profile media folder must stay inside CONTENT_OS_MEDIA_ROOT") from exc
    upload_root = profile_root / "uploads"
    upload_root.mkdir(parents=True, exist_ok=True)
    saved, rejected, imported = [], [], []
    for upload in files[:100]:
        original = Path(upload.filename or "").name
        ext = Path(original).suffix.lower()
        if not original or ext not in SUPPORTED_EXTS:
            rejected.append(original or "unnamed")
            continue
        target = upload_root / (uuid.uuid4().hex[:12] + "_" + original)
        size = 0
        with target.open("wb") as out:
            while True:
                chunk = upload.file.read(1024 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                if size > 500 * 1024 * 1024:
                    out.close()
                    target.unlink(missing_ok=True)
                    raise HTTPException(413, "File too large: " + original)
                out.write(chunk)
        asset = ingest_path(db, profile, target, source="local_upload")
        if asset is None:
            target.unlink(missing_ok=True)
            continue
        saved.append(original)
        imported.append(asset)
    db.commit()
    for asset in imported:
        db.refresh(asset)
    return {
        "saved": saved,
        "rejected": rejected,
        "added": len(imported),
        "assets": [{"id": row.id, "filename": row.filename, "preview_url": "/api/assets/" + str(row.id) + "/preview"} for row in imported],
    }

@app.get("/api/assets", response_model=list[AssetOut])
def list_assets(profile_id: str | None = None, limit: int = Query(200, ge=1, le=1000), db: Session = Depends(get_db), context: TenantContext = Depends(current_tenant)):
    stmt = select(Asset).join(Profile).where(Profile.workspace_id == context.workspace_id).order_by(Asset.created_at.desc()).limit(limit)
    if profile_id:
        stmt = stmt.where(Asset.profile_id == profile_id)
    return db.scalars(stmt).all()

@app.delete("/api/assets/{asset_id}")
def delete_asset_from_library(
    asset_id: int,
    delete_source_file: bool = Query(False),
    db: Session = Depends(get_db),
    context: TenantContext = Depends(current_tenant),
):
    try:
        return library_service.delete_from_library(
            db,
            context,
            asset_id,
            delete_source_file=delete_source_file,
        )
    except library_service.AssetDeleteSourceForbidden as exc:
        raise HTTPException(409, str(exc)) from exc
    except library_service.AssetDeleteBlocked as exc:
        used_by = [f"{count} {label}" for key, label in (
            ("posts", "postach"),
            ("slots", "slotach produkcyjnych"),
            ("review", "elementach Review"),
            ("ads", "kreacjach Ads"),
        ) if (count := exc.blockers[key])]
        raise HTTPException(
            409,
            {
                "message": "Asset jest używany i nie może zostać usunięty z Library.",
                "usage": exc.blockers,
                "used_by": used_by,
            },
        ) from exc


@app.get("/api/assets/{asset_id}/preview")
def asset_preview(asset_id: int, db: Session = Depends(get_db), context: TenantContext = Depends(current_tenant)):
    asset = workspace_scope.get_asset(db, context, asset_id)
    if not asset:
        raise HTTPException(404, "Asset not found")
    if asset.media_type not in {"image","video"}:
        raise HTTPException(415, "Preview supports image/video assets")
    try:
        if asset.media_type=="video":
            if asset.source in {"google_drive","google_drive_archive"} and asset.path.startswith("drive:"):
                source=google_drive_api.download_file(asset.path[6:])
            else:
                source=video_intelligence.poster_for(asset)
            path=thumbnail_for(asset.id,str(source))
        elif asset.source in {"google_drive","google_drive_archive"} and asset.path.startswith("drive:"):
            source = google_drive_api.thumbnail_file(asset.path[6:])
            path = thumbnail_for(asset.id, str(source))
        else:
            path = thumbnail_for(asset.id, asset.path)
    except Exception as exc:
        raise HTTPException(422, f"Could not generate preview: {exc}")
    return FileResponse(path, media_type="image/jpeg")


@app.get("/api/assets/{asset_id}/media")
def asset_media(asset_id: int, db: Session = Depends(get_db), context: TenantContext = Depends(current_tenant)):
    """Serve the actual media for Review playback; preview remains a lightweight poster/thumbnail."""
    asset = workspace_scope.get_asset(db, context, asset_id)
    if not asset:
        raise HTTPException(404, "Asset not found")
    if asset.media_type not in {"image", "video"}:
        raise HTTPException(415, "Media playback supports image/video assets")
    try:
        if asset.source in {"google_drive", "google_drive_archive"} and asset.path.startswith("drive:"):
            path = google_drive_api.download_file(asset.path[6:])
        else:
            path = Path(asset.path)
            if not path.is_file():
                raise FileNotFoundError(str(path))
    except Exception as exc:
        raise HTTPException(422, f"Could not read media: {exc}") from exc
    media_type = mimetypes.guess_type(asset.filename or str(path))[0]
    if not media_type:
        media_type = "video/mp4" if asset.media_type == "video" else "application/octet-stream"
    return FileResponse(path, media_type=media_type)


@app.post("/api/ingest/{profile_id}/scan", response_model=ScanResult)
def ingest_scan(profile_id: str, db: Session = Depends(get_db)):
    profile = db.get(Profile, profile_id)
    if not profile:
        raise HTTPException(404, "Profile not found")
    return scan_profile_folder(db, profile)

@app.post("/api/profiles/{profile_id}/review/from-assets")
def create_review_from_assets(
    profile_id: str,
    payload: LibraryReviewCreate,
    db: Session = Depends(get_db),
    context: TenantContext = Depends(current_tenant),
):
    workspace_scope.require_profile(db, context, profile_id)
    workspace_scope.require_role(context, workspace_scope.MUTATING_ROLES)

    assets = []
    seen = set()
    for asset_id in payload.asset_ids:
        if asset_id in seen:
            continue
        seen.add(asset_id)
        asset = workspace_scope.get_asset(db, context, asset_id)
        if not asset or asset.profile_id != profile_id:
            raise HTTPException(404, f"Asset {asset_id} not found in this profile")
        assets.append(asset)
    if not assets:
        raise HTTPException(422, "Wybierz co najmniej jeden asset")

    platform = (payload.platform or "").strip().lower()
    if not platform:
        publish_connections = []
        for row in provider_connections.list_connections(db, context, profile_id=profile_id):
            data = provider_connections.serialize(row)
            if data.get("status") != "connected":
                continue
            if "publish" not in (data.get("capabilities") or []):
                continue
            if not data.get("external_account_id"):
                continue
            publish_connections.append(data)
        if not publish_connections:
            raise HTTPException(409, "Brak podłączonego konta z uprawnieniem publish dla tego profilu")
        preferred = next((x for x in publish_connections if x.get("provider") == "facebook"), publish_connections[0])
        platform = str(preferred.get("provider") or "").strip().lower()

    if platform not in {"facebook", "instagram", "tiktok"}:
        raise HTTPException(422, f"Nieobsługiwana platforma publikacji: {platform}")

    if platform == "facebook" and len(assets) > 1:
        raise HTTPException(422, "Facebook publish obsługuje obecnie jeden asset. Wybierz jeden obraz do pierwszego posta.")

    media_types = {asset.media_type for asset in assets}
    if "video" in media_types:
        post_format = "reel"
    elif len(assets) > 1:
        post_format = "carousel"
    else:
        post_format = "photo"

    scheduled_for = payload.scheduled_for or (datetime.utcnow() + timedelta(days=1))
    session = ContentSession(
        profile_id=profile_id,
        kind="library_review",
        status="REVIEW_READY",
        goal=payload.theme.strip(),
        context_json=json.dumps({
            "source": "library_selection",
            "asset_ids": [asset.id for asset in assets],
            "platform": platform,
        }, ensure_ascii=False),
    )
    db.add(session)
    db.flush()

    slot = EditorialSlot(
        session_id=session.id,
        profile_id=profile_id,
        slot_key=f"library-{uuid.uuid4().hex[:12]}",
        status="COPY_PENDING",
        scheduled_for=scheduled_for,
        theme=payload.theme.strip(),
        lane="manual",
        format=post_format,
        platform=platform,
        objective=payload.objective.strip() or "reach",
        content_tier="STANDARD",
        rationale="Wybrano ręcznie z Biblioteki do Review.",
        media_query="",
        creative_brief_json=json.dumps({
            "source": "library_selection",
            "asset_ids": [asset.id for asset in assets],
        }, ensure_ascii=False),
    )
    db.add(slot)
    db.flush()

    option = ReviewOption(
        slot_id=slot.id,
        profile_id=profile_id,
        option_no=1,
        status="COPY_PENDING",
        asset_ids_json=json.dumps([asset.id for asset in assets]),
        caption="",
        rationale="Materiały wybrane ręcznie z Biblioteki.",
        score=1.0,
    )
    db.add(option)
    db.commit()

    copy_error = ""
    try:
        copy_result = copy_agent.write_slot_copy(db, slot)
    except Exception as exc:
        db.rollback()
        option = db.get(ReviewOption, option.id)
        slot = db.get(EditorialSlot, slot.id)
        if option:
            option.status = "READY"
            option.caption = ""
            db.add(option)
        if slot:
            slot.status = "WAITING_FOR_HUMAN"
            db.add(slot)
        db.commit()
        copy_result = {"slot_id": slot.id if slot else None, "updated": 0}
        copy_error = str(exc)

    workspace_scope.record_audit(
        db, context,
        action="review.created_from_library",
        entity_type="editorial_slot",
        entity_id=str(slot.id),
        detail={
            "profile_id": profile_id,
            "asset_ids": [asset.id for asset in assets],
            "platform": platform,
            "format": post_format,
        },
    )
    db.commit()
    return {
        "session_id": session.id,
        "slot_id": slot.id,
        "option_id": option.id,
        "platform": platform,
        "format": post_format,
        "copy": copy_result,
        "copy_error": copy_error,
        "status": slot.status,
    }


@app.get("/api/overview/{profile_id}", response_model=OverviewOut)
def overview(profile_id: str, db: Session = Depends(get_db)):
    if not db.get(Profile, profile_id):
        raise HTTPException(404, "Profile not found")
    counts = {s.value: 0 for s in PipelineStatus}
    rows = db.execute(
        select(Post.status, func.count(Post.id))
        .where(Post.profile_id == profile_id)
        .group_by(Post.status)
    ).all()
    for status, count in rows:
        counts[status] = count
    total_assets = db.scalar(select(func.count(Asset.id)).where(Asset.profile_id == profile_id)) or 0
    total_posts = db.scalar(select(func.count(Post.id)).where(Post.profile_id == profile_id)) or 0
    stmt = (
        select(Post)
        .where(Post.profile_id == profile_id, Post.status.in_(["WAITING_FOR_HUMAN", "APPROVED", "SCHEDULED"]))
        .options(selectinload(Post.asset_links).selectinload(PostAsset.asset))
        .order_by(Post.publish_at.is_(None), Post.publish_at)
        .limit(8)
    )
    next_posts = [serialize_post(p) for p in db.scalars(stmt).unique().all()]
    return OverviewOut(profile_id=profile_id, counts=counts, total_assets=total_assets, total_posts=total_posts, next_posts=next_posts)

@app.post("/api/posts/{post_id}/publish")
def publish_post_now(
    post_id: int,
    db: Session = Depends(get_db),
    context: TenantContext = Depends(current_tenant),
):
    workspace_scope.require_role(context, workspace_scope.MUTATING_ROLES)
    post = workspace_scope.get_post(db, context, post_id)
    if not post:
        raise HTTPException(404, "Post not found")
    if post.status != PipelineStatus.APPROVED.value:
        raise HTTPException(
            409,
            f"Post #{post_id} ma obecnie status {post.status}. "
            "Publikacja wymaga APPROVED. Odśwież Review i sprawdź bieżący stan posta.",
        )
    policy=db.get(ProfilePolicy,post.profile_id)
    if not policy or not policy.publishing_enabled:
        raise HTTPException(409, "Publishing is disabled for this profile")
    if distribution_service.facebook(post):
        try:
            return distribution_service.operate(db, post, "PUBLISH")
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(502, str(exc)) from exc
    try:
        result=publication_service.publish_post(db,post)
        return {"ok": result.get("status")==PipelineStatus.PUBLISHED.value, **result}
    except Exception as exc:
        db.rollback()
        current=db.get(Post,post_id)
        if current and current.status==PipelineStatus.PUBLISHING.value:
            current.status=PipelineStatus.ERROR.value
            db.add(current);db.commit()
        raise HTTPException(502, f"Publishing error: {exc}")

@app.post("/api/profiles/{profile_id}/distributions/reconcile")
def reconcile_profile_distributions(
    profile_id: str,
    db: Session = Depends(get_db),
    context: TenantContext = Depends(current_tenant),
):
    workspace_scope.require_profile(db, context, profile_id)
    try:
        return distribution_service.reconcile_profile(db, profile_id)
    except Exception as exc:
        raise HTTPException(502, f"Nie udało się zsynchronizować stanu Meta: {exc}") from exc


@app.post("/api/posts/{post_id}/reconcile")
def reconcile_post(post_id: int, db: Session = Depends(get_db), context: TenantContext = Depends(current_tenant)):
    workspace_scope.require_role(context, workspace_scope.MUTATING_ROLES)
    post = workspace_scope.get_post(db, context, post_id)
    if not post:
        raise HTTPException(404, "Post not found")
    try:
        return distribution_service.reconcile(db, post)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@app.post("/api/posts/{post_id}/facebook/schedule")
def schedule_post_on_facebook(
    post_id: int,
    db: Session = Depends(get_db),
    context: TenantContext = Depends(current_tenant),
):
    workspace_scope.require_role(context, workspace_scope.MUTATING_ROLES)
    post = db.scalar(select(Post).join(Profile).where(
        Post.id == post_id, Profile.workspace_id == context.workspace_id,
    ).options(selectinload(Post.asset_links).selectinload(PostAsset.asset)))
    if not post:
        raise HTTPException(404, "Post not found")
    try:
        if distribution_service.facebook(post):
            row = distribution_service.get(db, post)
            if row and (row.remote_id or row.state in {"REMOTE_SCHEDULED", "PUBLISHED"}):
                raise ValueError("Post ma już obiekt Meta. Zmień termin przez kalendarz zamiast ponownie planować.")
            return distribution_service.schedule(db, post)
        return meta_scheduling.schedule_page(db, post)
    except ValueError as exc:
        raise HTTPException(409, str(exc))
    except RuntimeError as exc:
        raise HTTPException(502, str(exc))


@app.post("/api/posts/{post_id}/publish-now")
def publish_scheduled_post_now(
    post_id: int,
    db: Session = Depends(get_db),
    context: TenantContext = Depends(current_tenant),
):
    """Explicit immediate publish for scheduled local posts, never ambiguous retries."""
    workspace_scope.require_role(context, workspace_scope.MUTATING_ROLES)
    post = workspace_scope.get_post(db, context, post_id)
    if not post:
        raise HTTPException(404, "Post not found")
    if post.status not in {PipelineStatus.SCHEDULED.value, PipelineStatus.APPROVED.value}:
        raise HTTPException(409, f"Post #{post_id} ma status {post.status}; nie można go teraz opublikować.")
    policy = db.get(ProfilePolicy, post.profile_id)
    if not policy or not policy.publishing_enabled:
        raise HTTPException(409, "Publikowanie jest wyłączone dla tego profilu.")
    if distribution_service.facebook(post):
        row = distribution_service.get(db, post)
        try:
            if row and row.state == "REMOTE_SCHEDULED":
                return distribution_service.operate(db, post, "PUBLISH_NOW")
            if row and row.state in distribution_service.BLOCKED:
                raise ValueError("Niepotwierdzona operacja Meta. Stan zostanie odświeżony automatycznie.")
            if post.review_state == "APPROVED" and (not row or not row.remote_id):
                return distribution_service.operate(db, post, "PUBLISH")
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(502, str(exc)) from exc
    if meta_scheduling.scheduled_attempt(db, post):
        try:
            return meta_scheduling.publish_remote_now(db, post)
        except RuntimeError as exc:
            raise HTTPException(502, str(exc))
    attempts = db.scalars(select(PublicationAttempt).where(PublicationAttempt.post_id == post_id)).all()
    blocked = [a for a in attempts if a.status in {
        "REMOTE_CALL_STARTED", "UNKNOWN", "SUCCEEDED", "STAGING"
    }]
    if blocked:
        raise HTTPException(409, "Post ma rozpoczętą lub niejednoznaczną próbę publikacji. Sprawdź próby wysyłki przed kolejnym działaniem.")
    for attempt in attempts:
        if attempt.status in {"STAGING_RETRY", "FAILED"}:
            attempt.status = "STAGED" if attempt.staged_urls_json and attempt.staged_urls_json != "[]" else "PENDING"
            attempt.not_before = None
            attempt.error = ""
            db.add(attempt)
    post.status = PipelineStatus.APPROVED.value
    db.add(post)
    db.commit()
    try:
        result = publication_service.publish_post(db, post)
        return {"ok": result.get("status") == PipelineStatus.PUBLISHED.value, **result}
    except Exception as exc:
        db.rollback()
        raise HTTPException(502, f"Nie udało się opublikować: {exc}") from exc


@app.post("/api/posts/{post_id}/cancel")
def cancel_local_post(
    post_id: int,
    db: Session = Depends(get_db),
    context: TenantContext = Depends(current_tenant),
):
    """Cancel local scheduling without deleting media or a remotely published post."""
    workspace_scope.require_role(context, workspace_scope.MUTATING_ROLES)
    post = workspace_scope.get_post(db, context, post_id)
    if not post:
        raise HTTPException(404, "Post not found")
    if post.status not in {PipelineStatus.WAITING_FOR_HUMAN.value,
                           PipelineStatus.APPROVED.value, PipelineStatus.SCHEDULED.value,
                           PipelineStatus.ERROR.value}:
        raise HTTPException(409, f"Nie można anulować posta ze statusem {post.status}.")
    if distribution_service.facebook(post):
        row = distribution_service.get(db, post)
        try:
            if row and row.state == "REMOTE_SCHEDULED":
                return distribution_service.operate(db, post, "CANCEL")
            if row and row.state in distribution_service.BLOCKED:
                raise ValueError("Niepotwierdzona operacja Meta. Poczekaj na automatyczną synchronizację.")
            if not row or not row.remote_id:
                return distribution_service.cancel_local(db, post)
            if row.state == "PUBLISHED":
                raise ValueError("Opublikowanego posta nie można usunąć z planu.")
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(502, str(exc)) from exc
    if meta_scheduling.scheduled_attempt(db, post):
        try:
            return meta_scheduling.remove_remote(db, post)
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(502, str(exc))
    attempts = db.scalars(select(PublicationAttempt).where(PublicationAttempt.post_id == post_id)).all()
    if any(a.status in {"REMOTE_CALL_STARTED", "UNKNOWN", "SUCCEEDED", "STAGING"} for a in attempts):
        raise HTTPException(409, "Post ma próbę publikacji wymagającą wyjaśnienia; nie można bezpiecznie anulować.")
    for attempt in attempts:
        attempt.status = "CANCELLED"
        attempt.not_before = None
        db.add(attempt)
    if distribution_service.facebook(post):
        try:
            return distribution_service.cancel_local(db, post)
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
    post.status = PipelineStatus.APPROVED.value if post.review_state == "APPROVED" else PipelineStatus.WAITING_FOR_HUMAN.value
    post.publish_at = None
    db.add(post)
    db.commit()
    return {"post_id": post.id, "status": post.status, "cancelled": True}


@app.patch("/api/posts/{post_id}/reschedule")
def reschedule_local_post(
    post_id: int,
    payload: SlotScheduleUpdate,
    db: Session = Depends(get_db),
    context: TenantContext = Depends(current_tenant),
):
    workspace_scope.require_role(context, workspace_scope.MUTATING_ROLES)
    post = workspace_scope.get_post(db, context, post_id)
    if not post:
        raise HTTPException(404, "Post not found")
    if post.status not in {PipelineStatus.SCHEDULED.value, PipelineStatus.APPROVED.value, PipelineStatus.WAITING_FOR_HUMAN.value}:
        raise HTTPException(409, "Można przenosić tylko zaplanowane lub zatwierdzone posty.")
    if distribution_service.facebook(post) and post.review_state == "APPROVED":
        row = distribution_service.get(db, post)
        try:
            if not row or row.state not in distribution_service.BLOCKED:
                return distribution_service.schedule(db, post, payload.scheduled_for)
            raise ValueError("Niepotwierdzona operacja Meta. Poczekaj na automatyczną synchronizację.")
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(502, str(exc)) from exc
    if meta_scheduling.scheduled_attempt(db, post):
        try:
            return meta_scheduling.change_remote(db, post, payload.scheduled_for)
        except ValueError as exc:
            raise HTTPException(422, str(exc))
        except RuntimeError as exc:
            raise HTTPException(502, str(exc))
    attempts = db.scalars(select(PublicationAttempt).where(PublicationAttempt.post_id == post_id)).all()
    if any(a.status in {"REMOTE_CALL_STARTED", "UNKNOWN", "SUCCEEDED", "STAGING"} for a in attempts):
        raise HTTPException(409, "Nie można przenieść posta z rozpoczętą/niepewną publikacją.")
    if distribution_service.facebook(post) and post.review_state == "APPROVED":
        try:
            return distribution_service.schedule(db, post, payload.scheduled_for)
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(502, str(exc)) from exc
    policy = db.get(ProfilePolicy, post.profile_id)
    from .services.time_utils import local_now
    from zoneinfo import ZoneInfo
    zone = (policy.audience_timezone or policy.timezone) if policy else "Europe/Warsaw"
    at = payload.scheduled_for
    if at.tzinfo is not None:
        at = at.astimezone(ZoneInfo(zone)).replace(tzinfo=None)
    if at <= local_now(zone):
        raise HTTPException(422, "Wybierz przyszłą godzinę publikacji.")
    post.publish_at = at
    if post.review_state == "APPROVED":
        post.status = PipelineStatus.SCHEDULED.value
    if distribution_service.facebook(post):
        row = distribution_service.ensure(db, post)
        row.state, row.intended_at = "LOCAL_PLANNED", post.publish_at
    db.commit()
    return {"post_id": post.id, "status": post.status, "publish_at": post.publish_at}


@app.get("/api/meta/{profile_id}/overview")
def meta_overview(profile_id: str):
    result = {"instagram": None, "facebook": None, "errors": []}
    try:
        ig = meta_api._ig_id(profile_id)
        profile = meta_api._request("GET", ig, profile_id=profile_id, params={
            "fields": "id,username,name,followers_count,follows_count,media_count,profile_picture_url"
        })
        media = meta_api._request("GET", f"{ig}/media", profile_id=profile_id, params={
            "fields": "id,caption,media_type,permalink,timestamp,like_count,comments_count",
            "limit": "12"
        }).get("data", [])
        result["instagram"] = {"profile": profile, "media": media}
    except Exception as exc:
        result["errors"].append({"platform": "instagram", "detail": str(exc)})
    try:
        page = meta_api.cfg(profile_id).get("page_id")
        if page:
            profile = meta_api._request("GET", page, profile_id=profile_id, params={
                "fields": "id,name,followers_count,fan_count,picture"
            })
            posts = meta_api._request("GET", f"{page}/posts", profile_id=profile_id, params={
                "fields": "id,message,created_time,permalink_url,shares,comments.limit(0).summary(true),reactions.limit(0).summary(true)",
                "limit": "12"
            }).get("data", [])
            result["facebook"] = {"profile": profile, "posts": posts}
    except Exception as exc:
        result["errors"].append({"platform": "facebook", "detail": str(exc)})
    return result

# AI zostaje w backendzie jako opcjonalny moduł. UI nie wymaga go do pracy.
@app.get("/api/ai/status", response_model=AIStatusOut)
def ai_status():
    return api_status()

@app.get("/api/chat/{profile_id}", response_model=list[ChatMessageOut])
def chat_history(profile_id: str, limit: int = Query(80, ge=1, le=200), db: Session = Depends(get_db)):
    if not db.get(Profile, profile_id):
        raise HTTPException(404, "Profile not found")
    rows = db.scalars(
        select(ChatMessage)
        .where(ChatMessage.profile_id == profile_id, ChatMessage.channel == "chat")
        .order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc())
        .limit(limit)
    ).all()
    return list(reversed(rows))

@app.post("/api/chat/{profile_id}", response_model=ChatReplyOut)
def chat(profile_id: str, payload: ChatRequest, db: Session = Depends(get_db)):
    profile = db.get(Profile, profile_id)
    if not profile:
        raise HTTPException(404, "Profile not found")
    if not api_status()["connected"]:
        raise HTTPException(503, "AI provider is not configured")
    user_msg = ChatMessage(profile_id=profile_id, role="user", content=payload.message.strip())
    db.add(user_msg)
    db.commit()
    db.refresh(user_msg)
    history = db.scalars(
        select(ChatMessage)
        .where(ChatMessage.profile_id == profile_id, ChatMessage.channel == "chat")
        .order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc())
        .limit(30)
    ).all()
    model_input = [{"role": m.role, "content": m.content} for m in reversed(history)]
    instructions = build_instructions(
        profile_id=profile.id, profile_name=profile.name, profile_type=profile.profile_type,
        description=profile.description, tone_prompt=profile.tone_prompt
    )
    reply, usage = generate_reply(instructions=instructions, messages=model_input, model=payload.model)
    assistant_msg = ChatMessage(
        profile_id=profile_id, role="assistant", content=reply,
        model=payload.model or api_status()["model"],
        input_tokens=usage.get("input_tokens"), output_tokens=usage.get("output_tokens")
    )
    db.add(assistant_msg)
    db.commit()
    db.refresh(assistant_msg)
    return ChatReplyOut(user_message=user_msg, assistant_message=assistant_msg, usage=usage)

def _oauth_http_error(exc: Exception) -> HTTPException:
    if isinstance(exc, provider_connections.OAuthStateExpired):
        return HTTPException(410, str(exc))
    if isinstance(exc, provider_connections.OAuthStateReplayed):
        return HTTPException(409, str(exc))
    if isinstance(exc, TenantAccessDenied):
        return HTTPException(404, "Resource not found")
    return HTTPException(400, str(exc))


@app.get("/api/provider-connections", response_model=list[ProviderConnectionOut])
def provider_connection_list(
    profile_id: str | None = None,
    db: Session = Depends(get_db),
    context: TenantContext = Depends(current_tenant),
):
    return [provider_connections.serialize(row) for row in provider_connections.list_connections(
        db, context, profile_id=profile_id,
    )]


@app.get("/api/provider-connections/capabilities")
def provider_connection_capabilities(
    profile_id: str,
    db: Session = Depends(get_db),
    context: TenantContext = Depends(current_tenant),
):
    return provider_connections.inspect_capabilities(db, context, profile_id=profile_id)


@app.post("/api/provider-connections/connect", response_model=ProviderConnectStartOut)
def provider_connection_start(
    payload: ProviderConnectRequest,
    db: Session = Depends(get_db),
    context: TenantContext = Depends(current_tenant),
):
    try:
        connection, oauth_session, _, authorization_url = provider_connections.start_connect(
            db, context, profile_id=payload.profile_id,
            provider=payload.provider, connection_type=payload.connection_type, capabilities=payload.capabilities,
        )
    except (TenantAccessDenied, ValueError) as exc:
        raise _oauth_http_error(exc) from exc
    return {
        "connection": provider_connections.serialize(connection),
        "authorization_url": authorization_url,
        "state_expires_at": oauth_session.expires_at,
    }


@app.get("/api/provider-connections/{connection_id}/resources")
def provider_connection_resources(
    connection_id: int,
    db: Session = Depends(get_db),
    context: TenantContext = Depends(current_tenant),
):
    try:
        return provider_connections.list_resources(db,context,connection_id)
    except (TenantAccessDenied, ValueError) as exc:
        raise _oauth_http_error(exc) from exc


@app.post("/api/provider-connections/{connection_id}/resource", response_model=ProviderConnectionOut)
def provider_connection_select_resource(
    connection_id: int,
    payload: ProviderResourceSelectRequest,
    db: Session = Depends(get_db),
    context: TenantContext = Depends(current_tenant),
):
    try:
        return provider_connections.serialize(provider_connections.select_resource(
            db,context,connection_id,
            resource_id=payload.resource_id,
            resource_type=payload.resource_type,
        ))
    except (TenantAccessDenied, ValueError, ProviderAdapterError) as exc:
        raise _oauth_http_error(exc) from exc


@app.get("/api/provider-connections/{connection_id}", response_model=ProviderConnectionOut)
def provider_connection_detail(
    connection_id: int,
    db: Session = Depends(get_db),
    context: TenantContext = Depends(current_tenant),
):
    try:
        return provider_connections.serialize(
            provider_connections.require_connection(db, context, connection_id)
        )
    except TenantAccessDenied as exc:
        raise HTTPException(404, "Provider connection not found") from exc


@app.post("/api/provider-connections/{connection_id}/disconnect", response_model=ProviderConnectionOut)
def provider_connection_disconnect(
    connection_id: int,
    db: Session = Depends(get_db),
    context: TenantContext = Depends(current_tenant),
):
    try:
        return provider_connections.serialize(
            provider_connections.disconnect(db, context, connection_id)
        )
    except (TenantAccessDenied, ValueError) as exc:
        raise _oauth_http_error(exc) from exc


@app.post("/api/provider-connections/{connection_id}/reconnect", response_model=ProviderConnectStartOut)
def provider_connection_reconnect(
    connection_id: int,
    payload: ProviderReconnectRequest | None = None,
    db: Session = Depends(get_db),
    context: TenantContext = Depends(current_tenant),
):
    try:
        connection, oauth_session, _, authorization_url = provider_connections.reconnect(
            db, context, connection_id,
            capabilities=payload.capabilities if payload else None,
        )
    except (TenantAccessDenied, ValueError) as exc:
        raise _oauth_http_error(exc) from exc
    return {
        "connection": provider_connections.serialize(connection),
        "authorization_url": authorization_url,
        "state_expires_at": oauth_session.expires_at,
    }


@app.get("/api/provider-oauth/{provider}/authorize")
def provider_fake_authorize(
    provider: str,
    state: str,
    outcome: str = "success",
    db: Session = Depends(get_db),
    context: TenantContext = Depends(current_tenant),
):
    if not is_fake_provider(provider):
        raise HTTPException(404, "Provider authorization endpoint not available")
    try:
        provider_connections.validate_authorization_state(
            db, context, raw_state=state, provider=provider,
        )
    except (TenantAccessDenied, ValueError) as exc:
        raise _oauth_http_error(exc) from exc
    code_by_outcome = {
        "success": "fake-success",
        "error": "fake-error",
        "reauth_required": "fake-reauth-required",
        "invalid_code": "fake-invalid",
    }
    if outcome not in code_by_outcome:
        raise HTTPException(400, "Unknown fake authorization outcome")
    callback_query = urlencode({"state": state, "code": code_by_outcome[outcome]})
    return RedirectResponse(
        url=f"/api/provider-oauth/{provider}/callback?{callback_query}", status_code=303,
    )


@app.get("/api/provider-oauth/{provider}/callback", response_model=ProviderConnectionOut)
def provider_oauth_callback(
    provider: str,
    state: str,
    code: str = "",
    error: str = "",
    workspace_id: str | None = None,
    profile_id: str | None = None,
    db: Session = Depends(get_db),
):
    try:
        expected_user_id,_=configured_fake_identity()
        context=provider_connections.callback_context_from_state(
            db,raw_state=state,provider=provider,expected_user_id=expected_user_id,
        )
        connection = provider_connections.complete_callback(
            db, context, provider=provider, raw_state=state, code=code,
            provider_error=error, claimed_workspace_id=workspace_id,
            claimed_profile_id=profile_id,
        )
        if not is_fake_provider(provider):
            return RedirectResponse(url="/?onboarding=resume#onboarding",status_code=303)
        return provider_connections.serialize(connection)
    except (TenantAccessDenied, ValueError, ProviderAdapterError) as exc:
        raise _oauth_http_error(exc) from exc


@app.get("/api/integrations")
def integrations_status():
    return all_statuses(test=False)

@app.post("/api/integrations/{key}/test")
def integration_test(
    key: str,
    profile_id: str | None = None,
    db: Session = Depends(get_db),
    context: TenantContext = Depends(current_tenant),
):
    if key == "meta" and profile_id:
        workspace_scope.require_profile(db, context, profile_id)
        return meta_api.test_facebook_profile(profile_id)
    try:
        return test_one(key)
    except KeyError:
        raise HTTPException(404, "Unknown integration")
    except Exception as exc:
        raise HTTPException(502, str(exc))

def _require_comfy_prompt(db: Session, context: TenantContext, profile_id: str, prompt_id: str) -> None:
    row = db.scalar(select(AuditEvent).where(
        AuditEvent.workspace_id == context.workspace_id,
        AuditEvent.entity_type == f"comfy_prompt:{profile_id}",
        AuditEvent.entity_id == prompt_id,
        AuditEvent.action == "comfy.generation_queued",
    ).order_by(AuditEvent.id.desc()))
    if not row:
        raise HTTPException(404, "ComfyUI prompt not found in this profile")


@app.get("/api/profiles/{profile_id}/comfy/status")
def comfy_profile_status(
    profile_id: str,
    db: Session = Depends(get_db),
    context: TenantContext = Depends(current_tenant),
):
    workspace_scope.require_profile(db, context, profile_id)
    return comfyui_api.status(test=True).to_dict()


@app.get("/api/profiles/{profile_id}/comfy/templates")
def comfy_templates(
    profile_id: str,
    db: Session = Depends(get_db),
    context: TenantContext = Depends(current_tenant),
):
    workspace_scope.require_profile(db, context, profile_id)
    return {"templates": comfy_engine.list_templates()}


@app.get("/api/profiles/{profile_id}/comfy/options")
def comfy_generation_options(
    profile_id: str,
    db: Session = Depends(get_db),
    context: TenantContext = Depends(current_tenant),
):
    workspace_scope.require_profile(db, context, profile_id)
    try:
        return {"available": True, **comfy_engine.generation_options()}
    except Exception as exc:
        return {
            "available": False,
            "error": str(exc),
            "unet_models": [],
            "checkpoints": [],
            "vae_models": [],
            "clip_models": [],
            "loras": [],
            "samplers": [],
            "schedulers": [],
        }


@app.post("/api/profiles/{profile_id}/comfy/generate")
def comfy_generate(
    profile_id: str,
    payload: ComfyGenerateRequest,
    db: Session = Depends(get_db),
    context: TenantContext = Depends(current_tenant),
):
    workspace_scope.require_profile(db, context, profile_id)
    workspace_scope.require_role(context, workspace_scope.MUTATING_ROLES)
    try:
        result = prompt_agent.generate_manual(db, profile_id, payload.user_brief.strip(), payload.format,
            client_id=f"content-os-{context.workspace_id}-{profile_id}")
        generation_debug = result.pop("generation_debug")
        workspace_scope.record_audit(
            db, context, action="comfy.generation_queued",
            entity_type=f"comfy_prompt:{profile_id}", entity_id=result["prompt_id"],
            detail={"profile_id": profile_id, "template_id": result["template_id"], **generation_debug},
        )
        db.commit()
        return result
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(422, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(502, str(exc)) from exc


@app.get("/api/profiles/{profile_id}/comfy/prompts/{prompt_id}")
def comfy_prompt_status(
    profile_id: str,
    prompt_id: str,
    db: Session = Depends(get_db),
    context: TenantContext = Depends(current_tenant),
):
    workspace_scope.require_profile(db, context, profile_id)
    _require_comfy_prompt(db, context, profile_id, prompt_id)
    try:
        return comfy_engine.inspect(prompt_id)
    except Exception as exc:
        raise HTTPException(502, str(exc)) from exc


@app.get("/api/profiles/{profile_id}/comfy/prompts/{prompt_id}/outputs/{output_index}")
def comfy_prompt_output(
    profile_id: str,
    prompt_id: str,
    output_index: int,
    db: Session = Depends(get_db),
    context: TenantContext = Depends(current_tenant),
):
    workspace_scope.require_profile(db, context, profile_id)
    _require_comfy_prompt(db, context, profile_id, prompt_id)
    try:
        state = comfy_engine.inspect(prompt_id)
        outputs = state.get("outputs") or []
        if output_index < 0 or output_index >= len(outputs):
            raise HTTPException(404, "ComfyUI output not found")
        info = outputs[output_index]
        payload = comfyui_api.fetch_output(info)
        filename = str(info.get("filename") or "output.bin")
        media_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
        return Response(content=payload, media_type=media_type, headers={
            "Cache-Control": "no-store",
            "Content-Disposition": f'inline; filename="{Path(filename).name}"',
        })
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(502, str(exc)) from exc


@app.post("/api/profiles/{profile_id}/comfy/prompts/{prompt_id}/collect")
def comfy_collect(
    profile_id: str,
    prompt_id: str,
    payload: ComfyCollectRequest,
    db: Session = Depends(get_db),
    context: TenantContext = Depends(current_tenant),
):
    workspace_scope.require_profile(db, context, profile_id)
    workspace_scope.require_role(context, workspace_scope.MUTATING_ROLES)
    _require_comfy_prompt(db, context, profile_id, prompt_id)
    try:
        result = comfy_engine.collect_to_library(
            db, profile_id=profile_id, prompt_id=prompt_id, template_id=payload.template_id,
        )
        if result.get("registered_assets"):
            workspace_scope.record_audit(
                db, context, action="comfy.outputs_collected",
                entity_type="profile", entity_id=profile_id,
                detail={
                    "prompt_id": prompt_id,
                    "template_id": payload.template_id,
                    "asset_ids": [x["id"] for x in result["registered_assets"]],
                },
            )
            db.commit()
        return result
    except Exception as exc:
        raise HTTPException(422, str(exc)) from exc


@app.post("/api/integrations/google_drive/authorize")
async def integration_google_drive_authorize():
    import asyncio
    try:
        return await asyncio.to_thread(google_drive_api.authorize)
    except Exception as exc:
        raise HTTPException(502, str(exc))


@app.get("/api/drive/folders")
def drive_folders(parent: str = "root"):
    try:
        items = google_drive_api._list_children(parent)
        return [{"id": x["id"], "name": x["name"]} for x in items if x.get("mimeType") == "application/vnd.google-apps.folder"]
    except Exception as exc:
        raise HTTPException(502, str(exc))

@app.post("/api/drive/{profile_id}/import")
def import_drive_folder(profile_id: str, folder: str, db: Session = Depends(get_db)):
    profile = db.get(Profile, profile_id)
    if not profile:
        raise HTTPException(404, "Profile not found")
    try:
        folder_id = google_drive_api.extract_folder_id(folder)
        max_files=max(1000,int(os.getenv("CONTENT_OS_DRIVE_IMPORT_LIMIT","20000") or "20000"))
        media = google_drive_api.list_media_recursive(folder_id, max_files=max_files)
    except Exception as exc:
        raise HTTPException(502, str(exc))
    added = skipped = 0
    for item in media:
        file_id = item["id"]
        digest = hashlib.sha256(("drive:" + file_id).encode()).hexdigest()
        existing_id=db.scalar(select(Asset.id).where(Asset.profile_id == profile_id, Asset.content_hash == digest))
        media_meta=item.get("videoMediaMetadata") if item.get("mimeType","").startswith("video/") else item.get("imageMediaMetadata")
        source_meta={
            "drive_file_id":file_id,
            "mime_type":item.get("mimeType"),
            "size":item.get("size"),
            "modified_time":item.get("modifiedTime"),
            "width":(media_meta or {}).get("width"),
            "height":(media_meta or {}).get("height"),
            "duration_ms":(media_meta or {}).get("durationMillis"),
        }
        if existing_id:
            existing=db.get(Asset,existing_id)
            try:current=json.loads(existing.tags or "{}")
            except Exception:current={}
            if not isinstance(current,dict):current={}
            current["source_meta"]=source_meta
            existing.tags=json.dumps(current,ensure_ascii=False)
            skipped += 1
            continue
        kind = "video" if item.get("mimeType", "").startswith("video/") else "image"
        db.add(Asset(profile_id=profile_id, source="google_drive", path="drive:" + file_id,
                     filename=item.get("name", file_id), media_type=kind, content_hash=digest,
                     tags=json.dumps({"source_meta":source_meta},ensure_ascii=False)))
        added += 1
    db.commit()
    return {"scanned": len(media), "added": added, "skipped": skipped,
            "limited": len(media) >= max_files, "limit": max_files}

@app.get("/api/drive/assets/{asset_id}/download")
def download_drive_asset(asset_id: int, db: Session = Depends(get_db)):
    asset = db.get(Asset, asset_id)
    if not asset or asset.source != "google_drive" or not asset.path.startswith("drive:"):
        raise HTTPException(404, "Drive asset not found")
    try:
        path = google_drive_api.download_file(asset.path[6:])
        return FileResponse(path, filename=asset.filename)
    except Exception as exc:
        raise HTTPException(502, str(exc))


@app.get('/api/visual-intelligence/rubrics')
def visual_rubric_definitions(db:Session=Depends(get_db)):
    return visual_intelligence.definitions(db)


@app.get('/api/assets/{asset_id}/visual-evaluation')
def asset_visual_evaluation(asset_id:int,db:Session=Depends(get_db),context:TenantContext=Depends(current_tenant)):
    return production_call(db,lambda:visual_intelligence.detail(db,context,asset_id))


@app.post('/api/assets/{asset_id}/visual-evaluation',status_code=202)
def request_visual_evaluation(asset_id:int,rubric_id:str='GENERAL_PHOTO',db:Session=Depends(get_db),context:TenantContext=Depends(current_tenant)):
    return production_call(db,lambda:visual_intelligence.request(db,context,asset_id,rubric_id))


@app.post("/api/quality/{asset_id}")
def assess_asset_quality(asset_id: int, use_vision: bool = True, force: bool = False,
                         db: Session = Depends(get_db)):
    asset = db.get(Asset, asset_id)
    if not asset:
        raise HTTPException(404, "Asset not found")
    try:
        cached = json.loads(asset.tags or "[]")
        profile = db.get(Profile, asset.profile_id)
        if not force and isinstance(cached, dict) and cached.get("quality_version") == 1 and (not asset.visual_rubric_id or visual_intelligence.current(db,asset)):
            if not use_vision or cached.get("vision") is not None:
                return {"asset_id": asset_id, "cached": True, **cached}
        result = visual_intelligence.assess(db, asset, profile.description if profile else "", use_vision)
        stored = {"quality_version": 1, **result}
        asset.tags = ai_quality.merge_quality_tags(asset, result)
        asset.ai_score = result["overall_score"]
        asset.status = "AI_REVIEWED" if use_vision else asset.status
        if use_vision:
            library_indexer.mark_done(asset)
        db.commit()
        return {"cached": False, **stored}
    except Exception as exc:
        db.rollback()
        raise HTTPException(422, str(exc))

@app.get("/api/library/{profile_id}/intelligence")
def library_intelligence_progress(
    profile_id: str,
    db: Session = Depends(get_db),
    context: TenantContext = Depends(current_tenant),
):
    workspace_scope.require_profile(db, context, profile_id)
    return library_indexer.progress(db, profile_id)


@app.post("/api/library/{profile_id}/intelligence/retry")
def retry_library_intelligence(
    profile_id: str,
    force: bool = False,
    db: Session = Depends(get_db),
    context: TenantContext = Depends(current_tenant),
):
    workspace_scope.require_profile(db, context, profile_id)
    workspace_scope.require_role(context, workspace_scope.MUTATING_ROLES)
    stmt=select(Asset.id).where(
        Asset.profile_id==profile_id,
        Asset.index_status=="ERROR",
    )
    ids=list(db.scalars(stmt).all())
    return library_indexer.enqueue_assets(db, profile_id, ids, force=force)


@app.get("/api/quality/{asset_id}")
def get_asset_quality(asset_id: int, db: Session = Depends(get_db), context:TenantContext=Depends(current_tenant)):
    asset = db.get(Asset, asset_id)
    if not asset:
        raise HTTPException(404, "Asset not found")
    data = json.loads(asset.tags or "[]")
    return {"asset_id": asset_id, "analyzed": isinstance(data, dict) and data.get("quality_version") == 1,
            "quality": data if isinstance(data, dict) else None,
            "visual_intelligence":visual_intelligence.detail(db,context,asset_id)}

@app.post("/api/quality/profile/{profile_id}/batch")
def quality_batch(profile_id: str, limit: int = Query(10, ge=1, le=50),
                  use_vision: bool = True, db: Session = Depends(get_db)):
    profile = db.get(Profile, profile_id)
    if not profile:
        raise HTTPException(404, "Profile not found")
    assets = db.scalars(select(Asset).where(
        Asset.profile_id == profile_id, Asset.media_type == "image"
    ).order_by(Asset.id).limit(1000)).all()
    completed = skipped = attempted = 0
    errors = []
    for asset in assets:
        if attempted >= limit:
            break
        cached = json.loads(asset.tags or "[]")
        if isinstance(cached, dict) and cached.get("quality_version") == 1 and (not use_vision or cached.get("vision") is not None) and (not asset.visual_rubric_id or visual_intelligence.current(db,asset)):
            skipped += 1
            continue
        attempted += 1
        try:
            result = visual_intelligence.assess(db,asset, profile.description, use_vision)
            asset.tags = ai_quality.merge_quality_tags(asset, result)
            asset.ai_score = result["overall_score"]
            if use_vision:
                asset.status = "AI_REVIEWED"
                library_indexer.mark_done(asset)
            db.commit()
            completed += 1
        except Exception as exc:
            db.rollback()
            errors.append({"asset_id": asset.id, "error": str(exc)})
    return {"profile_id": profile_id, "attempted": attempted, "completed": completed, "skipped": skipped, "errors": errors,
            "note": "Batch synchroniczny, limit dotyczy prób analizy, maksymalnie 50 zdjęć na wywołanie."}


@app.post("/api/quality/profile/{profile_id}/selected")
def quality_selected_assets(profile_id:str, asset_ids:list[int], use_vision:bool=True,
                            db:Session=Depends(get_db)):
    profile=db.get(Profile,profile_id)
    if not profile:
        raise HTTPException(404,"Profile not found")
    unique_ids=list(dict.fromkeys(int(x) for x in asset_ids))
    if not unique_ids:
        raise HTTPException(400,"No assets selected")
    if len(unique_ids)>50:
        raise HTTPException(400,"Maximum 50 assets per selected batch")
    completed=skipped=0
    errors=[]
    for asset_id in unique_ids:
        asset=db.get(Asset,asset_id)
        if not asset or asset.profile_id!=profile_id:
            errors.append({"asset_id":asset_id,"error":"Asset not found in profile"})
            continue
        if asset.media_type!="image":
            skipped+=1
            continue
        try:
            cached=json.loads(asset.tags or "[]")
            if isinstance(cached,dict) and cached.get("quality_version")==1 and (not use_vision or cached.get("vision") is not None) and (not asset.visual_rubric_id or visual_intelligence.current(db,asset)):
                skipped+=1
                continue
            result=visual_intelligence.assess(db,asset,profile.description,use_vision)
            asset.tags=ai_quality.merge_quality_tags(asset,result)
            asset.ai_score=result["overall_score"]
            if use_vision:
                asset.status="AI_REVIEWED"
                library_indexer.mark_done(asset)
            db.add(asset);db.commit()
            completed+=1
        except Exception as exc:
            db.rollback()
            errors.append({"asset_id":asset_id,"error":str(exc)})
    return {"profile_id":profile_id,"requested":len(unique_ids),"completed":completed,"skipped":skipped,"errors":errors}


@app.get("/api/quality/profile/{profile_id}/search")
def search_quality_assets(profile_id: str, q: str = Query(min_length=2, max_length=300),
                          limit: int = Query(30, ge=1, le=100), min_score: float = 0,
                          db: Session = Depends(get_db)):
    """Search indexed visual descriptions and tags, not filenames alone."""
    import re
    import unicodedata
    if not db.get(Profile, profile_id):
        raise HTTPException(404, "Profile not found")
    def normalize(value: str) -> str:
        value = unicodedata.normalize("NFKD", value.casefold())
        return "".join(ch for ch in value if not unicodedata.combining(ch))
    words = [w for w in re.findall(r"[\w]+", normalize(q)) if len(w) >= 3]
    if not words:
        raise HTTPException(400, "Podaj co najmniej jedno słowo o długości 3 znaków")
    assets = db.scalars(select(Asset).where(
        Asset.profile_id == profile_id, Asset.media_type == "image",
        Asset.ai_score.is_not(None), Asset.ai_score >= min_score
    )).all()
    matches = []
    for asset in assets:
        try:
            data = json.loads(asset.tags or "{}")
            vision = data.get("vision") or {}
            if not isinstance(vision, dict):
                continue
            subject = normalize(str(vision.get("subject", "")))
            tags = normalize(" ".join(str(t) for t in vision.get("tags", [])))
            # Require all query terms to be present; rank exact tag hits higher.
            if not all(w in (subject + " " + tags) for w in words):
                continue
            relevance = sum(3 if w in tags else 1 for w in words)
            score = round(relevance * 10 + (asset.ai_score or 0) * 0.3, 2)
            matches.append({"asset_id": asset.id, "filename": asset.filename,
                            "subject": vision.get("subject", ""), "tags": vision.get("tags", []),
                            "quality_score": asset.ai_score, "relevance_score": score,
                            "preview_url": f"/api/assets/{asset.id}/preview"})
        except (ValueError, TypeError, AttributeError):
            continue
    matches.sort(key=lambda row: (-row["relevance_score"], -row["quality_score"], row["asset_id"]))
    return {"query": q, "total": len(matches), "results": matches[:limit],
            "method": "keyword over AI-generated visual metadata; semantic embeddings not yet enabled"}


def production_call(db,operation):
    try:return operation()
    except IntegrityError as exc:
        db.rollback();raise HTTPException(409,"Concurrent production change; refresh and replay the request") from exc
    except TenantAccessDenied as exc:
        db.rollback();raise HTTPException(404,"Resource not found") from exc
    except ValueError as exc:
        db.rollback();raise HTTPException(409,str(exc)) from exc


@app.get("/api/identities")
def list_identities(profile_id:str|None=None,db:Session=Depends(get_db),context:TenantContext=Depends(current_tenant)):
    from .models import IdentityProfile, IdentityAvailability
    stmt=select(IdentityProfile).where(IdentityProfile.workspace_id==context.workspace_id)
    if profile_id:
        workspace_scope.require_profile(db,context,profile_id)
        stmt=stmt.join(IdentityAvailability).where(IdentityAvailability.profile_id==profile_id)
    return [identities.serialize(db,row) for row in db.scalars(stmt.order_by(IdentityProfile.display_name,IdentityProfile.id)).all()]


@app.post("/api/identities")
def create_identity(payload:identities.CreateIdentity,db:Session=Depends(get_db),context:TenantContext=Depends(current_tenant)):
    return production_call(db,lambda:identities.serialize(db,identities.create(db,context,payload)))


@app.get("/api/identities/{identity_id}/image-readiness")
def identity_image_readiness(identity_id:int,profile_id:str,db:Session=Depends(get_db),context:TenantContext=Depends(current_tenant)):
    def result():
        from types import SimpleNamespace
        from .services import identity_image_renderer, generative_qa
        row=identities.get(db,context,identity_id)
        try:
            spec=identities.bind(db,context.workspace_id,profile_id,dict(identity_profile_id=row.id,identity_mode='EXPLICIT'))
            candidate=SimpleNamespace(identity_profile_id=row.id,identity_revision=row.revision,production_spec_json=json.dumps(spec),workspace_id=context.workspace_id,profile_id=profile_id)
            if not prompt_agent.available():raise ValueError('Configure the local Prompt Agent')
            if not generative_qa.available():raise ValueError('Configure generated-media QA')
            plan=identity_image_renderer.prepare(db,candidate)
            return dict(status='EXECUTION_AVAILABLE',validation='NOT_VALIDATED',workflow=plan['template_id'],reference_conditioning=plan['reference_conditioning'],blockers=[])
        except (ValueError,OSError) as exc:return dict(status='BLOCKED',validation='NOT_VALIDATED',blockers=[str(exc)])
    return production_call(db,result)


@app.get("/api/identities/{identity_id}")
def identity_detail(identity_id:int,db:Session=Depends(get_db),context:TenantContext=Depends(current_tenant)):
    def result():
        from .models import IdentityRevision
        row=identities.get(db,context,identity_id)
        data=identities.serialize(db,row)
        data['history']=[dict(revision=r.revision,definition=json.loads(r.definition_json),actor_id=r.actor_id,created_at=r.created_at)
            for r in db.scalars(select(IdentityRevision).where(IdentityRevision.identity_profile_id==row.id).order_by(IdentityRevision.revision))]
        return data
    return production_call(db,result)


@app.patch("/api/identities/{identity_id}")
def update_identity(identity_id:int,payload:identities.EditIdentity,db:Session=Depends(get_db),context:TenantContext=Depends(current_tenant)):
    return production_call(db,lambda:identities.serialize(db,identities.edit(db,context,identities.get(db,context,identity_id),payload)))


@app.post("/api/identities/{identity_id}/references/{asset_id}")
def attach_identity_reference(identity_id:int,asset_id:int,payload:identities.ReferenceRequest,db:Session=Depends(get_db),context:TenantContext=Depends(current_tenant)):
    return production_call(db,lambda:identities.serialize(db,identities.attach(db,context,identities.get(db,context,identity_id),asset_id,payload)))


@app.delete("/api/identities/{identity_id}/references/{asset_id}/{role}")
def detach_identity_reference(identity_id:int,asset_id:int,role:identities.ReferenceRole,payload:identities.RevisionRequest,db:Session=Depends(get_db),context:TenantContext=Depends(current_tenant)):
    return production_call(db,lambda:identities.serialize(db,identities.detach(db,context,identities.get(db,context,identity_id),asset_id,role,payload)))


@app.put("/api/identities/{identity_id}/profiles/{profile_id}")
def allow_identity_profile(identity_id:int,profile_id:str,payload:identities.RevisionRequest,db:Session=Depends(get_db),context:TenantContext=Depends(current_tenant)):
    return production_call(db,lambda:identities.serialize(db,identities.allow_profile(db,context,identities.get(db,context,identity_id),profile_id,payload)))


@app.delete("/api/identities/{identity_id}/profiles/{profile_id}")
def disallow_identity_profile(identity_id:int,profile_id:str,payload:identities.RevisionRequest,db:Session=Depends(get_db),context:TenantContext=Depends(current_tenant)):
    return production_call(db,lambda:identities.serialize(db,identities.allow_profile(db,context,identities.get(db,context,identity_id),profile_id,payload,False)))


@app.get("/api/profiles/{profile_id}/default-identity")
def get_profile_default_identity(profile_id:str,db:Session=Depends(get_db),context:TenantContext=Depends(current_tenant)):
    return production_call(db,lambda:identities.default(db,context,profile_id))


@app.put("/api/profiles/{profile_id}/default-identity")
def set_profile_default_identity(profile_id:str,payload:identities.DefaultRequest,db:Session=Depends(get_db),context:TenantContext=Depends(current_tenant)):
    return production_call(db,lambda:identities.set_default(db,context,profile_id,payload.identity_profile_id))


@app.get("/api/production/artifacts")
def list_production_artifacts(profile_id:str|None=None,limit:int=Query(100,ge=1,le=200),db:Session=Depends(get_db),context:TenantContext=Depends(current_tenant)):
    from .models import ProductionArtifact
    stmt=select(ProductionArtifact).join(Profile,Profile.id==ProductionArtifact.profile_id).where(
        ProductionArtifact.workspace_id==context.workspace_id,Profile.workspace_id==context.workspace_id)
    if profile_id:stmt=stmt.where(ProductionArtifact.profile_id==profile_id)
    rows=db.scalars(stmt.order_by(ProductionArtifact.updated_at.desc(),ProductionArtifact.id.desc()).limit(limit)).all()
    return [production_artifacts.serialize(db,row) for row in rows]


@app.post("/api/production/artifacts")
def create_production_artifact(payload:production_artifacts.ArtifactCreate,db:Session=Depends(get_db),context:TenantContext=Depends(current_tenant)):
    return production_call(db,lambda:production_artifacts.serialize(db,production_artifacts.create(db,context,payload)))


@app.get("/api/production/artifacts/{artifact_id}")
def get_production_artifact(artifact_id:int,db:Session=Depends(get_db),context:TenantContext=Depends(current_tenant)):
    def result():
        from .models import ArtifactEvent
        row=production_artifacts.get(db,context,artifact_id)
        data=production_artifacts.serialize(db,row)
        data['history']=[dict(action=e.action,revision=e.revision,actor_id=e.actor_id,detail=json.loads(e.detail_json),created_at=e.created_at)
            for e in db.scalars(select(ArtifactEvent).where(ArtifactEvent.artifact_id==row.id).order_by(ArtifactEvent.id)).all()]
        return data
    return production_call(db,result)


@app.patch("/api/production/artifacts/{artifact_id}")
def edit_production_artifact(artifact_id:int,payload:production_artifacts.ArtifactEdit,db:Session=Depends(get_db),context:TenantContext=Depends(current_tenant)):
    return production_call(db,lambda:production_artifacts.serialize(db,production_artifacts.edit(db,context,production_artifacts.get(db,context,artifact_id),payload)))


@app.post("/api/production/artifacts/{artifact_id}/transition")
def transition_production_artifact(artifact_id:int,payload:production_artifacts.ArtifactTransition,db:Session=Depends(get_db),context:TenantContext=Depends(current_tenant)):
    return production_call(db,lambda:production_artifacts.serialize(db,production_artifacts.transition(db,context,production_artifacts.get(db,context,artifact_id),payload)))


@app.post("/api/production/artifacts/{artifact_id}/assets/{asset_id}")
def attach_production_asset(artifact_id:int,asset_id:int,db:Session=Depends(get_db),context:TenantContext=Depends(current_tenant)):
    return production_call(db,lambda:production_artifacts.serialize(db,production_artifacts.attach(db,context,production_artifacts.get(db,context,artifact_id),asset_id)))


@app.post("/api/production/artifacts/{artifact_id}/generate-still")
def generate_artifact_still(artifact_id:int,payload:identity_stills.GenerateStill,db:Session=Depends(get_db),context:TenantContext=Depends(current_tenant)):
    return production_call(db,lambda:production_artifacts.serialize(db,identity_stills.enqueue(db,context,production_artifacts.get(db,context,artifact_id),payload)))


@app.post("/api/production/artifacts/{artifact_id}/review")
def handoff_production_artifact(artifact_id:int,payload:production_artifacts.ReviewHandoff,db:Session=Depends(get_db),context:TenantContext=Depends(current_tenant)):
    return production_call(db,lambda:production_artifacts.serialize(db,production_artifacts.handoff(db,context,production_artifacts.get(db,context,artifact_id),payload)))


def video_project_call(db, operation):
    try:
        result = operation()
        return result if isinstance(result, dict) else video_projects.serialize(result)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Concurrent VideoProject change; reload and retry") from exc
    except TenantAccessDenied as exc:
        db.rollback()
        raise HTTPException(404, "VideoProject resource not found") from exc
    except video_projects.ProjectConflict as exc:
        db.rollback()
        raise HTTPException(409, str(exc)) from exc
    except ValueError as exc:
        db.rollback()
        raise HTTPException(422, str(exc)) from exc


@app.post("/api/video/projects")
def create_video_project(payload:video_projects.ProjectCreate,db:Session=Depends(get_db),context:TenantContext=Depends(current_tenant)):
    return video_project_call(db,lambda:video_projects.create(db,context,payload))


@app.get("/api/video/projects/{project_id}")
def get_video_project(project_id:int,db:Session=Depends(get_db),context:TenantContext=Depends(current_tenant)):
    return video_project_call(db,lambda:video_projects.get(db,context,project_id))


@app.put("/api/video/projects/{project_id}")
def update_video_project(project_id:int,payload:video_projects.ProjectUpdate,db:Session=Depends(get_db),context:TenantContext=Depends(current_tenant)):
    return video_project_call(db,lambda:video_projects.update(db,context,project_id,payload))


@app.post("/api/video/projects/{project_id}/operations")
def operate_video_project(project_id:int,payload:video_projects.ProjectOperationRequest,db:Session=Depends(get_db),context:TenantContext=Depends(current_tenant)):
    return video_project_call(db,lambda:video_projects.execute_operation(db,context,project_id,payload))


@app.get("/api/video/projects/{project_id}/history")
def get_video_project_history(project_id:int,db:Session=Depends(get_db),context:TenantContext=Depends(current_tenant)):
    return video_project_call(db,lambda:video_projects.history_status(db,context,project_id))


@app.post("/api/video/projects/{project_id}/undo")
def undo_video_project(project_id:int,payload:video_projects.HistoryActionRequest,db:Session=Depends(get_db),context:TenantContext=Depends(current_tenant)):
    return video_project_call(db,lambda:video_projects.undo(db,context,project_id,payload))


@app.post("/api/video/projects/{project_id}/redo")
def redo_video_project(project_id:int,payload:video_projects.HistoryActionRequest,db:Session=Depends(get_db),context:TenantContext=Depends(current_tenant)):
    return video_project_call(db,lambda:video_projects.redo(db,context,project_id,payload))


@app.get('/api/profile-relationships')
def list_profile_relationships(db:Session=Depends(get_db),context:TenantContext=Depends(current_tenant)):
    from .models import ProfileRelationship
    rows=db.scalars(select(ProfileRelationship).where(ProfileRelationship.workspace_id==context.workspace_id).order_by(ProfileRelationship.id).limit(200)).all()
    return [profile_relationships.snapshot(row) for row in rows]


@app.post('/api/profile-relationships')
def create_profile_relationship(payload:profile_relationships.Create,db:Session=Depends(get_db),context:TenantContext=Depends(current_tenant)):
    return production_call(db,lambda:profile_relationships.detail(db,context,profile_relationships.create(db,context,payload)))


@app.get('/api/profile-relationships/{relationship_id}')
def get_profile_relationship(relationship_id:int,db:Session=Depends(get_db),context:TenantContext=Depends(current_tenant)):
    return production_call(db,lambda:profile_relationships.detail(db,context,profile_relationships.get(db,context,relationship_id)))


@app.patch('/api/profile-relationships/{relationship_id}')
def edit_profile_relationship(relationship_id:int,payload:profile_relationships.Edit,db:Session=Depends(get_db),context:TenantContext=Depends(current_tenant)):
    return production_call(db,lambda:profile_relationships.detail(db,context,profile_relationships.edit(db,context,profile_relationships.get(db,context,relationship_id),payload)))


@app.post("/api/content-runs")
def create_content_run(payload: content_runs.RunRequest, db: Session = Depends(get_db), context: TenantContext = Depends(current_tenant)):
    try:
        return content_runs.describe(db, content_runs.create(db, context, payload))
    except TenantAccessDenied as exc:
        raise HTTPException(404, "Resource not found") from exc
    except ValueError as exc:
        raise HTTPException(409, str(exc))


@app.get("/api/content-runs")
def list_content_runs(db: Session = Depends(get_db), context: TenantContext = Depends(current_tenant)):
    rows=db.scalars(select(ContentSession).join(Profile).where(
        Profile.workspace_id==context.workspace_id, ContentSession.kind.in_([content_runs.KIND,multi_profile.GROUP]),ContentSession.parent_session_id.is_(None)
    ).order_by(ContentSession.id.desc()).limit(100)).all()
    return [content_runs.describe(db, row) for row in rows]


@app.get("/api/content-runs/{run_id}")
def get_content_run(run_id: int, db: Session = Depends(get_db), context: TenantContext = Depends(current_tenant)):
    try:
        return content_runs.describe(db, content_runs.get(db, context, run_id))
    except (TenantAccessDenied, ValueError) as exc:
        raise HTTPException(404, "Resource not found") from exc


@app.post("/api/content-runs/{run_id}/{action}")
def control_content_run(run_id: int, action: str, db: Session = Depends(get_db), context: TenantContext = Depends(current_tenant)):
    try:
        workspace_scope.require_role(context, workspace_scope.MUTATING_ROLES)
        row=content_runs.get(db, context, run_id)
    except (TenantAccessDenied, ValueError) as exc:
        raise HTTPException(404, "Resource not found") from exc
    if action not in {"pause", "resume", "cancel"}:
        raise HTTPException(404, "Unknown action")
    try:
        content_runs.control(db, row, action)
    except ValueError as exc:
        raise HTTPException(409, str(exc))
    return content_runs.describe(db, row)


@app.post("/api/sessions")
def create_content_session(
    profile_id: str,
    goal: str = "",
    campaign_id: int | None = None,
    db: Session = Depends(get_db),
    context: TenantContext = Depends(current_tenant),
):
    if not workspace_scope.get_profile(db, context, profile_id):
        raise HTTPException(404, "Profile not found")
    if campaign_id is not None:
        campaign = campaigns.get_campaign(db, context, campaign_id)
        if not campaign or campaign.profile_id != profile_id:
            raise HTTPException(404, "Campaign not found")
    session = job_queue.create_session(db, profile_id, goal=goal, campaign_id=campaign_id)
    for key, kind, priority in [
        ("research","RESEARCH",10),
        ("strategy","STRATEGY",20),
        ("plan","SESSION_PLAN",30),
        ("creative","CREATIVE_PLAN",32),
        ("index","MEDIA_INDEX",35),
        ("media","MEDIA",40),
        ("quality","QUALITY",50),
        ("copy","COPY",60),
        ("review","REVIEW",70),
    ]:
        job_queue.enqueue(db, session, key, kind, priority=priority)
    session.status = "QUEUED"
    db.commit(); db.refresh(session)
    return {"id":session.id,"profile_id":session.profile_id,"campaign_id":session.campaign_id,
            "status":session.status,"goal":session.goal}

@app.get("/api/sessions/{session_id}")
def get_content_session(session_id: int, db: Session = Depends(get_db)):
    session = db.get(ContentSession, session_id)
    if not session:
        raise HTTPException(404, "Session not found")
    jobs = db.scalars(select(PipelineJob).where(PipelineJob.session_id == session_id).order_by(PipelineJob.priority, PipelineJob.id)).all()
    return {"id":session.id,"profile_id":session.profile_id,"campaign_id":session.campaign_id,
            "kind":session.kind,"status":session.status,
            "goal":session.goal,"created_at":session.created_at,
            "jobs":[{"id":j.id,"key":j.job_key,"type":j.job_type,"status":j.status,"attempts":j.attempts,
                     "max_attempts":j.max_attempts,"error":j.error} for j in jobs]}

@app.post("/api/jobs/claim")
def claim_pipeline_job(db: Session = Depends(get_db), context: TenantContext = Depends(current_tenant)):
    job = job_queue.claim_next(db, workspace_id=context.workspace_id)
    if not job:
        return {"job":None}
    return {"job":{"id":job.id,"session_id":job.session_id,"profile_id":job.profile_id,
                   "key":job.job_key,"type":job.job_type,"attempt":job.attempts,
                   "payload":json.loads(job.payload_json or "{}")}}

@app.post("/api/jobs/{job_id}/complete")
def complete_pipeline_job(job_id:int, result:dict | None = None, db: Session = Depends(get_db)):
    job=db.get(PipelineJob,job_id)
    if not job: raise HTTPException(404,"Job not found")
    job_queue.finish(db,job,result or {})
    session=db.get(ContentSession,job.session_id)
    if session: job_queue.refresh_session_status(db,session)
    return {"ok":True,"status":job.status}

@app.post("/api/jobs/{job_id}/fail")
def fail_pipeline_job(job_id:int, error:str, db: Session = Depends(get_db)):
    job=db.get(PipelineJob,job_id)
    if not job: raise HTTPException(404,"Job not found")
    job_queue.fail(db,job,error)
    session=db.get(ContentSession,job.session_id)
    if session: job_queue.refresh_session_status(db,session)
    return {"ok":True,"status":job.status,"attempts":job.attempts}


@app.get("/api/research/providers")
def research_providers():
    return provider_statuses()

@app.post("/api/research/{profile_id}/collect")
def research_collect(profile_id: str, topics: list[str] = Query(default=[]), region: str = "PL",
                     limit_per_provider: int = Query(20, ge=1, le=100),
                     db: Session = Depends(get_db)):
    profile = db.get(Profile, profile_id)
    if not profile:
        raise HTTPException(404, "Profile not found")
    planned_topics = topics or build_topics(db, profile, 12)
    result = collect_research(db, profile_id, planned_topics, region, limit_per_provider)
    result["topics"] = planned_topics
    return result

@app.get("/api/research/{profile_id}/trends")
def research_trends(profile_id: str, window_days: int = Query(30, ge=1, le=120),
                    region: str | None = None, limit: int = Query(50, ge=1, le=200),
                    db: Session = Depends(get_db)):
    if not db.get(Profile, profile_id):
        raise HTTPException(404, "Profile not found")
    return assess_trends(db, profile_id, window_days=window_days, region=region, limit=limit)


@app.get("/api/research/{profile_id}/signals")
def research_signals(profile_id: str, source: str | None = None,
                     limit: int = Query(100, ge=1, le=500),
                     db: Session = Depends(get_db)):
    from .models import ResearchSignal
    stmt = select(ResearchSignal).where(ResearchSignal.profile_id == profile_id).order_by(
        ResearchSignal.observed_at.desc(), ResearchSignal.score.desc().nullslast()
    ).limit(limit)
    if source:
        stmt = stmt.where(ResearchSignal.source == source)
    rows = db.scalars(stmt).all()
    return [{"id":x.id,"source":x.source,"type":x.signal_type,"topic":x.topic,
             "summary":x.summary,"url":x.source_url,"region":x.region,"score":x.score,
             "confidence":x.confidence,"observed_at":x.observed_at,
             "valid_from":x.valid_from,"valid_until":x.valid_until} for x in rows]


@app.post("/api/performance/{profile_id}/instagram/ingest")
def ingest_instagram_metrics(profile_id: str, limit: int = Query(50, ge=1, le=100),
                             db: Session = Depends(get_db)):
    if not db.get(Profile, profile_id):
        raise HTTPException(404, "Profile not found")
    try:
        return performance_ingest.ingest_instagram_performance(db, profile_id, limit)
    except Exception as exc:
        raise HTTPException(502, str(exc))

@app.get("/api/strategy/{profile_id}")
def get_strategy(profile_id: str, horizon_days: int = Query(30, ge=7, le=90),
                 db: Session = Depends(get_db)):
    if not db.get(Profile, profile_id):
        raise HTTPException(404, "Profile not found")
    return strategy_engine.build_strategy(db, profile_id, horizon_days)

@app.post("/api/sessions/{session_id}/build-strategy")
def build_session_strategy(session_id: int, horizon_days: int = Query(30, ge=7, le=90),
                           db: Session = Depends(get_db)):
    session = db.get(ContentSession, session_id)
    if not session:
        raise HTTPException(404, "Session not found")
    strategy = strategy_engine.build_strategy(db, session.profile_id, horizon_days)
    session.plan_json = json.dumps({"strategy": strategy}, ensure_ascii=False)
    session.status = "STRATEGY_READY"
    db.commit()
    return strategy


@app.post("/api/sessions/{session_id}/plan")
def build_editorial_plan(session_id:int, horizon_days:int=Query(30,ge=7,le=90),
                         db:Session=Depends(get_db)):
    session=db.get(ContentSession,session_id)
    if not session: raise HTTPException(404,"Session not found")
    plan=session_planner.build_session_plan(db,session,horizon_days)
    stored=session_planner.persist_plan(db,session,plan)
    return {"session_id":session.id,"status":session.status,"slots":len(stored),"plan":plan}

@app.get("/api/sessions/{session_id}/slots")
def list_editorial_slots(session_id:int, db:Session=Depends(get_db)):
    session=db.get(ContentSession,session_id)
    if not session: raise HTTPException(404,"Session not found")
    rows=db.scalars(select(EditorialSlot).where(EditorialSlot.session_id==session_id).order_by(EditorialSlot.scheduled_for)).all()
    return [{"id":x.id,"campaign_id":x.campaign_id,"slot_key":x.slot_key,"status":x.status,"scheduled_for":x.scheduled_for,
             "theme":x.theme,"lane":x.lane,"format":x.format,"platform":x.platform,
             "objective":x.objective,"content_tier":x.content_tier,"rationale":x.rationale,"media_query":x.media_query,
             "creative_brief":json.loads(x.creative_brief_json or "{}"),
             "research_refs":json.loads(x.research_refs_json or "[]"),
             "strategy_score":x.strategy_score,"post_id":x.post_id} for x in rows]


@app.patch("/api/slots/{slot_id}/schedule")
def update_editorial_slot_schedule(slot_id:int, payload:SlotScheduleUpdate, db:Session=Depends(get_db)):
    try:
        return calendar_service.reschedule_slot(db,slot_id,payload.scheduled_for)
    except RuntimeError as exc:
        raise HTTPException(404,str(exc))


@app.post("/api/sessions/{session_id}/queue-media")
def queue_media_for_session(session_id:int, db:Session=Depends(get_db)):
    session=db.get(ContentSession,session_id)
    if not session: raise HTTPException(404,"Session not found")
    return media_bridge.enqueue_slot_media_jobs(db,session)


@app.post("/api/jobs/{job_id}/run")
def run_pipeline_job(job_id:int, db:Session=Depends(get_db)):
    job=db.get(PipelineJob,job_id)
    if not job: raise HTTPException(404,"Job not found")
    session=db.get(ContentSession,job.session_id)
    if session and session.kind==content_runs.KIND:
        raise HTTPException(409,"Content Run stages are driven by the pipeline worker")
    try:
        result=job_runner.run_job(db,job)
        session=db.get(ContentSession,job.session_id)
        if session: job_queue.refresh_session_status(db,session)
        return {"ok":True,"job_id":job.id,"status":job.status,"result":result}
    except Exception as exc:
        raise HTTPException(422,str(exc))


@app.post("/api/jobs/{job_id}/collect-comfy")
def collect_comfy_outputs(job_id:int, db:Session=Depends(get_db)):
    job=db.get(PipelineJob,job_id)
    if not job: raise HTTPException(404,"Job not found")
    try:
        if json.loads(job.payload_json or '{}').get('mode')=='identity_still':return identity_stills.collect(db,job)
        return comfy_collector.collect_generated_assets(db,job)
    except Exception as exc:
        raise HTTPException(422,str(exc))


@app.post("/api/slots/{slot_id}/prepare-review")
def prepare_slot_review(slot_id:int, db:Session=Depends(get_db)):
    slot=db.get(EditorialSlot,slot_id)
    if not slot: raise HTTPException(404,"Editorial slot not found")
    profile=db.get(Profile,slot.profile_id)
    try:
        quality=quality_orchestrator.build_review_candidates(
            db,slot,profile.description if profile else ""
        )
        if not quality.get("options"):
            return {"slot_id":slot.id,"quality":quality,"copy":{"updated":0},"status":slot.status}
        copy=copy_agent.write_slot_copy(db,slot)
        db.refresh(slot)
        return {"slot_id":slot.id,"quality":quality,"copy":copy,"status":slot.status}
    except Exception as exc:
        db.rollback()
        raise HTTPException(422,str(exc))

def require_review_role(context:TenantContext):
    try:
        workspace_scope.require_role(context,workspace_scope.MUTATING_ROLES | {"reviewer"})
    except TenantAccessDenied as exc:
        raise HTTPException(403,str(exc)) from exc


@app.get("/api/review/{profile_id}/feed")
def review_feed(profile_id:str, limit:int=Query(50,ge=1,le=200), db:Session=Depends(get_db)):
    return review_service.feed(db,profile_id,limit)


@app.post("/api/review/posts/{post_id}/approve")
def approve_manual_review(post_id:int,db:Session=Depends(get_db),context:TenantContext=Depends(current_tenant)):
    require_review_role(context)
    post=workspace_scope.require_post(db,context,post_id)
    try:
        return review_service.approve_manual_post(db,post)
    except ValueError as exc:
        db.rollback();raise HTTPException(409,str(exc)) from exc


@app.get("/api/review/{profile_id}")
def review_queue(profile_id:str, limit:int=Query(50,ge=1,le=200), db:Session=Depends(get_db)):
    if not db.get(Profile,profile_id): raise HTTPException(404,"Profile not found")
    return review_service.list_review_groups(db,profile_id,limit)

@app.post("/api/review/options/{option_id}/regenerate-copy")
def regenerate_review_copy(option_id:int, db:Session=Depends(get_db)):
    try:
        return review_service.regenerate_copy(db,option_id)
    except ValueError as exc:
        raise HTTPException(409,str(exc))
    except Exception as exc:
        db.rollback()
        raise HTTPException(422,str(exc))


@app.post("/api/review/options/{option_id}/approve")
def approve_review_option(option_id:int, db:Session=Depends(get_db), context:TenantContext=Depends(current_tenant)):
    require_review_role(context)
    try:
        return review_service.approve_option(db,option_id)
    except Exception as exc:
        db.rollback()
        raise HTTPException(422,str(exc))

@app.post("/api/review/options/{option_id}/reject")
def reject_review_option(option_id:int, note:str="", db:Session=Depends(get_db), context:TenantContext=Depends(current_tenant)):
    require_review_role(context)
    try:
        return review_service.reject_option(db,option_id,note)
    except Exception as exc:
        db.rollback()
        raise HTTPException(422,str(exc))

@app.patch("/api/review/options/{option_id}")
def edit_review_option(option_id:int, payload:ReviewOptionEdit, db:Session=Depends(get_db), context:TenantContext=Depends(current_tenant)):
    require_review_role(context)
    try:
        return review_service.modify_option(db,option_id,payload.caption,payload.note)
    except ValueError as exc:
        raise HTTPException(400,str(exc))
    except Exception as exc:
        db.rollback()
        raise HTTPException(422,str(exc))

@app.post("/api/review/options/{option_id}/feedback")
def review_feedback(option_id:int, action:str, note:str="", db:Session=Depends(get_db)):
    try:
        return review_service.feedback_action(db,option_id,action,note)
    except ValueError as exc:
        raise HTTPException(400,str(exc))
    except Exception as exc:
        db.rollback()
        raise HTTPException(422,str(exc))


@app.get("/api/scheduler/status")
def scheduler_status():
    return {
        "autopublish_enabled":scheduler.enabled(),
        "interval_seconds":max(10,int(os.getenv("CONTENT_OS_SCHEDULER_INTERVAL_SECONDS","30") or "30")),
    }

@app.post("/api/scheduler/run-due")
def scheduler_run_due(db:Session=Depends(get_db), context:TenantContext=Depends(current_tenant)):
    return scheduler.run_due_once(db,10,workspace_id=context.workspace_id)






@app.get("/api/references/{profile_id}")
def list_reference_items(profile_id:str, q:str="", limit:int=Query(12,ge=1,le=50), db:Session=Depends(get_db)):
    if not db.get(Profile,profile_id):
        raise HTTPException(404,"Profile not found")
    return reference_library.search(db,profile_id,q,limit)

@app.post("/api/references/{profile_id}")
def create_reference_item(profile_id:str, payload:ReferenceItemCreate, db:Session=Depends(get_db)):
    if not db.get(Profile,profile_id):
        raise HTTPException(404,"Profile not found")
    row=ReferenceItem(
        profile_id=profile_id,source_url=payload.source_url,reference_type=payload.reference_type,
        thumbnail_url=payload.thumbnail_url,description=payload.description,
        tags_json=json.dumps(payload.tags,ensure_ascii=False),
        license_usage=payload.license_usage,
        performance_context_json=json.dumps(payload.performance_context,ensure_ascii=False),
        status=payload.status,
    )
    db.add(row);db.commit();db.refresh(row)
    return {"id":row.id,"profile_id":row.profile_id,"reference_type":row.reference_type,
            "description":row.description,"tags":payload.tags,"status":row.status,
            "source_url":row.source_url,"thumbnail_url":row.thumbnail_url}



@app.get("/api/ads/{profile_id}/summary")
def ads_summary(profile_id:str, days:int=Query(30,ge=1,le=365), db:Session=Depends(get_db)):
    if not db.get(Profile,profile_id): raise HTTPException(404,"Profile not found")
    return ads_service.summary(db,profile_id,days)

@app.get("/api/ads/{profile_id}/policy")
def ads_policy(profile_id:str, db:Session=Depends(get_db)):
    if not db.get(Profile,profile_id): raise HTTPException(404,"Profile not found")
    return ads_service.policy_dict(ads_service.ensure_policy(db,profile_id))

@app.patch("/api/ads/{profile_id}/policy")
def update_ads_policy(profile_id:str, payload:AdPolicyUpdate, db:Session=Depends(get_db)):
    if not db.get(Profile,profile_id): raise HTTPException(404,"Profile not found")
    row=ads_service.ensure_policy(db,profile_id)
    data=payload.model_dump(exclude_none=True)
    if "allowed_platforms" in data:
        row.allowed_platforms_json=json.dumps(data.pop("allowed_platforms"),ensure_ascii=False)
    for key,value in data.items():
        setattr(row,key,value.upper() if key=="currency" and isinstance(value,str) else value)
    if row.external_writes_enabled and row.mode!="AUTOPILOT":
        row.external_writes_enabled=False
    db.add(row);db.commit();db.refresh(row)
    return ads_service.policy_dict(row)

@app.post("/api/ads/{profile_id}/recommendations/generate")
def generate_ads_recommendations(profile_id:str, platform:str="meta", days:int=Query(30,ge=7,le=365),
                                 limit:int=Query(12,ge=1,le=50), db:Session=Depends(get_db)):
    if not db.get(Profile,profile_id): raise HTTPException(404,"Profile not found")
    if platform not in {"meta","tiktok","google"}: raise HTTPException(400,"Unsupported platform")
    return ads_service.generate_recommendations(db,profile_id,days,limit,platform)

@app.get("/api/ads/{profile_id}/recommendations")
def list_ads_recommendations(profile_id:str, status:str|None=None, limit:int=Query(50,ge=1,le=200),
                             db:Session=Depends(get_db)):
    if not db.get(Profile,profile_id): raise HTTPException(404,"Profile not found")
    return ads_service.list_recommendations(db,profile_id,status,limit)

@app.post("/api/ads/recommendations/{recommendation_id}/decision")
def decide_ads_recommendation(recommendation_id:int, payload:AdRecommendationDecision, db:Session=Depends(get_db)):
    try:
        return ads_service.decide_recommendation(db,recommendation_id,payload.decision,payload.note)
    except RuntimeError as exc:
        raise HTTPException(404,str(exc))
    except ValueError as exc:
        raise HTTPException(409,str(exc))

@app.post("/api/ads/{profile_id}/creatives")
def create_ads_creative(profile_id:str, payload:AdCreativeCreate, db:Session=Depends(get_db)):
    if not db.get(Profile,profile_id): raise HTTPException(404,"Profile not found")
    try:
        return ads_service.create_creative(
            db,profile_id,payload.platform,payload.post_id,payload.asset_id,
            payload.content_tier,payload.copy,payload.cta,payload.landing_url
        )
    except ValueError as exc:
        raise HTTPException(400,str(exc))

@app.post("/api/ads/{profile_id}/performance")
def record_ads_performance(profile_id:str, payload:AdPerformanceCreate, db:Session=Depends(get_db)):
    if not db.get(Profile,profile_id): raise HTTPException(404,"Profile not found")
    return ads_service.record_performance(
        db,profile_id,platform=payload.platform,campaign_id=payload.campaign_id,
        creative_id=payload.creative_id,impressions=payload.impressions,clicks=payload.clicks,
        spend=payload.spend,conversions=payload.conversions,revenue=payload.revenue,
        currency=payload.currency.upper(),captured_at=payload.captured_at or datetime.utcnow(),
        raw_json=json.dumps(payload.raw,ensure_ascii=False)
    )

@app.post("/api/business/{profile_id}/events")
def record_business_event(profile_id:str, payload:BusinessEventCreate, db:Session=Depends(get_db)):
    if not db.get(Profile,profile_id):
        raise HTTPException(404,"Profile not found")
    if payload.post_id is not None:
        post=db.get(Post,payload.post_id)
        if not post or post.profile_id!=profile_id:
            raise HTTPException(400,"post_id does not belong to profile")
    row=BusinessEvent(
        profile_id=profile_id,post_id=payload.post_id,platform=payload.platform.strip().lower(),
        event_type=payload.event_type,external_user_id=payload.external_user_id.strip(),
        tracking_key=payload.tracking_key.strip(),content_tier=payload.content_tier,
        quantity=payload.quantity,amount=payload.amount,currency=payload.currency.upper(),
        occurred_at=payload.occurred_at or datetime.utcnow(),
        raw_json=json.dumps(payload.raw,ensure_ascii=False),
    )
    db.add(row);db.commit();db.refresh(row)
    return {"id":row.id,"profile_id":row.profile_id,"event_type":row.event_type,
            "post_id":row.post_id,"content_tier":row.content_tier,"amount":row.amount,
            "currency":row.currency,"occurred_at":row.occurred_at}

@app.get("/api/facebook/{profile_id}/history/status")
def facebook_history_status(
    profile_id: str,
    db: Session = Depends(get_db),
    context: TenantContext = Depends(current_tenant),
):
    workspace_scope.require_profile(db, context, profile_id)
    return facebook_history.readiness(profile_id)


@app.post("/api/facebook/{profile_id}/history/sync")
def sync_facebook_history(profile_id: str, after: str = Query("", max_length=2048),
                          limit: int = Query(100, ge=1, le=100),
                          db: Session = Depends(get_db),
                          context: TenantContext = Depends(current_tenant)):
    workspace_scope.require_profile(db, context, profile_id)
    workspace_scope.require_role(context, workspace_scope.MUTATING_ROLES)
    try:
        return facebook_history.sync_page(db, profile_id, after=after, limit=limit)
    except ValueError as exc:
        raise HTTPException(409, str(exc))
    except RuntimeError as exc:
        raise HTTPException(502, str(exc))


@app.get("/api/facebook/{profile_id}/history")
def get_facebook_history(profile_id: str,
                         limit: int = Query(1000, ge=1, le=10000),
                         db: Session = Depends(get_db),
                         context: TenantContext = Depends(current_tenant)):
    workspace_scope.require_profile(db, context, profile_id)
    return facebook_history.imported_posts(db, profile_id, limit=limit)


@app.get("/api/analytics/{profile_id}")
def profile_analytics(profile_id:str, days:int=Query(90,ge=7,le=36500), db:Session=Depends(get_db)):
    if not db.get(Profile,profile_id): raise HTTPException(404,"Profile not found")
    return analytics_service.build_analytics(db,profile_id,days)

@app.get("/api/calendar/{profile_id}")
def profile_calendar(profile_id:str, month:str|None=None, db:Session=Depends(get_db)):
    if not db.get(Profile,profile_id): raise HTTPException(404,"Profile not found")
    try:
        return calendar_service.build_calendar(db,profile_id,month)
    except ValueError:
        raise HTTPException(400,"month must be YYYY-MM-01")


@app.get("/api/autonomy/status")
def autonomy_status(profile_id:str|None=None, db:Session=Depends(get_db), context:TenantContext=Depends(current_tenant)):
    global_enabled=autonomy.enabled()
    profiles=autonomy.ensure_replenishment(db,dry_run=True,workspace_id=context.workspace_id) if global_enabled else {"enabled":False,"profiles":[]}
    target=None
    if profile_id:
        profile=workspace_scope.require_profile(db,context,profile_id)
        policy=profile_policy.get(db,profile.id)
        row=next((x for x in (profiles.get("profiles") or []) if x.get("profile_id")==profile.id),None)
        reasons=[]
        if not global_enabled:
            reasons.append("Globalny worker autonomii jest wyłączony w konfiguracji procesu.")
        if not policy or not policy.autonomy_enabled:
            reasons.append("Autonomia jest wyłączona w polityce tego profilu.")
        if global_enabled and policy and policy.autonomy_enabled and row is None:
            reasons.append("Profil nie został zakwalifikowany do bieżącego zakresu autonomii.")
        if row and row.get("active"):
            reasons.append("Profil ma już aktywny cykl.")
        if row and int(row.get("coverage_days") or 0)>=int(profiles.get("minimum_days") or 21):
            reasons.append("Kalendarz ma już wymagane pokrycie.")
        target={
            "profile_id":profile.id,
            "profile_autonomy_enabled":bool(policy and policy.autonomy_enabled),
            "eligible":bool(global_enabled and policy and policy.autonomy_enabled and row is not None),
            "coverage_days":int(row.get("coverage_days") or 0) if row else 0,
            "active":bool(row and row.get("active")),
            "recent_cycle":bool(row and row.get("recent_cycle")),
            "reasons":reasons,
        }
    return {
        "enabled":global_enabled,
        "global_enabled":global_enabled,
        "profiles":profiles,
        "target":target,
        "interval_seconds":max(2,int(os.getenv("CONTENT_OS_AUTONOMY_INTERVAL_SECONDS","5") or "5")),
    }

@app.post("/api/autonomy/replenish")
def autonomy_replenish(db:Session=Depends(get_db), context:TenantContext=Depends(current_tenant)):
    return autonomy.ensure_replenishment(db,workspace_id=context.workspace_id)

@app.post("/api/autonomy/tick")
def autonomy_tick(db:Session=Depends(get_db), context:TenantContext=Depends(current_tenant)):
    return autonomy.tick(db,workspace_id=context.workspace_id)


@app.get("/api/embeddings/status")
def embeddings_status():
    return {"available":embedding_service.available()}

@app.post("/api/embeddings/{profile_id}/index")
def index_profile_embeddings(profile_id:str, limit:int=Query(64,ge=1,le=512),
                             force:bool=False, db:Session=Depends(get_db)):
    if not db.get(Profile,profile_id): raise HTTPException(404,"Profile not found")
    try:
        return embedding_service.index_assets(db,profile_id,limit,force)
    except Exception as exc:
        raise HTTPException(422,str(exc))


@app.post("/api/autonomy/refresh-intelligence")
def autonomy_refresh_intelligence(db:Session=Depends(get_db), context:TenantContext=Depends(current_tenant)):
    if not autonomy.enabled():
        raise HTTPException(409,"Autonomy is disabled")
    return autonomy.refresh_intelligence(db,workspace_id=context.workspace_id)


@app.get("/api/readiness")
def system_readiness():
    return readiness.build_readiness()


@app.get("/api/sessions")
def list_content_sessions(profile_id:str|None=None, limit:int=Query(20,ge=1,le=100),
                          db:Session=Depends(get_db), context:TenantContext=Depends(current_tenant)):
    allowed_profile_ids=workspace_scope.profile_ids(db,context)
    stmt=select(ContentSession).where(
        ContentSession.profile_id.in_(allowed_profile_ids or ["__none__"])
    ).order_by(ContentSession.created_at.desc()).limit(limit)
    if profile_id:
        stmt=stmt.where(ContentSession.profile_id==profile_id)
    sessions=db.scalars(stmt).all()
    out=[]
    for session in sessions:
        jobs=db.scalars(select(PipelineJob).where(
            PipelineJob.session_id==session.id
        ).order_by(PipelineJob.priority,PipelineJob.id)).all()
        out.append({
            "id":session.id,"profile_id":session.profile_id,"campaign_id":session.campaign_id,"kind":session.kind,
            "status":session.status,"goal":session.goal,"created_at":session.created_at,
            "jobs":[{"id":j.id,"key":j.job_key,"type":j.job_type,"status":j.status,
                     "attempts":j.attempts,"priority":j.priority,"error":j.error} for j in jobs]
        })
    return out


@app.get("/api/mobile-review/status")
def mobile_review_status():
    return {"enabled":mobile_review.enabled()}

@app.post("/api/mobile-review/send-next")
def mobile_review_send_next(db:Session=Depends(get_db), context:TenantContext=Depends(current_tenant)):
    return mobile_review.send_next(db,workspace_id=context.workspace_id)


@app.get("/api/database/migrations")
def database_migrations():
    return db_migrations.status(engine)


@app.get("/api/profiles/{profile_id}/policy", response_model=ProfilePolicyOut)
def get_profile_policy(profile_id:str, db:Session=Depends(get_db)):
    if not db.get(Profile,profile_id): raise HTTPException(404,"Profile not found")
    return profile_policy.as_dict_for_profile(db,profile_policy.ensure(db,profile_id))

@app.patch("/api/profiles/{profile_id}/policy", response_model=ProfilePolicyOut)
def update_profile_policy(profile_id:str, payload:ProfilePolicyUpdate, db:Session=Depends(get_db)):
    if not db.get(Profile,profile_id): raise HTTPException(404,"Profile not found")
    row=profile_policy.ensure(db,profile_id)
    data=payload.model_dump(exclude_none=True)
    if "allowed_formats" in data:
        allowed=[x for x in data.pop("allowed_formats") if x in {"photo","carousel","reel","text"}]
        if not allowed: raise HTTPException(400,"At least one allowed format is required")
        row.allowed_formats_json=json.dumps(allowed,ensure_ascii=False)
    timezone_keys=[x for x in ("timezone","operator_timezone","audience_timezone") if x in data]
    if timezone_keys:
        from zoneinfo import ZoneInfo
        for key in timezone_keys:
            try: ZoneInfo(data[key])
            except Exception: raise HTTPException(400,f"Invalid {key}")
    for key,value in data.items():
        setattr(row,key,value.strip() if isinstance(value,str) else value)
    db.commit();db.refresh(row)
    return profile_policy.as_dict_for_profile(db,row)


@app.get("/api/bootstrap/{profile_id}")
def bootstrap_report(profile_id:str, db:Session=Depends(get_db)):
    try:
        return bootstrap.report(db,profile_id)
    except RuntimeError as exc:
        raise HTTPException(404,str(exc))


@app.get("/api/system/health")
def system_health_status(db:Session=Depends(get_db), context:TenantContext=Depends(current_tenant)):
    return system_health.build_health(db,workspace_id=context.workspace_id)


@app.get("/api/storage/retention")
def storage_retention_preview(retention_days:int|None=None, db:Session=Depends(get_db), context:TenantContext=Depends(current_tenant)):
    return storage_retention.cleanup(db,dry_run=True,retention_days=retention_days,workspace_id=context.workspace_id)

@app.post("/api/storage/retention/cleanup")
def storage_retention_cleanup(confirm:bool=False, retention_days:int|None=None, db:Session=Depends(get_db), context:TenantContext=Depends(current_tenant)):
    if not confirm:
        raise HTTPException(400,"Set confirm=true after reviewing /api/storage/retention")
    return storage_retention.cleanup(db,dry_run=False,retention_days=retention_days,workspace_id=context.workspace_id)


@app.get("/api/archive/status")
def archive_status():
    return {
        "enabled":master_archive.enabled(),
        "folder_configured":bool(os.getenv("GOOGLE_DRIVE_MASTER_FOLDER_ID","").strip()),
    }

@app.post("/api/archive/run")
def archive_run(db:Session=Depends(get_db), context:TenantContext=Depends(current_tenant)):
    return master_archive.archive_next(db,2,workspace_id=context.workspace_id)


@app.get("/api/publication/unknown")
def publication_unknown(profile_id:str|None=None, db:Session=Depends(get_db), context:TenantContext=Depends(current_tenant)):
    return publication_service.unknown_attempts(db,profile_id,workspace_id=context.workspace_id)

@app.post("/api/publication/attempts/{attempt_id}/resolve")
def publication_resolve_unknown(attempt_id:int, action:str, external_id:str="", db:Session=Depends(get_db)):
    try:
        return publication_service.resolve_unknown(db,attempt_id,action,external_id)
    except ValueError as exc:
        raise HTTPException(400,str(exc))
    except RuntimeError as exc:
        raise HTTPException(404,str(exc))
