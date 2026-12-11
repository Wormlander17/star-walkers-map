"""Turns Mapillary photo sequences (real dashcam and phone trips on the corridor) into trip files, so we can
measure REAL operating speed (85th percentile) per road piece without anyone recording new trips.
Run from the folder with get_photos.py and star_map_data (same token as get_photos.py):
    set MAPILLARY_TOKEN=MLY|...|...
    python mapillary_trips.py
    set NM_SPEED_ONLY=1
    python near_miss.py near_miss_trips_mapillary star_map_data mapillary
    copy mapillary_speed_by_segment.csv near_miss_speed_by_segment.csv
    python score.py          (it now uses the measured speeds for pieces with 30 or more samples)
HARD BRAKING IS NOT DETECTED FROM PHOTOS. Tested on simulated trips: speeds from photo positions are accurate on
average (within about 1 km/h) but too noisy for braking, which caught about 1 in 10 real hard stops and also
produced false events. Hard braking needs phone GPS speed (phyphox), see PHYPHOX_GUIDE.txt.
Limits: photo positions are GPS fixes and times are often rounded to the second; sequences with gaps over 10 s are
split; sequences with fewer than 20 usable points are dropped; the time of day of the photos is mixed."""
import csv, math, os, sys
from collections import defaultdict

OUT = "near_miss_trips_mapillary"
SMOOTH_S = 3.0        # speed is measured over at least this many seconds
MAX_GAP_S = 10.0      # a bigger gap in time splits the trip
MIN_POINTS = 20
MAX_SPEED_MS = 33.0   # about 120 km/h; faster is treated as a GPS error

def dist_m(a, b):
    k = math.cos(math.radians((a[1] + b[1]) / 2))
    return math.hypot((b[2] - a[2]) * k * 111320, (b[1] - a[1]) * 110540)

def split_trips(points):
    """points: list of (t_seconds, lat, lon) for ONE sequence, any order. Returns list of trips (lists)."""
    pts = sorted(set(points))
    trips, cur = [], []
    for p in pts:
        if cur and p[0] - cur[-1][0] > MAX_GAP_S:
            trips.append(cur); cur = []
        if cur and p[0] == cur[-1][0]:
            continue
        cur.append(p)
    if cur:
        trips.append(cur)
    return [t for t in trips if len(t) >= MIN_POINTS]

def speeds(trip):
    """Speed at each point, measured over a window of at least SMOOTH_S seconds centred on the point."""
    out = []
    n = len(trip)
    for i in range(n):
        j = i
        while j > 0 and trip[i][0] - trip[j][0] < SMOOTH_S / 2:
            j -= 1
        k = i
        while k < n - 1 and trip[k][0] - trip[i][0] < SMOOTH_S / 2:
            k += 1
        dt = trip[k][0] - trip[j][0]
        v = dist_m(trip[j], trip[k]) / dt if dt >= 1.0 else None
        out.append(v)
    return out

def build_trips(photos):
    """photos: list of dicts with sequence, captured_at (ms), lat, lon. Returns list of (name, rows)
    where rows are (t, lat, lon, speed_ms) in the same layout near_miss.py reads."""
    by = defaultdict(list)
    for p in photos:
        if p.get("sequence") and p.get("captured_at"):
            by[p["sequence"]].append((p["captured_at"] / 1000.0, p["lat"], p["lon"]))
    result = []
    for seq, pts in by.items():
        for n, trip in enumerate(split_trips(pts)):
            v = speeds(trip)
            rows = [(round(t - trip[0][0], 1), round(la, 6), round(lo, 6), round(s, 2))
                    for (t, la, lo), s in zip(trip, v) if s is not None and s <= MAX_SPEED_MS]
            if len(rows) >= MIN_POINTS:
                result.append((f"seq_{seq[-8:]}_{n}", rows))
    return result

def main():
    import get_photos as gp
    token = os.environ.get("MAPILLARY_TOKEN", "").strip().strip('"').strip("'")
    if not token:
        sys.exit("Set MAPILLARY_TOKEN first (same token as for get_photos.py).")
    photos = gp.get_photo_list(gp.AREA, token, "2000-01-01")
    trips = build_trips(photos)
    os.makedirs(OUT, exist_ok=True)
    km = 0.0
    for name, rows in trips:
        with open(os.path.join(OUT, name + ".csv"), "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["Time (s)", "Latitude (°)", "Longitude (°)", "Velocity (m/s)"])
            w.writerows(rows)
        km += sum(dist_m((0,) + a[1:3], (0,) + b[1:3]) for a, b in zip(rows, rows[1:])) / 1000
    print(f"{len(trips)} trips from {len(photos)} photos, about {km:.0f} km, written to {OUT}/")
    print("Next:  set NM_SPEED_ONLY=1   then   python near_miss.py", OUT, "star_map_data mapillary")

if __name__ == "__main__":
    main()
