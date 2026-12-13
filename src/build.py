"""Join waterfalls to their gauges and write the dashboard's data files."""
from __future__ import annotations

import csv
import datetime as dt
import json
from pathlib import Path

import status as S

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "docs" / "data"
STALE_HOURS = 72


def load_waterfalls(path: Path = ROOT / "waterfalls.csv") -> list[dict]:
    with open(path, newline="") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        r["lat"], r["lon"] = float(r["lat"]), float(r["lon"])
    return rows


def current_reading(g: dict, fetched: dt.datetime):
    """Latest instantaneous reading, or the last daily mean if that is stale."""
    if g.get("cfs") is not None and g.get("t"):
        t = dt.datetime.fromisoformat(g["t"])
        if (fetched.replace(tzinfo=None) - t).total_seconds() < STALE_HOURS * 3600:
            return g["cfs"], g["t"], "live"
    if g.get("days"):
        last = g["days"][-1]
        return last[1], last[0], "daily"
    return None, None, "none"


def build(snapshot: dict, falls: list[dict]):
    fetched = dt.datetime.fromisoformat(snapshot["fetched"])
    ref = fetched.date()
    gauges = {g["site"]: g for g in snapshot["gauges"]}
    out, hist = [], []
    for w in falls:
        g = gauges.get(w["site"]) if w["site"] else None
        rec = {k: w[k] for k in ("id", "name", "area", "region", "lat", "lon", "site", "link", "note")}
        if g is None:
            rec.update(status=S.classify(None, None, w["link"]), cfs=None, pct=None)
            out.append(rec)
            continue
        cfs, when, source = current_reading(g, fetched)
        pct = S.percentile_rank(cfs, g.get("today"))
        key = S.classify(cfs, pct, w["link"])
        pm = S.peak_month(g.get("monthly"))
        peak = g["monthly"][pm] if pm is not None else None
        weeks = S.weekly(g.get("days", []), ref)
        rec.update(
            status=key,
            cfs=cfs,
            reading_time=when,
            reading_source=source,
            pct=None if pct is None else round(pct, 1),
            today=g.get("today"),
            years=g.get("yrs"),
            n_years=g.get("n"),
            monthly=g.get("monthly"),
            peak_month=pm,
            share_of_peak=None if not peak or cfs is None else round(cfs / peak, 3),
            days=g.get("days"),
            weeks=[{**wk, "status": S.classify(wk["cfs"], wk["pct"], w["link"])} for wk in weeks],
        )
        out.append(rec)
        for wk in rec["weeks"]:
            hist.append({"week": wk["week"], "id": w["id"], "cfs": wk["cfs"], "pct": wk["pct"], "status": wk["status"]})
    counts = {}
    for r in out:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    latest = {
        "updated": snapshot["fetched"] + "Z",
        "as_of": ref.isoformat(),
        "trickle_cfs": S.TRICKLE_CFS,
        "statuses": S.STATUSES,
        "counts": counts,
        "waterfalls": out,
    }
    return latest, hist


def merge_history(path: Path, rows: list[dict]) -> list[dict]:
    """Upsert weekly rows by (week, id) so each run extends the record."""
    old = []
    if path.exists():
        with open(path, newline="") as f:
            old = list(csv.DictReader(f))
    keyed = {(r["week"], r["id"]): r for r in old}
    for r in rows:
        keyed[(r["week"], r["id"])] = {k: str(v) for k, v in r.items()}
    return sorted(keyed.values(), key=lambda r: (r["week"], r["id"]))


def write(latest: dict, hist: list[dict], out_dir: Path = DATA):
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "latest.json").write_text(json.dumps(latest, separators=(",", ":")))
    merged = merge_history(out_dir / "history.csv", hist)
    with open(out_dir / "history.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["week", "id", "cfs", "pct", "status"])
        w.writeheader()
        w.writerows(merged)
    return merged
