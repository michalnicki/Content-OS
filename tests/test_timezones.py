from datetime import datetime

from app.services.time_utils import parse_external_to_utc_naive, utc_naive_to_local


def test_meta_offset_timestamp_normalizes_to_utc():
    value=parse_external_to_utc_naive("2026-07-01T18:00:00+02:00")
    assert value==datetime(2026,7,1,16,0,0)


def test_utc_timestamp_restores_polish_summer_local_time():
    local=utc_naive_to_local(datetime(2026,7,1,16,0,0),"Europe/Warsaw")
    assert local==datetime(2026,7,1,18,0,0)


def test_utc_timestamp_restores_polish_winter_local_time():
    local=utc_naive_to_local(datetime(2026,12,1,17,0,0),"Europe/Warsaw")
    assert local==datetime(2026,12,1,18,0,0)
