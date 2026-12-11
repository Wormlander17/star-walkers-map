"""
Scores each 100 m road piece (pedestrian star rating, prototype v1) and ranks cheap fixes.
Standard library only. Run from the folder that contains star_map_data/ and labels_raw.txt.
All multipliers and costs below are OUR OWN ASSUMPTIONS for the prototype (see README).
"""
import csv, json, os, collections

DATA = "star_map_data"

# Risk is on the SAME scale as the iRAP Star Rating Demonstrator (v3.10) pedestrian Star Rating Score, so the star
# cut points are iRAP's own, not ours. The numbers below were read from the Demonstrator on 26 Nov 2026, changing one
# thing at a time (see demonstrator_sweeps.txt). Reference street: 50 km/h, footpath, marked crossing, physical median,
# no street lighting, 20,000 vehicles a day = score 44.2 (2.3 stars). Vehicle flow is NOT known from photos, so 20,000
# a day is assumed for every piece (2,000 a day would score about 3 times lower, 40,000 about 1.4 times higher).
BASE_BY_SPEED = {30: 7.8, 40: 19.8, 50: 44.2, 60: 133.1, 70: 188.0, 80: 221.0}   # Demonstrator score at that speed
FOOTPATH = {"n": 4.83, "p": 1.67, "y": 1.0, "u": 2.2}     # none, poor quality, ok; u = could not tell (mix of the others)
MEDIAN = {"y": 1.0, "n": 1.07, "u": 1.03}                 # physical median vs centreline only
CROSS_MISSING = 1.33     # no facility or unmarked crossing, compared with a marked crossing (1.0)
CROSS_PRESENT = 1.0
CROSS_RAISED = 0.73      # a raised marked crossing, compared with a flat marked one
REFUGE = 0.65            # a refuge island at a crossing (Demonstrator: 0.62 to 0.67)
LIGHT = {"y": 0.8, "n": 1.0, "u": 0.9}                    # street lighting seen / not present / could not tell
EXPOSURE = {"h": 3, "m": 2, "l": 1}   # how many people walk there; used ONLY to rank fixes (iRAP scores risk per person)
# iRAP v3.10 pedestrian bands, from the Demonstrator reply: 5 stars below 3, 4 below 9, 3 below 24, 2 below 54, 1 below
# 200 (0 at 400). The cut points are 1 : 3 : 8 : 18 times 3.0.
ANCHOR = 3.0
STAR_CUTS = [(1.0 * ANCHOR, 5), (3.0 * ANCHOR, 4), (8.0 * ANCHOR, 3), (18.0 * ANCHOR, 2)]  # below cut -> that many stars, else 1
BANDS = [(3.0, 5.0), (9.0, 4.0), (24.0, 3.0), (54.0, 2.0), (200.0, 1.0), (400.0, 0.0)]       # (score, stars), log scale between
OPERATING_SPEED_FILE = "near_miss_speed_by_segment.csv"    # optional, from near_miss.py with REAL trips
MIN_SPEED_SAMPLES = 30

# cost assumptions, in Rs lakh (1 lakh = 100,000)
COST_FOOTPATH_NEW_PER_100M = 20.0   # HIGH end, about 2 crore per km: BBMP Rs 273 crore for 110 km footpaths + 44 km asphalt (Deccan Herald)
COST_FOOTPATH_NEW_LOW_PER_100M = 9.0  # LOW end, Rs 90 lakh per km: BBMP model footpath figure from 2016 (Deccan Chronicle), older prices
COST_FOOTPATH_FIX_PER_100M = 12.0   # assumption: repair, widen, clear obstacles
COST_ZEBRA = 0.5                    # marking about 30 sq m at Rs 660 to 730 per sq m (a Mumbai tender, MCGM) is about Rs 0.2 lakh, plus stop lines, signs, studs: assumption
COST_RAISED_CROSSING = 3.0          # assumption
COST_REFUGE = 5.0                   # assumption
COST_SPEED_TABLE = 1.5              # assumption; rubber humps sell online at Rs 850 to 1,650 per metre but a built table costs more
COST_SKYWALK = 72.5                 # Rs 70 to 75 lakh each (Deccan Herald)


def score(speed, fp, cr, md, li, pd=None):
    """pd (pedestrian activity) is accepted but not used: iRAP scores risk per person on foot."""
    base = BASE_BY_SPEED.get(speed, BASE_BY_SPEED[50])
    cross = CROSS_PRESENT if cr in ("y", "b") else CROSS_MISSING
    return base * FOOTPATH[fp] * MEDIAN[md] * cross * LIGHT.get(li, 0.9)


def stars(s):
    for cut, n in STAR_CUTS:
        if s < cut:
            return n
    return 1


def star_decimal(s):
    """iRAP style decimal stars: straight line in log(score) between the band edges (matches the Demonstrator to 0.1)."""
    import math
    if s <= BANDS[0][0]:
        return min(5.9, round(5.0 + math.log(BANDS[0][0] / max(s, 0.01)) / math.log(3.0), 1))
    for (s0, k0), (s1, k1) in zip(BANDS, BANDS[1:]):
        if s <= s1:
            return round(k0 + (k1 - k0) * math.log(s / s0) / math.log(s1 / s0), 1)
    return 0.0


def lower_speed(speed):
    order = [30, 40, 50, 60, 70, 80]
    i = order.index(speed) if speed in order else 2
    return order[max(0, i - 1)]


def main():
    segs = list(csv.DictReader(open(os.path.join(DATA, "segments.csv"), encoding="utf-8")))
    photos = list(csv.DictReader(open(os.path.join(DATA, "photos.csv"), encoding="utf-8")))
    index = json.load(open("index.json"))
    id_by_n = {n: sid for n, sid in index}
    labels = {}
    for line in open("labels_raw.txt"):
        if line.startswith("#") or not line.strip():
            continue
        p = line.split()
        labels[id_by_n[int(p[0])]] = dict(zip(["fp", "cr", "md", "li", "sp", "pd", "q"], p[1:]))
    op_speed = {}
    if os.path.exists(OPERATING_SPEED_FILE):
        for r in csv.DictReader(open(OPERATING_SPEED_FILE, encoding="utf-8")):
            if int(r["n_samples"]) >= MIN_SPEED_SAMPLES:
                op_speed[r["segment_id"]] = float(r["p85_kmh"])
        print("operating speeds (85th percentile, measured) used for", len(op_speed), "pieces")
    by_seg = collections.defaultdict(list)
    for p in photos:
        by_seg[p["segment_id"]].append(p)

    out, fixes = [], []
    defaulted_speed = 0
    for s in segs:
        sid = s["segment_id"]
        try:
            speed = int(s["maxspeed"])
        except ValueError:
            speed = 50
            defaulted_speed += 1
        posted = speed
        if sid in op_speed:      # measured operating speed beats the posted limit (iRAP uses operating speed)
            speed = min(BASE_BY_SPEED, key=lambda k: abs(k - op_speed[sid]))
        length = float(s["length_m"])
        row = {"segment_id": sid, "road_name": s["road_name"], "mid_lat": s["mid_lat"], "mid_lon": s["mid_lon"],
               "length_m": length, "maxspeed": speed, "posted_speed": posted, "speed_source": "measured" if sid in op_speed else "posted"}
        L = labels.get(sid)
        if not L:
            row.update({"scored": False, "stars": "", "risk_score": "", "confidence": "", "newest_photo": ""})
            out.append(row)
            continue
        newest = max(p["captured_date"] for p in by_seg[sid])
        pts = (2 if L["fp"] != "u" else 0) + (1 if L["md"] != "u" else 0) + (1 if L["q"] == "g" else 0) + (1 if newest >= "2021-01-01" else 0)
        conf = "high" if pts >= 4 else ("medium" if pts >= 2 else "low")
        sc = score(speed, L["fp"], L["cr"], L["md"], L["li"], L["pd"])
        row.update({"scored": True, "stars": stars(sc), "star_decimal": star_decimal(sc), "risk_score": round(sc, 1), "confidence": conf,
                    "newest_photo": newest, "footpath": L["fp"], "crossing": L["cr"], "median": L["md"],
                    "lighting": L["li"], "ped_activity": L["pd"], "photo_quality": L["q"]})
        out.append(row)

        # candidate fixes for this piece
        units = length / 100.0
        cands = []
        if L["fp"] in ("n", "p"):
            after = score(speed, "y", L["cr"], L["md"], L["li"], L["pd"])
            cost = (COST_FOOTPATH_NEW_PER_100M if L["fp"] == "n" else COST_FOOTPATH_FIX_PER_100M) * units
            cands.append(("Build footpath" if L["fp"] == "n" else "Repair or widen footpath", after, cost))
        if L["cr"] not in ("y", "b") and L["pd"] in ("m", "h"):
            after = score(speed, L["fp"], "y", L["md"], L["li"], L["pd"])
            if speed >= 50:
                cands.append(("Raised zebra crossing", after * CROSS_RAISED, COST_RAISED_CROSSING))
            else:
                cands.append(("Zebra crossing with signs", after, COST_ZEBRA))
        if L["md"] == "n" and L["pd"] in ("m", "h"):
            after = score(speed, L["fp"], "y", L["md"], L["li"], L["pd"]) * REFUGE   # a crossing with a refuge
            cands.append(("Pedestrian refuge island", after, COST_REFUGE))
        if speed >= 50 and L["pd"] == "h":
            after = score(lower_speed(speed), L["fp"], L["cr"], L["md"], L["li"], L["pd"])
            cands.append(("Speed table, lower speed", after, COST_SPEED_TABLE))
        for name, after, cost in cands:
            red = sc - after
            if red <= 0:
                continue
            benefit = red * EXPOSURE[L["pd"]] * units
            fixes.append({"segment_id": sid, "road_name": s["road_name"], "mid_lat": s["mid_lat"], "mid_lon": s["mid_lon"],
                          "fix": name, "stars_before": stars(sc), "stars_after": stars(after),
                          "risk_before": round(sc, 1), "risk_after": round(after, 1),
                          "cost_lakh": round(cost, 2), "benefit": round(benefit, 2),
                          "priority": round(benefit / cost, 3), "confidence": conf,
                          "ped_activity": L["pd"]})
    fixes.sort(key=lambda f: -f["priority"])

    # Crossings and speed tables are spaced at least 200 m apart (and 150 m from a crossing or
    # footbridge we already saw), so we never recommend one every 100 m.
    import math
    def dist_m(a, b):
        la1, lo1, la2, lo2 = float(a["mid_lat"]), float(a["mid_lon"]), float(b["mid_lat"]), float(b["mid_lon"])
        dx = (lo2 - lo1) * 111320 * math.cos(math.radians((la1 + la2) / 2))
        dy = (la2 - la1) * 110540
        return math.hypot(dx, dy)
    spaced = ("Raised zebra crossing", "Zebra crossing with signs", "Speed table, lower speed")
    existing = [r for r in out if r.get("scored") and r.get("crossing") in ("y", "b")]
    taken, kept = [], []
    for f in fixes:
        if f["fix"] in spaced:
            if any(dist_m(f, t) < 200 for t in taken) or any(dist_m(f, e) < 150 for e in existing):
                continue
            taken.append(f)
        kept.append(f)
    fixes = kept
    for i, f in enumerate(fixes, 1):
        f["rank"] = i

    def wcsv(path, rows):
        keys = []
        for r in rows:
            for k in r:
                if k not in keys:
                    keys.append(k)
        with open(path, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=keys)
            w.writeheader()
            w.writerows(rows)
    wcsv("star_scores.csv", out)
    wcsv("fixes_ranked.csv", fixes)

    if defaulted_speed:
        print("WARNING:", defaulted_speed, "pieces have no speed limit in OpenStreetMap and were scored at 50 km/h")
    scored = [r for r in out if r["scored"]]
    tot_len = sum(r["length_m"] for r in scored)
    print("segments", len(out), "scored", len(scored), "unscored", len(out) - len(scored))
    star_counts = collections.Counter(r["stars"] for r in scored)
    print("stars (count):", dict(sorted(star_counts.items())))
    ldist = collections.defaultdict(float)
    for r in scored:
        ldist[r["stars"]] += r["length_m"]
    print("stars (share of length):", {k: round(100 * v / tot_len, 1) for k, v in sorted(ldist.items())})
    print("confidence:", dict(collections.Counter(r["confidence"] for r in scored)))
    print("fixes:", len(fixes), "types:", dict(collections.Counter(f["fix"] for f in fixes)))
    print("top 12:")
    for f in fixes[:12]:
        print(f["rank"], f["segment_id"], f["road_name"][:12], f["fix"], f["stars_before"], "->", f["stars_after"], "cost", f["cost_lakh"], "prio", f["priority"], f["confidence"])
    gap_n = [r for r in scored if r["footpath"] == "n"]
    gap_p = [r for r in scored if r["footpath"] == "p"]
    new_cost = sum(r["length_m"] / 100 * COST_FOOTPATH_NEW_PER_100M for r in gap_n)
    fix_cost = sum(r["length_m"] / 100 * COST_FOOTPATH_FIX_PER_100M for r in gap_p)
    prog = {"no_footpath_pieces": len(gap_n), "no_footpath_m": round(sum(r["length_m"] for r in gap_n)),
            "no_footpath_cost_lakh": round(new_cost, 1),
            "no_footpath_cost_low_lakh": round(sum(r["length_m"] / 100 * COST_FOOTPATH_NEW_LOW_PER_100M for r in gap_n), 1), "damaged_pieces": len(gap_p),
            "damaged_m": round(sum(r["length_m"] for r in gap_p)), "damaged_cost_lakh": round(fix_cost, 1)}
    json.dump(prog, open("footpath_programme.json", "w"))
    print("footpath programme:", prog)
    one_two = [r for r in scored if r["stars"] in (1, 2)]
    print("1-2 star pieces:", len(one_two), "length m:", sum(r["length_m"] for r in one_two))


if __name__ == "__main__":
    main()
