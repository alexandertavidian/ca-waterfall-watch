import datetime as dt
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import build  # noqa: E402
import status as S  # noqa: E402
import usgs  # noqa: E402

FIXTURE = ROOT / "tests" / "fixtures" / "usgs_2026-12-13.json"


def test_percentile_rank_hits_the_known_points():
    pcts = [10, 20, 40, 80, 160]
    for q, want in zip(pcts, S.PCT_LEVELS):
        assert S.percentile_rank(q, pcts) == pytest.approx(want)
    assert S.percentile_rank(30, pcts) == pytest.approx(37.5)


def test_percentile_rank_edges():
    pcts = [10, 20, 40, 80, 160]
    assert S.percentile_rank(0, pcts) == 0
    assert S.percentile_rank(5, pcts) == pytest.approx(5)
    assert 90 < S.percentile_rank(1000, pcts) < 99
    assert S.percentile_rank(None, pcts) is None
    assert S.percentile_rank(5, [1, None, 3, 4, 5]) is None


def test_tied_zero_percentiles_resolve_upward():
    # Dry-creek gauges often have p10 = p25 = 0.
    assert S.percentile_rank(0.14, [0, 0, 0.02, 1.2, 5.9]) == pytest.approx(52.54, abs=0.01)


def test_percentile_rank_is_monotonic():
    pcts = [0.5, 0.8, 1.7, 4, 9.2]
    qs = [0.01 * i for i in range(1, 2000)]
    ranks = [S.percentile_rank(q, pcts) for q in qs]
    assert all(b >= a for a, b in zip(ranks, ranks[1:]))


def test_classify():
    assert S.classify(100, 95) == "roaring"
    assert S.classify(100, 80) == "strong"
    assert S.classify(100, 50) == "flowing"
    assert S.classify(100, 15) == "low"
    assert S.classify(100, 5) == "very_low"
    assert S.classify(0.2, 95) == "trickle"  # high for the date, still tiny
    assert S.classify(None, None, "spring_fed") == "always"
    assert S.classify(None, None) == "no_data"


def test_weekly_groups_monday_to_sunday():
    ref = dt.date(2026, 12, 13)
    days = [[f"12-{d:02d}", 10, 5, 8, 10, 12, 20] for d in range(7, 14)]
    weeks = S.weekly(days, ref)
    assert [w["week"] for w in weeks] == ["2026-12-07"]
    assert weeks[0]["pct"] == pytest.approx(50)


def test_year_rollover():
    assert S.infer_year("12-31", dt.date(2027, 1, 4)) == dt.date(2026, 12, 31)


def test_build_from_fixture():
    snap = json.loads(FIXTURE.read_text())
    latest, hist = build.build(snap, build.load_waterfalls())
    falls = {w["id"]: w for w in latest["waterfalls"]}
    assert len(falls) == 14
    assert falls["burney-falls"]["status"] == "always"
    assert falls["cedar-creek-falls"]["status"] == "trickle"
    assert falls["vernal-fall"]["status"] == "flowing"
    assert falls["vernal-fall"]["peak_month"] == 4  # May
    assert sum(latest["counts"].values()) == 14
    assert {h["week"] for h in hist} >= {"2026-11-16", "2026-11-23", "2026-11-30"}


def test_reduce_matches_fixture_shape():
    iv = {"value": {"timeSeries": [{"sourceInfo": {"siteCode": [{"value": "1"}]},
                                    "values": [{"value": [{"dateTime": "2026-12-13T10:00:00.000-08:00", "value": "12.34"}]}]}]}}
    dv = {"value": {"timeSeries": [{"sourceInfo": {"siteCode": [{"value": "1"}]},
                                    "values": [{"value": [{"dateTime": "2026-12-12T00:00:00.000", "value": "11"}]}]}]}}
    stat = [{"site_no": "1", "ts_id": "a", "month_nu": m, "day_nu": d, "count_nu": "20",
             "begin_yr": "2000", "end_yr": "2025", "p10_va": "1", "p25_va": "2",
             "p50_va": "3", "p75_va": "4", "p90_va": "5"}
            for m, d in [("12", "12"), ("12", "13"), ("5", "1")]]
    (g,) = usgs.reduce(iv, dv, stat, dt.date(2026, 12, 13))
    assert g["cfs"] == 12.3
    assert g["today"] == [1, 2, 3, 4, 5]
    assert g["days"] == [["12-12", 11, 1, 2, 3, 4, 5]]
    assert len(g["monthly"]) == 12 and g["monthly"][4] == 3
