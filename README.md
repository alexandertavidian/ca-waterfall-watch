# Are California's waterfalls flowing?

A weekly report on 14 California waterfalls, from Yosemite to Big Sur to the San Gabriel Mountains. Each one is matched to a nearby USGS stream gauge, and its current flow is compared with every past year on the same calendar date.

**Live dashboard:** https://alexandertavidian.github.io/ca-waterfall-watch/

A GitHub Action refreshes the data every Monday, so the page stays current with no manual work.

## What it answers

- **Is it flowing right now?** Status from *Roaring* down to *Trickle*, based on the latest 15-minute gauge reading.
- **Is that normal for this time of year?** Today's flow is placed among the gauge's historical percentiles for the same date, using records that go back as far as 1913.
- **When is the best time to go?** Each card shows the typical flow for every month, so you can see when each fall peaks.
- **How has it changed lately?** A five-week chart against the normal range, plus a weekly history table that grows with every run.

## How the status is decided

| Status | Rule |
|---|---|
| Roaring | Above the 90th percentile for the date |
| Strong | 75th to 90th percentile |
| Flowing | 25th to 75th percentile |
| Low | 10th to 25th percentile |
| Very low | Below the 10th percentile |
| Trickle | Under 0.5 cubic feet per second at the gauge, whatever the percentile |
| Always flowing | Spring-fed (Burney Falls) |

The percentile is interpolated between the 10th, 25th, 50th, 75th and 90th percentiles that USGS publishes for each gauge and calendar day. The trickle floor matters in southern California, where "normal" for a dry creek can be close to zero.

## Honest about proxies

Few waterfalls have a gauge of their own, so each card states the relationship:

- **Gauge on the same creek:** Vernal Fall, Rainbow Falls, Tokopah Falls, Switzer Falls
- **Gauge in the same watershed:** Yosemite Falls, Bridalveil Fall, Pfeiffer Falls, Cataract Falls
- **Nearest gauge, so an estimate:** Horsetail Falls, McWay Falls, Alamere Falls, Eaton Canyon Falls, Cedar Creek Falls

Wapama Falls was left out on purpose: the only nearby gauge sits below Hetch Hetchy dam, so it measures water releases, not snowmelt.

## Project layout

```
waterfalls.csv          the 14 waterfalls, their gauges and how they relate
src/usgs.py             downloads current, daily and historical flow from USGS
src/status.py           percentile ranking, status rules, weekly summaries
src/build.py            joins waterfalls to gauges and writes docs/data/
update.py               runs the whole pipeline
tests/                  unit tests plus a saved USGS snapshot from Dec 13, 2026
docs/index.html         the dashboard (plain HTML, CSS and JavaScript, no framework)
.github/workflows/      the Monday update job
```

## Run it yourself

```bash
pip install -r requirements.txt
pytest -q
python update.py                                        # live data from USGS
python update.py --from tests/fixtures/usgs_2026-12-13.json   # replay a saved snapshot
```

The pipeline uses only the Python standard library. Then open `docs/index.html` through any local web server, for example `python -m http.server -d docs`.

## Data and limits

- Stream data: [USGS Water Services](https://waterservices.usgs.gov/) (instantaneous values, daily values and daily statistics).
- A gauge reading is a guide, not a guarantee. Always check the park's own conditions page, and stay away from fast water near the top of any fall.
- Map positions are approximate.

## License

MIT
