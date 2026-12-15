"""Background encodes only when the computer is idle (agent 1.37+): busy detection, the idle time before going on,
the processor limit and the settings."""
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import mp_idle  # noqa: E402
import mp_media  # noqa: E402
import mp_tasks_jobs  # noqa: E402
import mp_tasks_shrink  # noqa: E402
from mp_tasks_common import TaskError  # noqa: E402

HZ = 100
ENC = 4242  # the encode's pid in the stub process table


class Machine:
    """A fake /proc: total busy ticks, and a process table {pid: (ppid, ticks, state)}."""

    def __init__(self):
        self.now, self.total = 1000.0, 0
        self.procs = {1: (0, 0, "S"), os.getpid(): (1, 0, "S")}

    def run(self, secs, others=0.0, encode=0.0, agent=0.0):
        """`secs` seconds pass with that many cores used by others, the encode and the agent."""
        self.now += secs
        add = lambda pid, cores: self.procs.__setitem__(  # noqa: E731
            pid, (self.procs[pid][0], self.procs[pid][1] + int(cores * secs * HZ), self.procs[pid][2]))
        if ENC in self.procs:
            add(ENC, encode)
        add(os.getpid(), agent)
        self.total += int((others + encode + agent) * secs * HZ)


def watch(m, **s):
    settings = {"on": True, "idle_minutes": 15, "pause_files": [], "busy_cores": 0.5} | s
    w = mp_idle.IdleWatch(lambda: settings, clock=lambda: m.now, busy_reader=lambda: m.total,
                          procs_reader=lambda: dict(m.procs), hz=HZ, cpu=True)
    return w, settings


def tick(w, m, n, **load):
    for _ in range(n):
        m.run(mp_idle.SAMPLE, **load)
        w.sample()


class Busy(unittest.TestCase):
    def test_the_encode_itself_doesnt_count(self):
        m = Machine()
        m.procs[ENC] = (1, 0, "R")
        w, _ = watch(m)
        w.exclude(ENC)
        tick(w, m, 13, encode=4.0, agent=0.2, others=0.1)
        self.assertAlmostEqual(w.others_cores(), 0.1, places=2)
        self.assertIsNone(w.busy_now())

    def test_a_child_of_the_encode_doesnt_count_either(self):
        m = Machine()
        m.procs[ENC] = (1, 0, "R")
        m.procs[ENC + 1] = (ENC, 0, "R")
        w, _ = watch(m)
        w.exclude(ENC)
        w.sample()
        m.now += 60
        m.procs[ENC + 1] = (ENC, 3 * 60 * HZ, "R")
        m.total += 3 * 60 * HZ
        w.sample()
        self.assertIsNone(w.busy_now())

    def test_other_load_is_busy_averaged_over_a_minute(self):
        m = Machine()
        w, _ = watch(m)
        tick(w, m, 13, others=0.1)
        self.assertIsNone(w.busy_now())
        tick(w, m, 2, others=1.0)  # 10 s of one core: the minute's average is still under half a core
        self.assertIsNone(w.busy_now())
        tick(w, m, 6, others=1.0)  # 40 s of one core: over it
        self.assertEqual(w.busy_now(), "cpu")

    def test_without_the_encode_registered_it_counts(self):
        m = Machine()
        m.procs[ENC] = (1, 0, "R")
        w, _ = watch(m)
        tick(w, m, 13, encode=4.0)
        self.assertEqual(w.busy_now(), "cpu")

    def test_threshold_is_a_setting(self):
        m = Machine()
        w, s = watch(m, busy_cores=1.5)
        tick(w, m, 13, others=1.0)
        self.assertIsNone(w.busy_now())
        s["busy_cores"] = 0.5
        self.assertEqual(w.busy_now(), "cpu")

    def test_pause_file(self):
        m = Machine()
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "research.running")
            w, _ = watch(m, pause_files=[f])
            tick(w, m, 13)
            self.assertIsNone(w.busy_now())
            open(f, "w").close()
            self.assertEqual(w.busy_now(), "pause_file")  # at once, no sample needed

    def test_no_processor_check_elsewhere(self):
        m = Machine()
        w, _ = watch(m)
        w.cpu = False
        tick(w, m, 13, others=8.0)
        self.assertIsNone(w.busy_now())


class Hysteresis(unittest.TestCase):
    def test_goes_on_only_after_the_idle_minutes(self):
        m = Machine()
        w, s = watch(m, idle_minutes=2)
        tick(w, m, 1)
        self.assertFalse(w.ready())  # just turned on: the history is unknown, it waits the idle time first
        tick(w, m, 24)  # 2 minutes idle
        self.assertTrue(w.ready())
        tick(w, m, 12, others=2.0)  # a minute of load: busy
        self.assertEqual(w.busy_now(), "cpu")
        self.assertFalse(w.ready())
        tick(w, m, 13)  # the load ended: the minute's average drops, but the idle time starts only then
        self.assertIsNone(w.busy_now())
        self.assertFalse(w.ready())
        tick(w, m, 24)
        self.assertTrue(w.ready())

    def test_a_short_load_restarts_the_idle_time(self):
        m = Machine()
        w, s = watch(m, idle_minutes=1)
        tick(w, m, 13)
        self.assertTrue(w.ready())
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "busy")
            s["pause_files"] = [f]
            open(f, "w").close()
            tick(w, m, 1)
            self.assertFalse(w.ready())
            os.rename(f, f + ".old")
            tick(w, m, 6)  # 30 s
            self.assertFalse(w.ready())
            tick(w, m, 7)
            self.assertTrue(w.ready())

    def test_turning_it_off_forgets(self):
        m = Machine()
        w, s = watch(m, idle_minutes=0)
        tick(w, m, 3)
        s["on"] = False
        w.sample()
        self.assertFalse(w.on)
        self.assertFalse(w.samples)


class Cpus(unittest.TestCase):
    # i7-6700: 4 cores, cpu N and N+4 share a core
    SIB = staticmethod(lambda c: {c % 4, c % 4 + 4})

    def test_whole_cores_from_the_top(self):
        self.assertEqual(mp_idle.pick_cpus(4, range(8), self.SIB), [2, 3, 6, 7])
        self.assertEqual(mp_idle.pick_cpus(2, range(8), self.SIB), [3, 7])
        self.assertEqual(mp_idle.pick_cpus(3, range(8), self.SIB), [2, 3, 7])
        self.assertEqual(mp_idle.pick_cpus(1, range(8), self.SIB), [3])

    def test_no_limit_when_it_covers_all(self):
        self.assertIsNone(mp_idle.pick_cpus(8, range(8), self.SIB))

    def test_no_hyperthreads(self):
        self.assertEqual(mp_idle.pick_cpus(2, range(4), lambda c: {c}), [2, 3])

    def test_taskset(self):
        with mock.patch.object(mp_idle, "LINUX", True), mock.patch.object(mp_idle.shutil, "which", return_value="/usr/bin/taskset"):
            self.assertEqual(mp_idle.limit_cmd(["ffmpeg"], [2, 3, 6, 7]), ["taskset", "-c", "2,3,6,7", "ffmpeg"])
            self.assertEqual(mp_idle.limit_cmd(["ffmpeg"], None), ["ffmpeg"])

    def test_svt_level(self):
        self.assertEqual([mp_idle.svt_lp(n) for n in (0, 1, 2, 4, 6, 8)], [None, 1, 2, 3, 3, None])


class Runner(mp_tasks_shrink.ShrinkMixin):
    def __init__(self, cfg=None):
        self.cfg = cfg or {}
        self.saved = 0

    def save_cfg(self):
        self.saved += 1

    def encoders(self, codec="hevc"):
        return []

    def encoder_auto(self, codec="hevc"):
        return "cpu"


INFO = {"duration": 60, "audio": [], "video": {"codec": "h264", "height": 1080}}
SVT = {"cpu": {"encoder": "libsvtav1", "label": "SVT-AV1", "hw": False, "pre": [], "vf": "format=yuv420p", "args": []}}


class Command(unittest.TestCase):
    def cmd(self, codec, cfg):
        pr = mp_tasks_shrink._item_profile({"profile": "same", "q": mp_tasks_jobs.ENCODE_Q[codec]["balanced"],
                                            "to_codec": codec})
        with mock.patch.object(mp_media, "detect_av1", return_value=SVT), \
                mock.patch.object(mp_idle, "LINUX", True), \
                mock.patch.object(mp_idle, "cpu_count", return_value=8), \
                mock.patch.object(mp_idle, "pick_cpus", side_effect=lambda n: list(range(8 - n, 8))):
            return Runner(cfg)._shrink_cmd("in.mkv", "out.mkv", INFO, pr, "cpu")

    def test_svt_threads_follow_the_limit(self):
        c = self.cmd("av1", {"shrink_when_idle": True, "shrink_max_cpus": 4})
        self.assertEqual(c[c.index("-svtav1-params") + 1], "lp=3")
        self.assertNotIn("-svtav1-params", self.cmd("av1", {}))

    def test_x265_pools(self):
        c = self.cmd("hevc", {"shrink_when_idle": True})  # default: half of 8
        self.assertEqual(c[c.index("-x265-params") + 1], "log-level=error:pools=4")
        c = self.cmd("hevc", {})
        self.assertEqual(c[c.index("-x265-params") + 1], "log-level=error")

    def test_cap_only_when_idle_mode_is_on(self):
        with mock.patch.object(mp_idle, "LINUX", True), mock.patch.object(mp_idle, "cpu_count", return_value=8), \
                mock.patch.object(mp_idle, "pick_cpus", side_effect=lambda n: list(range(8 - n, 8))):
            self.assertIsNone(Runner({"shrink_max_cpus": 2})._cpu_cap())
            self.assertEqual(Runner({"shrink_when_idle": True, "shrink_max_cpus": 2})._cpu_cap(), [6, 7])


class Settings(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(mp_idle, "cpu_count", return_value=8)
        p.start()
        self.addCleanup(p.stop)

    def test_defaults(self):
        c = Runner().shrink_config()
        self.assertEqual((c["when_idle"], c["idle_minutes"], c["pause_files"], c["max_cpus"], c["cpus"]),
                         (False, 15, [], 4, 8))

    def test_set_and_reset(self):
        r = Runner()
        c = r.set_shrink_config({"when_idle": True, "idle_minutes": 1, "max_cpus": 2,
                                 "pause_files": ["/tmp/x/../research.running", "/tmp/research.running"]})
        self.assertEqual((c["when_idle"], c["idle_minutes"], c["max_cpus"], c["pause_files"]),
                         (True, 1, 2, ["/tmp/research.running"]))
        self.assertEqual(r.cfg["shrink_max_cpus"], 2)
        c = r.set_shrink_config({"when_idle": False, "idle_minutes": None, "max_cpus": None, "pause_files": []})
        self.assertEqual((c["when_idle"], c["idle_minutes"], c["max_cpus"], c["pause_files"]), (False, 15, 4, []))
        self.assertFalse({"shrink_when_idle", "shrink_idle_minutes", "shrink_max_cpus", "shrink_pause_files"} & set(r.cfg))

    def test_bad_values_change_nothing(self):
        r = Runner()
        for b in ({"when_idle": "yes"}, {"idle_minutes": -1}, {"idle_minutes": 2000}, {"idle_minutes": 1.5},
                  {"max_cpus": 0}, {"max_cpus": 9}, {"max_cpus": True}, {"pause_files": "x"},
                  {"pause_files": ["relative/file"]}, {"pause_files": ["/a\0b"]}, {"pause_files": ["/x"] * 21},
                  {"busy_cores": 0}, {"when_idle": True, "max_cpus": 99}):
            with self.subTest(b=b), self.assertRaises(TaskError):
                r.set_shrink_config(b)
        self.assertEqual(r.cfg, {})
        self.assertEqual(r.saved, 0)


class Stopped(unittest.TestCase):
    def test_reads_the_state(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "7"))
            with open(os.path.join(d, "7", "stat"), "w") as f:
                f.write("7 (ffmpeg (x)) T 1 7 7 0 -1 0 0 0 0 0 100 20 0 0 39 19 4 0")
            self.assertTrue(mp_idle.stopped(7, d))
            self.assertEqual(mp_idle.read_procs(d), {7: (1, 120, "T")})
            self.assertFalse(mp_idle.stopped(8, d))


if __name__ == "__main__":
    unittest.main()
