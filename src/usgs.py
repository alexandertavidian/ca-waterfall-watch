"""Download what we need from the USGS Water Services API.

Three requests per batch of up to 10 gauges (the service's limit):
  iv   latest 15-minute discharge reading
  dv   daily mean discharge for the last few weeks
  stat daily percentiles of discharge over each gauge's full record

The result is reduced to a compact per-gauge record, the same shape as
tests/fixtures/usgs_2026-12-13.json, so the rest of the pipeline can run
from a saved snapshot as well as from the live service.
"""
from __future__ import annotations

import datetime as dt
import gzip
import http.client
import json
import time
import urllib.error
import urllib.request
from statistics import median
from zoneinfo import ZoneInfo

BASE = "https://waterservices.usgs.gov/nwis/"
PARAM = "00060"  # discharge, cubic feet per second
DAYS = 35
TZ = ZoneInfo("America/Los_Angeles")
HEADERS = {"User-Agent": "ca-waterfall-watch (weekly portfolio project)", "Accept-Encoding": "gzip"}
RETRIES = 5


def _get(path: str, timeout: int = 90, retries: int = RETRIES, wait: float = 5.0) -> str:
    """GET a USGS endpoint, gzip-compressed, retrying dropped or slow responses.

    The service sometimes closes a long response partway through, so a cut-off
    download, a timeout or a 5xx is retried with a growing pause.
    """
    req = urllib.request.Request(BASE + path, headers=HEADERS)
    for attempt in range(1, retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                body = r.read()
                if r.headers.get("Content-Encoding") == "gzip":
                    body = gzip.decompress(body)
                return body.decode("utf-8")
        except urllib.error.HTTPError as e:
            if e.code < 500 or attempt == retries:
                raise
        except (http.client.IncompleteRead, urllib.error.URLError, TimeoutError,
                ConnectionError, EOFError, OSError):
            if attempt == retries:
                raise
        print(f"  USGS request failed (try {attempt} of {retries}), retrying: {path[:60]}")
        time.sleep(wait * attempt)


def r3(x):
    """Round to three significant figures, keeping None."""
    if x is None or x == "":
        return None
    try:
        v = float(x)
    except ValueError:
        return None
    if v == 0:
        return 0
    out = float(f"{v:.3g}")
    return int(out) if out.is_integer() else out


def parse_rdb(text: str):
    lines = [l for l in text.splitlines() if l and not l.startswith("#")]
    header = lines[0].split("\t")
    return [dict(zip(header, l.split("\t"))) for l in lines[2:]]


def reduce(iv_json: dict, dv_json: dict, stat_rows: list, today: dt.date) -> list:
    """Combine the three responses into compact per-gauge records."""
    latest = {}
    for ts in iv_json["value"]["timeSeries"]:
        site = ts["sourceInfo"]["siteCode"][0]["value"]
        vals = ts["values"][0]["value"]
        if vals:
            latest[site] = (vals[-1]["dateTime"][:16], float(vals[-1]["value"]))

    daily = {}
    for ts in dv_json["value"]["timeSeries"]:
        site = ts["sourceInfo"]["siteCode"][0]["value"]
        daily[site] = [(v["dateTime"][:10], float(v["value"]))
                       for v in ts["values"][0]["value"]]

    by_site: dict[str, dict[str, list]] = {}
    for r in stat_rows:
        by_site.setdefault(r["site_no"], {}).setdefault(r["ts_id"], []).append(r)

    out = []
    for site, series in by_site.items():
        # A gauge can carry more than one discharge series; keep the longest.
        rows = max(series.values(), key=lambda rs: sum(int(r["count_nu"] or 0) for r in rs))
        stats = {f'{int(r["month_nu"])}-{int(r["day_nu"])}':
                 [r3(r[k]) for k in ("p10_va", "p25_va", "p50_va", "p75_va", "p90_va")]
                 for r in rows}
        counts = {f'{int(r["month_nu"])}-{int(r["day_nu"])}': int(r["count_nu"] or 0) for r in rows}
        monthly = []
        for m in range(1, 13):
            vals = [float(r["p50_va"]) for r in rows if int(r["month_nu"]) == m and r["p50_va"] != ""]
            monthly.append(r3(median(vals)) if vals else None)
        key = f"{today.month}-{today.day}"
        days = []
        for d, v in daily.get(site, [])[-DAYS:]:
            k = f"{int(d[5:7])}-{int(d[8:10])}"
            days.append([d[5:], r3(v), *(stats.get(k) or [None] * 5)])
        t, cfs = latest.get(site, (None, None))
        out.append({
            "site": site,
            "cfs": r3(cfs),
            "t": t,
            "yrs": [rows[0]["begin_yr"], rows[0]["end_yr"]],
            "today": stats.get(key),
            "n": counts.get(key),
            "monthly": monthly,
            "days": days,
        })
    return out


def _daily(sites: list[str]) -> dict:
    """Daily means for the last 40 days, one gauge per request to keep each response small."""
    series = []
    for site in sites:
        js = json.loads(_get(f"dv/?format=json&sites={site}&parameterCd={PARAM}&period=P40D&siteStatus=all"))
        series += js["value"]["timeSeries"]
    return {"value": {"timeSeries": series}}


def fetch(sites: list[str], now: dt.datetime | None = None) -> dict:
    now = now or dt.datetime.now(TZ)
    gauges = []
    for i in range(0, len(sites), 10):
        batch = ",".join(sites[i:i + 10])
        iv = json.loads(_get(f"iv/?format=json&sites={batch}&parameterCd={PARAM}&siteStatus=all"))
        dv = _daily(sites[i:i + 10])
        stat = parse_rdb(_get(f"stat/?format=rdb&sites={batch}&statReportType=daily"
                              f"&statTypeCd=all&parameterCd={PARAM}"))
        gauges += reduce(iv, dv, stat, now.date())
    return {"fetched": now.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M"), "gauges": gauges}
