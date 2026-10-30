"""Research provider contracts.

Providers return normalized signals. Planner consumes only normalized records,
so external APIs can be added/removed without changing strategy logic.
"""
from __future__ import annotations
from dataclasses import dataclass, asdict
from datetime import datetime
from typing import Protocol, Iterable

@dataclass
class Signal:
    source:str
    signal_type:str
    topic:str
    summary:str=""
    source_url:str=""
    region:str=""
    score:float|None=None
    confidence:float|None=None
    observed_at:datetime|None=None
    valid_from:datetime|None=None
    valid_until:datetime|None=None
    raw:dict|None=None
    def to_dict(self):
        d=asdict(self)
        for k in ("observed_at","valid_from","valid_until"):
            if d[k]: d[k]=d[k].isoformat()
        return d

class ResearchProvider(Protocol):
    key:str
    def available(self)->bool: ...
    def collect(self, topics:list[str], region:str="PL", limit:int=20)->Iterable[Signal]: ...

class ProviderRegistry:
    def __init__(self): self._providers={}
    def register(self,provider:ResearchProvider): self._providers[provider.key]=provider
    def get(self,key:str): return self._providers.get(key)
    def available(self): return [k for k,p in self._providers.items() if p.available()]
    def all(self): return dict(self._providers)

registry=ProviderRegistry()
