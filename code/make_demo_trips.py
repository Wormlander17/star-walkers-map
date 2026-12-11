"""Makes FAKE phyphox style trips for testing near_miss.py. NOT real data."""
import csv, json, math, os, random
random.seed(7)
out = "near_miss_demo_trips"; os.makedirs(out, exist_ok=True)
geo = json.load(open("star_map_data/segments.geojson", encoding="utf-8"))["features"]
ways = {}
for f in geo:
    sid = f["properties"]["segment_id"]; way, n = sid.rsplit("_", 1)
    ways.setdefault(way, []).append((int(n), f["geometry"]["coordinates"]))
paths = {}
for w, lst in ways.items():
    lst.sort(); pts = []
    for _, c in lst: pts += c
    if len(pts) > 30: paths[w] = pts
def seglen(p, q):
    k = math.cos(math.radians(p[1])); return math.hypot((q[0]-p[0])*k*111320, (q[1]-p[1])*110540)
names = sorted(paths, key=lambda w: -len(paths[w]))[:4]
# a few arbitrary "hotspot" distances (metres along each way) where fake drivers brake hard
hot = {w: [random.uniform(100, 900) for _ in range(2)] for w in names}
for trip in range(24):
    w = random.choice(names); pts = paths[w][:] ; rev = random.random() < .5
    if rev: pts.reverse()
    cum = [0]
    for a, b in zip(pts, pts[1:]): cum.append(cum[-1] + seglen(a, b))
    total = cum[-1]; d, t, v = 0.0, 0.0, 9.0; rows = []
    while d < total:
        i = max(j for j in range(len(cum)) if cum[j] <= d); i = min(i, len(pts) - 2)
        f = (d - cum[i]) / max(1e-6, cum[i+1] - cum[i])
        lon = pts[i][0] + f * (pts[i+1][0] - pts[i][0]); lat = pts[i][1] + f * (pts[i+1][1] - pts[i][1])
        lon += random.gauss(0, 2.5) / (111320 * math.cos(math.radians(lat))); lat += random.gauss(0, 2.5) / 110540
        rows.append((round(t, 1), round(lat, 6), round(lon, 6), round(max(0, v), 2)))
        near = any(abs((d if not rev else total - d) - h) < 12 for h in hot[w])
        if near and random.random() < .45: v = max(2.0, v - random.uniform(3.0, 5.5))
        elif random.random() < .03: v = max(2.0, v - random.uniform(2.6, 3.4))
        else: v = min(14, max(3, v + random.uniform(-1, 1.3)))
        d += v; t += 1
    with open(f"{out}/trip_{trip:02d}.csv", "w", newline="") as fh:
        wr = csv.writer(fh); wr.writerow(["Time (s)", "Latitude (°)", "Longitude (°)", "Velocity (m/s)"]); wr.writerows(rows)
print("fake trips written:", len(os.listdir(out)))
