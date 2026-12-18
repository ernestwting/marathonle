"""Shared helpers: parse the curated race lists in tools/data/*.txt."""
import json, os, re

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "cache")
DATA = os.path.join(HERE, "data")


def slug(s):
    s = s.lower().replace("'", "")
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def load_races():
    races, seen = [], set()
    for fn in ("na.txt", "eu.txt", "world.txt"):
        country = continent = None
        for line in open(os.path.join(DATA, fn), encoding="utf-8"):
            line = line.strip()
            if not line:
                continue
            if line.startswith("@"):
                country, continent = [x.strip() for x in line[1:].split("|")]
                continue
            p = line.split("|")
            if len(p) < 6:
                continue
            name, query, month, fin, flags = p[0], p[1], int(p[2]), int(p[3]), p[4]
            avg = int(p[5]) if len(p) > 5 and p[5] else None
            key = slug(name) + "|" + slug(query)
            if key in seen:
                continue
            seen.add(key)
            rid = slug(name)
            if any(r["id"] == rid for r in races):
                rid = rid + "-" + slug(query.split(",")[0])
            races.append(dict(id=rid, name=name, query=query, country=country,
                              continent=continent, month=month, finishers=fin,
                              flags=flags, avg=avg))
    return races
