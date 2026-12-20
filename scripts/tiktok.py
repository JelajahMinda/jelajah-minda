"""TikTok API helper for Jelajah Minda.

Usage:
  python scripts/tiktok.py exchange <code>   -> writes tokens.json (from login code)
  python scripts/tiktok.py sync              -> refreshes tokens.json, writes data/tiktok.json
Needs env TIKTOK_CLIENT_SECRET. tokens.json is never committed (only its encrypted copy).
"""
import json, os, sys, time, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone

CLIENT_KEY = "sbawi06vtfjhv5a508"
REDIRECT_URI = "https://jelajahminda.github.io/jelajah-minda/callback.html"
API = "https://open.tiktokapis.com/v2"
SECRET = os.environ.get("TIKTOK_CLIENT_SECRET", "")


def call(method, url, data=None, token=None, form=False):
    headers = {}
    body = None
    if form:
        headers["Content-Type"] = "application/x-www-form-urlencoded"
        body = urllib.parse.urlencode(data).encode()
    elif data is not None:
        headers["Content-Type"] = "application/json"
        body = json.dumps(data).encode()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        sys.exit(f"TikTok API {e.code}: {e.read().decode()[:500]}")


def token_request(params):
    if not SECRET:
        sys.exit("TIKTOK_CLIENT_SECRET is not set")
    res = call("POST", f"{API}/oauth/token/",
               {"client_key": CLIENT_KEY, "client_secret": SECRET, **params}, form=True)
    if "access_token" not in res:
        sys.exit(f"Token error: {res.get('error')} {res.get('error_description')}")
    res["obtained_at"] = int(time.time())
    with open("tokens.json", "w") as f:
        json.dump(res, f)
    print(f"Token OK. Scopes: {res.get('scope')}. Refresh token valid {res.get('refresh_expires_in', 0)//86400} days.")
    return res


def exchange(code):
    token_request({"code": code, "grant_type": "authorization_code", "redirect_uri": REDIRECT_URI})


def sync():
    old = json.load(open("tokens.json"))
    tok = token_request({"grant_type": "refresh_token", "refresh_token": old["refresh_token"]})["access_token"]
    fields = "open_id,display_name,avatar_url,username,follower_count,following_count,likes_count,video_count"
    user = call("GET", f"{API}/user/info/?fields={fields}", token=tok)["data"]["user"]
    vfields = ("id,title,video_description,create_time,cover_image_url,share_url,duration,"
               "view_count,like_count,comment_count,share_count")
    videos, cursor = [], None
    for _ in range(50):
        body = {"max_count": 20}
        if cursor:
            body["cursor"] = cursor
        d = call("POST", f"{API}/video/list/?fields={vfields}", body, token=tok)["data"]
        videos += d.get("videos", [])
        if not d.get("has_more"):
            break
        cursor = d.get("cursor")
    os.makedirs("data", exist_ok=True)
    out = {"fetched_at": datetime.now(timezone.utc).isoformat(), "user": user, "videos": videos}
    with open("data/tiktok.json", "w") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print(f"Fetched {len(videos)} videos for @{user.get('username') or user.get('display_name')}.")
    record_history(user, videos)


def record_history(user, videos):
    """Keep one row per Malaysia-time day in data/history.json (the latest fetch of the day wins)."""
    path = "data/history.json"
    try:
        rows = json.load(open(path))
    except (FileNotFoundError, ValueError):
        rows = []
    day = datetime.now(timezone(timedelta(hours=8))).date().isoformat()
    row = {"date": day, "followers": user.get("follower_count", 0), "likes": user.get("likes_count", 0),
           "videos": user.get("video_count", 0), "views": sum(v.get("view_count", 0) for v in videos)}
    rows = [r for r in rows if r.get("date") != day] + [row]
    rows.sort(key=lambda r: r["date"])
    with open(path, "w") as f:
        json.dump(rows, f, indent=1)
    print(f"History: {day} followers={row['followers']}")


if __name__ == "__main__":
    if sys.argv[1:2] == ["exchange"]:
        exchange(sys.argv[2])
    elif sys.argv[1:2] == ["sync"]:
        sync()
    else:
        sys.exit(__doc__)
