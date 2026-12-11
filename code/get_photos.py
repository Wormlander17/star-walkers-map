"""
Road Safety Star Map: step 1, download street photos for a road corridor.

What it does
1. Gets the road shape from OpenStreetMap (free, no account).
2. Cuts the road into 100 m pieces ("segments").
3. Finds recent Mapillary photos near each piece.
4. Downloads up to 3 photos per piece and writes two CSV files.

How to run:
    python get_photos.py
No extra libraries needed, only plain Python.

You will be asked for your Mapillary access token. It is not saved anywhere.
Mapillary images are CC BY-SA. Credit: "Images from Mapillary, CC BY-SA".
"""

import csv
import getpass
import gzip
import json
import math
import os
import re
import struct
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

USER_AGENT = "road-safety-star-map/1.0 (WFEO hackathon student project)"


# ------------------------------------------------------------------
# Small web helpers using only built in Python (no pip needed)
# ------------------------------------------------------------------

class WebError(Exception):
    def __init__(self, status, message, body=""):
        super().__init__(message)
        self.status = status
        self.body = body


def http_request(url, params=None, headers=None, post_data=None, timeout=60):
    if params:
        url = url + "?" + urllib.parse.urlencode(params)
    body = urllib.parse.urlencode(post_data).encode() if post_data else None
    req = urllib.request.Request(url, data=body, headers={"User-Agent": USER_AGENT, **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read()
    except urllib.error.HTTPError as e:
        try:
            body = e.read().decode("utf-8", "replace")[:500]
        except Exception:
            body = ""
        raise WebError(e.code, f"HTTP {e.code}", body) from None
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise WebError(0, str(e)) from None


def http_json(url, **kwargs):
    return json.loads(http_request(url, **kwargs).decode("utf-8"))

# ------------------------------------------------------------------
# SETTINGS: change these if you pick a different corridor
# ------------------------------------------------------------------

# Area to search, as (south, west, north, east) in degrees.
# Default: Koramangala and Adugodi around Forum Mall, Bengaluru.
AREA = (12.915, 77.595, 12.955, 77.630)

# Roads to include. Matched against the OpenStreetMap road name,
# ignoring capital letters. "|" means "or".
ROAD_NAME_PATTERN = r"hosur|marigowda"

SEGMENT_LENGTH_M = 100      # length of each road piece
MAX_PHOTO_DISTANCE_M = 15   # photo must be this close to the road piece
PHOTOS_PER_SEGMENT = 3      # how many photos to keep per piece
OLDEST_PHOTO_DATE = "2021-01-01"  # prefer photos newer than this (older ones used only if nothing newer)

OUTPUT_DIR = "star_map_data"

OVERPASS_URLS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
]
MAPILLARY_TILE_URL = "https://tiles.mapillary.com/maps/vtp/mly1_public/2/{z}/{x}/{y}"
MAPILLARY_GRAPH = "https://graph.mapillary.com"
TILE_ZOOM = 14              # photo points are only in zoom 14 tiles


# ------------------------------------------------------------------
# Small geometry helpers (no extra libraries needed)
# ------------------------------------------------------------------

EARTH_RADIUS_M = 6371000.0


def distance_m(lat1, lon1, lat2, lon2):
    """Straight line distance in metres between two points (haversine)."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(a))


def to_local_xy(lat, lon, lat0, lon0):
    """Convert lat/lon to metres east (x) and north (y) of a reference point."""
    x = math.radians(lon - lon0) * EARTH_RADIUS_M * math.cos(math.radians(lat0))
    y = math.radians(lat - lat0) * EARTH_RADIUS_M
    return x, y


def point_to_segment_distance_m(lat, lon, a, b):
    """Distance from a point to the straight line piece a to b (a, b are (lat, lon))."""
    lat0, lon0 = a
    px, py = to_local_xy(lat, lon, lat0, lon0)
    bx, by = to_local_xy(b[0], b[1], lat0, lon0)
    length_sq = bx * bx + by * by
    if length_sq == 0:
        return math.hypot(px, py)
    t = max(0.0, min(1.0, (px * bx + py * by) / length_sq))
    return math.hypot(px - t * bx, py - t * by)


def interpolate(a, b, fraction):
    return (a[0] + (b[0] - a[0]) * fraction, a[1] + (b[1] - a[1]) * fraction)


def cut_line_into_pieces(points, piece_length_m):
    """Cut a road line (list of (lat, lon)) into pieces of about piece_length_m.
    Returns a list of pieces, each piece is a list of (lat, lon)."""
    pieces = []
    current = [points[0]]
    used = 0.0
    for i in range(1, len(points)):
        start, end = points[i - 1], points[i]
        step = distance_m(start[0], start[1], end[0], end[1])
        pos = 0.0
        while step - pos > 0:
            room = piece_length_m - used
            if step - pos >= room:
                cut = interpolate(start, end, (pos + room) / step)
                current.append(cut)
                pieces.append(current)
                current = [cut]
                used = 0.0
                pos += room
            else:
                current.append(end)
                used += step - pos
                pos = step
    # keep the last bit if it is at least a third of a piece, else join it
    if len(current) > 1:
        if used >= piece_length_m / 3 or not pieces:
            pieces.append(current)
        else:
            pieces[-1].extend(current[1:])
    return pieces


def line_length_m(points):
    return sum(distance_m(*points[i - 1], *points[i]) for i in range(1, len(points)))


def distance_to_line_m(lat, lon, points):
    return min(point_to_segment_distance_m(lat, lon, points[i - 1], points[i])
               for i in range(1, len(points)))


# ------------------------------------------------------------------
# Step 1: road shape from OpenStreetMap
# ------------------------------------------------------------------

def get_roads(area, name_pattern):
    south, west, north, east = area
    query = f"""
    [out:json][timeout:60];
    way["highway"]["name"~"{name_pattern}",i]({south},{west},{north},{east});
    out geom tags;
    """
    print("Getting road shapes from OpenStreetMap...")
    result = None
    for attempt in range(2):
        for url in OVERPASS_URLS:
            try:
                result = http_json(url, post_data={"data": query}, timeout=120)
                break
            except WebError as e:
                print(f"  OpenStreetMap server busy ({e}), trying another one...")
        if result is not None:
            break
        time.sleep(10)
    if result is None:
        sys.exit("Could not reach OpenStreetMap. Check your internet and try again in a few minutes.")
    roads = []
    for el in result.get("elements", []):
        geom = el.get("geometry") or []
        if len(geom) < 2:
            continue
        tags = el.get("tags", {})
        roads.append({
            "way_id": el["id"],
            "name": tags.get("name", ""),
            "highway": tags.get("highway", ""),
            "maxspeed": tags.get("maxspeed", ""),
            "lanes": tags.get("lanes", ""),
            "oneway": tags.get("oneway", ""),
            "points": [(g["lat"], g["lon"]) for g in geom],
        })
    print(f"  found {len(roads)} road parts")
    return roads


def make_segments(roads, piece_length_m):
    segments = []
    for road in roads:
        for i, piece in enumerate(cut_line_into_pieces(road["points"], piece_length_m)):
            mid = piece[len(piece) // 2]
            segments.append({
                "segment_id": f"{road['way_id']}_{i:03d}",
                "way_id": road["way_id"],
                "road_name": road["name"],
                "highway": road["highway"],
                "maxspeed": road["maxspeed"],
                "lanes": road["lanes"],
                "oneway": road["oneway"],
                "length_m": round(line_length_m(piece), 1),
                "mid_lat": mid[0],
                "mid_lon": mid[1],
                "points": piece,
                "photos": [],
            })
    print(f"  cut into {len(segments)} pieces of about {piece_length_m} m")
    return segments


# ------------------------------------------------------------------
# Step 2: photo list from Mapillary map tiles
# (the normal search endpoint returns nothing for our token, so we
#  read the same map tiles that the Mapillary website uses)
# ------------------------------------------------------------------

def lonlat_to_tile(lon, lat, z):
    n = 2 ** z
    x = int((lon + 180.0) / 360.0 * n)
    y = int((1.0 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2.0 * n)
    return x, y


def tile_point_to_lonlat(px, py, extent, x, y, z):
    n = 2 ** z
    lon = (x + px / extent) / n * 360.0 - 180.0
    lat = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * (y + py / extent) / n))))
    return lon, lat


def _varint(buf, pos):
    result, shift = 0, 0
    while True:
        b = buf[pos]
        pos += 1
        result |= (b & 0x7F) << shift
        if not b & 0x80:
            return result, pos
        shift += 7


def _fields(buf):
    """Walk through a protobuf message, giving (field number, wire type, value)."""
    pos = 0
    while pos < len(buf):
        key, pos = _varint(buf, pos)
        field, wt = key >> 3, key & 7
        if wt == 0:
            val, pos = _varint(buf, pos)
        elif wt == 2:
            length, pos = _varint(buf, pos)
            val = buf[pos:pos + length]
            pos += length
        elif wt == 1:
            val = buf[pos:pos + 8]
            pos += 8
        elif wt == 5:
            val = buf[pos:pos + 4]
            pos += 4
        else:
            raise ValueError(f"unknown protobuf wire type {wt}")
        yield field, wt, val


def _zigzag(n):
    return (n >> 1) ^ -(n & 1)


def _decode_value(buf):
    for field, wt, val in _fields(buf):
        if field == 1:
            return val.decode("utf-8", "replace")
        if field == 2:
            return struct.unpack("<f", val)[0]
        if field == 3:
            return struct.unpack("<d", val)[0]
        if field in (4, 5):
            return val
        if field == 6:
            return _zigzag(val)
        if field == 7:
            return bool(val)
    return None


def decode_tile_points(data, wanted_layer, x, y, z):
    """Read one Mapillary vector tile. Returns (list of points in the wanted layer,
    dict with the feature count of every layer). Each point is a dict of properties
    plus lon and lat."""
    if data[:2] == b"\x1f\x8b":
        data = gzip.decompress(data)
    points, layer_counts = [], {}
    for field, wt, layer_buf in _fields(data):
        if field != 3 or wt != 2:
            continue
        name, extent, keys, values, features = "", 4096, [], [], []
        for f, w, v in _fields(layer_buf):
            if f == 1:
                name = v.decode("utf-8", "replace")
            elif f == 2:
                features.append(v)
            elif f == 3:
                keys.append(v.decode("utf-8", "replace"))
            elif f == 4:
                values.append(_decode_value(v))
            elif f == 5:
                extent = v
        layer_counts[name] = len(features)
        if name != wanted_layer:
            continue
        for feat in features:
            tags, geom, gtype, fid = [], [], 0, None
            for f, w, v in _fields(feat):
                if f == 1:
                    fid = v
                elif f == 2:
                    p = 0
                    while p < len(v):
                        t, p = _varint(v, p)
                        tags.append(t)
                elif f == 3:
                    gtype = v
                elif f == 4:
                    p = 0
                    while p < len(v):
                        g, p = _varint(v, p)
                        geom.append(g)
            if gtype != 1:
                continue  # we only want point features (single photos)
            props = {}
            for i in range(0, len(tags) - 1, 2):
                props[keys[tags[i]]] = values[tags[i + 1]]
            if "id" not in props and fid is not None:
                props["id"] = fid
            cx = cy = 0
            i = 0
            while i < len(geom):
                cmd = geom[i]
                i += 1
                count, cid = cmd >> 3, cmd & 7
                if cid == 7:
                    continue
                for _ in range(count):
                    cx += _zigzag(geom[i])
                    cy += _zigzag(geom[i + 1])
                    i += 2
                    if cid == 1:
                        lon, lat = tile_point_to_lonlat(cx, cy, extent, x, y, z)
                        points.append({**props, "lon": lon, "lat": lat})
    return points, layer_counts


def get_photo_list(area, token, oldest_date):
    south, west, north, east = area
    oldest_ms = int(datetime.strptime(oldest_date, "%Y-%m-%d")
                    .replace(tzinfo=timezone.utc).timestamp() * 1000)
    x0, y1 = lonlat_to_tile(west, south, TILE_ZOOM)
    x1, y0 = lonlat_to_tile(east, north, TILE_ZOOM)
    tile_list = [(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)]
    print(f"Reading {len(tile_list)} Mapillary map tiles...")
    photos = {}
    raw_total, first_layers, failures = 0, None, 0
    for n, (x, y) in enumerate(tile_list, 1):
        url = MAPILLARY_TILE_URL.format(z=TILE_ZOOM, x=x, y=y)
        data = None
        for attempt in range(3):
            try:
                data = http_request(url, params={"access_token": token}, timeout=90)
                break
            except WebError as e:
                if e.status in (401, 403):
                    sys.exit("\nMapillary did not accept the token.\n"
                             f"Mapillary says: {e.body}")
                time.sleep(2 * (attempt + 1))
        if data is None:
            failures += 1
            print(f"  tile {n}/{len(tile_list)}: failed, skipping")
            continue
        try:
            pts, layers = decode_tile_points(data, "image", x, y, TILE_ZOOM)
        except Exception as e:
            failures += 1
            print(f"  tile {n}/{len(tile_list)}: could not read it ({e}), skipping")
            continue
        if first_layers is None:
            first_layers = layers
        for p in pts:
            raw_total += 1
            if not (south <= p["lat"] <= north and west <= p["lon"] <= east):
                continue
            pid = str(p.get("id", ""))
            if not pid:
                continue
            try:
                captured = int(p.get("captured_at") or 0)
            except (TypeError, ValueError):
                captured = 0
            photos[pid] = {
                "image_id": pid,
                "lat": p["lat"],
                "lon": p["lon"],
                "captured_at": captured,
                "is_recent": captured >= oldest_ms,
                "compass_angle": p.get("compass_angle", ""),
                "is_pano": bool(p.get("is_pano")),
                "sequence": p.get("sequence_id", ""),
                "thumb_url": "",
            }
        recent = sum(1 for ph in photos.values() if ph["is_recent"])
        print(f"  tile {n}/{len(tile_list)}: {len(photos)} photos so far ({recent} since {oldest_date})")

    # short report so we know what Mapillary gave us
    print("\nPhoto report:")
    print(f"  photos found in the tiles: {raw_total}")
    print(f"  photos inside our area:    {len(photos)}")
    dated = sorted(ph["captured_at"] for ph in photos.values() if ph["captured_at"])
    if dated:
        fmt = lambda ms: datetime.fromtimestamp(ms / 1000, timezone.utc).strftime("%Y-%m-%d")
        years = {}
        for ms in dated:
            yr = fmt(ms)[:4]
            years[yr] = years.get(yr, 0) + 1
        print(f"  oldest photo: {fmt(dated[0])}, newest photo: {fmt(dated[-1])}")
        print("  photos per year: " + ", ".join(f"{yr}: {c}" for yr, c in sorted(years.items())))
    if not photos:
        print(f"  layers inside the first tile: {first_layers}")
        print("  (send a screenshot of this to Claude)")
    return list(photos.values())


# ------------------------------------------------------------------
# Step 3: match photos to road pieces
# ------------------------------------------------------------------

def match_photos(segments, photos, max_dist_m, per_segment):
    for photo in photos:
        best, best_d = None, max_dist_m
        for seg in segments:
            # quick skip if far from the middle of the piece
            if distance_m(photo["lat"], photo["lon"], seg["mid_lat"], seg["mid_lon"]) > seg["length_m"] + max_dist_m:
                continue
            d = distance_to_line_m(photo["lat"], photo["lon"], seg["points"])
            if d <= best_d:
                best, best_d = seg, d
        if best is not None:
            photo["distance_to_road_m"] = round(best_d, 1)
            best["photos"].append(photo)
    for seg in segments:
        # prefer recent photos, then normal photos over 360 panoramas, then the newest
        seg["photos"].sort(key=lambda p: (not p["is_recent"], p["is_pano"], -p["captured_at"]))
        seg["photos"] = seg["photos"][:per_segment]
    covered = sum(1 for s in segments if s["photos"])
    covered_recent = sum(1 for s in segments if s["photos"] and s["photos"][0]["is_recent"])
    print(f"  {covered} of {len(segments)} road pieces have photos "
          f"({covered_recent} of them have recent photos)")


# ------------------------------------------------------------------
# Step 4: download photos and write files
# ------------------------------------------------------------------

def get_thumb_url(image_id, token):
    """Ask Mapillary for the picture link of one photo (by its id)."""
    data = http_json(f"{MAPILLARY_GRAPH}/{image_id}",
                     params={"access_token": token, "fields": "thumb_1024_url"}, timeout=60)
    return data.get("thumb_1024_url", "")


def download_and_save(segments, out_dir, token):
    photo_dir = os.path.join(out_dir, "photos")
    os.makedirs(photo_dir, exist_ok=True)
    seg_rows, photo_rows, features = [], [], []
    total = sum(len(s["photos"]) for s in segments)
    done = 0
    link_ok, link_fail = 0, 0
    for seg in segments:
        for p in seg["photos"]:
            done += 1
            path = os.path.join(photo_dir, f"{seg['segment_id']}_{p['image_id']}.jpg")
            if not os.path.exists(path) and not p["thumb_url"] and not (link_ok == 0 and link_fail >= 3):
                try:
                    p["thumb_url"] = get_thumb_url(p["image_id"], token)
                    link_ok += 1
                except WebError as e:
                    link_fail += 1
                    print(f"  could not get picture link for {p['image_id']}: {e} {e.body}")
                    if link_ok == 0 and link_fail >= 3:
                        print("  The first 3 picture links failed, so I will stop asking. "
                              "The csv files will still be saved (they have a Mapillary link per photo). "
                              "Send a screenshot to Claude.")
            if not os.path.exists(path) and p["thumb_url"]:
                try:
                    content = http_request(p["thumb_url"], timeout=60)
                    with open(path, "wb") as f:
                        f.write(content)
                except WebError as e:
                    print(f"  could not download {p['image_id']}: {e}")
                    path = ""
            if path and not os.path.exists(path):
                path = ""
            if done % 20 == 0 or done == total:
                print(f"  downloaded {done}/{total} photos")
            photo_rows.append({
                "segment_id": seg["segment_id"],
                "image_id": p["image_id"],
                "lat": p["lat"],
                "lon": p["lon"],
                "captured_date": datetime.fromtimestamp(p["captured_at"] / 1000, timezone.utc).strftime("%Y-%m-%d") if p["captured_at"] else "",
                "is_recent": p["is_recent"],
                "compass_angle": p["compass_angle"],
                "is_pano": p["is_pano"],
                "distance_to_road_m": p["distance_to_road_m"],
                "file": path,
                "mapillary_link": f"https://www.mapillary.com/app/?pKey={p['image_id']}",
            })
        row = {k: seg[k] for k in ("segment_id", "way_id", "road_name", "highway",
                                   "maxspeed", "lanes", "oneway", "length_m",
                                   "mid_lat", "mid_lon")}
        row["n_photos"] = len(seg["photos"])
        seg_rows.append(row)
        features.append({
            "type": "Feature",
            "properties": row,
            "geometry": {"type": "LineString",
                         "coordinates": [[lon, lat] for lat, lon in seg["points"]]},
        })

    write_csv(os.path.join(out_dir, "segments.csv"), seg_rows)
    write_csv(os.path.join(out_dir, "photos.csv"), photo_rows)
    with open(os.path.join(out_dir, "segments.geojson"), "w", encoding="utf-8") as f:
        json.dump({"type": "FeatureCollection", "features": features}, f)


def write_csv(path, rows):
    if not rows:
        return
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


# ------------------------------------------------------------------

def main():
    token = os.environ.get("MAPILLARY_TOKEN") or getpass.getpass(
        "Paste your Mapillary access token (it will not show while you paste), then press Enter: ").strip()
    token = token.strip().strip('"').strip("'").strip()
    if not token:
        sys.exit("No token given.")
    if not token.startswith("MLY|") or token.count("|") != 2:
        print("Warning: the token does not look like MLY|numbers|letters. "
              f"It starts with: {token[:6]!r} and has {len(token)} characters.")
    re.compile(ROAD_NAME_PATTERN)  # fails early if the pattern is broken

    roads = get_roads(AREA, ROAD_NAME_PATTERN)
    if not roads:
        sys.exit("No roads found. Check AREA and ROAD_NAME_PATTERN.")
    segments = make_segments(roads, SEGMENT_LENGTH_M)
    photos = get_photo_list(AREA, token, OLDEST_PHOTO_DATE)
    print("Matching photos to road pieces...")
    match_photos(segments, photos, MAX_PHOTO_DISTANCE_M, PHOTOS_PER_SEGMENT)
    print("Downloading photos...")
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    # optional second token (a user token) used only for the picture links
    user_token = os.environ.get("MAPILLARY_USER_TOKEN", "").strip().strip('"').strip("'").strip()
    if not user_token and os.path.exists("user_token.txt"):
        with open("user_token.txt", encoding="utf-8") as f:
            user_token = f.read().strip()
        print("Using the user token saved in user_token.txt for the picture links.")
    elif user_token:
        print("Using MAPILLARY_USER_TOKEN for the picture links.")
    download_and_save(segments, OUTPUT_DIR, user_token or token)
    print(f"\nDone. Everything is in the folder '{OUTPUT_DIR}':")
    print("  segments.csv      one row per 100 m road piece")
    print("  photos.csv        one row per photo, with a Mapillary link")
    print("  segments.geojson  road pieces for the map")
    print("  photos/           the photos themselves")


if __name__ == "__main__":
    main()
