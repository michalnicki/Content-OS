from __future__ import annotations
import os
from datetime import datetime
import httpx
from .base import Signal

class RedditProvider:
    key="reddit"
    def _approved(self)->bool:
        return os.getenv("REDDIT_DATA_API_APPROVED","").strip().lower() in {"1","true","yes"}
    def available(self)->bool:
        return self._approved() and bool(os.getenv("REDDIT_CLIENT_ID","").strip() and os.getenv("REDDIT_CLIENT_SECRET","").strip() and os.getenv("REDDIT_USER_AGENT","").strip())
    def _token(self)->str:
        if not self.available():
            raise RuntimeError("Reddit Data API wymaga zatwierdzonego dostępu, OAuth credentials i unikalnego User-Agent")
        cid=os.getenv("REDDIT_CLIENT_ID","").strip();secret=os.getenv("REDDIT_CLIENT_SECRET","").strip()
        ua=os.getenv("REDDIT_USER_AGENT","").strip()
        r=httpx.post("https://www.reddit.com/api/v1/access_token",auth=(cid,secret),
                     data={"grant_type":"client_credentials"},headers={"User-Agent":ua},timeout=20)
        r.raise_for_status()
        token=r.json().get("access_token")
        if not token: raise RuntimeError("Reddit OAuth nie zwrócił access_token")
        return token
    def collect(self,topics:list[str],region:str="PL",limit:int=20):
        token=self._token();ua=os.getenv("REDDIT_USER_AGENT","").strip()
        headers={"Authorization":f"bearer {token}","User-Agent":ua}
        signals=[]
        per_topic=max(3,min(15,limit//max(1,len(topics))))
        for topic in topics[:10]:
            r=httpx.get("https://oauth.reddit.com/search",
                        params={"q":topic,"sort":"hot","t":"week","limit":per_topic,"type":"link"},
                        headers=headers,timeout=25)
            r.raise_for_status()
            children=r.json().get("data",{}).get("children",[])
            if not children: continue
            posts=[x.get("data",{}) for x in children]
            score=sum(max(0,int(p.get("score") or 0)) for p in posts)
            comments=sum(max(0,int(p.get("num_comments") or 0)) for p in posts)
            top=sorted(posts,key=lambda p:(int(p.get("score") or 0)+2*int(p.get("num_comments") or 0)),reverse=True)[:3]
            momentum=min(100.0,10.0*len(posts)+0.08*score+0.15*comments)
            signals.append(Signal(
                source=self.key,signal_type="community_momentum",topic=topic,
                summary=f"{len(posts)} trafień z ostatniego tygodnia; score {score}; komentarze {comments}.",
                source_url=("https://www.reddit.com"+str(top[0].get("permalink",""))) if top else "",
                region=region,score=round(momentum,2),confidence=min(0.9,0.35+0.05*len(posts)),
                observed_at=datetime.utcnow(),
                raw={"posts":[{"id":p.get("id"),"subreddit":p.get("subreddit"),"title":p.get("title"),"score":p.get("score"),"comments":p.get("num_comments"),"permalink":p.get("permalink")} for p in top]}
            ))
        return sorted(signals,key=lambda s:s.score or 0,reverse=True)[:limit]
