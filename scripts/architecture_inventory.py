#!/usr/bin/env python3
"""Read-only, deterministic API and module inventory for A0.

Usage:
  python scripts/architecture_inventory.py > artifacts/architecture-inventory.json

Never writes to application databases or calls external providers.
"""
from __future__ import annotations

import ast
import json
from collections import defaultdict
from pathlib import Path

from fastapi.routing import APIRoute

from app import main


ROOT = Path(__file__).resolve().parents[1]


def _local_imports(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    imports = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.update(alias.name for alias in node.names if alias.name.startswith("app."))
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                # Relative import: record exactly as written, without guessing package ownership.
                imports.add("." * node.level + (node.module or ""))
            elif (node.module or "").startswith("app."):
                imports.add(node.module)
    return sorted(imports)


def collect() -> dict:
    routes = []
    for route in main.app.routes:
        if not isinstance(route, APIRoute):
            continue
        for method in sorted(route.methods or []):
            routes.append({
                "method": method,
                "path": route.path,
                "name": route.name,
                "guard_class": type(route).__name__,
                "tenant_guard": isinstance(route, main.TenantScopedRoute)
                    and route.path not in main.TENANT_GUARD_PUBLIC_PATHS,
                "public_exception": route.path in main.TENANT_GUARD_PUBLIC_PATHS,
                "response_model": str(route.response_model) if route.response_model else None,
                "status_code": route.status_code,
            })
    routes.sort(key=lambda r: (r["path"], r["method"]))

    modules = []
    for path in sorted((ROOT / "app").rglob("*.py")):
        modules.append({
            "path": path.relative_to(ROOT).as_posix(),
            "imports": _local_imports(path),
            "lines": len(path.read_text(encoding="utf-8").splitlines()),
        })

    ownership = defaultdict(list)
    for module in modules:
        parts = Path(module["path"]).parts
        owner = parts[1] if len(parts) > 2 else "app-root"
        ownership[owner].append(module["path"])

    return {
        "schema_version": 1,
        "route_count": len(routes),
        "routes": routes,
        "modules": modules,
        "ownership": {k: sorted(v) for k, v in sorted(ownership.items())},
        "limitations": [
            "Static imports are not a runtime call graph.",
            "Route metadata does not prove resource-level authorization.",
            "Provider E2E and GPU execution require separate validation.",
            "Response status/error semantics require targeted characterization tests.",
        ],
    }


if __name__ == "__main__":
    print(json.dumps(collect(), indent=2, ensure_ascii=False, sort_keys=True))
