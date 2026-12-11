"""Tests mapillary_trips.py on simulated photo sequences: noise only (no braking) and one real hard stop."""
import random, math, importlib.util, sys
sys.path.insert(0, ".")
import mapillary_trips as mt
import near_miss as nm
random.seed(3)
def sim(braking, n_trips=40, dt_choices=(1.0, 1.5, 2.0), noise=3.0):
    photos = []; base = (12.93, 77.61)
    for t in range(n_trips):
        v, x, ts = 9.0, 0.0, 1.5e12 + t * 1e7
        events = set(random.sample(range(15, 60), 1)) if braking else set()
        tcur = 0.0
        for i in range(80):
            dt = random.choice(dt_choices); tcur += dt
            if i in events: v = max(1.0, v - 5.0)        # a real hard stop: 5 m/s lost in one step
            else: v = min(13, max(3, v + random.uniform(-0.8, 1.0)))
            x += v * dt
            lat = base[0] + (x + random.gauss(0, noise)) / 110540
            lon = base[1] + random.gauss(0, noise) / (111320 * math.cos(math.radians(base[0])))
            photos.append({"sequence": f"s{t}", "captured_at": int((ts + tcur * 1000) // 1), "lat": lat, "lon": lon})
    return photos
for brake_limit in (-2.5, -3.5):
    nm.BRAKE = brake_limit
    for label, b in (("no braking at all", False), ("one real hard stop per trip", True)):
        trips = mt.build_trips(sim(b)); found = 0
        for name, rows in trips:
            found += len(nm.events_from_trip(rows))
        print(f"limit {brake_limit}: {label}: {len(trips)} trips, {found} events detected")
