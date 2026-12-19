#!/usr/bin/env python3
"""Shaded-terrain maps for the "where the radar looks" section of how.html, and each site's height points.

  python scripts/maps/make_maps.py brace ellenville greylock        # maps for these sites
  python scripts/maps/make_maps.py --points brace                   # print suggested height points

Terrain: AWS Terrain Tiles (Mapzen terrarium; USGS and other sources). Each site gets an area map (17-28 km
across, centred on launch), 1100 x 1100 px, Web Mercator, written to
assets/maps/<id>.jpg and <id>_near.jpg with their bounds in assets/maps/maps.json.
Height points (the rule used for Mt. Tom and Cannon): the highest ground within 3 km of a point 10 km north, east,
south and west of launch, plus the two highest summits within 12 km (at least 2 km from launch and each other).
"""
import io, json, math, sys, urllib.request
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[2]
CACHE = Path("/tmp/terrarium")
FT = 3.28084
SIZE = 1100
AREA_SPAN, NEAR_SPAN = 0.34, 0.032          # degrees of longitude across each map


def tile(z, x, y):
    CACHE.mkdir(exist_ok=True)
    f = CACHE / f"{z}_{x}_{y}.png"
    if not f.exists():
        url = f"https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"
        req = urllib.request.Request(url, headers={"User-Agent": "NEflyingradar"})
        f.write_bytes(urllib.request.urlopen(req, timeout=60).read())
    a = np.asarray(Image.open(f).convert("RGB"), dtype=np.float64)
    return a[..., 0] * 256 + a[..., 1] + a[..., 2] / 256 - 32768


def merc_y(lat):
    return math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))


def unmerc(m):
    return math.degrees(2 * math.atan(math.exp(m)) - math.pi / 2)


def frame(lat, lon, span):
    """A square Web-Mercator frame `span` degrees of longitude wide, centred on lat/lon."""
    lon0, lon1 = lon - span / 2, lon + span / 2
    half = math.radians(span) / 2
    m = merc_y(lat)
    return lon0, lon1, unmerc(m - half), unmerc(m + half)


def dem(lon0, lon1, lat0, lat1, px=SIZE):
    """Elevation (m) on a px x px grid over the frame, from the zoom whose pixels best match."""
    z = max(1, min(15, round(math.log2(px / ((lon1 - lon0) / 360 * 256)))))
    n = 2 ** z
    fx = lambda lo: (lo + 180) / 360 * n
    fy = lambda la: (1 - merc_y(la) / math.pi) / 2 * n
    x0, x1, y0, y1 = fx(lon0), fx(lon1), fy(lat1), fy(lat0)
    tx0, tx1, ty0, ty1 = int(x0), int(x1), int(y0), int(y1)
    big = np.zeros(((ty1 - ty0 + 1) * 256, (tx1 - tx0 + 1) * 256))
    for ty in range(ty0, ty1 + 1):
        for tx in range(tx0, tx1 + 1):
            big[(ty - ty0) * 256:(ty - ty0 + 1) * 256, (tx - tx0) * 256:(tx - tx0 + 1) * 256] = tile(z, tx, ty)
    xs = (np.linspace(x0, x1, px, endpoint=False) - tx0) * 256
    ys = (np.linspace(y0, y1, px, endpoint=False) - ty0) * 256
    xi, yi = np.clip(xs.astype(int), 0, big.shape[1] - 2), np.clip(ys.astype(int), 0, big.shape[0] - 2)
    fxr, fyr = (xs - xi)[None, :], (ys - yi)[:, None]
    a, b = big[np.ix_(yi, xi)], big[np.ix_(yi, xi + 1)]
    c, d = big[np.ix_(yi + 1, xi)], big[np.ix_(yi + 1, xi + 1)]
    return (a * (1 - fxr) + b * fxr) * (1 - fyr) + (c * (1 - fxr) + d * fxr) * fyr


def render(e, lon0, lon1, lat0, lat1, contour_ft, bold_ft):
    """Hypsometric tint (sea-green valleys to tan heights) under a hillshade, thin contours, water blue."""
    ft = e * FT
    lo, hi = np.percentile(ft, 1), ft.max()
    t = np.clip((ft - lo) / max(1.0, hi - lo), 0, 1)[..., None]
    low, mid, top = np.array([196, 214, 190.]), np.array([214, 216, 182.]), np.array([222, 196, 168.])
    col = np.where(t < 0.5, low + (mid - low) * (t / 0.5), mid + (top - mid) * ((t - 0.5) / 0.5))
    # hillshade, light from the north-west
    mpp = (lon1 - lon0) * 111320 * math.cos(math.radians((lat0 + lat1) / 2)) / e.shape[1]
    gy, gx = np.gradient(e, mpp)
    slope = np.arctan(np.hypot(gx, gy) * 1.6)
    aspect = np.arctan2(-gx, gy)
    az, alt = math.radians(315), math.radians(42)
    shade = np.sin(alt) * np.cos(slope) + np.cos(alt) * np.sin(slope) * np.cos(az - aspect)
    shade = np.clip(shade, 0, 1)[..., None]
    col = col * (0.55 + 0.6 * shade)
    water = (e <= 0.5)[..., None]
    col = np.where(water, np.array([168, 200, 222.]), col)
    img = Image.fromarray(np.clip(col, 0, 255).astype(np.uint8))
    # contours: where the contour band changes between neighbours
    band = np.floor(ft / contour_ft)
    edge = (band != np.roll(band, 1, 0)) | (band != np.roll(band, 1, 1))
    bold = np.floor(ft / bold_ft)
    bedge = (bold != np.roll(bold, 1, 0)) | (bold != np.roll(bold, 1, 1))
    edge[0, :] = edge[:, 0] = bedge[0, :] = bedge[:, 0] = False
    arr = np.asarray(img).astype(np.float64)
    arr[edge & ~water[..., 0]] *= 0.9
    arr[bedge & ~water[..., 0]] *= 0.82
    return Image.fromarray(arr.astype(np.uint8)).filter(ImageFilter.SMOOTH), float(ft[~water[..., 0]].min()) if (~water).any() else 0.0, float(hi)


def contour_steps(span_ft):
    for c, b in ((10, 50), (25, 100), (50, 250), (100, 500), (200, 1000)):
        if span_ft / c <= 60:
            return c, b
    return 200, 1000


def make(site):
    out = json.loads((ROOT / "assets/maps/maps.json").read_text())
    near = (site.get("map") or {}).get("near") or {}      # a close-up centred elsewhere (Ascutney: between its two launches)
    area = (site.get("map") or {}).get("area_span", AREA_SPAN)    # tighter where the height points sit close to launch
    for suffix, span in (("", area),):                     # area map only (close-ups dropped 12/2026)
        c_lat, c_lon = (near.get("lat", site["lat"]), near.get("lon", site["lon"])) if suffix else (site["lat"], site["lon"])
        lon0, lon1, lat0, lat1 = frame(c_lat, c_lon, span)
        e = dem(lon0, lon1, lat0, lat1)
        c, b = contour_steps((e.max() - np.percentile(e, 1)) * FT) if suffix else (100, 500)   # area maps: 100 ft like the others
        img, mn, mx = render(e, lon0, lon1, lat0, lat1, c, b)
        name = f"{site['id']}{suffix}"
        img.save(ROOT / f"assets/maps/{name}.jpg", quality=86)
        out[name] = {"img": f"assets/maps/{name}.jpg", "w": SIZE, "h": SIZE, "lon0": lon0, "lon1": lon1,
                     "lat1": lat1, "lat0": lat0, "min_ft": round(mn), "max_ft": round(mx), "contour_ft": c, "bold_ft": b}
        print(name, out[name]["min_ft"], out[name]["max_ft"], c, b)
    (ROOT / "assets/maps/maps.json").write_text(json.dumps(out, indent=1))


def hav(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
    return 2 * 6371 * math.asin(math.sqrt(math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2))


def points(site):
    """Suggested height points by the Mt. Tom / Cannon rule."""
    lat, lon = site["lat"], site["lon"]
    lon0, lon1, lat0, lat1 = frame(lat, lon, 0.42)
    e = dem(lon0, lon1, lat0, lat1, px=700)
    ys, xs = np.mgrid[0:700, 0:700]
    m1 = merc_y(lat1); mspan = m1 - merc_y(lat0)
    LA = np.vectorize(lambda y: unmerc(m1 - y / 700 * mspan))(np.arange(700))[:, None] * np.ones((1, 700))
    LO = (lon0 + xs / 700 * (lon1 - lon0))
    kx = 111.32 * math.cos(math.radians(lat))
    dist = np.hypot((LA - lat) * 111.32, (LO - lon) * kx)
    res = []
    for name, (dy, dx) in (("N", (10, 0)), ("E", (0, 10)), ("S", (-10, 0)), ("W", (0, -10))):
        cla, clo = lat + dy / 111.32, lon + dx / kx
        mask = np.hypot((LA - cla) * 111.32, (LO - clo) * kx) <= 3
        i = np.argmax(np.where(mask, e, -1e9))
        res.append({"name": f"{name} high ground", "lat": round(float(LA.flat[i]), 5), "lon": round(float(LO.flat[i]), 5), "elev_ft": round(float(e.flat[i] * FT))})
    # summits: local maxima within 12 km, highest first, spread out
    from scipy.ndimage import maximum_filter
    peaks = (e == maximum_filter(e, size=15)) & (dist <= 12) & (dist >= 2)
    cand = sorted(((float(e[y, x]), float(LA[y, x]), float(LO[y, x])) for y, x in zip(*np.nonzero(peaks))), reverse=True)
    picked = []
    for h, la, lo in cand:
        if all(hav((la, lo), (p[1], p[2])) >= 2 for p in picked):
            picked.append((h, la, lo))
        if len(picked) == 2:
            break
    for h, la, lo in picked:
        res.append({"name": "summit", "lat": round(la, 5), "lon": round(lo, 5), "elev_ft": round(h * FT)})
    return res


if __name__ == "__main__":
    args = sys.argv[1:]
    sites = {s["id"]: s for s in json.loads((ROOT / "sites.json").read_text())["sites"]}
    if args and args[0] == "--points":
        for sid in args[1:]:
            print(sid, json.dumps(points(sites[sid]), indent=1))
    else:
        for sid in args:
            make(sites[sid])
