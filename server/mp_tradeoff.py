"""Archive encoding by time, quality and space (agent 1.39+, docs/plan-archive-tradeoff.md).

Every encoder the agent's ffmpeg has, with each of its speed settings, is a *point*. For a point the model knows how
big a file gets at a given quality (VMAF) and how long the encode takes, so a client can lock one of time, quality and
space, move another, and read the third (with the encoder and settings that reach it).

- **Prior:** the SVT-AV1 4.3 research (presets × CRF on 1080p clips, two cores) gives each SVT-AV1 preset's size at
  equal VMAF and its processor time relative to preset 8; NVENC HEVC on a GTX 970 from the same research; x265, x264
  and the other cards are rough guesses. Absolute numbers (bytes per pixel·second, processor seconds per pixel·second)
  are typical for films and only a first guess.
- **Profile:** the server measures a few points on short pieces of the owner's own films (bytes, VMAF or PSNR,
  processor and wall seconds) and scales the prior to them: per encoder family a VMAF-vs-CRF line, a size scale and a
  speed scale. Families not measured borrow SVT-AV1's size scale (the content's difficulty) and, on the processor,
  its speed scale. The running encode is paused (SIGSTOP, as "busy" does) for the length of each point.
- **Clock cap:** processors capped at a lower clock for quiet (cpufreq `scaling_max_freq`) are common; the profile
  records the cap, and a changed cap rescales processor times by the ratio at once and measures again.
"""
import glob
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time

import mp_idle
import mp_media
from mp_i18n import T

# ---- prior

# family: ffmpeg encoder, codec, where it runs, its speed control (values slow → fast, default), quality flag,
# CRF/CQ at VMAF 93 on a typical film, VMAF lost per CRF step, CRF steps per doubling of size, size at equal VMAF vs
# SVT-AV1 preset 8 at its default speed, time unit ("cpu": processor seconds, "wall": seconds on the card)
FAMILIES = {
    "svt": dict(ff="libsvtav1", codec="av1", hw=False, label="SVT-AV1", speeds=["2", "3", "4", "5", "6", "7", "8", "9", "10"],
                default="8", qflag="crf", q93=32, vslope=0.5, qdouble=9.0, time="cpu"),
    "x265": dict(ff="libx265", codec="hevc", hw=False, label="x265", speeds=["slow", "medium", "fast"], default="fast",
                 qflag="crf", q93=23, vslope=0.8, qdouble=6.0, time="cpu"),
    "x264": dict(ff="libx264", codec="h264", hw=False, label="x264", speeds=["slow", "medium"], default="medium",
                 qflag="crf", q93=21, vslope=0.8, qdouble=6.0, time="cpu"),
    "nvenc_av1": dict(ff="av1_nvenc", codec="av1", hw=True, label="NVENC AV1", speeds=["p7", "p4"], default="p7",
                      qflag="cq", q93=32, vslope=0.6, qdouble=8.0, time="wall"),
    "nvenc_hevc": dict(ff="hevc_nvenc", codec="hevc", hw=True, label="NVENC HEVC", speeds=["p7", "p4"], default="p7",
                       qflag="cq", q93=27, vslope=0.7, qdouble=6.0, time="wall"),
    "nvenc_h264": dict(ff="h264_nvenc", codec="h264", hw=True, label="NVENC H.264", speeds=["p7"], default="p7",
                       qflag="cq", q93=24, vslope=0.7, qdouble=6.0, time="wall"),
}
# point id "family:speed" → (size vs SVT-AV1 p8 at equal VMAF, time vs the family's default speed)
POINTS = {
    "svt:2": (0.41, 17.7), "svt:3": (0.48, 9.1), "svt:4": (0.55, 3.86), "svt:5": (0.62, 3.02), "svt:6": (0.69, 2.22),
    "svt:7": (0.92, 1.35), "svt:8": (1.0, 1.0), "svt:9": (1.29, 0.61), "svt:10": (1.38, 0.40),
    "x265:slow": (1.12, 3.5), "x265:medium": (1.25, 1.5), "x265:fast": (1.38, 1.0),
    "x264:slow": (1.75, 1.6), "x264:medium": (1.95, 1.0),
    "nvenc_av1:p7": (0.95, 1.0), "nvenc_av1:p4": (1.05, 0.6),
    "nvenc_hevc:p7": (1.18, 1.0), "nvenc_hevc:p4": (1.27, 0.6),
    "nvenc_h264:p7": (2.25, 1.0),
}
B93 = 0.16          # bytes per pixel·second, SVT-AV1 p8 at VMAF 93, a typical 1080p film (~1.2 GB per hour)
CPU_PXS = 6.0e-7    # processor seconds per pixel·second, SVT-AV1 p8 (research: 0.95-1.43 s per second of 1080p)
WALL_PXS = {"nvenc_hevc": 1.3e-7, "nvenc_h264": 1.0e-7, "nvenc_av1": 1.3e-7}  # GTX 970: 16.5 s per minute of 1080p
THREAD_USE = 0.8    # how well an encode uses the processors it may run on
VMAF_RANGE = (80, 98)
DEFAULT = {"point": "svt:6", "vmaf": 93}  # the archive minimum (owner, 2026-12-16)
RESEARCH = T("SVT-AV1 research (4 clips, 1080p)", "badania SVT-AV1 (4 klipy, 1080p)")

# ---- what to measure: (point, CRF/CQ); a family is measured only when ffmpeg has its encoder
PLAN = [("svt:8", 30), ("svt:8", 40), ("svt:6", 35), ("nvenc_hevc:p7", 30), ("nvenc_hevc:p7", 38), ("x265:medium", 24)]
SAMPLES, SAMPLE_S = 4, 10


def family(pid):
    return FAMILIES[pid.split(":")[0]]


def speed_of(pid):
    return pid.split(":", 1)[1]


def available(encoders, av1_gpu=None):
    """Point ids whose encoder this ffmpeg has (`encoders`: names from `ffmpeg -encoders`); NVENC AV1 only when the
    card was found to encode it (`av1_gpu`), as ffmpeg lists it for every NVIDIA card."""
    out = []
    for pid in POINTS:
        fam = pid.split(":")[0]
        if FAMILIES[fam]["ff"] not in encoders:
            continue
        if fam == "nvenc_av1" and not av1_gpu:
            continue
        if fam.startswith("nvenc") and not any(e.startswith("h264_nvenc") for e in encoders):
            continue
        out.append(pid)
    return out


# ---- the model

def calibrate(measured):
    """Per family scales from measured points: {"fam": {"q93", "vslope", "size", "speed"}} (only what was measured).
    A record: {"point", "q", "bytes", "pxs", "vmaf" (or None), "cpu_s", "wall_s"}."""
    out = {}
    fams = {}
    for m in measured:
        fams.setdefault(m["point"].split(":")[0], []).append(m)
    for fam, ms in fams.items():
        f = FAMILIES[fam]
        cal = {}
        with_v = [m for m in ms if m.get("vmaf") is not None]
        # the lines come from one point measured at two or more CRFs (averages per CRF over the samples): VMAF per
        # CRF step, and VMAF per doubling of size (real films differ from the research clips: NVENC's size falls
        # twice as fast with quality as the prior said)
        by_point = {}
        for m in with_v:
            if m["pxs"] > 0 and m["bytes"] > 0:
                by_point.setdefault(m["point"], {}).setdefault(m["q"], []).append(m)
        line = max(by_point.values(), key=len, default={})
        if len(line) >= 2:
            avg = {q: (sum(m["vmaf"] for m in g) / len(g), sum(math.log2(m["bytes"] / m["pxs"]) for m in g) / len(g))
                   for q, g in line.items()}
            q1, q2 = min(avg), max(avg)
            (v1, b1), (v2, b2) = avg[q1], avg[q2]
            cal["vslope"] = min(max((v1 - v2) / (q2 - q1), 0.1), 2.0)
            if b1 > b2 and v1 > v2:
                cal["vdouble"] = min(max((v1 - v2) / (b1 - b2), 1.5, ), 12.0)
        if with_v:
            sl = cal.get("vslope", f["vslope"])
            cal["q93"] = sum(m["q"] - (93 - m["vmaf"]) / sl for m in with_v) / len(with_v)
        # size scale: measured bytes vs the prior at the measured quality (the point's own speed)
        ratios, per_point = [], {}
        vd = cal.get("vdouble", f["vslope"] * f["qdouble"])
        for m in ms:
            v = m["vmaf"] if m.get("vmaf") is not None else _vmaf_prior(m["point"], m["q"], cal)
            pred = B93 * POINTS[m["point"]][0] * 2 ** ((v - 93) / vd)
            if m["pxs"] > 0 and pred > 0:
                ratios.append(m["bytes"] / m["pxs"] / pred)
                per_point.setdefault(m["point"], []).append(ratios[-1])
        if ratios:
            cal["size"] = _median(ratios)  # unmeasured speeds of the family: research ratios times this
            cal["psize"] = {pid: _median(r) for pid, r in per_point.items()}  # a measured point: its own
        # speed scale: measured time per pixel·second vs the prior, per point
        sp = []
        for m in ms:
            prior = prior_time(m["point"])
            t = m.get("cpu_s") if f["time"] == "cpu" else m.get("wall_s")  # no processor time on Windows (no wait4)
            got = t / m["pxs"] if t and m["pxs"] > 0 else None
            if got:
                sp.append(got / prior)
        if sp:
            cal["speed"] = _median(sp)
        cal["points"] = sorted({m["point"] for m in ms})
        out[fam] = cal
    return out


def prior_time(pid):
    """The prior's processor seconds (or seconds on the card) per pixel·second of a point."""
    fam = pid.split(":")[0]
    if FAMILIES[fam]["time"] == "wall":
        return WALL_PXS.get(fam, 1.3e-7) * POINTS[pid][1]
    return CPU_PXS * {"svt": 1.0, "x265": 3.0, "x264": 0.8}.get(fam, 1.0) * POINTS[pid][1]


def _median(xs):
    xs = sorted(xs)
    n = len(xs)
    return xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2


def _vmaf_prior(pid, q, cal=None):
    f = family(pid)
    c = cal or {}
    return 93 - (q - c.get("q93", f["q93"])) * c.get("vslope", f["vslope"])


class Model:
    """Size and time of every available point for a selection. `cal` from calibrate(); `clock` = (MHz the profile
    was measured at, MHz now) for processor times; `threads` = processors an encode may use."""

    def __init__(self, points, cal=None, threads=4, clock=None):
        self.points, self.cal, self.threads = points, cal or {}, max(1, threads)
        self.clock = clock

    def _fam_cal(self, fam):
        c = dict(self.cal.get(fam) or {})
        svt = self.cal.get("svt") or {}
        if "size" not in c and "size" in svt:
            c["size"] = svt["size"]  # the content's difficulty is shared
        if "speed" not in c and FAMILIES[fam]["time"] == "cpu" and "speed" in svt:
            c["speed"] = svt["speed"]  # so is the processor
        return c

    def q_for(self, pid, vmaf):
        """CRF/CQ that gives `vmaf` with this point (rounded)."""
        f, c = family(pid), self._fam_cal(pid.split(":")[0])
        return int(round(c.get("q93", f["q93"]) - (vmaf - 93) / c.get("vslope", f["vslope"])))

    def vmaf_for(self, pid, q):
        f, c = family(pid), self._fam_cal(pid.split(":")[0])
        return 93 - (q - c.get("q93", f["q93"])) * c.get("vslope", f["vslope"])

    def bytes_pxs(self, pid, vmaf):
        f, c = family(pid), self._fam_cal(pid.split(":")[0])
        scale = (c.get("psize") or {}).get(pid, c.get("size", 1.0))
        return B93 * POINTS[pid][0] * scale * 2 ** ((vmaf - 93) / c.get("vdouble", f["vslope"] * f["qdouble"]))

    def work_pxs(self, pid):
        """Seconds of real time per pixel·second of video."""
        fam = pid.split(":")[0]
        f, c = FAMILIES[fam], self._fam_cal(fam)
        if f["time"] == "wall":
            return prior_time(pid) * c.get("speed", 1.0)
        cpu = prior_time(pid) * c.get("speed", 1.0)
        if self.clock and self.clock[0] and self.clock[1]:
            cpu *= self.clock[0] / self.clock[1]
        return cpu / (self.threads * THREAD_USE)

    def status(self, pid):
        fam = pid.split(":")[0]
        c = self.cal.get(fam) or {}
        if pid in (c.get("points") or []):
            return "measured"
        return "calibrated" if c else ("borrowed" if self.cal.get("svt") else "research")

    def tradeoff(self, pxs, source_bytes):
        """Every point for a selection of `pxs` pixel·seconds now taking `source_bytes`: hours of work and a curve of
        bytes over VMAF (never more than the files now take)."""
        out = []
        for pid in self.points:
            f = family(pid)
            curve = []
            for v in range(VMAF_RANGE[0], VMAF_RANGE[1] + 1):
                curve.append({"vmaf": v, "q": self.q_for(pid, v), "bytes": int(min(source_bytes, pxs * self.bytes_pxs(pid, v)))})
            out.append({"id": pid, "family": pid.split(":")[0], "codec": f["codec"], "encoder": f["ff"], "hw": f["hw"],
                        "label": f["label"], "speed": speed_of(pid), "qflag": f["qflag"],
                        "work_s": int(pxs * self.work_pxs(pid)), "status": self.status(pid), "curve": curve})
        return out


    def tradeoff_files(self, files, at=93):
        """As tradeoff(), file by file: `files` = [(pixel·seconds, bytes now, bytes of the sound that stays, the largest
        share of its size the result may have)]. A file whose result would be bigger than that stays as it is (the
        plan skips it), so the curve counts its size now; `work_s` and `files` count the files encoded at VMAF `at`."""
        out = []
        for pid in self.points:
            f = family(pid)
            curve = []
            wpx = self.work_pxs(pid)
            work = n = 0
            for v in range(VMAF_RANGE[0], VMAF_RANGE[1] + 1):
                bpx = self.bytes_pxs(pid, v)
                total = 0.0
                k = 0
                for pxs, size, audio, share in files:
                    est = pxs * bpx + audio
                    enc = est <= size * share
                    total += est if enc else size
                    k += enc
                    if v == at and enc:
                        work += pxs * wpx
                        n += 1
                curve.append({"vmaf": v, "q": self.q_for(pid, v), "bytes": int(total), "files": k})
            out.append({"id": pid, "family": pid.split(":")[0], "codec": f["codec"], "encoder": f["ff"], "hw": f["hw"],
                        "label": f["label"], "speed": speed_of(pid), "qflag": f["qflag"], "work_s": int(work),
                        "files": n, "status": self.status(pid), "curve": curve})
        return out


# ---- encoder arguments for a point (the encode itself, mp_tasks_shrink)

def args(pid, q, threads=None):
    """ffmpeg video arguments of a point at quality `q`."""
    fam, sp = pid.split(":")[0], speed_of(pid)
    if fam == "svt":
        a = ["-c:v", "libsvtav1", "-preset", sp, "-crf", str(q), *mp_media.AV1_GOP]
        if threads and (lp := mp_idle.svt_lp(threads)):
            a += ["-svtav1-params", f"lp={lp}"]
        return a
    if fam in ("x265", "x264"):
        a = ["-c:v", FAMILIES[fam]["ff"], "-preset", sp, "-crf", str(q)]
        if fam == "x265":
            a += ["-x265-params", "log-level=error" + (f":pools={threads}" if threads else "")]
        return a
    ff = FAMILIES[fam]["ff"]
    return ["-c:v", ff, "-preset", sp, "-tune", "hq", "-rc", "vbr", "-cq", str(q), "-b:v", "0",
            *(mp_media.AV1_GOP if fam == "nvenc_av1" else [])]


# ---- hardware key (a changed key means measuring again)

def clock_cap_mhz():
    """The lowest `scaling_max_freq` over the processors (MHz), or None (no cpufreq)."""
    vals = []
    for p in glob.glob("/sys/devices/system/cpu/cpu[0-9]*/cpufreq/scaling_max_freq"):
        try:
            with open(p) as f:
                vals.append(int(f.read().strip()) // 1000)
        except (OSError, ValueError):
            pass
    return min(vals) if vals else None


def cpu_name():
    try:
        with open("/proc/cpuinfo") as f:
            for line in f:
                if line.startswith("model name"):
                    return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return None


def gpu_name():
    if shutil.which("nvidia-smi"):
        try:
            r = subprocess.run(["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"], capture_output=True,
                               text=True, timeout=10)
            if r.returncode == 0 and r.stdout.strip():
                return r.stdout.strip().splitlines()[0]
        except (OSError, subprocess.TimeoutExpired):
            pass
    return None


def ffmpeg_facts():
    """{"version", "encoders": [names], "vmaf": bool}."""
    out = {"version": None, "encoders": [], "vmaf": False}
    try:
        v = subprocess.run(["ffmpeg", "-hide_banner", "-version"], capture_output=True, text=True, timeout=20).stdout
        out["version"] = (v.splitlines() or [""])[0].replace("ffmpeg version ", "").split(" ")[0] or None
        e = subprocess.run(["ffmpeg", "-hide_banner", "-encoders"], capture_output=True, text=True, timeout=20).stdout
        out["encoders"] = sorted({m.group(1) for m in re.finditer(r"^ V\S*\s+(\S+)", e, re.M)})
        fl = subprocess.run(["ffmpeg", "-hide_banner", "-filters"], capture_output=True, text=True, timeout=20).stdout
        out["vmaf"] = bool(re.search(r"\blibvmaf\b", fl))
    except (OSError, subprocess.TimeoutExpired):
        pass
    return out


# ---- measuring

def _run_measured(cmd):
    """(returncode, processor seconds of the command and its children or None, wall seconds, stderr tail)."""
    t0 = time.time()
    with tempfile.TemporaryFile("w+") as err:
        p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=err, text=True)
        cpu = None
        if hasattr(os, "wait4"):
            _, status, ru = os.wait4(p.pid, 0)
            p.returncode = os.waitstatus_to_exitcode(status)
            cpu = ru.ru_utime + ru.ru_stime
        else:
            p.wait()
        err.seek(0)
        tail = err.read()[-4000:]
    return p.returncode, cpu, time.time() - t0, tail


def measure_point(src, start, pid, q, out_dir, height, threads, cpus, vmaf_ok):
    """Encodes SAMPLE_S seconds of `src` from `start` with a point and measures it against the source piece.
    → {"bytes", "pxs", "vmaf"|None, "psnr"|None, "cpu_s", "wall_s"} or None when the encode failed."""
    out = os.path.join(out_dir, "sample.mkv")
    vf = f"scale=-2:{height}:flags=bicubic,format=yuv420p" if height else "format=yuv420p"
    cmd = ["ffmpeg", "-hide_banner", "-nostdin", "-y", "-loglevel", "error", "-ss", f"{start:.2f}", "-t",
           str(SAMPLE_S), "-i", src, "-map", "0:v:0", "-an", "-sn", "-vf", vf, *args(pid, q, threads), "-f", "matroska", out]
    cmd = mp_idle.limit_cmd(_nice(cmd), cpus)
    rc, cpu, wall, tail = _run_measured(cmd)
    if rc != 0 or not os.path.exists(out):
        return {"error": tail.strip().splitlines()[-1] if tail.strip() else f"ffmpeg {rc}"}
    size = os.path.getsize(out)
    pr = mp_media.probe(out) or {}
    v = pr.get("video") or {}
    w, h = v.get("width") or 0, v.get("height") or 0
    dur = pr.get("duration") or SAMPLE_S
    res = {"bytes": size, "pxs": w * h * dur, "cpu_s": cpu, "wall_s": wall, "vmaf": None, "psnr": None}
    # the reference: the same piece, scaled the same way; one cheap measure (VMAF on every 5th frame, else PSNR)
    # frames are paired by number: Matroska rounds timestamps to 1 ms, and pairing by time put every other frame of a
    # 23.976 fps piece against the previous reference frame (VMAF 64 instead of 94)
    ref = f"[1:v]{vf},settb=1/25,setpts=N[r];[0:v]format=yuv420p,settb=1/25,setpts=N[d]"
    if vmaf_ok:
        lav = f"{ref};[d][r]libvmaf=n_subsample=5:n_threads={max(1, threads or 1)}"
    else:
        lav = f"{ref};[d][r]psnr"
    cmd = ["ffmpeg", "-hide_banner", "-nostdin", "-i", out, "-ss", f"{start:.2f}", "-t", str(SAMPLE_S), "-i", src,
           "-lavfi", lav, "-f", "null", "-"]
    rc, _, _, tail = _run_measured(mp_idle.limit_cmd(_nice(cmd), cpus))
    if m := re.search(r"VMAF score[:=]\s*([\d.]+)", tail):
        res["vmaf"] = float(m.group(1))
    if m := re.search(r"PSNR y:([\d.]+|inf)", tail):
        res["psnr"] = float(m.group(1)) if m.group(1) != "inf" else 99.0
    return res


def _nice(cmd):
    if sys.platform != "win32":
        if shutil.which("ionice"):
            cmd = ["ionice", "-c", "3", *cmd]
        if shutil.which("nice"):
            cmd = ["nice", "-n", "19", *cmd]
    return cmd


def pick_samples(videos, n=SAMPLES):
    """`n` (path, start second, height) from library videos [(path, info)] of at least 720p and 10 minutes, spread
    over folders and sizes, the start at 30-60 % of the film (past the opening titles)."""
    good = [(p, i) for p, i in videos if ((i.get("video") or {}).get("height") or 0) >= 700 and (i.get("duration") or 0) >= 600]
    good.sort(key=lambda x: (os.path.dirname(x[0]), x[0]))
    if not good:
        return []
    out, seen = [], set()
    step = max(1, len(good) // n)
    for k in range(0, len(good), step):
        p, i = good[k]
        d = os.path.dirname(p)
        if d in seen and len(good) > n * 2:
            continue
        seen.add(d)
        frac = 0.3 + 0.1 * (len(out) % 4)
        out.append((p, round(i["duration"] * frac, 1), min((i.get("video") or {}).get("height") or 1080, 1080)))
        if len(out) >= n:
            break
    return out


class Profiler:
    """Measures the plan's points on the owner's films in the background and keeps the result in `path`.
    `videos()` → [(path, info)] of the library; `pause(on)` stops/lets go the running encode; `may_run()` → False
    while somebody watches; `threads()` → (processors an encode may use, their list or None)."""

    def __init__(self, path, videos, pause, may_run, threads, log):
        self.path, self.videos, self.pause_encode, self.may_run, self.threads, self.log = path, videos, pause, may_run, threads, log
        self.lock = threading.Lock()
        self.state, self.current, self.error = "idle", None, None
        self.wake = threading.Event()
        self.stop_ev = threading.Event()
        self.held = False
        self.data = self._load()
        self.facts = None
        self.thread = None

    def _load(self):
        try:
            with open(self.path) as f:
                d = json.load(f)
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            return {}

    def _save(self):
        tmp = self.path + ".tmp"
        with open(tmp, "w") as f:
            json.dump(self.data, f, indent=1)
        os.replace(tmp, self.path)

    def hardware(self):
        """The machine as the profile sees it, kept for a minute: a plan asks for the model once per file and
        encoder, and nvidia-smi on every ask made a preview of a big library take many minutes."""
        hc = getattr(self, "_hw", None)
        if hc and time.time() - hc[0] < 60:
            return hc[1]
        if self.facts is None:
            self.facts = ffmpeg_facts()
        n, _ = self.threads()
        hw = {"cpu": cpu_name(), "threads": os.cpu_count(), "max_cpus": n, "clock_cap_mhz": clock_cap_mhz(),
              "gpu": gpu_name(), "ffmpeg": self.facts["version"], "vmaf": self.facts["vmaf"],
              "encoders": [e for e in self.facts["encoders"] if e in {f["ff"] for f in FAMILIES.values()}]}
        self._hw = (time.time(), hw)
        return hw

    def ffmpeg_changed(self):
        """The agent's ffmpeg was installed or removed (mp_codecs): its facts are read again, stale() then sees the
        changed version and encoders and the profile is measured again."""
        self.facts, self._hw, self._model = None, None, None
        if self.thread and self.thread.is_alive():
            self.wake.set()

    @staticmethod
    def _key(hw):
        return {k: hw.get(k) for k in ("cpu", "gpu", "ffmpeg", "encoders", "max_cpus")}

    def points(self):
        hw = self.hardware()
        av1 = mp_media.av1_info() or {}
        return available(hw["encoders"], (av1.get("gpu") or {}).get("encoder") == "av1_nvenc")

    def plan(self):
        pts = set(self.points())
        return [(p, q) for p, q in PLAN if p in pts]

    def model(self):
        hw = self.hardware()
        n, _ = self.threads()
        meas = self.data.get("measured") or []
        clock = (self.data.get("clock_cap_mhz"), hw["clock_cap_mhz"]) if meas else None
        key = (len(meas), self.data.get("updated"), n, clock, id(hw))
        mc = getattr(self, "_model", None)
        if mc and mc[0] == key:
            return mc[1]
        model = Model(self.points(), calibrate([m for m in meas if m.get("bytes")]), threads=n, clock=clock)
        self._model = (key, model)
        return model

    def stale(self):
        """Why the profile must be measured (again), or None."""
        hw = self.hardware()
        if not self.data.get("measured"):
            return "none"
        if self.data.get("key") != self._key(hw):
            return "hardware"
        cap, was = hw.get("clock_cap_mhz"), self.data.get("clock_cap_mhz")
        if cap and was and abs(cap - was) / was > 0.05:
            return "clock"
        done = {(m["point"], m["q"], m.get("sample")) for m in self.data["measured"]}
        n = len(self.data.get("samples") or []) or SAMPLES
        if any((p, q, k) not in done for p, q in self.plan() for k in range(n)):
            return "incomplete"
        return None

    def status(self):
        hw = self.hardware()
        plan = self.plan()
        meas = self.data.get("measured") or []
        n = len(self.data.get("samples") or []) or SAMPLES
        done = {(m["point"], m["q"], m.get("sample")) for m in meas if m.get("bytes") or m.get("error")}
        total = len(plan) * n
        got = sum(1 for m in meas if (m["point"], m["q"]) in {(p, q) for p, q in plan})
        model = self.model()
        fams = []
        for fam, f in FAMILIES.items():
            pts = [p for p in model.points if p.startswith(fam + ":")]
            if not pts:
                continue
            st = model.status(pts[0]) if fam in model.cal else ("queued" if any(p.startswith(fam + ":") for p, _ in plan) else "research")
            fams.append({"id": fam, "label": f["label"], "hw": f["hw"], "codec": f["codec"], "status": st,
                         "points": len(pts)})
        return {"state": "paused" if self.held else self.state, "current": self.current, "error": self.error,
                "done_points": min(got, total), "total_points": total, "stale": self.stale(),
                "hardware": hw, "measured_at": {"clock_cap_mhz": self.data.get("clock_cap_mhz")},
                "families": fams, "updated": self.data.get("updated"), "complete": not plan or all((p, q, k) in done for p, q in plan for k in range(n))}

    def start(self, delay=120):
        if self.thread and self.thread.is_alive():
            self.wake.set()
            return
        self.thread = threading.Thread(target=self._loop, args=(delay,), daemon=True, name="tradeoff-profile")
        self.thread.start()

    def action(self, what):
        if what == "pause":
            self.held = True
        elif what == "start":
            self.held = False
            self.start(0)
            self.wake.set()
        elif what == "reset":
            with self.lock:
                self.data = {}
                self._save()
            self.held = False
            self.start(0)
            self.wake.set()
        else:
            raise ValueError(what)
        return self.status()

    def _loop(self, delay):
        if delay:
            self.wake.wait(delay)
        while not self.stop_ev.is_set():
            self.wake.clear()
            try:
                if not self.held and self.stale():
                    self._measure_next()
                    if not self.stale():
                        self.state = "done"
                        continue
                    self.wake.wait(20)  # between points the encode runs on
                    continue
                self.state = "done" if not self.stale() else "idle"
            except Exception as e:  # noqa: BLE001
                self.error = str(e)
                self.state = "idle"
                self.log(f"tradeoff profile: {e}")
                self.wake.wait(600)
                continue
            self.wake.wait(3600)

    def _measure_next(self):
        hw = self.hardware()
        why = self.stale()
        with self.lock:
            if why in ("hardware", "clock"):
                self.data = {}
            self.data.setdefault("measured", [])
            self.data["key"] = self._key(hw)
            self.data["clock_cap_mhz"] = hw.get("clock_cap_mhz")
            if not self.data.get("samples"):
                self.data["samples"] = [list(x) for x in pick_samples(self.videos())]
            samples = self.data["samples"]
        if not samples:
            self.state, self.error = "idle", T("no film of 720p and 10 min or more to measure on",
                                               "brak filmu 720p i 10 min lub dłuższego do pomiaru")
            self.held = True
            return
        done = {(m["point"], m["q"], m["sample"]) for m in self.data["measured"]}
        todo = [(p, q, k) for p, q in self.plan() for k in range(len(samples)) if (p, q, k) not in done]
        if not todo:
            return
        if not self.may_run():
            self.state = "waiting"
            return
        p, q, k = todo[0]
        src, start, height = samples[k]
        if not os.path.exists(src):
            with self.lock:
                self.data["samples"] = []
            return
        n, cpus = self.threads()
        self.state, self.current, self.error = "running", {"point": p, "q": q, "sample": k + 1, "samples": len(samples)}, None
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        tmp = tempfile.mkdtemp(prefix="mp-profile-")
        self.pause_encode(True)
        try:
            time.sleep(2)  # the running encode has stopped
            r = measure_point(src, start, p, q, tmp, height, n, cpus, hw["vmaf"])
        finally:
            self.pause_encode(False)
            for f in os.listdir(tmp):
                os.remove(os.path.join(tmp, f))
            os.rmdir(tmp)
        rec = {"point": p, "q": q, "sample": k, **(r or {"error": "no result"}), "at": int(time.time())}
        self.log(f"tradeoff profile: {p} q{q} sample {k + 1}: " + (rec.get("error") or
                 f"{rec['bytes'] >> 10} KiB vmaf {rec.get('vmaf')} cpu {rec.get('cpu_s') or 0:.1f}s wall {rec['wall_s']:.1f}s"))
        with self.lock:
            self.data["measured"].append(rec)
            self.data["updated"] = int(time.time())
            self._save()
        self.current = None
