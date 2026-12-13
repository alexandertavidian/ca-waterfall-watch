"""Turn a stream gauge reading into a waterfall status.

The idea: a waterfall's flow tracks the flow of the creek it sits on. USGS
publishes, for every gauge and every calendar day, the 10th/25th/50th/75th/90th
percentile of daily mean flow over the gauge's whole record. Comparing today's
flow with those percentiles tells us whether the creek is running low, normal
or high *for this time of year*. A floor on absolute flow catches the case
where "normal" still means almost nothing (southern California in a dry fall).
"""
from __future__ import annotations

import datetime as dt
from statistics import median

PCT_LEVELS = (10, 25, 50, 75, 90)

# Below this many cubic feet per second at the gauge we call it a trickle,
# whatever the percentile says.
TRICKLE_CFS = 0.5

STATUSES = {
    "roaring": "Roaring",
    "strong": "Strong",
    "flowing": "Flowing",
    "low": "Low",
    "very_low": "Very low",
    "trickle": "Trickle",
    "always": "Always flowing",
    "no_data": "No data",
}

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
          "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def percentile_rank(q: float | None, pcts) -> float | None:
    """Where flow q falls in the historical distribution for this date (0 to 99).

    pcts holds the 10/25/50/75/90th percentiles. Between known points we
    interpolate linearly; below the 10th we scale toward zero flow; above the
    90th we approach 99 without reaching it.
    """
    if q is None or pcts is None or any(p is None for p in pcts):
        return None
    if q <= 0:
        return 0.0
    p90 = pcts[-1]
    if q >= p90:
        if p90 <= 0:
            return 99.0
        return min(99.0, 90.0 + 10.0 * (1.0 - p90 / q))
    points = [(0.0, 0.0)] + list(zip(pcts, PCT_LEVELS))
    # Walk from the top so a run of tied values (often zeros) resolves upward.
    for (x0, y0), (x1, y1) in reversed(list(zip(points[:-1], points[1:]))):
        if x0 <= q <= x1 and x1 > x0:
            return y0 + (y1 - y0) * (q - x0) / (x1 - x0)
    return None


def classify(cfs: float | None, pct: float | None, link: str = "") -> str:
    """Status key for one waterfall."""
    if link == "spring_fed":
        return "always"
    if cfs is None or pct is None:
        return "no_data"
    if cfs < TRICKLE_CFS:
        return "trickle"
    if pct >= 90:
        return "roaring"
    if pct >= 75:
        return "strong"
    if pct >= 25:
        return "flowing"
    if pct >= 10:
        return "low"
    return "very_low"


def infer_year(mmdd: str, ref: dt.date) -> dt.date:
    """Daily rows carry month-day only; attach the year relative to ref."""
    m, d = (int(x) for x in mmdd.split("-"))
    year = ref.year if m <= ref.month else ref.year - 1
    return dt.date(year, m, d)


def weekly(days, ref: dt.date, min_days: int = 4):
    """Summarize daily rows into Monday-to-Sunday weeks.

    days: [[mm-dd, mean_cfs, p10, p25, p50, p75, p90], ...]
    Returns [{week, cfs, pct}] for weeks with at least min_days readings.
    """
    buckets: dict[dt.date, list] = {}
    for row in days:
        day = infer_year(row[0], ref)
        start = day - dt.timedelta(days=day.weekday())
        pct = percentile_rank(row[1], row[2:7])
        if pct is None or row[1] is None:
            continue
        buckets.setdefault(start, []).append((row[1], pct))
    out = []
    for start in sorted(buckets):
        vals = buckets[start]
        if len(vals) < min_days:
            continue
        out.append({
            "week": start.isoformat(),
            "cfs": _r3(median(v[0] for v in vals)),
            "pct": round(median(v[1] for v in vals), 1),
        })
    return out


def peak_month(monthly) -> int | None:
    """Index (0-11) of the month with the highest median flow."""
    vals = [(v, i) for i, v in enumerate(monthly or []) if v is not None]
    return max(vals)[1] if vals else None


def _r3(v: float) -> float:
    """Three significant figures."""
    return float(f"{v:.3g}") if v else 0.0
