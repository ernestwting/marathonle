"""Match real OSM marathon route relations (cache/osm_tiles) to races.
Writes cache/routes_real/<race id>.json  {kind:'osm', name, len, pts}."""
import glob, json, math, os, re
from common import load_races, CACHE
from routes import stitch, length, hav

OUT = os.path.join(CACHE, "routes_real"); os.makedirs(OUT, exist_ok=True)
BAD = ("half", "halb", "mezza", "semi", "10k", "10 k", "relay", "ultra", "1/2", "demi", "kids", "mini", "5k", "21", "media", "medio")
coords = json.load(open(os.path.join(CACHE, "geocode.json")))
rels = {}
for f in glob.glob(os.path.join(CACHE, "osm_tiles", "*.json")):
    for el in json.load(open(f)):
        rels[el["id"]] = el
print(len(rels), "relations downloaded")


def norm(s):
    return re.sub(r"[^a-z0-9 ]+", " ", s.lower())


cands = []
for el in rels.values():
    nm = el.get("tags", {}).get("name", "")
    if any(b in nm.lower() for b in BAD):
        continue
    line = stitch(el.get("members", []))
    if not line or len(line) < 20:
        continue
    L = length(line)
    if not 39.0 <= L <= 45.5:
        continue
    mid = line[len(line) // 2]
    cands.append(dict(id=el["id"], name=nm, line=line, L=L, mid=mid))
print(len(cands), "marathon-length candidates")

used, matched = set(), 0
STOP = {"marathon", "the", "of", "de", "city", "international", "run", "running", "race"}
scored = []
for r in load_races():
    c = coords.get(f'{r["query"]}, {r["country"]}')
    if not c:
        continue
    toks = (set(norm(r["name"]).split()) | set(norm(r["query"].split(",")[0]).split())) - STOP
    for cd in cands:
        d = min(hav(c, p) for p in cd["line"][:: max(1, len(cd["line"]) // 80)])
        if d > 25:
            continue
        overlap = len(toks & set(norm(cd["name"]).split()))
        scored.append((-(overlap * 10) + d / 5 + abs(cd["L"] - 42.195), r, cd, overlap, d))
scored.sort(key=lambda x: x[0])
done = set()
for s, r, cd, overlap, d in scored:
    if r["id"] in done or cd["id"] in used:
        continue
    # only accept when the relation's name mentions the race/city, or it is very close to the city
    if overlap == 0 and d > 8:
        continue
    done.add(r["id"]); used.add(cd["id"]); matched += 1
    pts = cd["line"]
    json.dump({"kind": "osm", "name": cd["name"], "len": round(cd["L"], 2), "pts": pts}, open(os.path.join(OUT, r["id"] + ".json"), "w"))
    print("match", r["id"], "<-", cd["name"], round(cd["L"], 1), "km, overlap", overlap, "dist", round(d, 1))
print("matched", matched)
