"""Build a 42.195 km route for every race.

Priority per race:
  1. "osm"      - a real marathon route relation from OpenStreetMap (Overpass) near the city
  2. "official" - hand-placed waypoints for iconic courses, snapped to footpaths/roads
  3. "generated"- an illustrative marathon-length route snapped to real roads around the city

Results are cached per race in tools/cache/routes/<id>.json so the script is resumable.
"""
import json, math, os, random, sys, time, urllib.error, urllib.parse, urllib.request, zlib
from concurrent.futures import ThreadPoolExecutor
from common import load_races, CACHE
from waypoints import WAYPOINTS

OUT = os.path.join(CACHE, "routes")
os.makedirs(OUT, exist_ok=True)
UA = "marathonle/0.1 (hobby game project)"
FOOT = "https://routing.openstreetmap.de/routed-foot/route/v1/driving/"
OVERPASS = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter"]
TARGET = 42.195


def hav(a, b):
    R = 6371.0088
    p1, p2 = math.radians(a[0]), math.radians(b[0])
    dp, dl = p2 - p1, math.radians(b[1] - a[1])
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R * math.asin(math.sqrt(h))


def length(pts):
    return sum(hav(pts[i], pts[i + 1]) for i in range(len(pts) - 1))


def trim(pts, km):
    out, acc = [pts[0]], 0.0
    for i in range(len(pts) - 1):
        d = hav(pts[i], pts[i + 1])
        if acc + d >= km:
            f = (km - acc) / d if d else 0
            out.append([pts[i][0] + (pts[i + 1][0] - pts[i][0]) * f, pts[i][1] + (pts[i + 1][1] - pts[i][1]) * f])
            return out
        acc += d
        out.append(pts[i + 1])
    return out


def http(url, data=None, timeout=60):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


import threading
HOSTS = [
    {"type": "valhalla", "url": "https://valhalla1.openstreetmap.de/route", "gap": 1.0, "next": 0.0, "down": 0.0},
    {"type": "osrm", "url": "https://routing.openstreetmap.de/routed-foot/route/v1/driving/", "gap": 1.1, "next": 0.0, "down": 0.0},
    {"type": "osrm", "url": "https://router.project-osrm.org/route/v1/driving/", "gap": 1.1, "next": 0.0, "down": 0.0},
]
_lock = threading.Lock()


def _pick():
    """Reserve the next free slot on a healthy host; returns (host, wait_seconds)."""
    with _lock:
        now = time.time()
        live = [h for h in HOSTS if h["down"] <= now] or [min(HOSTS, key=lambda h: h["down"])]
        h = min(live, key=lambda h: h["next"])
        start = max(now, h["next"], h["down"])
        h["next"] = start + h["gap"]
        return h, start - now


def decode6(str_):
    pts, i, la, lo = [], 0, 0, 0
    while i < len(str_):
        for axis in (0, 1):
            sh = v = 0
            while True:
                b = ord(str_[i]) - 63; i += 1
                v |= (b & 31) << sh; sh += 5
                if b < 32: break
            d = ~(v >> 1) if v & 1 else v >> 1
            if axis == 0: la += d
            else: lo += d
        pts.append([la / 1e6, lo / 1e6])
    return pts


def route(wps):
    """wps: [[lat,lon],...] -> list of [lat,lon] following roads, or None (genuinely unroutable)."""
    coords = ";".join(f"{lon:.5f},{lat:.5f}" for lat, lon in wps)
    for attempt in range(40):
        h, wait = _pick()
        time.sleep(max(0, wait))
        try:
            if h["type"] == "valhalla":
                body = json.dumps({"locations": [{"lat": la, "lon": lo} for la, lo in wps], "costing": "pedestrian"}).encode()
                req = urllib.request.Request(h["url"], data=body, headers={"User-Agent": UA, "Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=60) as r:
                    d = json.load(r)
                pts = []
                for leg in d["trip"]["legs"]:
                    seg = decode6(leg["shape"])
                    pts += seg if not pts else seg[1:]
                return pts
            d = http(h["url"] + coords + "?overview=full&geometries=geojson&continue_straight=false", timeout=45)
            if d.get("code") == "Ok":
                return [[y, x] for x, y in d["routes"][0]["geometry"]["coordinates"]]
            return None
        except urllib.error.HTTPError as e:
            if e.code in (429, 502, 503, 504):
                h["down"] = time.time() + 90
                continue
            return None  # 400/404: genuinely unroutable
        except Exception:
            h["down"] = time.time() + 90  # refused/timeout: rest this host, use the other
    raise RuntimeError("routers unavailable")


def offset(c, bearing, km):
    la = math.radians(c[0])
    return [c[0] + km * math.cos(bearing) / 111.0, c[1] + km * math.sin(bearing) / (111.0 * max(0.2, math.cos(la)))]


# ---------------------------------------------------------------- real OSM courses
def stitch(members):
    ways = [[[p["lat"], p["lon"]] for p in m["geometry"]] for m in members
            if m.get("type") == "way" and m.get("geometry")]
    if not ways:
        return None
    line, gaps = ways[0][:], 0.0
    for w in ways[1:]:
        a, b = line[-1], line[0]
        d_end = min(hav(a, w[0]), hav(a, w[-1]))
        d_start = min(hav(b, w[0]), hav(b, w[-1]))
        if d_start < d_end:           # prepend
            if hav(b, w[-1]) > hav(b, w[0]):
                w = w[::-1]
            gaps += d_start
            line = w + line
        else:
            if hav(a, w[0]) > hav(a, w[-1]):
                w = w[::-1]
            gaps += d_end
            line = line + w
    return line if gaps < 3.0 else None


def osm_course(race, c):
    q = ('[out:json][timeout:40];relation["route"~"^(running|foot|hiking|road)$"]'
         '["name"~"marathon|maraton|marat[oó]n|marathon|maratona|marath[oó]n|マラソン|馬拉松|马拉松",i]'
         f'(around:35000,{c[0]},{c[1]});out geom;')
    data = None
    for url in OVERPASS:
        try:
            data = http(url, urllib.parse.urlencode({"data": q}).encode(), timeout=70)
            break
        except Exception:
            time.sleep(3)
    if not data:
        return None
    best = None
    for el in data.get("elements", []):
        nm = el.get("tags", {}).get("name", "").lower()
        if any(w in nm for w in ("half", "halb", "mezza", "semi", "10k", "relay", "ultra", "1/2", "demi")):
            continue
        line = stitch(el.get("members", []))
        if not line:
            continue
        L = length(line)
        if not 38.0 <= L <= 47.0:
            continue
        score = abs(L - TARGET) - (3 if any(t in nm for t in race["name"].lower().split()[:2]) else 0)
        if best is None or score < best[0]:
            best = (score, line)
    return best[1] if best else None


# ---------------------------------------------------------------- generated courses
def generate(race, c):
    rng = random.Random(zlib.crc32(race["id"].encode()))
    style = rng.choices(["loop", "outback", "p2p", "lollipop"], [4, 2, 3, 1])[0]
    for attempt in range(6):
        theta = rng.uniform(0, 2 * math.pi)
        if style in ("loop", "lollipop"):
            R = 5.0 if style == "loop" else 4.0
            ctr = offset(c, rng.uniform(0, 6.28), rng.uniform(0, 1.5))
            n = rng.randint(6, 9)
            def build(R):
                pts = []
                for i in range(n):
                    a = theta + 2 * math.pi * i / n + rng.uniform(-0.25, 0.25)
                    pts.append(offset(ctr, a, R * rng.uniform(0.65, 1.35)))
                return pts + [pts[0]]
        elif style == "outback":
            R = 17.0
            def build(R):
                pts = [offset(c, theta, 0.3)]
                for i in range(1, 5):
                    pts.append(offset(offset(c, theta, R * i / 4), theta + 1.57, rng.uniform(-R / 7, R / 7)))
                return pts
        else:
            R = 24.0
            ang = theta
            def build(R):
                pts = [offset(c, ang + math.pi, R * 0.5)]
                for i in range(1, 6):
                    base = offset(c, ang + math.pi, R * 0.5 - R * i / 5)
                    pts.append(offset(base, ang + 1.57, rng.uniform(-R / 7, R / 7)))
                return pts
        state = None
        for it in range(4):
            wps = build(R)
            if style == "loop" or style == "lollipop":
                wps = wps  # closed
            line = route(wps)
            pass
            if not line:
                break
            L = length(line)
            if style == "outback":
                L *= 2
            state = line
            if abs(L - TARGET) < 1.5 or (L > TARGET and L < TARGET + 4.0):
                break
            R *= max(0.5, min(2.0, TARGET / L)) ** (0.9 if style != "loop" else 1.0)
        if not state:
            continue
        if style == "outback":
            half = trim(state, TARGET / 2) if length(state) > TARGET / 2 else state
            state = half + half[::-1][1:]
        L = length(state)
        if L >= TARGET:
            state = trim(state, TARGET)
        elif L < 36.0:
            continue
        return state, style
    return None, style


def official_course(race):
    wps = WAYPOINTS[race["id"]]
    line = route(wps)
    if not line:
        return None
    return trim(line, TARGET) if length(line) > TARGET else line


def process(race, coords):
    f = os.path.join(OUT, race["id"] + ".json")
    if os.path.exists(f):
        return
    c = coords.get(race["gq"])
    if not c:
        return
    kind, style, line = None, None, None
    try:
        _process(race, c, f)
    except RuntimeError:
        print("router down, skipping for now", race["id"], flush=True)


def _process(race, c, f):
    kind, style, line = None, None, None
    if race["id"] in WAYPOINTS:
        line = official_course(race)
        if line and length(line) < 36.0:
            line = None
        kind, style = "official", "mixed"
    if not line and not os.environ.get("NO_OSM"):
        line = osm_course(race, c)
        kind = "osm"
        time.sleep(1.0)
    if not line:
        line, style = generate(race, c)
        kind = "generated"
    if not line:
        print("FAIL", race["id"], flush=True)
        json.dump({"fail": True}, open(f, "w"))
        return
    json.dump({"kind": kind, "style": style, "len": round(length(line), 2), "pts": line}, open(f, "w"))
    print("ok", race["id"], kind, round(length(line), 1), flush=True)


if __name__ == "__main__":
    coords = json.load(open(os.path.join(CACHE, "geocode.json")))
    races = load_races()
    for r in races:
        r["gq"] = f'{r["query"]}, {r["country"]}'
    only = sys.argv[1:]
    if only:
        races = [r for r in races if r["id"] in only]
    with ThreadPoolExecutor(max_workers=3) as ex:
        list(ex.map(lambda r: process(r, coords), races))
