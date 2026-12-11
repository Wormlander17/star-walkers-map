import csv, json, os, base64, io, collections
from PIL import Image

DATA = "star_map_data"
OUT = "site"
os.makedirs(os.path.join(OUT, "data"), exist_ok=True)
os.makedirs(os.path.join(OUT, "photos"), exist_ok=True)

def clean_road(n):
    if n.startswith("Ramp to Hosur"):
        return "Hosur Road ramp"
    return n.replace("Doctor M H", "Dr M H").replace("Dr. M H", "Dr M H")

segs = list(csv.DictReader(open(os.path.join(DATA, "segments.csv"), encoding="utf-8")))
geo = json.load(open(os.path.join(DATA, "segments.geojson"), encoding="utf-8"))["features"]
coords = {f["properties"]["segment_id"]: f["geometry"]["coordinates"] for f in geo}
scores = {r["segment_id"]: r for r in csv.DictReader(open("star_scores.csv", encoding="utf-8"))}
fixrows = list(csv.DictReader(open("fixes_ranked.csv", encoding="utf-8")))
photos = list(csv.DictReader(open(os.path.join(DATA, "photos.csv"), encoding="utf-8")))
first_photo = {}
for p in photos:
    first_photo.setdefault(p["segment_id"], p)

segments, idx = [], {}
for i, s in enumerate(segs):
    sid = s["segment_id"]
    sc = scores[sid]
    rec = {"id": sid, "road": clean_road(s["road_name"]),
           "coords": [[round(c[0], 6), round(c[1], 6)] for c in coords[sid]],
           "len": float(s["length_m"]), "speed": int(sc["maxspeed"]),
           "scored": sc["scored"] == "True", "fixes": []}
    if rec["scored"]:
        rec.update({"stars": int(sc["stars"]), "dec": float(sc["star_decimal"]), "risk": float(sc["risk_score"]), "conf": sc["confidence"],
                    "newest": sc["newest_photo"], "fp": sc["footpath"], "cr": sc["crossing"], "md": sc["median"],
                    "li": sc["lighting"], "pd": sc["ped_activity"], "q": sc["photo_quality"]})
        p = first_photo[sid]
        fn = os.path.join(DATA, "photos", os.path.basename(p["file"].replace("\\", "/")))
        im = Image.open(fn).convert("RGB")
        im.thumbnail((420, 320))
        im.save(os.path.join(OUT, "photos", f"{i}.jpg"), quality=72, optimize=True)
        rec["thumb"] = f"photos/{i}.jpg"
        rec["link"] = p["mapillary_link"]
        rec["newest"] = p["captured_date"]
    idx[sid] = i
    segments.append(rec)

for f in fixrows:
    segments[idx[f["segment_id"]]]["fixes"].append(
        {"fix": f["fix"], "before": int(f["stars_before"]), "after": int(f["stars_after"]), "cost": float(f["cost_lakh"]),
         "red": round(100 * (1 - float(f["risk_after"]) / float(f["risk_before"])))})

top, seen = [], set()
for f in fixrows:
    if f["segment_id"] in seen:
        continue
    seen.add(f["segment_id"])
    top.append({"si": idx[f["segment_id"]], "fix": f["fix"], "before": int(f["stars_before"]), "after": int(f["stars_after"]),
                "cost": float(f["cost_lakh"]), "conf": f["confidence"],
                "red": round(100 * (1 - float(f["risk_after"]) / float(f["risk_before"])))})
nm = {}
nmmeta = None
if os.path.exists("demo_nm_by_segment.csv"):
    for r in csv.DictReader(open("demo_nm_by_segment.csv", encoding="utf-8")):
        nm[r["segment_id"]] = int(r["hard_brakes"])
    for sid, c in nm.items():
        segments[idx[sid]]["nm"] = c
    nmmeta = {"demo": True, "trips": 24, "km": 24.0}
prog = json.load(open("footpath_programme.json"))
sc_rows = [r for r in scores.values() if r["scored"] == "True"]
tot_len = sum(float(r["length_m"]) for r in sc_rows)
def share_1star(f):
    """share of photographed road at 1 star if vehicle flow changes the scores by factor f (iRAP: 10,000 a day is x0.70, 40,000 is x1.43 of 20,000)"""
    return round(100 * sum(float(r["length_m"]) for r in sc_rows if float(r["risk_score"]) * f >= 54.0) / tot_len)
sens = {"lo": share_1star(0.70), "base": share_1star(1.0), "hi": share_1star(1.43)}
short = sum(1 for s in segs if float(s["length_m"]) < 60)
SP = ("Raised zebra crossing", "Zebra crossing with signs", "Speed table, lower speed")
cheap = {"n": sum(1 for f in fixrows if f["fix"] in SP), "cost": round(sum(float(f["cost_lakh"]) for f in fixrows if f["fix"] in SP), 1)}
data = {"cheap": cheap, "prog": prog, "sens": sens, "short": short, "nmMeta": nmmeta, "segments": segments, "fixes": top[:25], "topN": 12}
json.dump(data, open(os.path.join(OUT, "data", "segments.json"), "w"), separators=(",", ":"))

tpl = open("page_template.html", encoding="utf-8").read()
open(os.path.join(OUT, "index.html"), "w", encoding="utf-8").write(tpl)

# standalone single file with everything inside
sa = json.loads(json.dumps(data))
for s in sa["segments"]:
    if s.get("thumb"):
        b = open(os.path.join(OUT, s["thumb"]), "rb").read()
        s["thumb"] = "data:image/jpeg;base64," + base64.b64encode(b).decode()
inject = "<script>window.STAR_DATA=" + json.dumps(sa, separators=(",", ":")) + ";</script>\n<script>\n(function(){"
single = tpl.replace("<script>\n(function(){", inject, 1)
open("pedestrian_star_map_offline.html", "w", encoding="utf-8").write(single)
print("segments", len(segments), "top", [ (t["fix"], t["cost"]) for t in top[:12]])
print("sizes", os.path.getsize(os.path.join(OUT, "data", "segments.json")), os.path.getsize("pedestrian_star_map_offline.html"))
