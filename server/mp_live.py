"""Casting with on-the-fly transcoding (agent 1.38+): a Chromecast that can't play a file gets HLS made while it plays.

The receiver gets a **VOD** playlist of the whole film (`#EXT-X-ENDLIST`, fixed SEG-second segments numbered from the
film's start), not ffmpeg's own EVENT playlist: Google's receiver treats any playlist without ENDLIST as live, starts it
at the live edge and only seeks inside the newest window. With a VOD list it shows the film's real length and time,
and seeking is the receiver's own. ffmpeg writes the segments (MPEG-TS, H.264 + AAC: what the Default Media Receiver
plays without extra load options) into a per-session directory under the cache, never next to the film:

- video is always encoded (the best H.264 encoder mp_media found: NVENC, VAAPI…; decoding of AV1 and other codecs the
  card can't do falls back to the processor), with a keyframe forced at every multiple of SEG seconds, so ffmpeg's
  segment n always starts at n·SEG in the film, whichever position a run started from (`-ss n·SEG`,
  `-start_number n`, `-output_ts_offset n·SEG`);
- audio: the one track mp_media.pick_audio picks (the same choice as "Prepare"), AAC stereo;
- a segment request that ffmpeg will reach soon waits for it; one further away (a seek past the transcoded part)
  restarts ffmpeg at that segment; segments already made stay (seeking back costs nothing);
- ffmpeg is stopped (SIGSTOP) when it is MAX_AHEAD seconds ahead of what the receiver asks for and goes on at
  RESUME_AHEAD, so a paused film doesn't keep a core busy or fill the disk; segments KEEP_BEHIND seconds behind the
  receiver are deleted;
- one session per server: a new one (another film, another audio track) ends the old one. A session ends on stop, after
  IDLE seconds without any request, or when its directory is found stale at agent start.

The ffmpeg run is detached (mp_detached: its own systemd scope), so an agent restart leaves it running: at start the
agent adopts a session whose directory saw activity in the last ADOPT_MAX seconds (its ticket URLs stay valid, tickets
are signed with the agent's stored secret) and removes the rest.
"""
import json
import math
import os
import secrets
import shutil
import signal
import sys
import threading
import time

import mp_detached
import mp_media
from mp_i18n import T

SEG = 4  # seconds per segment
START_READY = 3  # segments ready from the start position before a client loads the playlist (~12 s)
AHEAD_WAIT = 8  # a request this many segments past ffmpeg's head waits instead of restarting ffmpeg there
MAX_AHEAD = 300  # seconds ffmpeg may run ahead of the receiver before it is stopped
RESUME_AHEAD = 200
KEEP_BEHIND = 900  # seconds of segments kept behind the receiver
IDLE = 1800  # a session with no request for this long ends (a long pause on the TV included)
ADOPT_MAX = 600  # a session found at agent start is adopted when it was used this recently
WAIT = 25  # seconds a segment request waits for ffmpeg before answering 503 (the receiver retries)
MIN_FREE = 2 << 30  # bytes free on the cache disk to start a session
# a container length this far past the last full segment isn't a segment of its own: the length often runs a few ms
# past the last frame (a 420.008 s film had its last frame before 420), and ffmpeg makes no segment of that
TAIL = 0.5


class LiveError(Exception):
    def __init__(self, msg, status=409):
        super().__init__(msg)
        self.status = status


def base_dir():
    if sys.platform == "win32":
        return os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "magneticplayer", "cache", "live")
    return os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "magneticplayer", "live")


def seg_name(n):
    return f"s{n:05d}.ts"


def _priority(cmd):
    """Lower priority than playback elsewhere, but not idle: a live stream mustn't starve behind a torrent's disk
    writes the way an archive encode may (mp_tasks_common._nice uses nice 19 + the idle I/O class)."""
    if sys.platform != "win32":
        if shutil.which("ionice"):
            cmd = ["ionice", "-c", "2", "-n", "7", *cmd]
        if shutil.which("nice"):
            cmd = ["nice", "-n", "10", *cmd]
    return cmd


def encoder_args(name, args):
    """The encoder's arguments from mp_media.ENCODERS, tuned for streaming: a faster NVENC preset and a peak rate a
    Chromecast on Wi-Fi keeps up with."""
    out = list(args)
    if name == "h264_nvenc":
        out[out.index("-preset") + 1] = "p4"
        out[out.index("-maxrate") + 1] = "10M"
        out[out.index("-bufsize") + 1] = "20M"
        out += ["-forced-idr", "1"]
    elif "-maxrate" not in out and name not in ("h264_vaapi", "h264_qsv"):
        out += ["-maxrate", "10M", "-bufsize", "20M"]
    return out


def ffmpeg_cmd(full, enc_name, audio_index, start_seg, out_dir):
    """The ffmpeg run that writes segments start_seg, start_seg+1… of `full` into `out_dir`."""
    name, _label, pre, vf, args = next(e for e in mp_media.ENCODERS if e[0] == enc_name)
    at = start_seg * SEG
    cmd = ["ffmpeg", "-hide_banner", "-nostdin", "-y", "-loglevel", "error", *mp_media.input_pre(pre, full)]
    if at:
        cmd += ["-ss", str(at)]
    cmd += ["-i", full, "-map", "0:v:0"]
    if audio_index is not None:
        cmd += ["-map", f"0:a:{audio_index}"]
    cmd += ["-vf", vf, "-c:v", name, *encoder_args(name, args), "-g", "600",
            "-force_key_frames", f"expr:gte(t,n_forced*{SEG})"]
    if audio_index is not None:
        cmd += ["-c:a", "aac", "-b:a", "192k", "-ac", "2"]
    cmd += ["-sn", "-dn", "-max_muxing_queue_size", "4096",
            "-f", "hls", "-hls_time", str(SEG), "-hls_list_size", "0", "-hls_playlist_type", "event",
            "-hls_flags", "temp_file+independent_segments", "-start_number", str(start_seg),
            "-hls_segment_filename", os.path.join(out_dir, "s%05d.ts")]
    if at:
        cmd += ["-output_ts_offset", str(at)]
    cmd += ["-progress", "pipe:1", "-nostats", os.path.join(out_dir, "run.m3u8")]
    return _priority(cmd)


def _settled(path, quiet=0.3):
    """`path` once nothing has written to it for `quiet` seconds. ffmpeg 4.4 writes a whole TS segment at its end
    (seen: the file appears at its full size), but a reader could still meet the last milliseconds of that write."""
    try:
        age = time.time() - os.path.getmtime(path)
    except OSError:
        return path
    if age < quiet:
        time.sleep(quiet - age)
    return path


def _spawn_detached(session_dir, cmd, meta):
    return mp_detached.Detached.start(session_dir, cmd, meta, "ffmpeg")


class Session:
    def __init__(self, base, sid, d):
        self.id = sid
        self.dir = os.path.join(base, sid)
        self.full, self.title = d["full"], d.get("title") or os.path.basename(d["full"])
        self.duration = float(d["duration"])
        self.audio = d.get("audio")  # index among the film's audio tracks, or None (no audio)
        self.audio_desc = d.get("audio_desc")
        self.encoder = d.get("encoder")
        self.ref = d.get("ref") or {}
        self.start_seg = int(d.get("start_seg") or 0)
        self.created = d.get("created") or time.time()
        self.last = d.get("last") or time.time()
        self.last_req = d.get("last_req")  # the segment the receiver asked for last
        self.run_id, self.run_start = d.get("run_id"), int(d.get("run_start") or 0)
        self.head = self.run_start  # first segment the current run hasn't written yet
        self.proc = None
        self.stopped = False  # SIGSTOP sent (ffmpeg far enough ahead)
        self.error = d.get("error")  # kept in session.json: a session that failed is not adopted after a restart
        self.fails = []  # (time, segment) of runs that ended with an error
        self.run_at = 0.0  # when the current run started
        self.run_until = None  # the first segment already made past the current run's start (it ends there)
        self.eof = d.get("eof")  # first segment past the film's real end, when a run ended there short of `count`

    @property
    def count(self):
        return max(1, math.ceil((self.duration - TAIL) / SEG - 1e-6))

    @property
    def end(self):
        """One past the last segment that will exist."""
        return self.count if self.eof is None else min(self.eof, self.count)

    def seg_dur(self, n):
        return max(0.001, self.duration - n * SEG) if n == self.count - 1 else SEG

    def path(self, n):
        return os.path.join(self.dir, seg_name(n))

    def ready(self, n):
        return os.path.exists(self.path(n))

    def contiguous(self, n):
        """First segment from `n` that isn't there."""
        while n < self.end and self.ready(n):
            n += 1
        return n

    def running(self):
        return self.proc is not None and self.proc.poll() is None

    def save(self):
        d = {"full": self.full, "title": self.title, "duration": self.duration, "audio": self.audio,
             "audio_desc": self.audio_desc, "encoder": self.encoder, "ref": self.ref, "start_seg": self.start_seg,
             "created": self.created, "last": self.last, "last_req": self.last_req, "run_id": self.run_id,
             "run_start": self.run_start, "eof": self.eof, "error": self.error}
        tmp = os.path.join(self.dir, "session.json.tmp")
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(d, f, ensure_ascii=False)
            os.replace(tmp, os.path.join(self.dir, "session.json"))
        except OSError:
            pass


class Live:
    """The server's live transcode (at most one). `spawn(session_dir, cmd, meta)` starts ffmpeg and returns an object
    like mp_detached.Detached (poll, terminate, send_signal, err_tail, progress, id); tests pass a stub."""

    def __init__(self, log, base=None, spawn=None, clock=time.time, encoder=None, monitor=True):
        self.log = log
        self.base = base or base_dir()
        self.spawn = spawn or _spawn_detached
        self.clock = clock
        self.encoder = encoder or (lambda: mp_media.detect_encoder())
        self.lock = threading.RLock()
        self.session = None
        self.monitor = monitor
        self._thread = None
        self._adopt()

    # ---- agent start: adopt a fresh session, clear the rest
    def _adopt(self):
        try:
            names = sorted(os.listdir(self.base))
        except OSError:
            return
        found = []
        for n in names:
            d = os.path.join(self.base, n)
            try:
                with open(os.path.join(d, "session.json"), encoding="utf-8") as f:
                    found.append((json.load(f), n))
            except (OSError, ValueError):
                self._remove_dir(d)
        found.sort(key=lambda x: x[0].get("last") or 0, reverse=True)
        for i, (data, sid) in enumerate(found):
            fresh = (i == 0 and self.clock() - (data.get("last") or 0) < ADOPT_MAX and os.path.isfile(data.get("full") or "")
                     and not data.get("error"))  # a failed one would be reused with its broken segment and never start
            if not fresh:
                self._remove_dir(os.path.join(self.base, sid))
                continue
            s = Session(self.base, sid, data)
            if s.run_id:
                p = mp_detached.Detached.find(s.dir, s.run_id)
                if p is not None and p.poll() is None:
                    p.send_signal(signal.SIGCONT)  # it may have been stopped when the agent went down
                    s.proc = p
            s.head = s.contiguous(s.run_start)
            s.last = self.clock()
            self.session = s
            self.log("live: adopted session", sid, os.path.basename(s.full), "running" if s.proc else "idle")
            self._watch()

    def _remove_dir(self, d):
        for p in mp_detached.Detached.all(d):
            if p.poll() is None:
                p.terminate()
        shutil.rmtree(d, ignore_errors=True)

    # ---- sessions
    def start(self, full, title, info, audio_index=None, start=0.0, ref=None, audio_desc=None):
        """The session for `full` (the running one when it is the same film and audio track), with ffmpeg started at
        `start` seconds if that part isn't there yet."""
        enc = self.encoder()
        if not enc:
            raise LiveError(T("this server has no ffmpeg (install it: install-root.sh)",
                              "na tym serwerze nie ma ffmpeg (zainstaluj: install-root.sh)"), 501)
        dur = float(info.get("duration") or 0)
        if not info.get("video") or dur <= 0:
            raise LiveError(T("can't read the video's length or picture", "nie da się odczytać długości ani obrazu filmu"), 422)
        with self.lock:
            s = self.session
            if s and s.full == full and s.audio == audio_index and not s.error:
                s.last = self.clock()
                seg = min(int(max(0.0, start or 0) // SEG), s.count - 1)
                if not s.ready(seg):
                    self._ensure(s, seg)
                s.start_seg = seg
                s.last_req = None
                s.save()
                return self.status(s.id)
            if s:
                self._end(s, "replaced")
            os.makedirs(self.base, exist_ok=True)
            if shutil.disk_usage(self.base).free < MIN_FREE:
                raise LiveError(T("not enough disk space for the transcoded stream", "za mało miejsca na dysku na przekodowany strumień"), 507)
            sid = secrets.token_hex(8)
            os.makedirs(os.path.join(self.base, sid))
            seg = int(max(0.0, start or 0) // SEG)
            s = Session(self.base, sid, {"full": full, "title": title, "duration": dur, "audio": audio_index,
                                         "audio_desc": audio_desc, "encoder": enc["encoder"], "ref": ref or {},
                                         "start_seg": seg, "created": self.clock(), "last": self.clock()})
            s.start_seg = seg = min(seg, s.count - 1)
            self.session = s
            self._run(s, seg)
            self.log("live: session", sid, os.path.basename(full), f"from {seg * SEG}s", enc["encoder"])
            self._watch()
            return self.status(sid)

    def get(self, sid):
        with self.lock:
            s = self.session
            return s if s and s.id == sid else None

    def stop(self, sid=None):
        with self.lock:
            s = self.session
            if s and (sid is None or s.id == sid):
                self._end(s, "stopped")
                return True
            return False

    def _end(self, s, why):
        if s.proc is not None:
            s.proc.terminate()
            for _ in range(30):
                if s.proc.poll() is not None:
                    break
                time.sleep(0.1)
        shutil.rmtree(s.dir, ignore_errors=True)
        if self.session is s:
            self.session = None
        self.log("live: session", s.id, "ended:", why)

    def _run(self, s, seg):
        """(Re)starts ffmpeg at segment `seg`."""
        if s.proc is not None and s.proc.poll() is None:
            s.proc.terminate()
        s.error = None
        s.stopped = False
        cmd = ffmpeg_cmd(s.full, s.encoder, s.audio, seg, s.dir)
        s.proc = self.spawn(s.dir, cmd, {"session": s.id, "start": seg})
        s.run_id = getattr(s.proc, "id", None)
        s.run_start = s.head = seg
        s.run_at = self.clock()
        s.run_until = next((k for k in range(seg + 1, s.end) if s.ready(k)), None)
        s.save()

    def _ensure(self, s, n):
        """Segment `n` will come: ffmpeg is on its way there, or restarted at it."""
        if s.ready(n):
            return
        if s.running() and s.run_start <= n <= s.head + AHEAD_WAIT:
            self._resume(s)
            return
        recent = [t for t, seg in s.fails if seg == n and self.clock() - t < 30]
        if len(recent) >= 2:
            raise LiveError(s.error or T("the transcode keeps failing here", "przekodowanie ciągle tu się psuje"), 500)
        self.log("live: restart at", n * SEG, "s (", s.id, ")")
        self._run(s, n)

    def _resume(self, s):
        if s.stopped and s.proc is not None:
            s.proc.send_signal(signal.SIGCONT)
            s.stopped = False

    # ---- serving
    def playlist(self, sid):
        s = self.get(sid)
        if not s:
            return None
        s.last = self.clock()
        # the last segment may be up to SEG + TAIL long; the target is its length rounded (RFC 8216 4.3.3.1)
        target = max(SEG, int(s.seg_dur(s.count - 1) + 0.5))
        lines = ["#EXTM3U", "#EXT-X-VERSION:3", f"#EXT-X-TARGETDURATION:{target}", "#EXT-X-MEDIA-SEQUENCE:0",
                 "#EXT-X-PLAYLIST-TYPE:VOD", "#EXT-X-INDEPENDENT-SEGMENTS"]
        for n in range(s.count):
            lines += [f"#EXTINF:{s.seg_dur(n):.3f},", seg_name(n)]
        lines.append("#EXT-X-ENDLIST")
        return "\n".join(lines) + "\n"

    def segment(self, sid, n, wait=WAIT, step=0.2):
        """Path of segment `n` once it is there, or None (no such session/segment, or not made in time)."""
        with self.lock:
            s = self.get(sid)
            if not s or not 0 <= n < s.end:
                return None
            s.last = self.clock()
            s.last_req = n
            if not s.ready(n):
                self._ensure(s, n)
        end = time.time() + wait
        while time.time() < end:
            if s.ready(n):
                return _settled(s.path(n))
            with self.lock:
                if self.session is not s:
                    return None
                self._advance(s)
                # a seek elsewhere moved ffmpeg on: an old request doesn't pull it back (the receiver asks again)
                if not s.ready(n) and not (s.running() and s.run_start <= n <= s.head + AHEAD_WAIT):
                    return s.path(n) if s.ready(n) else None
            time.sleep(step)
        return _settled(s.path(n)) if s.ready(n) else None

    # ---- state
    def _advance(self, s):
        if s.head < s.run_start:
            s.head = s.run_start
        s.head = s.contiguous(s.head)
        if s.proc is not None and s.proc.poll() is not None:
            rc = s.proc.poll()
            if rc == 0 and s.head < s.count and (s.count - s.head) <= 2:
                # the film's frames ended a little before its stated length: no more segments will come
                s.eof = s.head
            elif s.head < s.count:  # an error, or an early clean exit (counts as one, so it can't loop)
                tail = "\n".join(s.proc.err_tail(5)).strip()
                s.error = tail[-300:] or T(f"ffmpeg exited with code {rc}", f"ffmpeg zakończył się kodem {rc}")
                s.fails.append((self.clock(), s.run_start))
                s.save()
                self.log("live: ffmpeg failed", s.id, rc, tail[-200:])
            if hasattr(s.proc, "remove"):
                s.proc.remove()  # its keeper's files; the segments stay
            s.proc = None

    def tick(self):
        """Once a second: follow ffmpeg, stop/resume it by how far ahead it is, delete old segments, end an idle
        session."""
        with self.lock:
            s = self.session
            if not s:
                return False
            if self.clock() - s.last > IDLE:
                self._end(s, "idle")
                return False
            self._advance(s)
            if s.running() and s.run_until is not None and s.contiguous(s.run_start) >= s.run_until:
                # the run reached segments a later run already made: it filled its gap, no need to make them again
                self.log("live: filled", s.run_start * SEG, "-", s.run_until * SEG, "s (", s.id, ")")
                s.proc.terminate()
                s.proc, s.stopped = None, False
            at = s.last_req if s.last_req is not None else s.start_seg
            gap = s.contiguous(at)
            if (s.last_req is not None and gap < s.end and (gap - at) * SEG < RESUME_AHEAD
                    and not any(seg == gap for _, seg in s.fails)
                    # a request still in flight from before a seek isn't a seek back: give a new run a moment
                    and not (s.running() and self.clock() - s.run_at < 15)):
                # the made part ends soon ahead of the receiver and ffmpeg isn't on its way there (a seek back left
                # a gap before a later run, or the run ended): make it before the receiver asks, not when it does
                try:
                    self._ensure(s, gap)
                except LiveError:
                    pass  # failing there: the receiver's own request reports it
            if s.running():
                ahead = (s.head - at) * SEG
                if not s.stopped and ahead > MAX_AHEAD and s.head > at:
                    s.proc.send_signal(signal.SIGSTOP)
                    s.stopped = True
                elif s.stopped and ahead < RESUME_AHEAD:
                    self._resume(s)
            keep = at - KEEP_BEHIND // SEG
            if keep > 0:
                for name in os.listdir(s.dir):
                    if name.startswith("s") and name.endswith(".ts") and name[1:-3].isdigit() and int(name[1:-3]) < keep:
                        try:
                            os.remove(os.path.join(s.dir, name))
                        except OSError:
                            pass
            s.save()
            return True

    def _watch(self):
        if not self.monitor or (self._thread and self._thread.is_alive()):
            return

        def loop():
            while True:
                time.sleep(1)
                try:
                    if not self.tick():
                        return
                except Exception as e:  # noqa: BLE001 (the monitor must not die on one bad tick)
                    self.log("live: monitor", repr(e))
        self._thread = threading.Thread(target=loop, daemon=True)
        self._thread.start()

    def status(self, sid=None):
        """{id, state, duration, start, position, ready_to, head, startable, speed, encoder, audio, error}; seconds
        are film time. `ready_to`: how far the transcoded part reaches, without a gap, from where the receiver is
        (its last segment request, else the start); `startable`: enough is ready to load the playlist."""
        with self.lock:
            s = self.session if sid is None else self.get(sid)
            if not s:
                return None
            self._advance(s)
            at = s.last_req if s.last_req is not None else s.start_seg
            end = s.contiguous(at)
            if s.error and not s.running():
                state = "error"
            elif s.running():
                state = "paused" if s.stopped else "running"
            else:
                state = "done" if end >= s.end else "idle"
            first = s.contiguous(s.start_seg)
            speed = None
            if s.running():
                sp = (s.proc.progress() or {}).get("speed", "") if hasattr(s.proc, "progress") else ""
                try:
                    speed = float(sp[:-1]) if sp.endswith("x") else None
                except ValueError:
                    speed = None
            return {"id": s.id, "state": state, "title": s.title, "duration": s.duration, "segment": SEG,
                    "start": s.start_seg * SEG, "position": at * SEG,
                    "ready_to": min(end * SEG, s.duration), "head": min(s.head * SEG, s.duration),
                    "startable": first - s.start_seg >= START_READY or first >= s.end,
                    "speed": speed, "encoder": mp_media.encoder_label({"encoder": s.encoder, "label": next(
                        (e[1] for e in mp_media.ENCODERS if e[0] == s.encoder), s.encoder)}),
                    "audio": s.audio_desc, "error": s.error if state == "error" else None}

    def for_file(self, full):
        """The session's status when it plays `full`, else None (for the probe)."""
        with self.lock:
            s = self.session
            return self.status(s.id) if s and s.full == full else None

    def busy(self):
        with self.lock:
            return bool(self.session and self.clock() - self.session.last < 300)
