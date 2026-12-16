"""Test only: search subtitles for a torrent's video through the agent API (osarchive must be among the results)."""
import json, os, sys, urllib.request

T = open(os.path.expanduser("~/.config/magneticplayer/cli-token")).read().strip()
B = "http://localhost:8765"


def call(path, body=None):
    req = urllib.request.Request(B + path, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Authorization": "Bearer " + T, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.loads(r.read())


want = sys.argv[1].lower()
ts = call("/api/torrents")
ts = ts.get("torrents", ts) if isinstance(ts, dict) else ts
t = next(x for x in ts if want in x["name"].lower())
files = call(f"/api/torrents/{t['id']}/files")
fl = files.get("files", files) if isinstance(files, dict) else files
f = max(fl, key=lambda x: x["size"])
res = call("/api/subs/search", {"torrent_id": t["id"], "file_index": f["index"], "languages": "pl,en"})
print("providers:", res.get("providers"))
by = {}
for r in res["results"]:
    by.setdefault((r["provider"], r["lang"]), 0)
    by[(r["provider"], r["lang"])] += 1
print(by)
print([ (r["provider"], r["lang"], r["release"], r.get("title_match")) for r in res["results"] if r["provider"] == "osarchive"][:6])
