"""Non-destructive checks and source diagnostics."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from mp_tasks_common import TaskError, _decode_damage, _ffmpeg_reason, _Cancelled
from mp_tasks_shrink import ShrinkMixin
from mp_tasks_jobs import JobsMixin


class Verify(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.file = Path(tmp.name, "film.mp4")
        self.file.write_bytes(b"placeholder")
        self.worker = ShrinkMixin()
        self.worker._root_path = lambda rid: tmp.name
        self.worker._cpu_cap = lambda: None
        self.worker.cancel_ev = threading.Event()

    def item(self):
        st = self.file.stat()
        return dict(root_id="films", path=self.file.name, size=st.st_size, mtime=int(st.st_mtime))

    def test_scoped_plan_includes_unprobeable_files(self):
        jobs = JobsMixin()
        jobs._matcher = mock.Mock(return_value="scope")
        jobs._plan = lambda kind, run, m: run({})
        jobs._plan_facts = mock.Mock(return_value=[(dict(id="films", index=0, name="Films"),
                                                  dict(self.item(), rel=self.file.name), str(self.file))])
        plan = jobs.plan_verify({"roots": []})
        self.assertEqual(plan["items"][0]["op"], "verify")
        self.assertEqual(plan["bytes"], self.file.stat().st_size)
        self.assertFalse(jobs._plan_facts.call_args.kwargs["probe"])

    def test_repeated_message(self):
        lines = ["[aac @ 0x1234] channel element 0.0 is not allocated",
                 "[h264 @ 0x1234] Invalid NAL unit size (0 > 1786).",
                 "    Last message repeated 7 times", "Conversion failed!"]
        self.assertEqual(_decode_damage(lines), "both")
        self.assertIn("Invalid NAL", _ffmpeg_reason(lines, 1))
        self.assertNotIn("repeated", _ffmpeg_reason(lines[-2:], 1))
        self.assertIsNone(_decode_damage(["[libsvtav1] encoder failed", "No space left on device"]))

    def test_result_classification(self):
        for log, fails in [("[null @ 0x1] non monotonically increasing dts", False),
                           ("[vist#0:0/h264 @ 0x1] Error submitting packet to decoder: Invalid data", True),
                           ("Unknown decoder", True)]:
            self.worker._check_run = mock.Mock(return_value=subprocess.CompletedProcess([], 0, "", log))
            if fails:
                with self.assertRaises(TaskError):
                    self.worker._verify_source(self.item(), {})
            else:
                self.worker._verify_source(self.item(), {})
            self.assertIsNone(self.worker._check_run.call_args.args[2])

    @mock.patch("mp_tasks_shrink.mp_media.probe", return_value={"duration": 12})
    @mock.patch("mp_tasks_shrink.mp_detached.Detached.find")
    def test_successful_encoder_does_not_replace_damaged_source(self, find, probe):
        part = self.file.with_name(".film.mp-shrink.part.mkv")
        part.write_bytes(b"partial output")
        proc = find.return_value
        proc.meta = {"part": str(part)}
        proc.poll.return_value = proc.returncode = 0
        proc.err_tail.return_value = ["[h264 @ 0x1234] Invalid NAL unit size (0 > 1786).",
                                      "Last message repeated 7 times"]
        w = self.worker
        w.encodes = str(self.file.parent)
        w.lock = threading.Lock()
        w._inside = mock.Mock(return_value=False)
        w._torrents = w.log = w._govern = mock.Mock()
        with self.assertRaisesRegex(TaskError, "video|obraz"):
            w._shrink(dict(self.item(), profile="same", job="existing"), mock.Mock(), {})
        self.assertFalse(part.exists())
        self.assertEqual(self.file.read_bytes(), b"placeholder")
        probe.assert_called_once_with(str(self.file))

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg unavailable")
    def test_real_decode_and_cancel_preserve_input(self):
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=128x96:d=1",
                        "-f", "lavfi", "-i", "sine=d=1", "-c:v", "mpeg4", "-c:a", "aac",
                        "-y", str(self.file)], check=True)
        data = self.file.read_bytes()
        self.worker._verify_source(self.item(), {})
        self.worker.cancel_ev.set()
        with self.assertRaises(_Cancelled):
            self.worker._verify_source(self.item(), {})
        self.assertEqual(self.file.read_bytes(), data)
        self.worker.cancel_ev.clear()
        self.file.write_bytes(data[:len(data)//2])
        with self.assertRaises(TaskError):
            self.worker._verify_source(self.item(), {})
        self.assertEqual(self.file.read_bytes(), data[:len(data)//2])
