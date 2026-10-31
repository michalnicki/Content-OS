from datetime import datetime

from app.services.calendar_service import month_bounds
from app.services.session_planner import _distributed_sequence, _lane_sequence, _schedule_days
from app.services.strategy_engine import _format_key


def test_lane_sequence_preserves_total_and_mix():
    seq=_lane_sequence({"proven":6,"adjacent":3,"experiments":1},10)
    assert len(seq)==10
    assert seq.count("proven")==6
    assert seq.count("adjacent")==3
    assert seq.count("experiment")==1


def test_schedule_days_respects_horizon_and_target():
    days=_schedule_days(12,30,[3,4,2,3,3])
    assert len(days)==12
    assert min(days)>=0
    assert max(days)<30


def test_format_distribution_exact_length():
    seq=_distributed_sequence({"photo":0.4,"carousel":0.3,"reel":0.3},17,["photo","carousel","reel"])
    assert len(seq)==17
    assert set(seq)<= {"photo","carousel","reel"}


def test_calendar_bounds_cover_full_weeks():
    month_start,next_month,grid_start,grid_end=month_bounds("2026-11-01")
    assert month_start==datetime(2026,11,1)
    assert next_month==datetime(2026,12,1)
    assert grid_start.weekday()==0
    assert grid_end.weekday()==0
    assert grid_start<=month_start<next_month<=grid_end


def test_format_normalization():
    assert _format_key("CAROUSEL_ALBUM")=="carousel"
    assert _format_key("REELS")=="reel"
    assert _format_key("IMAGE")=="photo"
