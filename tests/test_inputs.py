"""입력·환산 검증: 데이터 무결성, 운행일, 요금 시간대, 편도 에너지 유도."""
import pytest

from v2g_optimizer.params import RunOptions, load_params
from v2g_optimizer.timegrid import buy_price, locations, tou_band


def test_operating_days_2025(ctx):
    assert len(ctx.smp) == 365
    assert len(ctx.days) == 244          # 2025 평일 − 공휴일


def test_recent_period_loads():
    from v2g_optimizer.data import load_smp
    p = load_params(opts=RunOptions(smp_period="recent"))
    assert len(load_smp(p)) == 365


def test_trip_energy_matches_team_sheet(params):
    # 「일렉시티2층전기버스_비용계산_쉬운정리」 2_전비·충전 탭 값
    assert params.trip_kwh("spring_fall") == pytest.approx(77.43, abs=0.01)
    assert params.trip_kwh("summer") == pytest.approx(92.92, abs=0.01)
    assert params.trip_kwh("winter") == pytest.approx(88.23, abs=0.01)


def test_schedule_covers_day(params):
    loc = locations(params)
    assert len(loc) == 48
    assert loc.count("drive") == 6 and loc.count("site") == 18 and loc.count("depot") == 24


@pytest.mark.parametrize("season,hour,band", [("winter", 3, 0), ("winter", 10, 2), ("winter", 13, 1),
                                              ("summer", 16, 2), ("summer", 21, 1), ("spring_fall", 23, 0)])
def test_tou_band(season, hour, band):
    assert tou_band(season, hour) == band


def test_buy_price_includes_adders(params):
    assert buy_price(params, "summer", 3) == pytest.approx((79.2 + 14.0) * 1.027)


def test_overrides_do_not_leak():
    a = load_params(**{"battery.pack_value_usd_per_kwh": 999.0})
    b = load_params()
    assert a.raw["battery"]["pack_value_usd_per_kwh"] == 999.0
    assert b.raw["battery"]["pack_value_usd_per_kwh"] == 128.0


def test_unknown_override_rejected():
    with pytest.raises(KeyError):
        load_params(**{"battery.not_a_key": 1})
