"""Geocode each race's city via Nominatim (1 req/s, cached)."""
import json, os, sys, time, urllib.parse, urllib.request
from common import load_races, CACHE

UA = "marathonle/0.1 (hobby game project)"
path = os.path.join(CACHE, "geocode.json")
cache = json.load(open(path)) if os.path.exists(path) else {}


def lookup(q):
    url = "https://nominatim.openstreetmap.org/search?format=json&limit=1&q=" + urllib.parse.quote(q)
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=20) as r:
                d = json.load(r)
            return [float(d[0]["lat"]), float(d[0]["lon"])] if d else None
        except Exception as e:
            time.sleep(3)
    return None


races = load_races()
todo = []
for r in races:
    q = f'{r["query"]}, {r["country"]}'
    r["gq"] = q
    if q not in cache and q not in todo:
        todo.append(q)
print(len(races), "races;", len(todo), "to geocode", flush=True)
for i, q in enumerate(todo):
    res = lookup(q)
    if not res:  # fall back to just the city + country
        parts = [x.strip() for x in q.split(",")]
        res = lookup(f"{parts[0]}, {parts[-1]}")
        time.sleep(1.1)
    cache[q] = res
    if i % 20 == 0:
        json.dump(cache, open(path, "w"))
        print(i, q, res, flush=True)
    time.sleep(1.1)
json.dump(cache, open(path, "w"))
print("done; missing:", [q for q, v in cache.items() if not v])
