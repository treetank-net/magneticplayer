"""Add the archive.org .torrent (keeps its web seeds) to Deluge through the agent's backend; download only <FILM_A>.mp4."""
import base64, json, os, sys, time
sys.path.insert(0, os.path.expanduser("~/.local/share/magneticplayer"))
import mp_torrents
cfg = json.load(open(os.path.expanduser("~/.config/magneticplayer/config.json")))
b = mp_torrents.DelugeBackend(cfg)
data = base64.b64encode(open("/tmp/notld.torrent", "rb").read()).decode()
opts = {"sequential_download": True, "prioritize_first_last_pieces": True,
        "download_location": "<FILMS_DIR>"}
tid = b.call("core.add_torrent_file", "<FILM_A_TORRENT>.torrent", data, opts)
print("added", tid)
time.sleep(2)
files = b.call("core.get_torrent_status", tid, ["files"])["files"]
pr = [1 if f["path"].endswith("/<FILM_A>.mp4") else 0 for f in files]
print("keep", [f["path"] for f, p in zip(files, pr) if p])
b.call("core.set_torrent_options", [tid], {"file_priorities": pr})
