"""On jmpc: subs list + search + download (async job) for one torrent file. The token is read here, never printed."""
import json
import os
import sys
import time
import urllib.request

T = open(os.path.expanduser("~/.config/magneticplayer/cli-token")).read().strip()
BASE = "http://localhost:8765"
REF = {"torrent_id": sys.argv[1], "file_index": int(sys.argv[2])}
LANG = sys.argv[3]
PICK = sys.argv[4] if len(sys.argv) > 4 else None


def call(method, path, body=None):
    req = urllib.request.Request(BASE + path, method=method, data=json.dumps(body).encode() if body else None,
                                 headers={"Authorization": "Bearer " + T, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return r.status, json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:300]


def wait(job):
    for _ in range(300):
        st, j = call("GET", f"/api/subs/job?id={job}")
        if j.get("done"):
            return j
        time.sleep(1)
    return j


q = f"torrent_id={REF['torrent_id']}&file_index={REF['file_index']}"
print("list:", call("GET", "/api/subs/list?" + q))
if PICK == "list":
    sys.exit()
st, r = call("POST", "/api/subs/search", dict(REF, languages=LANG, **{"async": True}))
j = wait(r["job"])
res = (j.get("result") or {}).get("results") or []
print("search error:", j.get("error"), "results:", len(res))
for i, x in enumerate(res[:8]):
    print(i, {k: x.get(k) for k in ("provider", "lang", "hash_match", "title_match", "machine", "score", "downloads")})
if PICK is None:
    sys.exit()
x = res[int(PICK)]
st, r = call("POST", "/api/subs/download", dict(REF, id=x["id"], provider=x["provider"], languages=LANG,
                                                 fit="wait", **{"async": True}))
print("download start:", st, r)
j = wait(r["job"])
print("download:", {k: j.get(k) for k in ("phase", "done", "error", "result")})
print("list:", call("GET", "/api/subs/list?" + q))
