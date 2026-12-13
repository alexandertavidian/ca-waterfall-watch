"""Weekly update: fetch USGS readings, score every waterfall, write docs/data.

    python update.py                       # live data from USGS
    python update.py --from snapshot.json  # rerun from a saved snapshot
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

import build  # noqa: E402
import usgs  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="snapshot", help="saved USGS snapshot (JSON)")
    args = ap.parse_args()
    falls = build.load_waterfalls()
    if args.snapshot:
        snap = json.loads(Path(args.snapshot).read_text())
    else:
        sites = sorted({w["site"] for w in falls if w["site"]})
        snap = usgs.fetch(sites)
    latest, hist = build.build(snap, falls)
    merged = build.write(latest, hist)
    print(f"Updated {latest['updated']}: {latest['counts']}  ({len(merged)} weekly rows)")
    for w in latest["waterfalls"]:
        pct = "" if w.get("pct") is None else f"{w['pct']:5.1f} pct"
        cfs = "" if w.get("cfs") is None else f"{w['cfs']} cfs"
        print(f"  {w['name']:<22} {latest['statuses'][w['status']]:<15} {cfs:<12} {pct}")


if __name__ == "__main__":
    main()
