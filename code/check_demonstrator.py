"""Compares our scoring with the iRAP Star Rating Demonstrator (v3.10) on the 10 reference streets.
Reads demonstrator_results.csv (numbers read from the Demonstrator) and score.py.  Run:  python check_demonstrator.py
Pedestrian activity is not used by the Demonstrator or by score(), so it is ignored here."""
import csv, math, importlib.util
spec = importlib.util.spec_from_file_location("score", "score.py"); sc = importlib.util.module_from_spec(spec); spec.loader.exec_module(sc)
AADT = 20000   # score.py assumes this vehicle flow for every piece
rows = [r for r in csv.DictReader(open("demonstrator_results.csv")) if int(r["aadt"]) == AADT]
def ranks(v):
    o = sorted(range(len(v)), key=lambda i: v[i]); rk = [0.0] * len(v); i = 0
    while i < len(o):
        j = i
        while j + 1 < len(o) and v[o[j + 1]] == v[o[i]]: j += 1
        for k in range(i, j + 1): rk[o[k]] = (i + j) / 2 + 1
        i = j + 1
    return rk
def pearson(x, y):
    n = len(x); mx, my = sum(x) / n, sum(y) / n
    sx = sum((a - mx) ** 2 for a in x) ** .5; sy = sum((b - my) ** 2 for b in y) ** .5
    return sum((a - mx) * (b - my) for a, b in zip(x, y)) / (sx * sy)
ours, theirs, ratio = [], [], []
print(f"{'case':34s} {'ours':>7s} {'iRAP':>7s} {'ours/iRAP':>9s}  stars ours / iRAP (whole stars)")
for r in rows:
    o = sc.score(int(r["speed_kmh"]), r["footpath"], "y" if r["crossing"] == "y" else "u", r["median"], "n", r["pedestrians"])
    d = float(r["demonstrator_srs"]); ours.append(o); theirs.append(d); ratio.append(math.log(o / d))
    name = f"{r['speed_kmh']} km/h fp {r['footpath']} cross {r['crossing']} median {r['median']}"
    print(f"{name:34s} {o:7.1f} {d:7.1f} {o / d:9.2f}  {sc.stars(o)} / {sc.stars(d)}")
print(f"\nRank agreement with iRAP (1.0 is perfect): {pearson(ranks(ours), ranks(theirs)):.2f}")
print(f"Typical error: ours is within a factor of {math.exp(sum(abs(x) for x in ratio) / len(ratio)):.2f} of iRAP on average, worst {math.exp(max(abs(x) for x in ratio)):.2f}")
same = sum(sc.stars(o) == sc.stars(d) for o, d in zip(ours, theirs))
print(f"Same whole star as iRAP in {same} of {len(rows)} cases")
