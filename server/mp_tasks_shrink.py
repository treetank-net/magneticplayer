"""Shrinking videos: encoder choice and speed, the encode itself (detached ffmpeg), pausing it while somebody watches,
the ffmpeg command line."""
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time

import mp_detached
import mp_idle
import mp_library
import mp_media
import mp_tradeoff
from mp_i18n import T
from mp_tasks_reencode import LOUDNORM
from mp_tasks_common import (
    ENCODERS, MIN_SAVING, MODERN, OLD_GROWTH, PROFILES, RESERVE, TaskError, _Cancelled, _Held, _audio_codec,
    _audio_errors, _audio_keep, _damage_reason, _decode_damage, _dev, _ffmpeg_reason, _nice, _readable_length,
    _rm, _signal, _torrent_of, in_hours
)


AUDIO_FIX = {"copy": True, "audio": "keep"}  # the picture copied, the damaged tracks re-encoded, the rest copied
WATCH_MODES = ("continue", "pause")
SAME_DISK_DUTY = (1.0, 2.0)  # an encode on the disk somebody watches from: seconds running, seconds stopped
SAME_DISK_FREE = 8 << 20  # ... unless it reads less than this per second (x265 does), then it runs at full speed
CODECS = ("hevc", "av1", "h264")  # what the Encode task writes (agent 1.35+)


def detected(codec="hevc"):
    """The encoders found for a codec, without waiting ({} while detection runs): {"cpu": …, "gpu": …?}."""
    if codec == "av1":
        return mp_media.av1_info() or {}
    if codec == "h264":
        hw = mp_media.detect_encoder() if mp_media.hevc_info() is not None else None
        out = {"cpu": {"encoder": "libx264", "label": "x264", "hw": False}}
        if hw and hw.get("hw"):
            out["gpu"] = {"encoder": hw["encoder"], "label": hw["label"], "hw": True}
        return out
    return mp_media.hevc_info() or {}


def detect(codec="hevc"):
    """Like detected(), but waits for (or runs) the detection."""
    if codec == "av1":
        return mp_media.detect_av1()
    mp_media.detect_hevc()
    return detected(codec)


def _video_decode_errors(stderr, vcodec):
    """Lines of a decode check that are about the result's picture. Only the video decoder's own complaints count:
    the null muxer's (repeated timestamps from AVI sources) and the copied audio's ("[mp3float] Header missing": a
    damaged frame already in the original, copied as is, read while ffmpeg probes the file) are not the encode's
    fault; they rejected every episode of an old series."""
    out = []
    for ln in stderr.splitlines():
        if not ln.strip() or ln.lstrip().startswith("Last message repeated"):
            continue
        m = re.match(r"\[(\w+) @", ln)
        if m and m.group(1) != (vcodec or m.group(1)):
            continue
        out.append(ln)
    return out


def _read_bytes(pid):
    """Bytes a process has read (Linux /proc; with the page cache, which is fine as an upper bound), or None."""
    try:
        with open(f"/proc/{pid}/io") as f:
            for line in f:
                if line.startswith("rchar:"):  # read_bytes misses reads through FUSE (ntfs-3g USB disks)
                    return int(line.split()[1])
    except (OSError, ValueError):
        return None
    return None


def _audio_damaged(full, a):
    """The audio track `a` of `full` has frames its decoder rejects (a full decode of that track only)."""
    return _audio_errors(full, a) > 0


def _gpu_input(codec):
    """(input options, filter suffix) of the graphics card's encoder for a codec, as detection found it (1.39+)."""
    if codec == "h264":
        hw = mp_media.detect_encoder()
        row = next((e for e in mp_media.ENCODERS if hw and e[0] == hw["encoder"] and hw.get("hw")), None)
        return (row[2], row[3][len(mp_media._SCALE) + 1:]) if row else ([], "format=yuv420p")
    e = (mp_media.detect_av1() if codec == "av1" else mp_media.detect_hevc()).get("gpu")
    return (e["pre"], e["vf"]) if e else ([], "format=yuv420p")


def _item_profile(i):
    """The encode settings of a task item: the sound fix, the old-picture H.264 profile or a storage profile, with the
    item's own overrides (compression quality, sound mode; agent 1.16+)."""
    if i.get("audio_fix"):
        return AUDIO_FIX
    if i.get("reencode"):  # re-encode (agent 1.18.1+): the command comes from mp_tasks_reencode, this only steers checks
        v = i["reencode"].get("video")
        return {"copy": not v, "codec": "h264" if v == "h264" else "hevc", "audio": "keep", "reencode": True}
    pr = MODERN if i.get("modern") else PROFILES[i["profile"]]
    if i.get("q"):
        pr = dict(pr, crf=i["q"]["crf"], cq=i["q"]["cq"])
    if i.get("to_codec"):  # the Encode task (1.35+): hevc, av1 or h264 with the chosen quality
        pr = dict(pr, codec=i["to_codec"], encode=True)
    if i.get("point"):  # 1.39+: an encoder setting from the time/quality/space choice (mp_tradeoff)
        pr = dict(pr, point=i["point"])
    if i.get("audio_mode"):
        pr = dict(pr, audio=i["audio_mode"])
    return pr


MAX_PAUSE_FILES = 20


def _idle_fields(b):
    """The "only when idle" settings of a POST /api/config/shrink body, validated, as config keys (None = back to the
    default); raises TaskError and changes nothing on a bad value."""
    out = {}
    if "when_idle" in b:
        if not isinstance(b["when_idle"], bool):
            raise TaskError(T("when_idle must be true or false", "when_idle to true albo false"))
        out["shrink_when_idle"] = b["when_idle"] or None
    if "idle_minutes" in b:
        v = b["idle_minutes"]
        if v is not None and (isinstance(v, bool) or not isinstance(v, int) or not 0 <= v <= 1440):
            raise TaskError(T("idle_minutes must be a whole number from 0 to 1440",
                              "idle_minutes to liczba całkowita od 0 do 1440"))
        out["shrink_idle_minutes"] = v
    if "max_cpus" in b:
        v, n = b["max_cpus"], mp_idle.cpu_count()
        if v is not None and (isinstance(v, bool) or not isinstance(v, int) or not 1 <= v <= n):
            raise TaskError(T(f"max_cpus must be a whole number from 1 to {n}",
                              f"max_cpus to liczba całkowita od 1 do {n}"))
        out["shrink_max_cpus"] = v
    if "busy_cores" in b:
        v = b["busy_cores"]
        if v is not None and (isinstance(v, bool) or not isinstance(v, (int, float)) or not 0.05 <= v <= 256):
            raise TaskError(T("busy_cores must be a number from 0.05 to 256", "busy_cores to liczba od 0,05 do 256"))
        out["shrink_busy_cores"] = v
    if "pause_files" in b:
        v = b["pause_files"]
        if v is None:
            v = []
        if not isinstance(v, list) or len(v) > MAX_PAUSE_FILES:
            raise TaskError(T(f"pause_files must be a list of up to {MAX_PAUSE_FILES} paths",
                              f"pause_files to lista najwyżej {MAX_PAUSE_FILES} ścieżek"))
        paths = []
        for p in v:
            if not isinstance(p, str) or not p.strip() or "\0" in p or len(p) > 4096:
                raise TaskError(T("every pause file must be a path", "każdy plik pauzy musi być ścieżką"))
            p = os.path.expanduser(p.strip())
            if not os.path.isabs(p):
                raise TaskError(T(f"a pause file needs a full path: {p}", f"plik pauzy wymaga pełnej ścieżki: {p}"))
            p = os.path.normpath(p)
            if p not in paths:
                paths.append(p)
        out["shrink_pause_files"] = paths or None
    return out


class ShrinkMixin:

    # ---- encoders (shrinking)

    def encoders(self, codec="hevc"):
        """Encoders to choose from, labelled in the request's language (the card only once detection has found it)."""
        if codec != "hevc":
            det = detected(codec)
            out = [{"id": e, "label": self.encoder_label(e, codec), "bframes": True,
                    "note": (T("smallest files, slowest", "najmniejsze pliki, najwolniej") if e == "cpu" else
                             T("fast, files a little larger than from the processor",
                               "szybko, pliki trochę większe niż z procesora"))}
                   for e in ("cpu", "gpu") if e in det]
            if codec == "av1" and (det.get("cpu") or {}).get("encoder") == "libaom-av1":
                out[0]["note"] = T("very slow on this server (no SVT-AV1): hours per film",
                                   "na tym serwerze bardzo wolno (bez SVT-AV1): godziny na film")
            return out
        det = mp_media.hevc_info() or {}
        out = [{"id": "cpu", "label": self.encoder_label("cpu"), "bframes": True,
                "note": T("smallest files, slowest", "najmniejsze pliki, najwolniej")}]
        if g := det.get("gpu"):
            out.append({"id": "gpu", "label": self.encoder_label("gpu"), "bframes": g["bframes"],
                        "note": T("fast, files a little larger than from the processor",
                                  "szybko, pliki trochę większe niż z procesora") if g["bframes"] else
                        T("fast, but an older card without B-frames: files about 30% larger",
                          "szybko, ale starsza karta bez B-klatek: pliki o ok. 30% większe")})
        return out

    @staticmethod
    def encoder_label(enc, codec="hevc"):
        e = detected(codec or "hevc").get(enc) or {}
        if enc == "gpu":
            return e.get("label") or T("graphics card", "karta graficzna")
        if codec in ("av1", "h264"):
            return T(f"Processor ({e.get('label') or codec})", f"Procesor ({e.get('label') or codec})")
        return T("Processor (x265)", "Procesor (x265)")

    def encoder_auto(self, codec="hevc"):
        g = detected(codec).get("gpu")
        return "gpu" if g and g.get("bframes", True) else "cpu"

    def resolve_encoder(self, choice=None, codec="hevc"):
        choice = choice or self.cfg.get("shrink_encoder") or "auto"
        if choice == "auto":
            return self.encoder_auto(codec)
        return "gpu" if choice == "gpu" and detected(codec).get("gpu") else "cpu"

    def shrink_config(self):
        s = self._idle_settings()
        return {"encoder": self.cfg.get("shrink_encoder") or "auto", "auto": self.encoder_auto(),
                "while_watching": self.cfg.get("shrink_while_watching") or "continue",
                "detecting": mp_media.hevc_info() is None, "encoders": self.encoders(),
                # agent 1.37+: background encodes only when the computer is otherwise idle (mp_idle)
                "when_idle": s["on"], "idle_minutes": s["idle_minutes"], "pause_files": s["pause_files"],
                "max_cpus": s["max_cpus"], "cpus": mp_idle.cpu_count(), "busy_cores": s["busy_cores"],
                "cpu_check": bool(getattr(getattr(self, "idlewatch", None), "cpu", False))}

    def _idle_settings(self):
        n = mp_idle.cpu_count()
        mc = self.cfg.get("shrink_max_cpus")
        return {"on": bool(self.cfg.get("shrink_when_idle")),
                "idle_minutes": self.cfg.get("shrink_idle_minutes", mp_idle.IDLE_MINUTES),
                "pause_files": list(self.cfg.get("shrink_pause_files") or []),
                "max_cpus": min(mc, n) if isinstance(mc, int) and mc > 0 else mp_idle.default_max_cpus(n),
                "busy_cores": self.cfg.get("shrink_busy_cores") or mp_idle.BUSY_CORES}

    def _cpu_cap(self):
        """The processors a background encode may use when it runs only on an idle computer (a sorted list), or
        None (no limit: the setting is off, or the limit covers every processor)."""
        s = self._idle_settings()
        if not s["on"] or not mp_idle.LINUX:
            return None
        try:
            return mp_idle.pick_cpus(s["max_cpus"])
        except OSError:
            return None

    def _idle_ready(self):
        """A background encode may start now: the setting is off, or the computer has been idle long enough."""
        w = getattr(self, "idlewatch", None)
        s = self._idle_settings()
        return not s["on"] or w is None or w.ready(s)

    def set_shrink_config(self, b):
        if "encoder" in b:
            if b["encoder"] not in ENCODERS:
                raise TaskError(T("encoder must be auto, cpu or gpu", "koder to auto, cpu albo gpu"))
        if "while_watching" in b:
            if b["while_watching"] not in WATCH_MODES:
                raise TaskError(T("while_watching must be continue or pause", "while_watching to continue albo pause"))
        new = _idle_fields(b)
        if "encoder" in b:
            self.cfg["shrink_encoder"] = b["encoder"]
        if "while_watching" in b:
            self.cfg["shrink_while_watching"] = b["while_watching"]
        for k, v in new.items():
            if v is None:
                self.cfg.pop(k, None)
            else:
                self.cfg[k] = v
        self.save_cfg()
        return self.shrink_config()

    @staticmethod
    def _speed_key(enc, codec="hevc"):
        return enc if (codec or "hevc") == "hevc" else f"{enc}_{codec}"

    def _av1_speed(self, enc, codec):
        """SVT-AV1's preset an encode of this codec on this encoder runs at ("8" unless `av1_preset`), or None."""
        if codec != "av1" or enc != "cpu" or (detected("av1").get("cpu") or {}).get("encoder", "libsvtav1") != "libsvtav1":
            return None
        return str(int(self.cfg.get("av1_preset") or 8))

    def _speed(self, enc, codec="hevc", preset=None):
        """Pixel·seconds of video per second of work: learned from real encodes, else the detection trial (H.264:
        x265's, a little quicker on the processor; the card's H.264 and HEVC encoders run at about the same speed).
        `preset` (1.39+): SVT-AV1's preset other than 8 has its own learned number; until it has one, preset 8's is
        divided by the research's time ratio (preset 6 is ~2.2× slower: its ETA was that much too short)."""
        codec = codec or "hevc"
        speeds = self.cfg.get("shrink_speed") or {}
        if preset and preset != "8":
            if speeds.get(f"{self._speed_key(enc, codec)}_p{preset}"):
                return speeds[f"{self._speed_key(enc, codec)}_p{preset}"]
            base = self._speed(enc, codec)
            ratio = (mp_tradeoff.POINTS.get(f"svt:{preset}") or (None, None))[1]
            return base / ratio if base and ratio else base
        learned = speeds.get(self._speed_key(enc, codec))
        if learned:
            return learned
        if codec == "av1":
            return (detected("av1").get(enc) or {}).get("speed")
        sp = (self.cfg.get("shrink_speed") or {}).get(enc) or ((mp_media.hevc_info() or {}).get(enc) or {}).get("speed")
        return sp / 0.6 if sp and codec == "h264" and enc == "cpu" else sp

    def _learn_speed(self, enc, px_seconds, work, codec="hevc", preset=None):
        if work < 30:
            return
        v = px_seconds / work
        sp = self.cfg.setdefault("shrink_speed", {})
        k = self._speed_key(enc, codec) + (f"_p{preset}" if preset and preset != "8" else "")
        sp[k] = round(v if not sp.get(k) else 0.7 * sp[k] + 0.3 * v)
        self.save_cfg()

    def _end_seeding(self, i, full):
        """Compression of a file that was still seeding, accepted in the preview (agent 1.34.2): the torrent is removed
        from the client (its files stay) right before the encode, as the "end seeding" step after a download does."""
        tid = _torrent_of(os.path.realpath(full), self._torrents())
        if tid is None:
            return  # seeding already ended
        if tid != i["end_seeding"]:
            raise TaskError(T("the file now belongs to another torrent", "plik należy teraz do innego torrenta"))
        be = self.backend()
        ratio = next((t.get("ratio") for t in be.list() if t["id"] == tid), None)
        be.action(tid, "remove")
        for _ in range(30):
            if all(t["id"] != tid for t in be.list()):
                break
            time.sleep(1)
        else:
            raise TaskError(T("the torrent client didn't remove the torrent", "klient torrentów nie usunął torrenta"))
        i["seeding_ended"] = True
        self.log(f"compression: seeding of {tid} ended before encoding (ratio {ratio}); the files stay")

    def _shrink(self, i, progress, t):
        root = self._root_path(i["root_id"])
        full = os.path.join(root, i["path"])
        if not os.path.exists(full):
            self._drop_job(i)
            raise TaskError(T("the file no longer exists", "pliku już nie ma"))
        st = os.stat(full)
        if st.st_size != i["size"]:
            self._drop_job(i)
            raise TaskError(T("the file changed since the preview", "plik zmienił się od podglądu"))
        if i.get("reencode") and not i["reencode"].get("remux"):  # re-encode with only subtitles to write: file untouched
            wrote = self._reencode_srts(full, i["reencode"])
            if wrote:
                i["subs_written"] = wrote
            progress(i["size"])
            return
        if i.get("end_seeding"):
            t["phase"] = "end_seeding"
            self._end_seeding(i, full)
        if self._inside(full, self._torrents()):
            raise TaskError(T("the file is back in the torrent client", "plik jest z powrotem w kliencie torrentów"))
        if not mp_detached.Detached.find(self.encodes, i.get("job")):
            # the new file is written next to the old one before the old one goes to the trash (on the same disk):
            # without room, ffmpeg dies at the end with ENOSPC, file after file (457 such errors on a full disk)
            need = int(i.get("est") or st.st_size) + (256 << 20)
            u = shutil.disk_usage(os.path.dirname(full))
            if u.free - need < int(u.total * RESERVE):
                self._relieve(root, need + int(u.total * RESERVE) - u.free)
            free = shutil.disk_usage(os.path.dirname(full)).free
            if free < need:
                raise TaskError(T(f"not enough room on the disk: about {need >> 20} MB needed, {free >> 20} MB free "
                                  f"(the trash of its library folders may hold old originals)",
                                  f"za mało miejsca na dysku: potrzeba ok. {need >> 20} MB, wolne {free >> 20} MB "
                                  f"(kosz folderów biblioteki może trzymać stare oryginały)"))
            # the reserve: an item that would leave the disk under it starts only when the original can go to another
            # disk's trash afterwards (otherwise a long run creeps the disk towards full, item by item)
            u = shutil.disk_usage(os.path.dirname(full))
            if self.trash_days() > 0 and u.free - need < int(u.total * RESERVE) \
                    and self._spare_disk(_dev(root), st.st_size) is None:
                raise TaskError(T(f"the disk would go under its {int(RESERVE * 100)}% reserve and no other library disk "
                                  f"has room for the original in its trash",
                                  f"dysk zszedłby poniżej rezerwy {int(RESERVE * 100)}%, a żaden inny dysk biblioteki "
                                  f"nie ma miejsca na oryginał w koszu"))
        info = mp_media.probe(full)
        pr = _item_profile(i)
        rp = i.get("reencode")
        stem, ext = os.path.splitext(full)
        oext = ".mp4" if rp and rp.get("format") == "mp4" else ".mkv"
        out_final = stem + oext
        part = os.path.join(os.path.dirname(full), f".{os.path.basename(stem)}.mp-shrink.part{oext}")
        enc = t.get("enc") or "cpu"  # tasks from before 1.7 ran on the processor
        if enc == "gpu" and not pr.get("copy") and not detect(pr.get("codec") or "hevc").get("gpu"):
            self.log("shrink: the graphics card's encoder is gone, using the processor")
            enc = "cpu"
        dur = info["duration"]
        # an encode started before an agent restart: attach to it (it went on meanwhile) instead of starting over
        p = mp_detached.Detached.find(self.encodes, i.get("job"))
        if p and (p.meta.get("part") != part or p.poll() not in (None, 0)):
            p.terminate()
            p.remove()
            p = None
        if p:
            self.log("shrink: attached to the running encode of", os.path.basename(full))
            enc = p.meta.get("enc") or enc
        else:
            _rm(part)
            # an audio track copied as is must decode cleanly: damaged MP3 frames in an old AVI ("Header missing")
            # are skipped by ffmpeg but stop a phone's decoder, and the copied track kept the whole film silent there
            if rp:  # re-encode (1.18.1+): subtitles next to the file first, then one encode for every other step
                wrote = self._reencode_srts(full, rp)
                if wrote:
                    i["subs_written"] = wrote
                broken = self._reencode_broken(full, info, rp)
            elif i.get("audio_fix"):  # found by the preview (the file is unchanged since: same size)
                broken = set(i.get("broken") or [])
            elif i.get("no_audio_fix") or i.get("loudness"):
                broken = set()  # the owner switched the fix off (1.39+), or every track is re-encoded anyway
            else:
                broken = {a["index"] for a in _audio_keep(info, pr["audio"])
                          if _audio_codec(a, pr["audio"]) == ["copy"] and _audio_damaged(full, a)}
            if broken:
                self.log(f"shrink: {os.path.basename(full)}: audio track(s) {sorted(broken)} don't decode cleanly, re-encoded")
            if rp:
                cmd = self._reencode_cmd(full, part, info, rp, enc, broken)
            else:
                cmd = self._shrink_cmd(full, part, info, pr, enc, broken, to_h=i.get("to_height") if not pr.get("copy") else None,
                                       aac=i.get("aac") or "standard", loudness=bool(i.get("loudness")))
            self.log("shrink:", os.path.basename(full), "sound only" if i.get("audio_fix") else
                     "re-encode: " + ",".join(i.get("steps") or []) if rp else i["profile"], enc)
            cap = self._cpu_cap()
            if cap:  # only when idle (1.37+): never more than `shrink_max_cpus` processors
                cmd = mp_idle.limit_cmd(cmd, cap)
                self.log("shrink: limited to processors", ",".join(map(str, cap)))
            os.makedirs(self.encodes, exist_ok=True)
            p = mp_detached.Detached.start(self.encodes, cmd, {"part": part, "full": full, "enc": enc}, "shrink")
            i["job"] = p.id
            with self.lock:
                self._save()
        with self.lock:
            self.proc = p
        t["phase"] = "encode"
        done = threading.Event()
        work = [0.0]  # seconds the encoder was allowed to run (to learn its speed)
        gov = threading.Thread(target=self._govern, args=(p, t, full, done, work), daemon=True)
        gov.start()
        stop = False
        try:
            while p.poll() is None:
                us = p.progress().get("out_time_us", "")
                if us.isdigit() and dur:
                    progress(int(i["size"] * min(int(us) / 1e6 / dur, 1)))
                if self.cancel_ev.wait(1):
                    raise _Cancelled()
                if t.get("held") and sys.platform != "win32":
                    raise _Held()
        except _Held:
            # paused by the owner: the encode stays where it is, suspended, and is attached to again on resume
            done.set()
            gov.join(5)
            stop = True
            self.log("shrink: paused", os.path.basename(full))
            raise
        except _Cancelled:
            done.set()
            p.terminate()
            try:
                p.wait(60)
            except subprocess.TimeoutExpired:
                pass
            p.remove()
            i.pop("job", None)
            _rm(part)
            raise
        finally:
            done.set()
            _signal(p, "SIGSTOP" if stop else "SIGCONT")
            t.update(paused=False, hold=None)
            with self.lock:
                self.proc = None
        errors = p.err_tail(None)
        err_tail = errors[-40:]
        p.remove()
        i.pop("job", None)
        if self.cancel_ev.is_set():
            _rm(part)
            raise _Cancelled()
        damage = _decode_damage(errors)
        if p.returncode != 0:
            _rm(part)
            if p.returncode == -1:
                raise TaskError(T("the encode was interrupted (the computer restarted?)", "kodowanie zostało przerwane (restart komputera?)"))
            reason = _ffmpeg_reason(err_tail, p.returncode)
            raise TaskError((_damage_reason(damage) + " " if damage else "") + reason)
        if damage in ("video", "both"):
            _rm(part)
            raise TaskError(_damage_reason(damage) + T(" Original kept.", " Oryginał zachowany."))
        t["phase"] = "verify"  # the result is probed and decoded whole: minutes on a long film, the bar stands at the end
        new = os.path.getsize(part)
        try:
            ninfo = mp_media.probe(part)
        except Exception as e:  # noqa: BLE001
            _rm(part)
            raise TaskError(T(f"the result can't be read: {e}", f"wyniku nie da się odczytać: {e}"))
        got = ninfo.get("duration") or 0
        if abs(got - dur) > max(2.0, dur * 0.005) and abs(got - _readable_length(full)) > max(2.0, got * 0.005):
            _rm(part)
            raise TaskError(T("the result has a different length, the original was kept", "wynik ma inną długość, oryginał został"))
        if rp and new > st.st_size * rp.get("max_growth", OLD_GROWTH):
            _rm(part)
            i["state"] = "skipped"
            i["error"] = T("the result was bigger than the original, the original was kept",
                           "wynik był większy niż oryginał, oryginał został")
            return
        if not rp and new > st.st_size * (OLD_GROWTH if i.get("old_format") or i.get("audio_fix") or i.get("compat")
                                          else 1 - pr.get("min_saving", MIN_SAVING) / 2):
            _rm(part)
            i["state"] = "skipped"
            i["error"] = T("the result wasn't much smaller, the original was kept", "wynik nie był wyraźnie mniejszy, oryginał został")
            return
        dec = self._check_run(mp_idle.limit_cmd(_nice(["ffmpeg", "-hide_banner", "-nostdin", "-v", "error", "-i", part,
                                                       "-map", "0:v:0", "-f", "null", "-"]), self._cpu_cap()), t, part)
        bad = _video_decode_errors(dec.stderr, (ninfo.get("video") or {}).get("codec"))
        if dec.returncode != 0 or bad:
            _rm(part)
            self.log(f"shrink: {os.path.basename(full)}: decode check: {(bad or [dec.stderr.strip()[-200:]])[0]}")
            raise TaskError(T("the result doesn't decode cleanly, the original was kept", "wynik nie dekoduje się czysto, oryginał został"))
        if i.get("audio_fix") and any(_audio_damaged(part, a) for a in ninfo.get("audio") or []):
            _rm(part)
            raise TaskError(T("the new sound doesn't decode cleanly either, the original was kept",
                              "nowy dźwięk też nie dekoduje się czysto, oryginał został"))
        if not pr.get("copy") and not rp and (pr.get("codec") != "h264" or pr.get("encode")):
            h = (ninfo.get("video") or {}).get("height") or 0  # modernise's H.264 runs its own settings: not learned
            if not pr.get("point"):  # a chosen point (1.39+) is timed by the profile, not by these numbers
                self._learn_speed(enc, dur * h * h * 16 / 9, work[0], pr.get("codec") or "hevc",
                                  self._av1_speed(enc, pr.get("codec") or "hevc"))
        # a film being watched (or probed by a phone that plays its own copy) keeps its name until it's left alone:
        # the player asks for byte ranges of the original
        real = os.path.realpath(full)
        while any(os.path.realpath(w["path"]) == real for w in self.watching()):
            t["hold"] = "in_use"
            if self.cancel_ev.wait(5):
                t["hold"] = None
                _rm(part)
                raise _Cancelled()
        t["hold"] = None
        t["phase"] = "replace"
        # swap: the original to the trash (its own disk's: a rename, or another disk's when this one runs short),
        # the result in its place; an item with "trash": False (after download, seeding over) deletes it right away
        if self.trash_days() > 0 and i.get("trash", True):
            self._to_trash(full, root, i)
        else:
            os.remove(full)
        os.rename(part, out_final)
        mp_media.remove_variant(full)
        i.update(saved=st.st_size - new, new_size=new, new_path=os.path.relpath(out_final, root))
        self.log(f"shrink done: {os.path.basename(full)} {st.st_size >> 20} → {new >> 20} MB")
        # the new name (.avi → .mkv) shows in search at once; the catalog walks again at most every 10 minutes
        mp_library.forget_names()
        if time.time() - getattr(self, "_walked", 0) > 600:
            self._walked = time.time()
            self.library.invalidate()

    def _verify_source(self, i, t):
        root = os.path.realpath(self._root_path(i["root_id"]))
        full = os.path.realpath(os.path.join(root, i["path"]))
        if os.path.commonpath([root, full]) != root or not os.path.isfile(full):
            raise TaskError(T("file unavailable", "plik niedostępny"))
        st = os.stat(full)
        if (st.st_size, int(st.st_mtime)) != (i["size"], i["mtime"]):
            raise TaskError(T("file changed since preview", "plik zmienił się od podglądu"))
        t["phase"] = "check_source"
        cmd = _nice(["ffmpeg", "-nostdin", "-v", "error", "-threads", "2", "-i", full,
                     "-map", "0:V", "-map", "0:a?", "-f", "null", "-"])
        dec = self._check_run(mp_idle.limit_cmd(cmd, self._cpu_cap()), t, None)
        lines = [ln for ln in dec.stderr.splitlines() if ln.strip() and
                 not ln.lstrip().startswith(("[null @", "Last message repeated"))]
        damage = _decode_damage(lines)
        if damage:
            raise TaskError(_damage_reason(damage))
        if dec.returncode or lines:
            raise TaskError(T("Check inconclusive. ", "Nie udało się potwierdzić poprawności pliku. ") +
                            _ffmpeg_reason(lines, dec.returncode or None))

    def _check_run(self, cmd, t, part):
        """The decode check of a result (minutes of processor time on a long film). With "only when idle" it is
        stopped while the computer is busy and goes on after the idle time, like the encode; a cancel ends it."""
        w = getattr(self, "idlewatch", None)
        govern = w and sys.platform != "win32" and self._idle_settings()["on"]
        if part and not govern:
            return subprocess.run(cmd, capture_output=True, text=True)
        with tempfile.TemporaryFile("w+", errors="replace") as err:
            p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=err, text=True)
            stopped = False
            try:
                while p.poll() is None:
                    if self.cancel_ev.wait(1):
                        raise _Cancelled()
                    if not govern:
                        continue
                    s = self._idle_settings()
                    if not s["on"]:
                        stopped = False
                    elif stopped:
                        stopped = not w.ready(s)
                    else:
                        stopped = bool(w.busy_now(s))
                    t["hold"], t["paused"] = ("busy", True) if stopped else (None, False)
                    p.send_signal(signal.SIGSTOP if stopped else signal.SIGCONT)
            except _Cancelled:
                if stopped:
                    p.send_signal(signal.SIGCONT)
                p.kill()
                p.wait()
                if part:
                    _rm(part)
                raise
            finally:
                t["hold"], t["paused"] = None, False
            err.seek(0)
            return subprocess.CompletedProcess(cmd, p.returncode, "", err.read())

    def _hold(self, full_dev):
        """Why an encode should not run at full speed now: None, watching / conversion (stop), same_disk (slower)."""
        w = [x for x in self.watching() if x["kind"] != "probe"]
        if not w:
            return None
        if (self.cfg.get("shrink_while_watching") or "continue") == "pause":
            return "watching"
        if any(x["kind"] == "convert" for x in w):
            return "conversion"
        for x in w:
            try:
                if os.stat(x["path"]).st_dev == full_dev:
                    return "same_disk"
            except OSError:
                pass
        return None

    def _govern(self, p, t, full, done, work):
        """Runs next to an encode: stops it, slows it down on a busy disk (SIGSTOP/SIGCONT) or lets it run.
        On the disk somebody watches from, only an encode that reads a lot (a graphics card on a big file) is slowed
        down: x265 reads a few MB/s and a USB disk serves a stream next to it with plenty to spare.
        Only when idle (`shrink_when_idle`, 1.37+): stopped at once while the computer is busy (mp_idle), and let go
        again only after `shrink_idle_minutes` of idleness."""
        try:
            dev = os.stat(full).st_dev
        except OSError:
            dev = None
        can = sys.platform != "win32"
        last, rate = _read_bytes(p.pid), None
        w = getattr(self, "idlewatch", None)
        if w and p.pid:
            w.exclude(p.pid)  # the encode's own processor time never makes the computer busy
        # an encode found stopped (an agent restart while it was held) waits for the idle time too
        idle_stop = bool(w and can and p.pid and mp_idle.stopped(p.pid))
        try:
            while not done.is_set():
                if t.get("held") and can:  # paused by the owner: _shrink stops the encode for good at its next check
                    _signal(p, "SIGSTOP")
                    done.wait(1)
                    continue
                if can and not in_hours(t.get("hours")):  # outside the task's hours (1.35+): stopped until they come
                    t["hold"], t["paused"] = "hours", True
                    _signal(p, "SIGSTOP")
                    done.wait(20)
                    continue
                if can and self.profiling:  # a profile point runs (1.39+): stopped for its length, then on again
                    t["hold"], t["paused"] = "profiling", True
                    _signal(p, "SIGSTOP")
                    done.wait(1)
                    continue
                s = self._idle_settings()
                if w and can and s["on"]:
                    why = None if idle_stop else w.busy_now(s)
                    if why:
                        self.log(f"shrink: the computer is busy ({why}), the encode is stopped until it has been idle "
                                 f"for {s['idle_minutes']} min")
                    idle_stop = not w.ready(s) if idle_stop else bool(why)
                    if idle_stop:
                        t["hold"], t["paused"] = "busy", True
                        _signal(p, "SIGSTOP")
                        done.wait(2)
                        continue
                else:
                    idle_stop = False
                hold = self._hold(dev) if can else None
                if hold == "same_disk" and rate is not None and rate < SAME_DISK_FREE:
                    hold = None
                t["hold"] = hold
                t["paused"] = hold in ("watching", "conversion")
                if hold in ("watching", "conversion"):
                    _signal(p, "SIGSTOP")
                    done.wait(2)
                    continue
                run = SAME_DISK_DUTY[0] if hold == "same_disk" else 1.0
                _signal(p, "SIGCONT")
                done.wait(run)
                work[0] += run
                now = _read_bytes(p.pid)
                if now is not None and last is not None:
                    rate = (now - last) / run  # bytes read while it was allowed to run
                last = now
                if hold == "same_disk" and not done.is_set():
                    _signal(p, "SIGSTOP")
                    done.wait(SAME_DISK_DUTY[1])
        finally:
            if w and p.pid:
                w.release(p.pid)

    def _shrink_cmd(self, full, out, info, pr, enc="cpu", broken=(), to_h=None, aac="standard", loudness=False):
        v = info["video"]
        cap = self._cpu_cap()  # only when idle (1.37+): the processors it may use, for the encoder's thread count
        h = to_h or min(v.get("height") or pr.get("height", 0), pr.get("height", 1 << 16))
        h -= h % 2
        # even dimensions: old AVIs can be 351 px wide, and 4:2:0 HEVC/H.264 needs both even
        vf = f"scale=-2:{h}" if (v.get("height") or 0) > h else "scale=trunc(iw/2)*2:trunc(ih/2)*2"
        cmd = ["ffmpeg", "-hide_banner", "-nostdin", "-y", "-loglevel", "error", "-i", full, "-map", "0:v:0"]
        keep = _audio_keep(info, pr["audio"])
        for a in keep:
            cmd += ["-map", f"0:a:{a['index']}"]
        cmd += ["-map", "0:s?", "-map_chapters", "0"]
        if pr.get("copy"):
            cmd += ["-c:v", "copy"]
        elif pr.get("point"):  # 1.39+: the chosen encoder and speed; the card's input options as its codec has them
            pre, vfx = [], "format=yuv420p"
            if mp_tradeoff.family(pr["point"])["hw"]:
                pre, vfx = _gpu_input(pr.get("codec") or "hevc")
            cmd[6:6] = mp_media.input_pre(pre, full)
            cmd += ["-vf", f"{vf},{vfx}", *mp_tradeoff.args(pr["point"], pr["crf"], len(cap) if cap else None)]
        elif pr.get("codec") == "h264":  # old picture → H.264 (modernize, 1.16+)
            hw = mp_media.detect_encoder() if enc == "gpu" else None
            row = next((e for e in mp_media.ENCODERS if hw and e[0] == hw["encoder"] and hw.get("hw")), None)
            if row:
                name, _, pre, hvf, args = row
                args = list(args)
                for flag in ("-cq:v", "-qp", "-global_quality"):  # the quality chosen in the Encode task (1.35+)
                    if flag in args and pr.get("encode"):
                        args[args.index(flag) + 1] = str(pr["cq"])
                cmd[6:6] = mp_media.input_pre(pre, full)
                cmd += ["-vf", f"{vf},{hvf[len(mp_media._SCALE) + 1:]}", "-c:v", name, *args]  # its own scale left out
            else:
                cmd += ["-vf", f"{vf},format=yuv420p", "-c:v", "libx264", "-preset", "medium", "-crf", str(pr["crf"]),
                        "-profile:v", "high"]
        elif pr.get("codec") == "av1":  # the Encode task (1.35+)
            det = mp_media.detect_av1()
            e = det.get(enc) or det.get("cpu")
            if not e:
                raise TaskError(T("this server's ffmpeg has no AV1 encoder", "ffmpeg na tym serwerze nie ma kodera AV1"))
            pre, vfx, vargs = mp_media.av1_cmd(e, pr["cq"] if e["hw"] else pr["crf"], self.cfg.get("av1_preset"))
            cmd[6:6] = mp_media.input_pre(pre, full)
            cmd += ["-vf", f"{vf},{vfx}", *vargs]
            if e["encoder"] == "libsvtav1" and (lp := mp_idle.svt_lp(len(cap or ()))):
                cmd += ["-svtav1-params", f"lp={lp}"]  # fewer threads on the processors it is limited to (1.37+)
        elif enc == "gpu":
            pre, vfx, vargs = mp_media.hevc_cmd(mp_media.detect_hevc()["gpu"], pr["cq"])
            cmd[6:6] = mp_media.input_pre(pre, full)  # input options (e.g. the VAAPI device) go before -i
            cmd += ["-vf", f"{vf},{vfx}", *vargs]
        else:
            cmd += ["-vf", f"{vf},format=yuv420p", "-c:v", "libx265", "-preset", self.cfg.get("shrink_preset", "fast"),
                    "-crf", str(pr["crf"]), "-x265-params", "log-level=error" + (f":pools={len(cap)}" if cap else "")]
        if not pr.get("copy") and (pr.get("codec") or "hevc") == "hevc":
            cmd += ["-tag:v", "hvc1"]
        for n, a in enumerate(keep):
            how = _audio_codec(a, pr["audio"])
            if pr.get("loudness") or loudness:  # even loudness (Encode, 1.39+): every track, as Re-encode does
                multi = (a.get("channels") or 2) > 2
                cmd += [f"-filter:a:{n}", LOUDNORM, f"-c:a:{n}", "aac", f"-b:a:{n}", "384k" if multi else "192k"]
                continue
            if a["index"] in broken:
                # re-encoded (AAC plays everywhere); the gaps of the skipped frames are filled so the sound stays in sync.
                # 128k stereo: the damaged tracks are old MP3s of ~96-128k, and 192k grew the files by ~12 % for nothing
                multi = (a.get("channels") or 2) > 2
                how = ["aac", "-b:a", ("384k" if multi else "192k") if aac == "high" else ("256k" if multi else "128k")]
                cmd += [f"-filter:a:{n}", "aresample=async=1:first_pts=0"]
            cmd += [f"-c:a:{n}", *how]
        cmd += ["-c:s", "copy", "-max_muxing_queue_size", "4096", "-progress", "pipe:1", "-nostats", "-f", "matroska", out]
        return _nice(cmd)
