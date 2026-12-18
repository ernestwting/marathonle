# Marathonle

Guess the marathon from the shape of its course. 6 guesses, daily + practice mode.

**Play:** open `site/index.html` in a browser (no server needed). Host `site/` anywhere static to share it.

## Data pipeline (`tools/`)
1. `data/*.txt` – curated list of 790 races (name | city | month | finishers | flags | avg minutes). `M` = World Marathon Major, `A` = Abbott age-group qualifier.
2. `python3 geocode.py` – city coordinates via Nominatim (cached).
3. `NO_OSM=1 python3 routes.py` – builds a 42.195 km route per race (cached, resumable). Hand-waypointed courses live in `waypoints.py`.
4. `python3 build.py` – writes `site/data/data.js`.

## Honest caveats
- Almost all routes are *illustrative* marathon-length routes snapped to real roads near each city, not official courses (the result screen says which). Only a handful of majors are hand-traced.
- Finisher counts, average times, months and Abbott flags are approximate, from memory; verify before relying on them.
