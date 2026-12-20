"""Fill the archive with days from before the radar started, rebuilt from Open-Meteo's HRRR history.

HRRR only (Open-Meteo keeps no RRFS history), no ensembles, clouds or NWS discussion. Open-Meteo builds its history
from the first hours of each HRRR run, so a rebuilt day is a bit sharper than a real midday forecast was; the
archive marks these days ("rebuilt") and never overwrites a day the radar archived itself.

  python3 scripts/backfill_hrrr.py fetch 2026-01 2026-02     # months of HRRR history into the cache (Open-Meteo calls)
  python3 scripts/backfill_hrrr.py build 2026-01 2026-02     # cached months -> data/archive/<date>.json (no calls)
  python3 scripts/backfill_hrrr.py fetch-days days.json      # only the days pilots flew, only the sites flown
  python3 scripts/backfill_hrrr.py build-days days.json      #   (days.json: [{"date": "2023-06-04", "site": "brace"}, ...])

One request per month for all sites and height points: about 800 weighted calls a month. The cache (default
~/hrrr_hist, override with HRRR_CACHE) is the raw input, so the days can be rebuilt later with new rules.
"""
import gzip
import json
import os
import sys
import urllib.parse
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build_forecast as bf  # noqa: E402

CACHE = Path(os.environ.get("HRRR_CACHE", Path.home() / "hrrr_hist"))
BASE = "https://historical-forecast-api.open-meteo.com/v1/forecast"
MID = "ncep_hrrr_conus"
LEAD = 3                      # the day type needs the 3 days before


def month_span(ym):
    y, m = map(int, ym.split("-"))
    first = date(y, m, 1)
    last = (date(y + (m == 12), m % 12 + 1, 1) - timedelta(days=1))
    return first, last


def sites_now():
    parents = json.loads((ROOT / "sites.json").read_text())["sites"]
    return parents, bf.expand_sites(parents)


def fetch(ym):
    first, last = month_span(ym)
    last = min(last, date.today() - timedelta(days=1))
    _fetch(ym, first, last, sites_now()[1], CACHE / f"{ym}.json.gz")


def _fetch(tag, first, last, sites, out):
    ym = tag
    if out.exists():
        print(f"{ym}: cached")
        return
    hourly = bf.SURFACE_VARS + bf.SKYGRAM_VARS + ["boundary_layer_height"] + bf.level_vars(bf.DET_FETCH_LEVELS)
    for hv in (hourly + ["sensible_heat_flux"], hourly):
        q = {"latitude": ",".join(str(s["lat"]) for s in sites), "longitude": ",".join(str(s["lon"]) for s in sites),
             "hourly": ",".join(hv), "models": MID, "timezone": bf.TZ, "wind_speed_unit": "kn",
             "start_date": (first - timedelta(days=LEAD)).isoformat(), "end_date": last.isoformat()}
        if all(s.get("lz_ft") is not None or s.get("_hpoint") for s in sites):       # as the radar asks
            q["elevation"] = ",".join("nan" if s.get("_hpoint") else f"{s.get('model_ground_ft', s['lz_ft']) / bf.FT:.0f}"
                                      for s in sites)
        url = BASE + "?" + urllib.parse.urlencode(q)
        try:
            data = bf.http_json(url, tries=2, timeout=600)   # the history API can be slow
            break
        except bf.Limited:
            raise
        except Exception as e:  # noqa: BLE001 - a variable the history lacks: ask again without it
            print(f"{ym}: {e}, trying without surface heat flux")
    else:
        raise RuntimeError(f"{ym}: no data")
    data = data if isinstance(data, list) else [data]
    out.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(out, "wt") as fh:
        json.dump({"ids": [s["id"] for s in sites], "data": data}, fh, separators=(",", ":"))
    ndays = (last - first).days + 1 + LEAD
    print(f"{ym}: {len(data)} points, about {len(sites) * max(1, len(hv) / 10) * max(1, ndays / 14):.0f} weighted calls")


def cut(d, keep):
    hr = d.get("hourly") or {}
    ix = [i for i, t in enumerate(hr.get("time", [])) if t[:10] in keep]
    return dict(d, hourly={k: [v[i] for i in ix] for k, v in hr.items()})


def build(ym):
    first, last = month_span(ym)
    with gzip.open(CACHE / f"{ym}.json.gz", "rt") as fh:
        c = json.load(fh)
    _build(c, first, last)


def _build(c, first, last, only=None):
    parents, sites = sites_now()
    if only:                                            # flight days: just the sites flown that day
        parents = [p for p in parents if p["id"] in only]
        sites = [s for s in sites if s.get("parent", s["id"]) in only]
    pos = {sid: k for k, sid in enumerate(c["ids"])}
    sites = [s for s in sites if s["id"] in pos]          # a point added since the fetch: left out
    folder = ROOT / "data" / "archive"
    ix_path = folder / "index.json"
    ix = json.loads(ix_path.read_text()) if ix_path.exists() else {"dates": []}
    rebuilt = set(ix.get("rebuilt", []))
    n = 0
    d = first
    while d <= last:
        ds = d.isoformat()
        path = folder / f"{ds}.json"
        if path.exists() and ds not in rebuilt:          # a day the radar archived itself stays
            d += timedelta(days=1)
            continue
        keep = {(d - timedelta(days=k)).isoformat() for k in range(LEAD + 1)}
        data = [cut(c["data"][pos[s["id"]]], keep) for s in sites]
        if not any(sum(v is not None for t, v in zip(x["hourly"].get("time", []), x["hourly"].get("temperature_2m", [])) if t[:10] == ds)
                   for x in data):                     # no data for the day itself
            d += timedelta(days=1)
            continue
        at = datetime.combine(d, datetime.min.time(), tzinfo=bf._tz()).replace(hour=12, minute=30)
        bf._NOW = at
        bf.GRAD.clear()
        info = {"name": "HRRR", "kind": "model", "provider": "Open-Meteo", "id": MID, "status": "ok", "run": None}
        log = []
        try:
            res = bf.build(sites, {"HRRR": (MID, data, info)}, {}, None, log, sources=[], parents=parents, cdata=None)
        finally:
            bf._NOW = None
        days = res.get("days") or []
        if not days or days[0]["date"] != ds:
            print(f"{ds}: no day built")
            d += timedelta(days=1)
            continue
        day = dict(days[0], frozen_at=at.isoformat(timespec="minutes"))
        rec = {"date": ds, "frozen_at": day["frozen_at"], "day": day, "rebuilt": "HRRR history (Open-Meteo)"}
        path.write_text(json.dumps(rec, separators=(",", ":")))
        rebuilt.add(ds)
        n += 1
        d += timedelta(days=1)
    dates = sorted(p.stem for p in folder.glob("????-??-??.json"))
    ix_path.write_text(json.dumps({"dates": dates, "rebuilt": sorted(rebuilt & set(dates))}))
    print(f"{first}–{last}: {n} days rebuilt")


def flight_days(path):
    """[(date, site)] from a JSON list of {"date", "site"}: the days pilots flew (HRRR history starts 2021-03-22)."""
    pairs = sorted({(x["date"], x["site"]) for x in json.loads(Path(path).read_text()) if x["date"] >= "2021-03-22"})
    by = {}
    for d, s in pairs:
        by.setdefault(d, []).append(s)
    return by


def fetch_days(path):
    _, sites = sites_now()
    for ds, flown in flight_days(path).items():
        d = date.fromisoformat(ds)
        for sid in flown:
            _fetch(f"{ds} {sid}", d, d, [s for s in sites if s.get("parent", s["id"]) == sid],
                   CACHE / "days" / f"{ds}_{sid}.json.gz")


def build_days(path):
    for ds, flown in flight_days(path).items():
        d = date.fromisoformat(ds)
        files = [CACHE / "days" / f"{ds}_{sid}.json.gz" for sid in flown]
        if not all(f.exists() for f in files):
            print(f"{ds}: not fetched yet")
            continue
        c = {"ids": [], "data": []}
        for f in files:
            with gzip.open(f, "rt") as fh:
                x = json.load(fh)
            c["ids"] += x["ids"]
            c["data"] += x["data"]
        _build(c, d, d, only=set(flown))


if __name__ == "__main__":
    cmd, args = sys.argv[1], sys.argv[2:]
    if cmd in ("fetch-days", "build-days"):             # a JSON list of {"date", "site"} (the flight days)
        (fetch_days if cmd == "fetch-days" else build_days)(args[0])
    else:
        for ym in args:
            (fetch if cmd == "fetch" else build)(ym)
