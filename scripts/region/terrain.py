"""One-time terrain sampling for the region panels (area-elevation weighting: every bit of ground lifts its own thermals).

For every region polygon: sample ground height on a ~2.5 km grid (AWS terrain tiles, no Open-Meteo calls),
give each cell to its nearest probe point, and store per probe a histogram of ground heights in 500 ft buckets.
build_region.py then lets each probe's thermals rise from all the ground it stands for, weighted by area.
Re-runs only when the polygons or probe points change.
"""
import hashlib
import json
import math
import os
import sys
import urllib.parse

sys.path.insert(0, os.path.dirname(__file__))
from build_region import REGIONS, FT, http_json  # noqa: E402

OUT = os.path.join(os.path.dirname(__file__), "..", "..", "data", "region", "terrain.json")
STEP = 0.025   # degrees, about 2.5 km


def inside(la, lo, poly):
    c = False
    for k in range(len(poly)):
        a, b = poly[k], poly[k - 1]
        if (a[0] > la) != (b[0] > la) and lo < (b[1] - a[1]) * (la - a[0]) / (b[0] - a[0]) + a[1]:
            c = not c
    return c


def tile_elev(pts, zm=10):
    """Ground heights (m) from the public AWS terrain tiles (Terrarium PNG, zoom 10, about 150 m; a few files, no key),
    so a re-sample costs no Open-Meteo calls."""
    import io
    import urllib.request
    from PIL import Image
    n, tiles, out = 2 ** zm, {}, []
    for la, lo in pts:
        X = (lo + 180) / 360 * n
        Y = (1 - math.log(math.tan(math.pi / 4 + math.radians(la) / 2)) / math.pi) / 2 * n
        xy = (int(X), int(Y))
        if xy not in tiles:
            url = f"https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{zm}/{xy[0]}/{xy[1]}.png"
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "sdflyingradar terrain"}), timeout=60) as r:
                tiles[xy] = Image.open(io.BytesIO(r.read())).convert("RGB")
        r_, g_, b_ = tiles[xy].getpixel((min(255, int((X % 1) * 256)), min(255, int((Y % 1) * 256))))
        out.append(r_ * 256 + g_ + b_ / 256 - 32768)
    print(f"terrain: {len(tiles)} tiles")
    return out


def key():
    return hashlib.sha1(json.dumps(["v3-bucket-means"] + [[r["id"], r["poly"], r["points"]] for r in REGIONS]).encode()).hexdigest()[:12]


def main():
    k = key()
    try:
        with open(OUT) as f:
            if json.load(f).get("key") == k:
                print("terrain: up to date")
                return 0
    except Exception:  # noqa: BLE001
        pass
    cells = []   # (region index, lat, lon)
    for ri, r in enumerate(REGIONS):
        las = [p[0] for p in r["poly"]]
        los = [p[1] for p in r["poly"]]
        la = math.floor(min(las) / STEP) * STEP + STEP / 2
        while la < max(las):
            lo = math.floor(min(los) / STEP) * STEP + STEP / 2
            while lo < max(los):
                if inside(la, lo, r["poly"]):
                    cells.append((ri, round(la, 4), round(lo, 4)))
                lo += STEP
            la += STEP
    print(f"terrain: {len(cells)} cells")
    try:
        elev = tile_elev([(c[1], c[2]) for c in cells])
    except Exception as e:  # noqa: BLE001
        print(f"terrain: elevation tiles failed ({str(e)[:120]}); keeping the old file")
        return 0
    out = {"key": k, "step_deg": STEP, "regions": {}}
    for ri, r in enumerate(REGIONS):
        pts = r["points"]
        hist = [{} for _ in pts]
        hsum = [{} for _ in pts]
        n = 0
        for (cri, la, lo), e in zip(cells, elev):
            if cri != ri or e is None or e <= 1:   # sea (and the bay) is not ground
                continue
            cl = math.cos(math.radians(la))
            j = min(range(len(pts)), key=lambda j: (pts[j][1] - la) ** 2 + ((pts[j][2] - lo) * cl) ** 2)
            b = str(int(max(0, e) * FT // 500 * 500))
            hist[j][b] = hist[j].get(b, 0) + 1
            hsum[j][b] = hsum[j].get(b, 0) + max(0, e) * FT
            n += 1
        if not n:
            continue
        out["regions"][r["id"]] = {"cells": n, "probes": [{"name": p[0], "hist": {b: round(c / n, 4) for b, c in sorted(h.items(), key=lambda x: int(x[0]))},
                                                           "mean_ft": {b: round(hs[b] / c) for b, c in h.items()}}
                                                          for p, h, hs in zip(pts, hist, hsum)]}
        share = [round(sum(h.values()) / n, 2) for h in hist]
        print(r["id"], n, "cells, probe shares", share)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w") as f:
        json.dump(out, f, separators=(",", ":"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
