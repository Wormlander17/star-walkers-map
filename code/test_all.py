"""Quick self checks. Run:  python test_all.py   (from the folder with score.py and label_photos.py)"""
import importlib.util, json, os
def load(name):
    spec = importlib.util.spec_from_file_location(name, name + ".py"); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m
sc, lp, nm = load("score"), load("label_photos"), load("near_miss")
# 1 scoring behaves sensibly
base = sc.score(50, "n", "u", "n", "y", "h")
assert sc.score(50, "y", "u", "n", "y", "h") < base, "adding a footpath must lower risk"
assert sc.score(50, "n", "y", "n", "y", "h") < base, "adding a crossing must lower risk"
assert sc.score(50, "n", "u", "y", "y", "h") < base, "adding a median must lower risk"
assert sc.score(30, "n", "u", "n", "y", "h") < base < sc.score(80, "n", "u", "n", "y", "h"), "risk must rise with speed"
assert sc.score(50, "u", "u", "u", "y", "m") > sc.score(50, "y", "u", "u", "y", "m"), "unknown footpath is scored worse than a seen one"
# 2 stars are monotone
prev = 6
for r in [0.1, 0.6, 2, 5, 12, 40]:
    s = sc.stars(r); assert s <= prev; prev = s
# 3 label parser accepts good answers and rejects bad ones
good = 'Sure: {"footpath":"y","crossing":"u","median":"n","lighting":"u","speed_calming":"n","pedestrians":"m","photo_quality":"g","reason":"kerb on left"}'
assert lp.parse_answer(good)["footpath"] == "y"
assert lp.parse_answer('{"footpath":"maybe"}') is None and lp.parse_answer("no json") is None
# 4 braking detector finds a hard stop and ignores a gentle one
trip = [(t, 12.9, 77.6, v) for t, v in enumerate([10, 10, 9.5, 5, 5, 5, 4.5, 4.4, 4.3, 4.2, 4.0])]
assert len(nm.events_from_trip(trip)) == 1
assert len(nm.events_from_trip([(t, 12.9, 77.6, 10 - 0.5 * t) for t in range(10)])) == 0
# 5 speeds from photo sequences are accurate on average
import random, math
mt = load("mapillary_trips")
random.seed(1); ph = []
for k in range(20):
    x = 0; tc = 0
    for i in range(60):
        dt = random.choice((1.0, 1.5, 2.0)); tc += dt; x += max(1, 8 + random.gauss(0, 1.5)) * dt
        ph.append({"sequence": "s%d" % k, "captured_at": int(1.5e12 + k * 1e7 + tc * 1000),
                   "lat": 12.93 + (x + random.gauss(0, 3)) / 110540, "lon": 77.61 + random.gauss(0, 3) / 108500})
v = [r[3] * 3.6 for _, rows in mt.build_trips(ph) for r in rows]
assert abs(sum(v) / len(v) - 28.8) < 3, "mean speed from photo sequences is off"
# 6 data files agree
labels = [l for l in open("labels_raw.txt") if l.strip() and not l.startswith("#")]
assert len(labels) == len(json.load(open("index.json")))
print("all checks passed")
