from __future__ import annotations
import os

class GoogleTrendsProvider:
    key="google_trends"
    def available(self)->bool:
        # Official Google Trends API remains limited-access alpha. We do not fake
        # availability with an unofficial scraper.
        return os.getenv("GOOGLE_TRENDS_ALPHA_ENABLED","").strip().lower() in {"1","true","yes"}
    def collect(self,topics:list[str],region:str="PL",limit:int=20):
        raise RuntimeError("Google Trends official API adapter requires alpha credentials/contract before requests can be implemented safely")
