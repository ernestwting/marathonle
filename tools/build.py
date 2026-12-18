"""Assemble site/data/data.js from the cached geocodes + routes."""
import json, math, os
from common import load_races, CACHE, HERE
from routes import hav, length

SITE = os.path.join(os.path.dirname(HERE), "site", "data")
os.makedirs(SITE, exist_ok=True)


def dp(pts, eps):
    """Douglas-Peucker in a local flat projection (eps in km)."""
    la0 = math.radians(pts[0][0])
    xy = [(p[1] * 111.32 * math.cos(la0), p[0] * 110.57) for p in pts]
    keep = [False] * len(pts)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        a, b = stack.pop()
        ax, ay = xy[a]; bx, by = xy[b]
        dx, dy = bx - ax, by - ay
        n = math.hypot(dx, dy)
        best, idx = 0, -1
        for i in range(a + 1, b):
            if n < 1e-9:  # closed segment: distance to the shared endpoint
                d = math.hypot(xy[i][0] - ax, xy[i][1] - ay)
            else:
                d = abs(dy * (xy[i][0] - ax) - dx * (xy[i][1] - ay)) / n
            if d > best:
                best, idx = d, i
        if best > eps and idx > 0:
            keep[idx] = True
            stack += [(a, idx), (idx, b)]
    return [p for p, k in zip(pts, keep) if k]


def enc(pts):
    out, pl, pg = [], 0, 0
    for la, lo in pts:
        a, b = round(la * 1e5), round(lo * 1e5)
        for v in (a - pl, b - pg):
            v = ~(v << 1) if v < 0 else v << 1
            while v >= 0x20:
                out.append(chr((0x20 | (v & 0x1F)) + 63)); v >>= 5
            out.append(chr(v + 63))
        pl, pg = a, b
    return "".join(out)


def classify(pts):
    n = len(pts)
    first, second = pts[: n // 2], pts[n // 2:]
    sample = second[:: max(1, len(second) // 40)]
    ref = first[:: max(1, len(first) // 200)]
    near = sum(1 for p in sample if min(hav(p, q) for q in ref) < 0.25)
    if near / len(sample) > 0.7:
        return "outback"
    return "loop" if hav(pts[0], pts[-1]) < 1.5 else "p2p"


def main():
    coords = json.load(open(os.path.join(CACHE, "geocode.json")))
    races, routes, skipped = [], {}, []
    for r in load_races():
        c = coords.get(f'{r["query"]}, {r["country"]}')
        rf = os.path.join(CACHE, "routes", r["id"] + ".json")
        if not c or not os.path.exists(rf):
            skipped.append(r["id"]); continue
        d = json.load(open(rf))
        if d.get("fail"):
            skipped.append(r["id"]); continue
        pts = dp(d["pts"], 0.012)
        ext_lat = max(p[0] for p in pts) - min(p[0] for p in pts)
        ext_lon = max(p[1] for p in pts) - min(p[1] for p in pts)
        w = ext_lon * 111.32 * math.cos(math.radians(pts[0][0]))
        h = ext_lat * 110.57
        races.append(dict(id=r["id"], n=r["name"], c=r["query"].split(",")[0].replace("Saint ", "St. "),
                          co=r["country"], ct=r["continent"], la=round(c[0], 4), lo=round(c[1], 4),
                          m=r["month"], f=r["finishers"], t=r["avg"] or 285, fl=r["flags"],
                          k=d["kind"], s=classify(pts), w=round(w, 1), h=round(h, 1)))
        routes[r["id"]] = enc(pts)
    with open(os.path.join(SITE, "data.js"), "w") as f:
        f.write("window.MARATHONS=" + json.dumps(races, separators=(",", ":"), ensure_ascii=False) + ";\n")
        f.write("window.ROUTES=" + json.dumps(routes, separators=(",", ":")) + ";\n")
    kinds = {}
    for r in races: kinds[r["k"]] = kinds.get(r["k"], 0) + 1
    print(len(races), "races;", kinds, "skipped", len(skipped), skipped[:20])
    print("size KB", os.path.getsize(os.path.join(SITE, "data.js")) // 1024)


if __name__ == "__main__":
    main()
