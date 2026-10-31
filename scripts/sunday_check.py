from __future__ import annotations
import json
import sys

from app.database import SessionLocal, engine
from app.models import Profile
from app.research import provider_statuses
from app.services import bootstrap, db_migrations, integrations, readiness, system_health, lmstudio_manager
from sqlalchemy import select

def mark(ok:bool)->str:
    return "OK" if ok else "!!"

def main()->int:
    print("="*72)
    print("CONTENT OS — SUNDAY READINESS CHECK")
    print("="*72)
    print("Read-only check. It does not create sessions or publish anything.\n")

    try:
        migration=db_migrations.status(engine)
        print(f"[{mark(bool(migration.get('up_to_date')))}] DB schema: v{migration.get('current',0)} / v{migration.get('latest',0)}")
    except Exception as exc:
        print(f"[!!] DB schema check failed: {exc}")
        return 1

    ready=readiness.build_readiness()
    print(f"[{mark(bool(ready.get('ready_for_planning')))}] Planning readiness")
    print(f"    autonomy global: {ready.get('autonomy_enabled')}")
    print(f"    autopublish global: {ready.get('autopublish_enabled')}")
    print(f"    Telegram Review: {ready.get('telegram_review_enabled')}")
    print("    research providers:", ", ".join(ready.get("research_available") or []) or "none")

    print("\nLocal AI / runtime:")
    for item in ready.get("items") or []:
        if item.get("key") in {
            "planner","vision","embeddings","ffmpeg","comfy_workflow","comfy_output",
            "generative_qa","identity_reference","lmstudio_gpu_handoff"
        }:
            print(f"  [{mark(bool(item.get('ready')))}] {item.get('label')}: {item.get('detail')}")

    if lmstudio_manager.enabled():
        try:
            loaded=lmstudio_manager.loaded_managed()
            print(f"  [OK] LM Studio managed instances loaded: {len(loaded)}")
            for row in loaded:
                print(f"       - {row.get('model')} ({row.get('instance_id')})")
        except Exception as exc:
            print(f"  [!!] LM Studio v1 model API: {exc}")

    print("\nIntegrations (configured state, no external write/test):")
    try:
        for item in integrations.all_statuses(test=False):
            state="OK" if item.get("configured") else "--"
            print(f"  [{state}] {item.get('name')}: {item.get('detail')}")
    except Exception as exc:
        print("  [!!]",exc)

    print("\nResearch providers:")
    for item in provider_statuses():
        print(f"  [{'OK' if item.get('available') else '--'}] {item.get('key')}")

    with SessionLocal() as db:
        profiles=db.scalars(select(Profile).where(Profile.active.is_(True)).order_by(Profile.created_at)).all()
        print("\nProfiles:")
        for profile in profiles:
            try:
                b=bootstrap.report(db,profile.id)
            except Exception as exc:
                print(f"\n  {profile.name} [{profile.id}] — ERROR: {exc}")
                continue
            policy=b.get("policy") or {}
            media=b.get("media") or {}
            cal=b.get("calendar") or {}
            review=b.get("review") or {}
            print(f"\n  {profile.name} [{profile.id}]")
            print(f"    autonomy={policy.get('autonomy_enabled')} publishing={policy.get('publishing_enabled')} generation={policy.get('generation_mode')}")
            print(f"    media={media.get('total',0)} | AI analyzed={media.get('ai_analyzed',0)} | embeddings={media.get('embeddings',0)}")
            print(f"    calendar={cal.get('coverage_days',0)} days / {cal.get('future_slots',0)} slots | review={review.get('ready_options',0)} options")
            print(f"    next_action={b.get('next_action')}")
            for blocker in b.get("blockers") or []:
                print(f"    BLOCKER: {blocker.get('detail') or blocker.get('key')}")

        health=system_health.build_health(db)

    print("\nSystem health:")
    print(f"  state={health.get('state')}")
    pipe=health.get("pipeline") or {}
    print(f"  jobs: pending={pipe.get('jobs_pending',0)} running={pipe.get('jobs_running',0)} failed={pipe.get('jobs_failed',0)}")
    for warning in health.get("warnings") or []:
        print("  WARNING:",warning)

    print("\nNo sessions were created and no publishing action was executed.")
    print("="*72)
    return 0

if __name__=="__main__":
    raise SystemExit(main())
