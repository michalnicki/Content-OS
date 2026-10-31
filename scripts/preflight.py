from __future__ import annotations
import compileall
import json
import sys

def main()->int:
    print("Content OS preflight")
    print("="*60)
    ok=compileall.compile_dir("app",quiet=1)
    print(f"[{'OK' if ok else 'FAIL'}] Python compile")
    if not ok:
        return 1
    try:
        from app.database import SessionLocal
        from app.services.system_health import build_health
        import app.main  # noqa: F401
        print("[OK] app.main import")
    except Exception as exc:
        print(f"[FAIL] import: {exc}")
        return 1
    try:
        with SessionLocal() as db:
            health=build_health(db)
        print(json.dumps(health,ensure_ascii=False,indent=2,default=str))
    except Exception as exc:
        print(f"[WARN] health check unavailable before first app startup: {exc}")
        return 0
    warnings=health.get("warnings") or []
    if warnings:
        print("\nWarnings:")
        for warning in warnings:
            print(" -",warning)
    print("\nPreflight complete.")
    return 0

if __name__=="__main__":
    raise SystemExit(main())
