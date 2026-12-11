"""Repeatable AI labelling of road pieces from their Mapillary photos, using the Claude API.
Needs:  pip install anthropic pillow     and an API key in the environment variable ANTHROPIC_API_KEY.
Run from the folder that holds star_map_data:   python label_photos.py
Writes labels_vlm.csv (every answer plus a short reason) and labels_vlm_raw.txt (same format as labels_raw.txt,
ready for score.py). Resumes where it stopped if you run it again. Costs a few cents per 100 pieces.
NOTE: written and unit tested for its parsing code only; it has NOT been run against the live API yet.
Compare its output with labels_raw.txt on a sample before trusting it."""
import base64, csv, io, json, os, sys, time

DATA = "star_map_data"
MODEL = "claude-sonnet-5-5"
OUT_CSV, OUT_RAW = "labels_vlm.csv", "labels_vlm_raw.txt"

PROMPT = """You are helping rate pedestrian road safety from street photos. The photos below were all taken within
15 m of the same 100 m piece of road, from a car dashboard. Answer ONLY from what you can actually see.
If the photos do not show something clearly, answer "u" (could not tell). Never guess.

Return one JSON object with these keys:
footpath: "y" raised footpath clearly present on at least one side, "p" present but damaged, very narrow, blocked or only partly present, "n" clearly none (people would walk on the carriageway), "u" cannot tell
crossing: "y" zebra or marked pedestrian crossing visible, "b" footbridge or skywalk visible, "u" none seen
median: "y" median or barrier between directions, "n" clearly none, "u" cannot tell
lighting: "y" street light poles visible, "n" clearly none, "u" cannot tell
speed_calming: "y" speed bump or table visible, "n" none seen
pedestrians: "l" few people on foot, "m" some, "h" many
photo_quality: "g" road clearly visible, "p" poor (dark, blocked, blurry)
reason: one short sentence naming what you saw for the footpath answer.
Return only the JSON."""

KEYS = {"footpath": "ynpu", "crossing": "ybu", "median": "ynu", "lighting": "ynu",
        "speed_calming": "yn", "pedestrians": "lmh", "photo_quality": "gp"}

def parse_answer(text):
    """Pull the JSON out of the reply and check every value is allowed. Returns dict or None."""
    a, b = text.find("{"), text.rfind("}")
    if a < 0 or b < 0:
        return None
    try:
        d = json.loads(text[a:b + 1])
    except ValueError:
        return None
    for k, ok in KEYS.items():
        v = str(d.get(k, "")).strip().lower()
        if v not in list(ok):
            return None
        d[k] = v
    d["reason"] = str(d.get("reason", ""))[:200]
    return d

def photo_block(path):
    from PIL import Image
    im = Image.open(path).convert("RGB")
    im.thumbnail((1024, 768))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=85)
    return {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                         "data": base64.b64encode(buf.getvalue()).decode()}}

def main():
    import anthropic
    client = anthropic.Anthropic()
    segs = list(csv.DictReader(open(os.path.join(DATA, "segments.csv"), encoding="utf-8")))
    photos = list(csv.DictReader(open(os.path.join(DATA, "photos.csv"), encoding="utf-8")))
    by = {}
    for p in photos:
        by.setdefault(p["segment_id"], []).append(p)
    done = {}
    if os.path.exists(OUT_CSV):
        for r in csv.DictReader(open(OUT_CSV, encoding="utf-8")):
            done[r["segment_id"]] = r
    covered = [s["segment_id"] for s in segs if s["segment_id"] in by]
    fields = ["segment_id", "footpath", "crossing", "median", "lighting", "speed_calming", "pedestrians", "photo_quality", "reason"]
    new_file = not os.path.exists(OUT_CSV)
    with open(OUT_CSV, "a", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        if new_file:
            w.writeheader()
        for i, sid in enumerate(covered):
            if sid in done:
                continue
            content = []
            for p in by[sid][:3]:
                f = os.path.join(DATA, "photos", os.path.basename(p["file"].replace("\\", "/")))
                if os.path.exists(f):
                    content.append(photo_block(f))
            if not content:
                continue
            content.append({"type": "text", "text": PROMPT})
            ans = None
            for attempt in range(3):
                try:
                    r = client.messages.create(model=MODEL, max_tokens=400, messages=[{"role": "user", "content": content}])
                    ans = parse_answer(r.content[0].text)
                    if ans:
                        break
                except Exception as e:
                    print("  retry after error:", e)
                    time.sleep(3 * (attempt + 1))
            if not ans:
                print(sid, "no valid answer, skipped")
                continue
            w.writerow({"segment_id": sid, **{k: ans[k] for k in fields[1:]}})
            fh.flush()
            print(f"{i + 1}/{len(covered)} {sid} footpath={ans['footpath']} crossing={ans['crossing']} ped={ans['pedestrians']}")
    # write the file score.py can read (same order and columns as labels_raw.txt)
    rows = {r["segment_id"]: r for r in csv.DictReader(open(OUT_CSV, encoding="utf-8"))}
    with open(OUT_RAW, "w") as out:
        out.write("# n fp cr md li sp pd q   (made by label_photos.py)\n")
        for n, sid in enumerate(covered):
            r = rows.get(sid)
            if r:
                out.write(f"{n} {r['footpath']} {r['crossing']} {r['median']} {r['lighting']} {r['speed_calming']} {r['pedestrians']} {r['photo_quality']}\n")
    print("wrote", OUT_CSV, "and", OUT_RAW)

if __name__ == "__main__":
    main()
