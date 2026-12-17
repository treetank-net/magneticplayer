"""Run with ssh HOST python3 - [TASK_ID] < status.py. Read-only, no external dependencies."""
import argparse
import json
from pathlib import Path
import re
import urllib.request


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", nargs="?")
    args = parser.parse_args()
    if args.task and not re.fullmatch(r"[a-f0-9]{8}", args.task):
        parser.error("expected an eight-digit hexadecimal task ID")
    token = (Path.home() / ".config/magneticplayer/cli-token").read_text().strip()
    client = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())

    def get(path):
        req = urllib.request.Request("http://127.0.0.1:8765/api/" + path,
                                     headers={"Authorization": "Bearer " + token})
        with client.open(req, timeout=15) as response:
            return json.load(response)

    if args.task:
        tasks = [get("tasks/" + args.task)]
    else:
        info = get("info")
        print(json.dumps({"agent": info.get("version"), "app": get("app/version").get("version_name"),
                          "verify": "verify" in info.get("features", {}).get("jobs", [])}))
        tasks = [t for t in get("tasks?brief=1") if t["state"] in ("running", "queued")]
    for task in tasks:
        fields = ("id", "kind", "state", "phase", "pct", "paused", "held", "errors", "items_done", "item_count")
        print(json.dumps({key: task.get(key) for key in fields}))
        for index, item in enumerate(task.get("items", [])):
            if item["state"] in ("running", "error"):
                print(json.dumps({"index": index, "state": item["state"], "job": item.get("job"),
                                  "error": item.get("error")}, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError) as exc:
        raise SystemExit(f"Status unavailable ({type(exc).__name__}). Check service, CLI token and API version.")
