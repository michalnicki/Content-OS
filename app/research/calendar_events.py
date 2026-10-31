from __future__ import annotations
from datetime import date, datetime, timedelta
from .base import Signal

SOURCE_URL="https://www.gov.pl/web/your-europe/working-time-setting-and-settlement"

def _easter_sunday(year:int)->date:
    a=year%19;b=year//100;c=year%100;d=b//4;e=b%4;f=(b+8)//25;g=(b-f+1)//3
    h=(19*a+b-d-g+15)%30;i=c//4;k=c%4;l=(32+2*e+2*i-h-k)%7
    m=(a+11*h+22*l)//451
    month=(h+l-7*m+114)//31
    day=((h+l-7*m+114)%31)+1
    return date(year,month,day)

def polish_public_events(year:int)->list[tuple[date,str,str]]:
    easter=_easter_sunday(year)
    return [
        (date(year,1,1),"Nowy Rok","public_holiday"),
        (date(year,1,6),"Święto Trzech Króli","public_holiday"),
        (easter,"Wielkanoc","public_holiday"),
        (easter+timedelta(days=1),"Poniedziałek Wielkanocny","public_holiday"),
        (date(year,5,1),"Święto Pracy","public_holiday"),
        (date(year,5,3),"Święto Konstytucji 3 Maja","public_holiday"),
        (easter+timedelta(days=49),"Zielone Świątki","public_holiday"),
        (easter+timedelta(days=60),"Boże Ciało","public_holiday"),
        (date(year,8,15),"Wniebowzięcie NMP / Święto Wojska Polskiego","public_holiday"),
        (date(year,11,1),"Wszystkich Świętych","public_holiday"),
        (date(year,11,11),"Narodowe Święto Niepodległości","public_holiday"),
        (date(year,12,24),"Wigilia","public_holiday"),
        (date(year,12,25),"Boże Narodzenie","public_holiday"),
        (date(year,12,26),"Drugi dzień Bożego Narodzenia","public_holiday"),
    ]

class CalendarEventsProvider:
    key="calendar_pl"
    def available(self)->bool:return True
    def collect(self,topics:list[str],region:str="PL",limit:int=20):
        if str(region or "").upper()!="PL":
            return []
        today=date.today()
        end=today+timedelta(days=120)
        rows=[]
        for year in {today.year,end.year}:
            for when,name,kind in polish_public_events(year):
                if today<=when<=end:
                    rows.append(Signal(
                        source=self.key,signal_type=kind,topic=name,
                        summary=f"Oficjalne polskie święto: {name}. Potencjalny kontekst publikacji, jeśli pasuje do profilu.",
                        source_url=SOURCE_URL,region="PL",score=1.0,confidence=1.0,
                        observed_at=datetime.utcnow(),valid_from=datetime.combine(when,datetime.min.time()),
                        valid_until=datetime.combine(when,datetime.max.time()),
                        raw={"date":when.isoformat(),"official":True},
                    ))
        rows.sort(key=lambda s:s.valid_from or datetime.max)
        return rows[:limit]
