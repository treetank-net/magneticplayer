"""Background encodes only when the computer is otherwise idle (agent 1.37+, `shrink_when_idle`).

A server that also runs other long jobs (builds, research, anything timed) gets its archive encodes only in the gaps:
- busy = a pause file exists (`shrink_pause_files`: the other job creates one while it runs), or, on Linux, processes
  other than the encode (and the agent itself, with its checks) used more than `shrink_busy_cores` (0.5) of a core
  averaged over the last minute (/proc/stat minus the excluded processes' utime+stime);
- an encode is stopped (SIGSTOP) as soon as the computer is busy, and goes on (SIGCONT) only after `shrink_idle_minutes`
  (15) of continuous idleness; a new file starts only after the same idle time;
- the encode never gets more than `shrink_max_cpus` logical processors (half of them by default): CPU affinity with
  `taskset`, whole cores first (both hyper-threads of a core), the core of cpu0 last.

One sample every SAMPLE seconds, and only while the setting is on. Other systems: pause files only.
"""
import collections
import os
import shutil
import sys
import threading
import time

SAMPLE = 5  # seconds between samples
WINDOW = 60  # seconds the processor load is averaged over
BUSY_CORES = 0.5  # default: others using more than half a core on average = busy
IDLE_MINUTES = 15
LINUX = sys.platform.startswith("linux")


def cpu_count():
    try:
        return len(os.sched_getaffinity(0))
    except (AttributeError, OSError):
        return os.cpu_count() or 1


def default_max_cpus(n=None):
    return max(1, (n or cpu_count()) // 2)


def read_busy_jiffies(path="/proc/stat"):
    """Processor time spent on anything but idle/iowait since boot, summed over all processors (clock ticks)."""
    with open(path) as f:
        for line in f:
            if line.startswith("cpu "):
                v = [int(x) for x in line.split()[1:]]
                # user nice system idle iowait irq softirq steal (guest time is already inside user/nice)
                return sum(v[:3]) + sum(v[5:8])
    raise OSError("no cpu line")


def read_procs(proc="/proc"):
    """{pid: (ppid, utime + stime, state)} of every process (clock ticks; all threads of a process included)."""
    out = {}
    try:
        names = os.listdir(proc)
    except OSError:
        return out
    for n in names:
        if not n.isdigit():
            continue
        try:
            with open(os.path.join(proc, n, "stat")) as f:
                s = f.read()
        except OSError:
            continue  # ended meanwhile
        rest = s[s.rfind(")") + 2:].split()
        try:
            out[int(n)] = (int(rest[1]), int(rest[11]) + int(rest[12]), rest[0])
        except (IndexError, ValueError):
            continue
    return out


def tree(procs, roots):
    """The roots and all their descendants that exist in `procs`."""
    kids = collections.defaultdict(list)
    for pid, (ppid, _, _) in procs.items():
        kids[ppid].append(pid)
    out, todo = set(), [r for r in roots if r in procs]
    while todo:
        p = todo.pop()
        if p in out:
            continue
        out.add(p)
        todo.extend(kids.get(p, ()))
    return out


def stopped(pid, proc="/proc"):
    """The process is stopped (SIGSTOP) now."""
    try:
        with open(os.path.join(proc, str(pid), "stat")) as f:
            s = f.read()
        return s[s.rfind(")") + 2:].split()[0] in ("T", "t")
    except (OSError, IndexError):
        return False


def _siblings(cpu, sysfs="/sys/devices/system/cpu"):
    """Logical processors sharing a core with `cpu` (itself included)."""
    try:
        with open(os.path.join(sysfs, f"cpu{cpu}", "topology", "thread_siblings_list")) as f:
            txt = f.read().strip()
    except OSError:
        return {cpu}
    out = set()
    for part in txt.split(","):
        a, _, b = part.partition("-")
        try:
            out.update(range(int(a), int(b or a) + 1))
        except ValueError:
            return {cpu}
    return out or {cpu}


def pick_cpus(n, allowed=None, siblings=_siblings):
    """`n` logical processors for an encode, whole cores first, highest cores first (cpu0's core, which serves
    most interrupts and the desktop, last); None when `n` covers them all (no limit needed)."""
    allowed = sorted(allowed if allowed is not None else os.sched_getaffinity(0))
    if n >= len(allowed):
        return None
    cores, seen = [], set()
    for c in allowed:
        if c in seen:
            continue
        core = sorted(siblings(c) & set(allowed)) or [c]
        seen.update(core)
        cores.append(core)
    cores.sort(key=lambda core: -core[0])
    out = []
    for core in cores:
        out.extend(core[:n - len(out)])
        if len(out) >= n:
            break
    return sorted(out)


def limit_cmd(cmd, cpus):
    """The command run on the given processors only (Linux `taskset`); unchanged without a limit or taskset."""
    if not cpus or not LINUX or not shutil.which("taskset"):
        return cmd
    return ["taskset", "-c", ",".join(str(c) for c in cpus), *cmd]


def svt_lp(n):
    """SVT-AV1's level of parallelism (`lp`, 1-6 in SVT-AV1 2.0+; its own choice is 4 on 8 logical processors) for
    an encode limited to `n` processors: fewer threads than processors to fight over. None = SVT-AV1 decides."""
    if not n:
        return None
    return 1 if n <= 1 else 2 if n <= 3 else 3 if n <= 6 else None


class IdleWatch:
    """Watches whether the computer is idle. `settings()` → {"on", "idle_minutes", "pause_files", "busy_cores"}."""

    def __init__(self, settings, clock=time.time, busy_reader=read_busy_jiffies, procs_reader=read_procs,
                 hz=None, cpu=None):
        self.settings, self.clock = settings, clock
        self.busy_reader, self.procs_reader = busy_reader, procs_reader
        if cpu is None:
            cpu = LINUX and os.path.exists("/proc/stat")
        self.cpu = cpu  # the processor part (Linux); elsewhere pause files only
        try:
            self.hz = hz or os.sysconf("SC_CLK_TCK")
        except (AttributeError, ValueError, OSError):
            self.hz = 100
        self.lock = threading.Lock()
        self.roots = {os.getpid()}  # the agent itself (its probes and decode checks) never makes the computer busy
        self.encodes = set()  # pids of running encodes (their whole process trees are left out)
        self.reset()

    def reset(self):
        with self.lock:
            self.samples = collections.deque()  # (time, seconds, others' ticks)
            self.prev = None  # (time, busy ticks, {excluded pid: ticks})
            self.last_busy = self.clock()  # unknown history counts as busy until proven idle
            self.on = False

    # ---- what the encode loop asks

    def exclude(self, pid):
        if pid:
            with self.lock:
                self.encodes.add(pid)

    def release(self, pid):
        with self.lock:
            self.encodes.discard(pid)

    def pause_file(self, s=None):
        """The first pause file that exists, or None."""
        for p in (s or self.settings()).get("pause_files") or []:
            try:
                if os.path.exists(p):
                    return p
            except (OSError, ValueError):
                continue
        return None

    def others_cores(self):
        """Processors used by everything else, averaged over the last WINDOW seconds (None before two samples)."""
        with self.lock:
            if not self.samples:
                return None
            secs = sum(s[1] for s in self.samples)
            ticks = sum(s[2] for s in self.samples)
        return ticks / self.hz / secs if secs > 0 else None

    def busy_now(self, s=None):
        """Why the computer is busy now ("pause_file", "cpu") or None."""
        s = s or self.settings()
        if self.pause_file(s):
            return "pause_file"
        c = self.others_cores()
        if c is not None and c > float(s.get("busy_cores") or BUSY_CORES):
            return "cpu"
        return None

    def idle_for(self):
        """Seconds since the computer was last seen busy (since the setting was turned on, at most)."""
        return max(0.0, self.clock() - self.last_busy)

    def ready(self, s=None):
        """An encode may start or go on after a stop: idle now and for `idle_minutes`."""
        s = s or self.settings()
        if self.busy_now(s):
            self.last_busy = self.clock()
            return False
        return self.idle_for() >= 60 * float(s.get("idle_minutes", IDLE_MINUTES))

    # ---- sampling

    def sample(self):
        """One sample (every SAMPLE seconds from the loop; tests call it directly)."""
        s = self.settings()
        if not s.get("on"):
            if self.on:
                self.reset()
            return
        if not self.on:
            self.reset()
            self.on = True
        if self.cpu:
            try:
                total = self.busy_reader()
                procs = self.procs_reader()
            except (OSError, ValueError):
                total, procs = None, None
            if total is not None:
                now = self.clock()
                with self.lock:
                    roots = self.roots | self.encodes
                ex = {p: procs[p][1] for p in tree(procs, roots)}
                with self.lock:
                    if self.prev:
                        t0, total0, ex0 = self.prev
                        dt = now - t0
                        # an excluded process new since the last sample counts from its start (it began inside it)
                        mine = sum(v - ex0.get(p, 0) for p, v in ex.items() if v >= ex0.get(p, 0))
                        others = max(0, (total - total0) - mine)
                        if dt > 0:
                            self.samples.append((now, dt, others))
                        while self.samples and now - self.samples[0][0] >= WINDOW:
                            self.samples.popleft()
                    self.prev = (now, total, ex)
        if self.busy_now(s):
            self.last_busy = self.clock()

    def loop(self, stop=None):
        while not (stop and stop.is_set()):
            try:
                self.sample()
            except Exception:  # noqa: BLE001 — a bad sample must not end the watch
                pass
            time.sleep(SAMPLE)

    def start(self):
        threading.Thread(target=self.loop, daemon=True).start()
        return self
