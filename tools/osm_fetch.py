"""Download real marathon route relations from OpenStreetMap (Overpass), in small tiles so
the server doesn't truncate the response. Cached per tile in cache/osm_tiles/."""
import json, os, sys, time, urllib.parse, urllib.request
from common import CACHE

OUT = os.path.join(CACHE, "osm_tiles"); os.makedirs(OUT, exist_ok=True)
MIRRORS = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter"]
NAME = "marathon|maraton|maratona|marathon|marat[oó]n|マラソン|马拉松|馬拉松|마라톤"
step = 15
tiles = [(la, lo) for la in range(-45, 75, step) for lo in range(-180, 180, step)]
print(len(tiles), "tiles", flush=True)
for la, lo in tiles:
    f = os.path.join(OUT, f"{la}_{lo}.json")
    if os.path.exists(f): continue
    q = (f'[out:json][timeout:120];relation["route"~"^(running|foot|hiking|road)$"]["name"~"{NAME}",i]'
         f'({la},{lo},{la+step},{lo+step});out geom;')
    for attempt in range(6):
        try:
            req = urllib.request.Request(MIRRORS[attempt % 2], data=urllib.parse.urlencode({"data": q}).encode(),
                                         headers={"User-Agent": "marathonle/0.1 (hobby project)"})
            with urllib.request.urlopen(req, timeout=150) as r:
                d = json.load(r)
            els = d.get("elements", [])
            json.dump(els, open(f, "w"))
            print(la, lo, len(els), flush=True)
            break
        except Exception as e:
            print("retry", la, lo, repr(e)[:80], flush=True); time.sleep(15 * (attempt + 1))
    time.sleep(4)
print("done")
