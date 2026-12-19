#!/usr/bin/env python3
"""The Cape pressure gradient: sea-level pressure at Portland ME (KPWM) minus Nantucket (KACK), in mb.

North minus south across Cape Cod. Positive = higher pressure to the north, which pushes air from the east:
onshore at White Crest (Wellfleet). Negative = westerly flow, offshore there.

Writes
  data/pressure.json      observed gradient + Provincetown wind (last 10 days) and each model's forecast,
                          corrected by its median miss against the observed gradient over the past 3 days
  data/pressure_obs.json  every observed hour, kept 92 days (filled in once from the Iowa METAR archive),
                          for the month view and the "does it work?" check on the page

Display only: the radar's Wellfleet score does not use it (yet). A failure here never costs a forecast.
"""
import json
import math
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[2]
UA = "NEflyingradar (github.com/sdflyingradar/NEflyingradar)"
PTS = {"PWM": ("Portland ME", 43.6462, -70.3093), "ACK": ("Nantucket", 41.2531, -70.0603)}
WIND = ("PVC", "Provincetown", 42.0719, -70.2214)          # observed wind near White Crest, to check against
MODELS = {"HRRR": "ncep_hrrr_conus", "RRFS": "ncep_rrfs_conus", "GFS": "gfs_global",
          "ECMWF": "ecmwf_ifs025", "ICON": "icon_global"}
DAYS, KEEP_DAYS, RECENT_DAYS = 7, 92, 10
# bands (mb), set from Sep-Dec 2026: hours with Provincetown wind from 50-110 deg were ~0% below 0 mb, <20% from
# 0 to +2, about half from +2 to +8, and above +8 four in five onshore hours blew over 18 mph
BANDS = [
    {"lo": None, "hi": 0.0, "key": "west", "label": "Westerly", "note": "offshore at White Crest"},
    {"lo": 0.0, "hi": 2.0, "key": "weak", "label": "Weak", "note": "no real push either way"},
    {"lo": 2.0, "hi": 6.0, "key": "east", "label": "Easterly push", "note": "onshore about half the time"},
    {"lo": 6.0, "hi": 8.0, "key": "strong", "label": "Strong", "note": "onshore, often gusty"},
    {"lo": 8.0, "hi": None, "key": "blown", "label": "Blown out", "note": "most onshore hours over 18 mph"},
]


def http(url, timeout=60):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode()


def hour_key(dt):
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H")


def obs_recent(log):
    """The last 3 days of METARs: ({hour: gradient mb}, {hour: [dir deg, mph, gust mph]}, latest pressures)."""
    slp = {"KPWM": {}, "KACK": {}}
    wind = {}
    rows = json.loads(http("https://aviationweather.gov/api/data/metar?ids=KPWM,KACK,KPVC&hours=72&format=json"))
    for r in sorted(rows or [], key=lambda r: r.get("obsTime") or 0):
        st, t = r.get("icaoId"), r.get("obsTime")
        if not t:
            continue
        k = hour_key(datetime.fromtimestamp(int(t), timezone.utc))
        if st in slp and r.get("slp") is not None:
            slp[st][k] = float(r["slp"])
        elif st == "KPVC" and r.get("wspd") is not None:
            d = r.get("wdir")
            d = float(d) if isinstance(d, (int, float)) else None          # "VRB" -> no direction
            g = r.get("wgst")
            wind[k] = [d, round(float(r["wspd"]) * 1.15078), round(float(g) * 1.15078) if g else None]
    both = sorted(k for k in slp["KPWM"] if k in slp["KACK"])
    latest = {"at": both[-1] + ":00Z", "PWM": slp["KPWM"][both[-1]], "ACK": slp["KACK"][both[-1]]} if both else {}
    log.append(f"obs: {len(both)} gradient hours, {len(wind)} Provincetown wind hours")
    return {k: round(slp["KPWM"][k] - slp["KACK"][k], 1) for k in both}, wind, latest


def backfill(log):
    """92 days from the Iowa Environmental Mesonet ASOS archive, the first time only."""
    end = datetime.now(timezone.utc)
    start = end - timedelta(days=KEEP_DAYS)
    url = ("https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py?station=PWM&station=ACK&station=PVC"
           "&data=mslp&data=drct&data=sknt&data=gust"
           f"&year1={start.year}&month1={start.month}&day1={start.day}&year2={end.year}&month2={end.month}&day2={end.day}"
           "&tz=Etc/UTC&format=onlycomma&missing=empty&report_type=3")
    slp = {"PWM": {}, "ACK": {}}
    wind = {}
    for line in http(url, timeout=240).splitlines()[1:]:
        p = line.split(",")
        if len(p) < 6:
            continue
        k = p[1][:13].replace(" ", "T")
        try:
            if p[0] in slp and p[2]:
                slp[p[0]][k] = float(p[2])
            elif p[0] == "PVC" and p[4]:
                wind[k] = [float(p[3]) if p[3] else None, round(float(p[4]) * 1.15078),
                           round(float(p[5]) * 1.15078) if p[5] else None]
        except ValueError:
            pass
    grad = {k: round(slp["PWM"][k] - slp["ACK"][k], 1) for k in slp["PWM"] if k in slp["ACK"]}
    log.append(f"history: filled in {len(grad)} past hours")
    return grad, wind


def keep_history(grad, wind, log, path):
    try:
        h = json.loads(path.read_text()) if path.exists() else {}
    except Exception:  # noqa: BLE001
        h = {}
    hours = h.get("hourly", {})
    if not h.get("backfilled"):
        try:
            g0, w0 = backfill(log)
            old = {k: [g0[k]] + (w0.get(k) or [None, None, None]) for k in g0}
            hours = {**old, **hours}
            h["backfilled"] = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        except Exception as e:  # noqa: BLE001 - try again next run
            log.append(f"history: backfill failed ({str(e)[:80]})")
    for k, g in grad.items():
        hours[k] = [g] + (wind.get(k) or [None, None, None])
    cut = hour_key(datetime.now(timezone.utc) - timedelta(days=KEEP_DAYS))
    h["hourly"] = dict(sorted((k, v) for k, v in hours.items() if k >= cut))
    h["note"] = "UTC hour: [Portland minus Nantucket sea-level pressure mb, Provincetown wind dir deg, mph, gust mph]"
    path.write_text(json.dumps(h, separators=(",", ":")))
    return h["hourly"]


def models(obs, log):
    q = {"latitude": ",".join(str(PTS[k][1]) for k in ("PWM", "ACK")),
         "longitude": ",".join(str(PTS[k][2]) for k in ("PWM", "ACK")),
         "hourly": "pressure_msl", "models": ",".join(MODELS.values()), "timezone": "UTC",
         "past_days": 3, "forecast_days": DAYS + 1}
    pwm, ack = [d["hourly"] for d in json.loads(http("https://api.open-meteo.com/v1/forecast?" + urllib.parse.urlencode(q)))]
    out = {}
    for name, mid in MODELS.items():
        a, b = pwm.get(f"pressure_msl_{mid}") or [], ack.get(f"pressure_msl_{mid}") or []
        hours = {t[:13]: x - y for t, x, y in zip(pwm["time"], a, b) if x is not None and y is not None}
        if len(hours) < 24:
            log.append(f"{name}: no data")
            continue
        diffs = [hours[k] - obs[k] for k in hours if k in obs]
        bias = median(diffs) if len(diffs) >= 12 else 0.0
        out[name] = {"bias": round(bias, 2), "n": len(diffs), "hourly": {k: round(v - bias, 1) for k, v in hours.items()}}
        log.append(f"{name}: bias {bias:+.1f} mb over {len(diffs)} h")
    return out


def main():
    log = []
    try:
        obs, wind, latest = obs_recent(log)
    except Exception as e:  # noqa: BLE001
        obs, wind, latest = {}, {}, {}
        log.append(f"obs failed ({str(e)[:80]})")
    hist = keep_history(obs, wind, log, ROOT / "data" / "pressure_obs.json")
    obs_all = {k: v[0] for k, v in hist.items()}              # model bias against more than the last 3 days' METARs
    try:
        mods = models({k: v for k, v in obs_all.items() if k >= hour_key(datetime.now(timezone.utc) - timedelta(days=3))}, log)
    except Exception as e:  # noqa: BLE001
        mods = {}
        log.append(f"models failed ({str(e)[:80]})")
    cut = hour_key(datetime.now(timezone.utc) - timedelta(days=RECENT_DAYS))
    out = {
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M+00:00"),
        "what": "Portland ME (KPWM) minus Nantucket (KACK) sea-level pressure, mb. Positive = higher to the north = easterly push",
        "points": {k: {"name": v[0], "lat": v[1], "lon": v[2]} for k, v in PTS.items()},
        "wind_station": {"id": WIND[0], "name": WIND[1], "lat": WIND[2], "lon": WIND[3]},
        "latest": latest, "bands": BANDS,
        "obs": {k: v for k, v in hist.items() if k >= cut},
        "models": mods, "log": log,
    }
    if not hist and not mods:
        print("\n".join(log), file=sys.stderr)
        sys.exit("no pressure data; keeping the previous file")
    (ROOT / "data" / "pressure.json").write_text(json.dumps(out, separators=(",", ":")))
    print("\n".join(log))


if __name__ == "__main__":
    main()
