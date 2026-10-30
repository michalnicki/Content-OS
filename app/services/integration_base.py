from __future__ import annotations
from dataclasses import dataclass, asdict
from typing import Any

@dataclass
class IntegrationStatus:
    key: str
    name: str
    configured: bool
    connected: bool
    detail: str = ""
    capabilities: list[str] | None = None

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["capabilities"] = self.capabilities or []
        return data
