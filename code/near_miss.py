"""Hard braking events from phone GPS speed (phyphox 'Location (GPS)' CSV exports).
Usage: python near_miss.py <folder with phyphox csv files> [segments_folder] [out_prefix]
Each CSV needs columns for time, latitude, longitude and speed (m/s). Column names are matched loosely.
A hard braking event = speed falls by 2.5 m/s or more in one second, starting from 5 m/s or faster.
Events within 5 s of each other are merged. Each event is snapped to the nearest 100 m road piece (25 m max)."""
import csv, glob, json, math, os, sys

BRAKE = float(os.environ.get("NM_BRAKE", "-2.5"))          # m/s per second 
SPEED_ONLY = bool(os.environ.get("NM_SPEED_ONLY"))   # only measure speeds, skip braking (use for photo sequence trips)
MIN_START = float(os.environ.get("NM_MIN_START", "5.0"))  # m/s, about 18 km/h
MERGE_S = 5.0
SNAP_M = 25.0

def find_col(header, words):
    for i, h in enumerate(header):
        hl = h.lower()
        if any(w in hl for w in words):
            return i
    return None

def read_trip(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f))
    if not rows:
        return []
    h = rows[0]
    it, ila, ilo, isp = (find_col(h, ["time"]), find_col(h, ["latitude", "lat"]),
                         find_col(h, ["longitude", "lon"]), find_col(h, ["velocity", "speed"]))
    if None in (it, ila, ilo, isp):
        print("  skipped (missing columns):", os.path.basename(path), h)
        return []
    out = []
    for r in rows[1:]:
        try:
            out.append((float(r[it]), float(r[ila]), float(r[ilo]), float(r[isp])))
        except (ValueError, IndexError):
            pass
    return out

def events_from_trip(trip):
    ev = []
    for a, b in zip(trip, trip[1:]):
        dt = b[0] - a[0]
        if 0.5 <= dt <= 2.5 and a[3] >= MIN_START:
            acc = (b[3] - a[3]) / dt
            if acc <= BRAKE:
                ev.append({"t": (a[0] + b[0]) / 2, "lat": (a[1] + b[1]) / 2, "lon": (a[2] + b[2]) / 2,
                           "acc": acc, "v_before": a[3]})
    merged = []
    for e in ev:
        if merged and e["t"] - merged[-1]["t"] <= MERGE_S:
            if e["acc"] < merged[-1]["acc"]:
                merged[-1] = e
        else:
            merged.append(e)
    return merged

def load_segments(folder):
    geo = json.load(open(os.path.join(folder, "segments.geojson"), encoding="utf-8"))["features"]
    return {f["properties"]["segment_id"]: f["geometry"]["coordinates"] for f in geo}

def dist_point_line_m(lat, lon, line):
    k = math.cos(math.radians(lat))
    px, py = lon * k * 111320, lat * 110540
    best = 1e9
    for (x1, y1), (x2, y2) in zip(line, line[1:]):
        ax, ay, bx, by = x1 * k * 111320, y1 * 110540, x2 * k * 111320, y2 * 110540
        dx, dy = bx - ax, by - ay
        L2 = dx * dx + dy * dy
        t = 0 if L2 == 0 else max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / L2))
        best = min(best, math.hypot(px - (ax + t * dx), py - (ay + t * dy)))
    return best

def main():
    folder = sys.argv[1] if len(sys.argv) > 1 else "near_miss_trips"
    segfolder = sys.argv[2] if len(sys.argv) > 2 else "star_map_data"
    prefix = sys.argv[3] if len(sys.argv) > 3 else "near_miss"
    segs = load_segments(segfolder)
    files = sorted(glob.glob(os.path.join(folder, "*.csv")))
    print(len(files), "trip files in", folder)
    all_ev, km, trips_ok = [], 0.0, 0
    speeds = {}   # segment_id -> list of km/h samples, for operating speed
    for fp in files:
        trip = read_trip(fp)
        if len(trip) < 10:
            continue
        trips_ok += 1
        for a, b in zip(trip, trip[1:]):
            km += (b[0] - a[0]) * (a[3] + b[3]) / 2 / 1000
        for pt in trip:
            if pt[3] >= 1.0:   # skip standing still
                best, bd = None, 1e9
                for sid, line in segs.items():
                    d = dist_point_line_m(pt[1], pt[2], line)
                    if d < bd:
                        best, bd = sid, d
                if bd <= SNAP_M:
                    speeds.setdefault(best, []).append(pt[3] * 3.6)
        for e in ([] if SPEED_ONLY else events_from_trip(trip)):
            e["trip"] = os.path.basename(fp)
            best, bd = None, 1e9
            for sid, line in segs.items():
                d = dist_point_line_m(e["lat"], e["lon"], line)
                if d < bd:
                    best, bd = sid, d
            e["segment_id"] = best if bd <= SNAP_M else ""
            e["snap_m"] = round(bd, 1)
            all_ev.append(e)
    if SPEED_ONLY:
        print("speed only mode: braking events are not written")
    with open(prefix + "_events.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["trip", "lat", "lon", "decel_ms2", "speed_before_ms", "segment_id", "snap_m"])
        for e in all_ev:
            w.writerow([e["trip"], round(e["lat"], 6), round(e["lon"], 6), round(e["acc"], 2),
                        round(e["v_before"], 1), e["segment_id"], e["snap_m"]])
    cnt = {}
    for e in all_ev:
        if e["segment_id"]:
            cnt[e["segment_id"]] = cnt.get(e["segment_id"], 0) + 1
    with open(prefix + "_by_segment.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["segment_id", "hard_brakes", "trips_in_data"])
        for sid, c in sorted(cnt.items(), key=lambda x: -x[1]):
            w.writerow([sid, c, trips_ok])
    with open(prefix + "_speed_by_segment.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["segment_id", "p85_kmh", "n_samples"])
        for sid, v in sorted(speeds.items()):
            v.sort()
            w.writerow([sid, round(v[min(len(v) - 1, int(0.85 * len(v)))], 1), len(v)])
    snapped = sum(1 for e in all_ev if e["segment_id"])
    print(f"{trips_ok} trips, {km:.1f} km driven, {len(all_ev)} hard braking events, {snapped} on our road pieces, {len(cnt)} pieces affected")

if __name__ == "__main__":
    main()
