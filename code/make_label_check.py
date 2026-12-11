"""Builds label_check.html: a page where a PERSON labels a random sample of road pieces from the photos,
without seeing our labels. The person downloads labels_human_raw.txt; then run:
    python compare_labels.py labels_raw.txt labels_human_raw.txt
Run from the folder that holds star_map_data and index.json.   python make_label_check.py"""
import csv, json, random, base64, io, os
from PIL import Image
N = 30
index = json.load(open("index.json")); n_by_sid = {sid: n for n, sid in index}
labelled = set()
for line in open("labels_raw.txt"):
    if line.strip() and not line.startswith("#"): labelled.add(int(line.split()[0]))
photos = {}
for r in csv.DictReader(open("star_map_data/photos.csv", encoding="utf-8")):
    photos.setdefault(r["segment_id"], []).append(r)
pool = sorted(n_by_sid[s] for s in photos if n_by_sid[s] in labelled)
random.seed(7); pick = sorted(random.sample(pool, N)); sid_by_n = {n: s for n, s in index}
pieces = []
for n in pick:
    ph = sorted(photos[sid_by_n[n]], key=lambda r: float(r["distance_to_road_m"]))[:3]; imgs = []
    for r in ph:
        im = Image.open(os.path.join("star_map_data", "photos", os.path.basename(r["file"].replace("\\", "/")))).convert("RGB")
        im.thumbnail((720, 540)); b = io.BytesIO(); im.save(b, "JPEG", quality=70)
        imgs.append("data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode())
    pieces.append({"n": n, "imgs": imgs})
Q = [("fp", "Footpath", [("y", "Yes, a raised footpath on at least one side"), ("p", "Partly: damaged, very narrow, blocked or only some of it"), ("n", "No footpath at all (people would walk on the road)"), ("u", "Cannot tell from the photos")]),
     ("cr", "Marked crossing", [("y", "Yes, zebra or marked crossing visible"), ("b", "Footbridge or skywalk visible"), ("u", "None seen")]),
     ("md", "Median", [("y", "Yes, median or barrier between directions"), ("n", "No median"), ("u", "Cannot tell")]),
     ("li", "Street lights", [("y", "Light poles visible"), ("n", "Clearly none"), ("u", "Cannot tell")]),
     ("sp", "Speed bump or table", [("y", "Yes, visible"), ("n", "None seen")]),
     ("pd", "People walking", [("l", "Few"), ("m", "Some"), ("h", "Many")]),
     ("q", "Photo quality", [("g", "Road clearly visible"), ("p", "Poor: dark, blocked, blurry")])]
html = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Label check</title><style>
body{margin:0;background:#faf8f2;color:#2b2a26;font:16px/1.45 system-ui,sans-serif}
main{max-width:900px;margin:0 auto;padding:20px}
.card{background:#fff;border:1px solid #e3ded0;border-radius:12px;padding:14px;margin:16px 0}
.imgs{display:flex;gap:8px;flex-wrap:wrap}.imgs img{width:calc(33% - 6px);min-width:240px;border-radius:8px}
.q{display:grid;grid-template-columns:170px 1fr;gap:6px;margin-top:8px;align-items:center}select{padding:6px;font-size:15px;max-width:100%}
.bar{position:sticky;top:0;background:#faf8f2;padding:10px 0;border-bottom:1px solid #e3ded0;z-index:2}
button{padding:10px 16px;font-size:16px;border-radius:8px;border:1px solid #2b2a26;background:#2b2a26;color:#fff;cursor:pointer}
.done{border-color:#7aa874}
</style></head><body><main>
<h1>Label check: """ + str(N) + """ road pieces</h1>
<p>Each box shows up to 3 photos taken near the same 100 m of road. Answer only what you can really see. If you cannot see it, pick "Cannot tell" (or "None seen"). Do not guess. Takes about 15 minutes.</p>
<div class="bar"><span id="prog"></span> &nbsp; <button id="dl" type="button">Download my answers</button></div>
<div id="list"></div></main>
<script>
var P=""" + json.dumps(pieces) + """, Q=""" + json.dumps(Q) + """;
var ans={};try{ans=JSON.parse(localStorage.getItem("lc_ans")||"{}");}catch(e){}
function save(){try{localStorage.setItem("lc_ans",JSON.stringify(ans));}catch(e){}}
function complete(n){var a=ans[n];if(!a)return false;return Q.every(function(q){return a[q[0]];});}
function prog(){var d=P.filter(function(p){return complete(p.n);}).length;document.getElementById("prog").textContent=d+" of "+P.length+" pieces done";}
var L=document.getElementById("list");
P.forEach(function(p,k){var c=document.createElement("div");c.className="card";c.id="c"+p.n;
 var h=document.createElement("h2");h.textContent="Piece "+(k+1)+" of "+P.length;c.appendChild(h);
 var im=document.createElement("div");im.className="imgs";p.imgs.forEach(function(s){var i=document.createElement("img");i.src=s;i.alt="Street photo";im.appendChild(i);});c.appendChild(im);
 Q.forEach(function(q){var r=document.createElement("div");r.className="q";var l=document.createElement("label");l.textContent=q[1];var s=document.createElement("select");
  var o=document.createElement("option");o.value="";o.textContent="Choose...";s.appendChild(o);
  q[2].forEach(function(x){var o=document.createElement("option");o.value=x[0];o.textContent=x[1];s.appendChild(o);});
  s.value=(ans[p.n]&&ans[p.n][q[0]])||"";
  s.onchange=function(){ans[p.n]=ans[p.n]||{};ans[p.n][q[0]]=s.value;save();c.className="card"+(complete(p.n)?" done":"");prog();};
  r.appendChild(l);r.appendChild(s);c.appendChild(r);});
 if(complete(p.n))c.className="card done";L.appendChild(c);});
prog();
document.getElementById("dl").onclick=function(){
 var lines=["# n fp cr md li sp pd q   (human labels)"];var cnt=0;
 P.forEach(function(p){if(complete(p.n)){var a=ans[p.n];lines.push(p.n+" "+Q.map(function(q){return a[q[0]];}).join(" "));cnt++;}});
 if(cnt<P.length&&!confirm("Only "+cnt+" of "+P.length+" pieces are finished. Download anyway?"))return;
 var b=new Blob([lines.join("\\n")+"\\n"],{type:"text/plain"});var a=document.createElement("a");a.href=URL.createObjectURL(b);a.download="labels_human_raw.txt";document.body.appendChild(a);a.click();a.remove();};
</script></body></html>"""
open("label_check.html", "w", encoding="utf-8").write(html)
print("wrote label_check.html with", len(pieces), "pieces,", round(len(html) / 1e6, 1), "MB")
