from __future__ import annotations
import os

class TikTokResearchProvider:
    key="tiktok_research"
    def available(self)->bool:
        return os.getenv("TIKTOK_RESEARCH_APPROVED","").strip().lower() in {"1","true","yes"} and bool(os.getenv("TIKTOK_RESEARCH_TOKEN","").strip())
    def collect(self,topics:list[str],region:str="PL",limit:int=20):
        raise RuntimeError("TikTok Research Tools are not a general commercial trend API; provider requires separately approved research access")
