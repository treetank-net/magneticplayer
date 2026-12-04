#!/usr/bin/env python3
"""Which links the streaming services' Android apps take: a monthly check for "Watch on" (docs/plan-streaming.md).

For every app in apps.json: download its newest release from APKPure, or APKMirror when that fails (the maker's
original: signer pinned, a repackaged file fails), read
the link filters (VIEW intent filters) from its manifest, check that the link shapes the phone hands it (`expect`)
still match, and compare everything with the last snapshot (snapshot.json). Exit 1 when something changed or an
expected link no longer matches, so the scheduled CI job fails and mails. It never changes the app's code: a filter
only says an app accepts a link, not that it shows the title (Prime Video's app accepted the web page's id and then
showed an error), so a new rewrite still needs a test in the app.

  tools/applinks/applinks.py [--only PKG,...] [--apk PKG=FILE ...] [--write] [--work DIR]

--apk uses a local APK/bundle instead of downloading; --write saves the new snapshot. The Android SDK tools run from
the CI's image (docker), or from $ANDROID_BUILD_TOOLS when set. Downloaded files are data only: never installed or run.
"""
import argparse, json, os, re, shutil, subprocess, sys, tempfile, time, urllib.request, http.cookiejar, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
APKMIRROR = "https://www.apkmirror.com"
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36"
IMAGE = "ghcr.io/cirruslabs/android-sdk:36"
PAUSE = float(os.environ.get("APPLINKS_PAUSE", "10"))    # seconds between apps (APKMirror answers 403 to bursts)
ANDROID = "http://schemas.android.com/apk/res/android:"


def log(*a):
    print(*a, file=sys.stderr, flush=True)


class Unavailable(Exception):
    """No usable file for the app this time (no source, or only another device's build)."""


# ---- APKMirror
class Mirror:
    def __init__(self):
        self.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def get(self, path, ref=None, tries=3):
        url = path if path.startswith("http") else APKMIRROR + path
        for i in range(tries):
            time.sleep(2 + 10 * i)
            try:
                r = urllib.request.Request(url, headers={"User-Agent": UA, **({"Referer": ref} if ref else {})})
                with self.op.open(r, timeout=120) as f:
                    return f.read()
            except urllib.error.HTTPError as e:
                if e.code not in (403, 429, 503) or i == tries - 1:
                    raise
                log(f"  {e.code}, waiting")
                time.sleep(60)

    def latest(self, app):
        """(version page, download page) of the newest non-beta release; prefers a plain APK over a bundle."""
        page = self.get(app).decode("utf-8", "replace")
        rels = [h for h in dict.fromkeys(re.findall(r'href="(' + re.escape(app) + r'[^"]+-release/)"', page))
                if not re.search(r"beta|alpha", h)]
        if not rels:
            raise RuntimeError("no release on " + app)
        rel = rels[0]
        page = self.get(rel).decode("utf-8", "replace")
        cands = []
        for row in re.findall(r'<div class="table-row headerFont">(.*?)</div>\s*</div>', page, re.S):
            h = re.search(r'href="(' + re.escape(rel) + r'[^"]*-download/)"', row)
            if h:
                cands.append((0 if "BUNDLE" not in row else 1, h.group(1)))
        if not cands:
            cands = [(0, h) for h in re.findall(r'href="(' + re.escape(rel) + r'[^"]*-download/)"', page)]
        if not cands:
            raise RuntimeError("no variant on " + rel)
        return rel, sorted(cands)[0][1]

    def download(self, var, out):
        page = self.get(var).decode("utf-8", "replace")
        d = re.search(r'href="([^"]+/download/\?key=[^"]+)"', page)
        if not d:
            raise RuntimeError("no download page on " + var)
        page = self.get(d.group(1).replace("&amp;", "&"), APKMIRROR + var).decode("utf-8", "replace")
        f = re.search(r'href="(/wp-content/themes/APKMirror/download\.php\?[^"]+)"', page)
        if not f:
            raise RuntimeError("no file link on " + var)
        data = self.get(f.group(1).replace("&amp;", "&"), APKMIRROR + var)
        if data[:2] != b"PK":
            raise RuntimeError("not a zip from " + var)
        with open(out, "wb") as fh:
            fh.write(data)


class ApkPure:
    """APKPure's direct download by package name (the one apkeep uses); answers servers' IPs, unlike APKMirror."""
    URL = "https://d.apkpure.com/b/XAPK/{}?version=latest"

    def get(self, pkg, rng=None):
        r = urllib.request.Request(self.URL.format(pkg), headers={"User-Agent": UA, **({"Range": rng} if rng else {})})
        return urllib.request.urlopen(r, timeout=300)

    def latest(self, pkg):
        """An id of the newest release (the file's URL names package, version code and hash) without downloading it."""
        with self.get(pkg, "bytes=0-3") as f:
            if f.read(2) != b"PK":
                raise RuntimeError("APKPure: not a zip for " + pkg)
            return "apkpure:" + f.geturl().split("?")[0].rsplit("/", 1)[-1]

    def download(self, pkg, out):
        with self.get(pkg) as f, open(out, "wb") as fh:
            shutil.copyfileobj(f, fh)
        with open(out, "rb") as fh:
            if fh.read(2) != b"PK":
                raise RuntimeError("APKPure: not a zip for " + pkg)


# ---- SDK tools
class Sdk:
    def __init__(self, work):
        self.work = work
        self.bt = os.environ.get("ANDROID_BUILD_TOOLS")

    def run(self, tool, *args):
        """Runs an SDK tool on files inside the work dir."""
        if self.bt:
            cmd = [os.path.join(self.bt, tool), *args]
        else:
            cmd = ["docker", "run", "--rm", "--cpus=1", "--network=none", "-v", f"{self.work}:{self.work}:ro", IMAGE,
                   "bash", "-c", 'exec "$(ls -d /opt/android-sdk-linux/build-tools/* | tail -1)/$0" "$@"', tool, *args]
        return subprocess.run(cmd, capture_output=True, text=True, timeout=600).stdout


def base_apk(path, work, pkg=""):
    """The base APK of an APK or a bundle (.apkm: base.apk + splits; .xapk: <package>.apk + config.*.apk)."""
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        if "AndroidManifest.xml" in names:
            return path
        base = next((n for n in ("base.apk", pkg + ".apk") if n in names), None) or next(
            (n for n in names if n.endswith(".apk") and "split" not in n and not n.startswith("config.")), None)
        if not base:
            raise RuntimeError("no base.apk in " + path)
        out = os.path.join(work, os.path.basename(path) + ".base.apk")
        with z.open(base) as src, open(out, "wb") as dst:
            shutil.copyfileobj(src, dst)
        return out


def signers(sdk, apk):
    """SHA-256 of every signing certificate (an app may have one per SDK range, e.g. after a key rotation)."""
    out = sdk.run("apksigner", "verify", "--print-certs", apk)
    return sorted(set(re.findall(r"^Signer[^:\n]*certificate SHA-256 digest: ([0-9a-f]{64})", out, re.M)))


def strings(sdk, apk):
    """Resource id → string value (for manifest attributes like @string/deeplink_host)."""
    res, cur = {}, None
    for line in sdk.run("aapt2", "dump", "resources", apk).splitlines():
        m = re.match(r"\s+resource (0x[0-9a-f]+) string/", line)
        if m:
            cur = m.group(1)
            continue
        m = re.match(r'\s+\([^)]*\) "(.*)"$', line)
        if cur and m:
            res.setdefault(cur, m.group(1))
            cur = None
    return res


def manifest(sdk, apk):
    """(package, version, version code, link filters) from the manifest: one filter per <intent-filter> with action VIEW and data."""
    tree = sdk.run("aapt2", "dump", "xmltree", "--file", "AndroidManifest.xml", apk)
    res = None

    def val(line):
        nonlocal res
        m = re.search(r'="([^"]*)"', line)
        if m:
            return m.group(1)
        m = re.search(r"=@(0x[0-9a-f]+)", line)
        if m:
            if res is None:
                res = strings(sdk, apk)
            return res.get(m.group(1), "@" + m.group(1))
        return line.split("=", 1)[-1].strip()

    pkg = ver = code = None
    tv, feat = False, None
    stack, act, filt, out = [], None, None, []
    for line in tree.splitlines():
        m = re.match(r"(\s*)E: (\S+)", line)
        if m:
            ind, el = len(m.group(1)), m.group(2)
            while stack and stack[-1][0] >= ind:
                if stack.pop()[1] == "intent-filter" and filt:
                    if "android.intent.action.VIEW" in filt["actions"] and filt["data"]:
                        out.append(filt)
                    filt = None
            stack.append((ind, el))
            if el == "intent-filter":
                filt = {"activity": act, "actions": set(), "auto": False, "data": []}
            elif el == "data" and filt is not None:
                filt["data"].append({})
            continue
        m = re.match(r"\s*A: (?:" + re.escape(ANDROID) + r")?(\w+)", line)
        if not m or not stack:
            continue
        name, el = m.group(1), stack[-1][1]
        if el == "manifest" and name == "package":
            pkg = val(line)
        elif el == "manifest" and name == "versionName":
            ver = val(line)
        elif el == "manifest" and name == "versionCode":
            hx, dec = re.search(r"\)=\(type 0x10\)0x([0-9a-f]+)", line), re.search(r'\)="?(\d+)', line)
            code = int(hx.group(1), 16) if hx else int(dec.group(1)) if dec else None
        elif el == "uses-feature" and name == "name":
            feat = val(line)
        elif el == "uses-feature" and name == "required" and feat == "android.software.leanback":
            tv = "0xffffffff" in line or "true" in line
        elif el in ("activity", "activity-alias") and name == "name":
            act = val(line)
        elif filt is not None:
            if el == "action" and name == "name":
                filt["actions"].add(val(line))
            elif el == "intent-filter" and name == "autoVerify":
                filt["auto"] = "0xffffffff" in line or "true" in line
            elif el == "data":
                filt["data"][-1][name] = val(line)
    filters = []
    for f in out:
        d = f["data"]
        schemes = sorted({x["scheme"] for x in d if "scheme" in x})
        if not any(s in ("http", "https") for s in schemes):
            continue
        filters.append({"activity": (f["activity"] or "").rsplit(".", 1)[-1], "verified": f["auto"], "schemes": schemes,
                        "hosts": sorted({x["host"] for x in d if "host" in x}),
                        "paths": sorted({(k, x[k]) for x in d for k in x if k.startswith("path")})})
    filters.sort(key=lambda f: (f["hosts"], f["paths"], f["activity"]))
    for f in filters:
        f["paths"] = [list(p) for p in f["paths"]]
    if tv:      # a build for Android TV under the same package (APKPure has only that one of SkyShowtime and Max)
        raise Unavailable(f"the file is the Android TV build ({ver})")
    return pkg, ver, code, filters


# ---- Android's matching (IntentFilter + PatternMatcher), enough for http(s) links
def glob_match(pattern, s):
    """PatternMatcher.PATTERN_SIMPLE_GLOB: '.' any char, '*' repeats the previous one, '\\' escapes."""
    rx, i = "", 0
    while i < len(pattern):
        c = pattern[i]
        if c == "\\" and i + 1 < len(pattern):
            rx += re.escape(pattern[i + 1]); i += 2; continue
        rx += "." if c == "." else ("*" if c == "*" else re.escape(c))
        i += 1
    return re.fullmatch(rx, s) is not None


def path_ok(kind, pat, path):
    if kind == "path":
        return path == pat
    if kind == "pathPrefix":
        return path.startswith(pat)
    if kind == "pathSuffix":
        return path.endswith(pat)
    if kind == "pathPattern":
        return glob_match(pat, path)
    if kind == "pathAdvancedPattern":
        return re.fullmatch(pat, path) is not None
    return False


def takes(filters, link):
    """The filters (activity names) that take this link."""
    m = re.match(r"^(\w+)://([^/:?#]+)(?::\d+)?([^?#]*)", link)
    if not m:
        return []
    scheme, host, path = m.group(1), m.group(2).lower(), m.group(3) or "/"
    hit = []
    for f in filters:
        if scheme not in f["schemes"]:
            continue
        if f["hosts"] and not any(h == host or (h.startswith("*.") and (host.endswith(h[1:]) or host == h[2:]))
                                  for h in f["hosts"]):
            continue
        if f["paths"] and not any(path_ok(k, p, path) for k, p in f["paths"]):
            continue
        hit.append(f["activity"])
    return hit


# ---- the run
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--apk", action="append", default=[])
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--work")
    a = ap.parse_args()
    apps = json.load(open(os.path.join(HERE, "apps.json")))["apps"]
    snap_path = os.path.join(HERE, "snapshot.json")
    old = json.load(open(snap_path)) if os.path.exists(snap_path) else {}
    only = {x for x in a.only.split(",") if x}
    local = dict(x.split("=", 1) for x in a.apk)
    work = a.work or tempfile.mkdtemp(prefix="applinks-")
    os.makedirs(work, exist_ok=True)
    work = os.path.abspath(work)
    sdk, mirror, pure = Sdk(work), Mirror(), ApkPure()
    new, problems, changes, missing = dict(old), [], [], []
    first = True
    for app in apps:
        pkg = app["package"]
        if only and pkg not in only:
            continue
        try:
            if pkg in local:
                path = os.path.abspath(local[pkg])
                if not path.startswith(work):
                    shutil.copy(path, os.path.join(work, os.path.basename(path)))
                    path = os.path.join(work, os.path.basename(path))
                rel = "local"
            else:
                if not first:
                    time.sleep(PAUSE)
                first = False
                # APKPure first (by package name), APKMirror when it fails and the app has a page there
                try:
                    rel, var, src = pure.latest(pkg), pkg, pure
                except Exception as e:
                    if not app.get("apkmirror"):
                        raise
                    log(f"{pkg}: APKPure failed ({e}), trying APKMirror")
                    (rel, var), src = mirror.latest(app["apkmirror"]), mirror
                prev = old.get(pkg) or {}
                if prev.get("release") == rel and not a.write:
                    log(f"{pkg}: {rel.rstrip('/').rsplit('/', 1)[-1]} unchanged since the snapshot")
                    rec = prev
                    rel = None
                if rel:
                    path = os.path.join(work, pkg + ".bin")
                    src.download(var, path)
            if rel:
                apk = base_apk(path, work, pkg)
                certs = signers(sdk, apk)
                got_pkg, ver, code, filters = manifest(sdk, apk)
                if got_pkg != pkg:
                    raise RuntimeError(f"the file is {got_pkg}, not {pkg}")
                if not certs:
                    raise RuntimeError("no valid signature")
                if app.get("signer") and app["signer"] not in certs:
                    raise RuntimeError(f"signed by {certs}, expected {app['signer']}: not the maker's APK")
                rec = {"service": app["service"], "version": ver, "code": code, "release": rel, "signers": certs,
                       "filters": filters}
                prev = old.get(pkg) or {}
                if code and prev.get("code") and code < prev["code"]:
                    # a mirror may serve an older or another device's build (APKPure gave SkyShowtime 6.11 for 7.11)
                    log(f"{pkg}: the source has an older build ({ver}, {code} < {prev['code']}), the snapshot kept")
                    rec = prev
            new[pkg] = rec
            was = (old.get(pkg) or {}).get("filters")
            if was is not None and was != rec["filters"]:
                changes.append(pkg)
                log(f"{pkg}: link filters changed ({(old[pkg] or {}).get('version')} → {rec['version']})")
                for f in rec["filters"]:
                    if f not in was:
                        log("   +", json.dumps(f))
                for f in was:
                    if f not in rec["filters"]:
                        log("   -", json.dumps(f))
            for link in app.get("expect", []):
                if not takes(rec["filters"], link):
                    problems.append(f"{pkg}: no longer takes {link}")
            for link in app.get("not", []):
                if takes(rec["filters"], link):
                    problems.append(f"{pkg}: now takes {link} (a rewrite may be unnecessary)")
            log(f"{pkg} {rec.get('version')}: {len(rec['filters'])} link filters")
        except (urllib.error.URLError, Unavailable) as e:     # no source this time: reported, fails the job only when most apps miss
            missing.append(f"{pkg}: {e}")
            log(f"{pkg}: {e}")
        except Exception as e:      # one app's failure doesn't stop the others
            problems.append(f"{pkg}: {e}")
            log(f"{pkg}: {e}")
    if a.write:
        with open(snap_path, "w") as fh:
            json.dump(new, fh, indent=1, sort_keys=True)
            fh.write("\n")
    else:
        with open(os.path.join(work, "snapshot.json"), "w") as fh:
            json.dump(new, fh, indent=1, sort_keys=True)
    for p in problems:
        print("PROBLEM", p)
    for c in changes:
        print("CHANGED", c)
    for m in missing:
        print("UNAVAILABLE", m)
    tried = sum(1 for x in apps if not only or x["package"] in only)
    return 1 if problems or changes or len(missing) * 2 > tried else 0


if __name__ == "__main__":
    sys.exit(main())
