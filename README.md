# NE Flying Radar

Live at https://sdflyingradar.github.io/neflyingradar/

An automatic, optimistic paragliding forecast for New England club sites: Mount Tom, Wellfleet / White Crest Beach and Cannon Mountain.
Built from the same engine as SD Flying Radar, with the Southern California parts removed. **Experimental: not locally tuned yet.**

## What is in it

- **Radar** (`index.html`): 7 days, every site scored 1–5 from blended models (HRRR, RRFS, then ECMWF, GFS, ICON via Open-Meteo).
  Launch wind and direction, gusts, wind aloft, rain, cloud and thermal strength over each site's flying window.
  The "models disagree" note shows when one global model is the odd one out.
- **SkyGram**: lift through the day by height for three areas (Mt. Tom / Connecticut valley, outer Cape, Franconia).
- **Weather overview**: NWS Boston/Norton (BOX) area forecast discussion, summarized by Claude if `ANTHROPIC_API_KEY` is set, otherwise shown as bullets.
- **What this is** (`how.html`), with the maps of where the radar looks.

Left out on purpose: Santa Ana and offshore regimes, the LAX–DAG pressure page, the balloon page, the lab, visitor stats, trip areas.

## Site data (sites.json)

From the NEPHC site guides (Mt. Tom and Cannon updated 12/10/2026, Wellfleet 2/20/2026), checked against a terrain model:

| Site | Launch | Wind (from) | PG wind | Notes |
|---|---|---|---|---|
| Mt. Tom | 42.242079, −72.647993, 1,150 ft; LZ 200 ft | 270–330° (ideal 290–310°), WSW launch 270–280° | 6–15 mph, +5 gust | H4/P4; Westover Class D behind launch; flyable year-round |
| Wellfleet | 41.934225, −69.979792, ~70 ft; beach LZ | 50–110° (ideal 70–90°) | 8–15 mph, +3 gust | Oct 2 – Apr 14 only; not NEPHC managed; tide not modeled |
| Cannon | summit 4,080 ft; main LZ 44.171286, −71.691545 | 330–020° (ideal 340–010°) | 0–15 mph, +5 gust | P3 mountain; PG only; scored June–November |

**Estimates to tune with local pilots:** wind-aloft limits, over-the-back sectors, thermal ceilings and XC thresholds, flying hours,
gust thresholds used for scoring, Cannon's launch point (the terrain-model summit at 44.1565, −71.699), and the SkyGram town points.

## Set up a new repository

1. Create the GitHub repository and push these files to `main`.
2. Settings → Pages: deploy from branch `main`, folder `/`.
3. Settings → Actions → General: allow read and write for workflow permissions.
4. Optional secret `ANTHROPIC_API_KEY` for the summarized NWS discussion.
5. Actions → Update forecast → Run workflow once. After that it runs on GitHub's timer
   (`.github/workflows/forecast.yml`: full runs ~5:50 am and 5 pm Eastern, light runs 7:30, 9, 11:30 am, 2, 8, 11 pm and 2 am; Eastern time all year, daylight saving included).

## Local checks

```
python3 -m unittest discover -s tests -q      # 19 San Diego-specific tests are skipped
python3 scripts/build_forecast.py --sample      # sample data, no network
python3 -m http.server                          # open http://localhost:8000
```

## SD radar features, and what the NE copy does with each

| SD feature | NE | Why |
|---|---|---|
| 7-day site scores, model blend, "models disagree" | yes | same engine |
| Weather Overview (NWS discussion) | yes, NWS Boston/Norton (BOX) | the local forecast office |
| SkyGram / climb grid per site | yes, 3 areas | same builder, NE areas |
| Thermal site cards (top of lift, lift and wind icons, launch dial) | yes, Mt. Tom and Cannon | both are thermal sites with ridge soaring |
| Coast ridge card with hourly wind table (Torrey) | yes, Wellfleet, with launch dial | Wellfleet is the coastal ridge |
| Launch wind windows, height points around launch | yes | from the club's wind windows; points 10 km N/E/S/W |
| Glass-off pill | Mt. Tom | the club guide's evening "wonder wind" |
| Soaring floor (steady wind onto the slope) | yes | generic rule |
| Off-season | hard closed season | Wellfleet town rule, Cannon tram season |
| How it works, measuring maps, scoring sheet | yes | rewritten for NE, scoring sheet generated from sites.json |
| Where the radar looks (maps on the What this is page: launch window, height points, SkyGram area, LZ) | new, replaces the measuring charts | |
| Update timeline | yes, radar lane | no balloon lane yet |
| Past days archive, trend arrows | yes | written by the forecast build |
| Phone view, grid view, install button | yes | generic |
| Balloon (sounding) page | yes: Albany NY (ALY, 72518; nearest to Mt. Tom), Gray ME (GYX, 74389; Cannon), Upton NY (OKX, 72501; coast) | Albany and Gray launch intermittently since 2025 (NWS staffing); a missed 12Z flight falls back to the latest flight and the page flags its age. No Cape balloon: Chatham closed in 2021. Workflow: sounding.yml |
| LAX–DAG pressure page, Santa Ana / switch-day regimes, offshore points | no | Southern California only |
| Elsinore switch, Laguna convergence rules | no | site-specific to SD |
| Trip areas | no | the club lists no other sites with guides; add them once there is site data |
| "Flown" day markers (flights.csv) | empty | needs local pilots' flight reports |
| Visitor stats (GoatCounter) | no | needs its own GoatCounter account |
| Lab, lapse study, pressure study | no | not wanted for the NE copy |
| Live station wind | no (not in SD either) | Mt. Tom has a club Holfuy station; needs its station id |
| Tide | not yet | Wellfleet needs it; NOAA tide predictions could feed a pill |

## Possible next steps

- Tide pill for Wellfleet (NOAA tide predictions).
- Tune the scores against local pilots' reports and XCSkies / SkySight.
