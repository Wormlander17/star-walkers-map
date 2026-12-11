"""
Gets a Mapillary USER token (standard library only).

Steps (the script tells you the same thing when it runs):
 1. On the Mapillary developers page click View under "Authorization URL",
    copy that link and open it in your browser (signed in to Mapillary).
 2. Click Allow / Authorize.
 3. You land on a mapillary.com page. Copy the WHOLE address from the
    address bar. It contains  code=...
 4. Paste it here when asked.

Before running, set the app secret (the "Client secret" View button):
    set "MAPILLARY_CLIENT_SECRET=...paste here..."
"""
import os
import sys
import json
import urllib.request
import urllib.error
import urllib.parse

CLIENT_ID = 29043934638590142   # your app id from the developers page

client_token = os.environ.get("MAPILLARY_TOKEN", "").strip().strip('"').strip("'").strip()
secret = os.environ.get("MAPILLARY_CLIENT_SECRET", "").strip().strip('"').strip("'").strip()
if client_token.count("|") == 2:
    secret = secret or client_token.split("|")[2]
if not secret and not client_token:
    sys.exit("Set the token first:  set \"MAPILLARY_TOKEN=MLY|...\"")
if not client_token or client_token.count("|") != 2:
    client_token = f"MLY|{CLIENT_ID}|{secret}"

print("Paste the whole address from the browser address bar (or just the code), then press Enter.")
text = input("> ").strip().strip('"').strip("'")
code = text
if "code=" in text:
    query = urllib.parse.urlparse(text).query or text.split("?", 1)[-1]
    code = urllib.parse.parse_qs(query).get("code", [""])[0]
    if not code:
        code = text.split("code=", 1)[1].split("&", 1)[0].split("#", 1)[0]
code = code.strip()
if not code:
    sys.exit("Could not find a code in what you pasted.")
print(f"Got a code of {len(code)} characters. Asking Mapillary for the user token...")

payload = {"grant_type": "authorization_code", "code": code, "client_id": CLIENT_ID}
attempts = [
    ("full client token in header, JSON body", "OAuth " + client_token, "json"),
    ("bare secret in header, JSON body", "OAuth " + secret, "json"),
    ("full client token in header, form body", "OAuth " + client_token, "form"),
    ("access_token in link, JSON body", None, "json"),
]
answer = None
for label, auth, kind in attempts:
    url = "https://graph.mapillary.com/token"
    headers = {"User-Agent": "Mozilla/5.0"}
    if auth:
        headers["Authorization"] = auth
    else:
        url += "?access_token=" + urllib.parse.quote(client_token, safe="|")
    if kind == "json":
        data = json.dumps(payload).encode()
        headers["Content-Type"] = "application/json"
    else:
        data = urllib.parse.urlencode(payload).encode()
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    print("Trying:", label)
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=data, method="POST", headers=headers), timeout=60) as r:
            answer = json.loads(r.read().decode("utf-8", "replace"))
        print("  worked")
        break
    except urllib.error.HTTPError as e:
        print(f"  HTTP {e.code}: {e.read().decode('utf-8', 'replace')[:160]}")
    except Exception as e:
        print("  failed:", e)
if answer is None:
    sys.exit("\nNone of the styles worked. If the messages say the code is used or expired, "
             "open the connect link again for a fresh code. Otherwise screenshot this for Claude.")

user_token = answer.get("access_token")
if not user_token:
    sys.exit("No access_token in the answer: " + json.dumps(answer)[:400])
try:
    print("Success. The token lasts about", round(int(answer.get("expires_in")) / 86400), "days.")
except (TypeError, ValueError):
    print("Success. The token lasts about", answer.get("expires_in", "?"), "seconds.")

# quick check on a known photo
test_id = "953825812203259"
url = f"https://graph.mapillary.com/{test_id}?fields=id,thumb_1024_url&access_token=" + urllib.parse.quote(user_token, safe="|")
try:
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=60) as r:
        res = json.loads(r.read().decode("utf-8", "replace"))
    print("Photo check: WORKS" if res.get("thumb_1024_url") else "Photo check: answered but no picture link: " + str(res)[:200])
except urllib.error.HTTPError as e:
    print("Photo check: FAILED", e.code, e.read().decode("utf-8", "replace")[:200])

with open("user_token.txt", "w") as f:
    f.write(user_token)
print("\nCopy this whole line and run it in this cmd window, then run get_photos.py again:\n")
print(f'set "MAPILLARY_USER_TOKEN={user_token}"')
