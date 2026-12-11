"""How much do two label files agree? Run after label_photos.py:   python compare_labels.py labels_raw.txt labels_vlm_raw.txt
Prints agreement per question and lists the pieces where the footpath answers differ, so a person can look at them."""
import sys, collections, json
a_file = sys.argv[1] if len(sys.argv) > 1 else "labels_raw.txt"
b_file = sys.argv[2] if len(sys.argv) > 2 else "labels_vlm_raw.txt"
names = ["footpath", "crossing", "median", "lighting", "speed_calming", "pedestrians", "photo_quality"]
def read(p):
    return {int(l.split()[0]): l.split()[1:] for l in open(p) if l.strip() and not l.startswith("#")}
A, B = read(a_file), read(b_file)
common = sorted(set(A) & set(B))
print(f"{len(common)} pieces in both files")
for i, nm in enumerate(names):
    same = sum(1 for n in common if A[n][i] == B[n][i])
    print(f"  {nm:14s} agree {same}/{len(common)} = {100 * same / len(common):.0f}%")
conf = collections.Counter((A[n][0], B[n][0]) for n in common if A[n][0] != B[n][0])
print("footpath disagreements (first file, second file): count")
for (x, y), c in conf.most_common():
    print(f"  {x} vs {y}: {c}")
try:
    idx = {n: s for n, s in json.load(open("index.json"))}
    diff = [n for n in common if A[n][0] != B[n][0]]
    print("pieces to look at (n and segment id):", [(n, idx.get(n)) for n in diff[:30]])
except OSError:
    pass
