"""Installing codecs for the agent (agent 1.41+, mp_codecs): picking the build from a release listing, download with
resume and checksum, unpacking only what is needed, the encoder check, PATH, the card check and removing it. A local
HTTP server stands in for GitHub; the "ffmpeg" in the archive is a shell script that prints encoder lists."""
import hashlib
import io
import json
import os
import sys
import tarfile
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import mp_codecs  # noqa: E402
from mp_core import ApiError  # noqa: E402

FULL = """#!/bin/sh
case "$2" in
  -version) echo "ffmpeg version n8.1.4-test Copyright";;
  -encoders) printf ' V....D libx264              x264\\n V..... libsvtav1            SVT-AV1\\n';;
  -filters) printf ' .. libvmaf           VV->V      VMAF\\n';;
esac
"""
NO_VMAF = FULL.replace("libvmaf", "psnr")
BRANCH = {(8, 1): "ffmpeg-n8.1.4-41-gabc-linux64-gpl-8.1", (9, 1): "ffmpeg-n9.1.2-7-gdef-linux64-gpl-9.1"}


def make_tar(top, script):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:xz") as tf:
        for name, data, mode in ((f"{top}/bin/ffmpeg", script, 0o755), (f"{top}/bin/ffprobe", script, 0o755),
                                 (f"{top}/bin/ffplay", "#!/bin/sh\n", 0o755), (f"{top}/LICENSE.txt", "GPL", 0o644),
                                 (f"{top}/doc/ffmpeg.html", "<html>", 0o644)):
            b = data.encode()
            ti = tarfile.TarInfo(name)
            ti.size, ti.mode = len(b), mode
            tf.addfile(ti, io.BytesIO(b))
    return buf.getvalue()


class Fake:
    """GitHub: the release listing, checksums and assets (with Range), counting requests."""

    def __init__(self, scripts=None, bad_sum=False, digest=True):
        self.files, self.hits, self.ranges = {}, [], []
        self.drop_after = None  # break the first asset download after this many bytes
        scripts = scripts or {(8, 1): FULL, (9, 1): FULL}
        assets, sums = [], []
        for br, script in scripts.items():
            top = BRANCH[br]
            data = make_tar(top, script)
            name = top + ".tar.xz"
            self.files["/" + name] = data
            h = hashlib.sha256(data).hexdigest()
            sums.append(f"{'0' * 64 if bad_sum else h}  {name}")
            assets.append({"name": name, "size": len(data), "browser_download_url": None,
                           **({"digest": "sha256:" + h} if digest else {})})
        assets.append({"name": "ffmpeg-n8.1.4-41-gabc-win64-gpl-8.1.zip", "size": 1, "browser_download_url": None})
        assets.append({"name": "ffmpeg-n8.1.4-41-gabc-linux64-gpl-shared-8.1.tar.xz", "size": 1, "browser_download_url": None})
        self.files["/checksums.sha256"] = ("\n".join(sums) + "\n").encode()
        assets.append({"name": "checksums.sha256", "size": 1, "browser_download_url": None})
        self.assets = assets
        fake = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                fake.hits.append(self.path)
                if self.path == "/releases":
                    body = json.dumps(fake.listing()).encode()
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                data = fake.files.get(self.path)
                if data is None:
                    self.send_response(404)
                    self.end_headers()
                    return
                start = 0
                rng = self.headers.get("Range")
                if rng:
                    start = int(rng.split("=")[1].split("-")[0])
                    fake.ranges.append(start)
                    self.send_response(206)
                    self.send_header("Content-Range", f"bytes {start}-{len(data) - 1}/{len(data)}")
                else:
                    self.send_response(200)
                body = data[start:]
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                if fake.drop_after and self.path.endswith(".tar.xz"):
                    n, fake.drop_after = fake.drop_after, None
                    self.wfile.write(body[:n])
                    self.wfile.flush()
                    self.connection.close()
                    return
                self.wfile.write(body)

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.base = f"http://127.0.0.1:{self.srv.server_address[1]}"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def listing(self):
        assets = [dict(a, browser_download_url=f"{self.base}/{a['name']}") for a in self.assets]
        return [{"tag_name": "latest", "assets": assets},
                {"tag_name": "autobuild-2026-12-16-13-58", "assets": assets},
                {"tag_name": "autobuild-2026-12-15-13-58", "assets": assets}]

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()


@unittest.skipUnless(sys.platform.startswith("linux"), "Linux only")
class Install(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = os.path.join(self.tmp.name, "opt", "ffmpeg-svt")
        self.path = os.environ.get("PATH", "")
        self.changed = 0
        self.fake = None
        m = mock.patch.object(mp_codecs, "target", return_value="linux64")
        m.start()
        self.addCleanup(m.stop)

    def tearDown(self):
        os.environ["PATH"] = self.path
        if self.fake:
            self.fake.close()
        self.tmp.cleanup()

    def codecs(self, card=None, **kw):
        self.fake = self.fake or Fake(**kw)

        def changed():
            self.changed += 1
        return mp_codecs.Codecs(lambda *a: None, on_change=changed, card_check=card, base=self.base,
                                api_url=self.fake.base + "/releases")

    def wait(self, c):
        for _ in range(300):
            if not (c.thread and c.thread.is_alive()):
                return c.status()
            time.sleep(0.05)
        self.fail("install didn't end")

    def test_pick_assets(self):
        f = Fake()
        try:
            rel, sums, assets = mp_codecs.pick_assets(f.listing(), "linux64")
        finally:
            f.close()
        self.assertEqual(rel, "autobuild-2026-12-16-13-58")  # dated, not the moving "latest"
        self.assertTrue(sums.endswith("/checksums.sha256"))
        self.assertEqual([a["branch"] for a in assets], [(9, 1), (8, 1)])  # newest branch first, no shared/win/master
        self.assertEqual(len(assets[0]["digest"]), 64)
        self.assertIsNone(mp_codecs.pick_assets([{"tag_name": "autobuild-x", "assets": []}], "linux64"))

    def test_checksum_of(self):
        t = "ab" * 32 + "  a.tar.xz\n" + "cd" * 32 + " *b.tar.xz\n"
        self.assertEqual(mp_codecs.checksum_of(t, "b.tar.xz"), "cd" * 32)
        self.assertIsNone(mp_codecs.checksum_of(t, "c.tar.xz"))

    def test_install_and_remove(self):
        c = self.codecs()
        before = c.status()
        self.assertTrue(before["supported"])
        self.assertTrue(before["can_install"])
        self.assertIsNone(before["installed"])
        c.action({"action": "install"})
        s = self.wait(c)
        self.assertEqual(s["job"]["state"], "done", s["job"])
        self.assertEqual(s["job"]["progress"], 100)
        self.assertEqual(s["installed"]["by"], "agent")
        self.assertTrue(s["installed"]["active"])
        self.assertTrue(s["ffmpeg"]["local"])
        self.assertTrue(s["ffmpeg"]["svtav1"] and s["ffmpeg"]["vmaf"])
        self.assertEqual(s["missing"], [])
        self.assertEqual(s["installed"]["asset"], BRANCH[(9, 1)] + ".tar.xz")
        self.assertEqual(self.changed, 1)
        self.assertEqual(os.environ["PATH"].split(os.pathsep)[0], os.path.join(self.base, "bin"))
        top = os.path.join(self.base, BRANCH[(9, 1)])
        self.assertEqual(sorted(os.listdir(top)), ["LICENSE.txt", "bin"])
        self.assertEqual(sorted(os.listdir(os.path.join(top, "bin"))), ["ffmpeg", "ffprobe"])  # no ffplay, no docs
        self.assertEqual(os.listdir(os.path.join(self.base, "dl")), [])  # the archive is gone after the install
        # a restart finds it again
        os.environ["PATH"] = self.path
        c2 = mp_codecs.Codecs(lambda *a: None, base=self.base)
        c2.use_at_start()
        self.assertEqual(os.environ["PATH"].split(os.pathsep)[0], os.path.join(self.base, "bin"))
        # removed: PATH and the folder
        s = c.action({"action": "remove"})
        self.assertIsNone(s["installed"])
        self.assertFalse(os.path.exists(self.base))
        self.assertNotIn(os.path.join(self.base, "bin"), os.environ["PATH"].split(os.pathsep))
        self.assertEqual(self.changed, 2)
        with self.assertRaises(ApiError):
            c.action({"action": "remove"})

    def test_resume_after_a_break(self):
        c = self.codecs()
        self.fake.drop_after = 200
        with mock.patch.object(c.cancel_ev, "wait", return_value=False):  # no 5 s pause between tries
            c.install()
            s = self.wait(c)
        self.assertEqual(s["job"]["state"], "done", s["job"])
        self.assertIn(200, self.fake.ranges)  # the second request asked for the rest only

    def test_card_too_old_for_newest_branch(self):
        tried = []

        def card(ff):
            tried.append(ff)
            return "h264_nvenc fails with this ffmpeg" if "9.1" in ff else None
        c = self.codecs(card=card)
        c.install()
        s = self.wait(c)
        self.assertEqual(s["job"]["state"], "done", s["job"])
        self.assertEqual(s["installed"]["asset"], BRANCH[(8, 1)] + ".tar.xz")
        self.assertEqual(len(tried), 2)
        self.assertFalse(os.path.exists(os.path.join(self.base, BRANCH[(9, 1)])))

    def test_card_fails_with_every_branch(self):
        c = self.codecs(card=lambda ff: "nope")
        c.install()
        s = self.wait(c)
        self.assertEqual(s["job"]["state"], "error")
        self.assertIn("nope", s["job"]["detail"])
        self.assertIsNone(s["installed"])
        self.assertEqual(self.changed, 0)

    def test_bad_checksum(self):
        c = self.codecs(bad_sum=True, digest=False)
        c.install()
        s = self.wait(c)
        self.assertEqual(s["job"]["state"], "error")
        self.assertIsNone(s["installed"])
        self.assertNotEqual(os.environ["PATH"].split(os.pathsep)[0], os.path.join(self.base, "bin"))

    def test_checksums_disagree_with_github(self):
        c = self.codecs(bad_sum=True, digest=True)
        c.install()
        s = self.wait(c)
        self.assertEqual(s["job"]["state"], "error")
        self.assertIn("GitHub", s["job"]["detail"])
        self.assertEqual(self.fake.hits.count("/" + BRANCH[(9, 1)] + ".tar.xz"), 0)  # refused before downloading

    def test_build_without_vmaf(self):
        c = self.codecs(scripts={(8, 1): NO_VMAF})
        c.install()
        s = self.wait(c)
        self.assertEqual(s["job"]["state"], "error")
        self.assertIn("libvmaf", s["job"]["error"])
        self.assertIsNone(s["installed"])

    def test_cancel_keeps_the_part(self):
        c = self.codecs()
        c.cancel_ev.set()  # cancelled before the first chunk
        with mock.patch.object(c.cancel_ev, "clear"):
            c.install()
            s = self.wait(c)
        self.assertEqual(s["job"]["state"], "cancelled")
        self.assertIsNone(s["installed"])

    def test_hand_install_is_left_alone(self):
        os.makedirs(os.path.join(self.base, "ffmpeg-n8.1-latest-linux64-gpl-8.1", "bin"))
        os.symlink("ffmpeg-n8.1-latest-linux64-gpl-8.1/bin", os.path.join(self.base, "bin"))
        c = self.codecs()
        s = c.status()
        self.assertEqual(s["installed"]["by"], "hand")
        self.assertFalse(s["can_install"])
        self.assertFalse(s["can_remove"])
        with self.assertRaises(ApiError) as e:
            c.action({"action": "install"})
        self.assertEqual(e.exception.status, 409)
        c.use_at_start()  # no mark: the drop-in decides, not the agent
        self.assertNotEqual(os.environ["PATH"].split(os.pathsep)[0], os.path.join(self.base, "bin"))

    def test_bad_action(self):
        c = self.codecs()
        with self.assertRaises(ApiError) as e:
            c.action({"action": "nope"})
        self.assertEqual(e.exception.status, 400)


class Unsupported(unittest.TestCase):
    def test_windows(self):
        with mock.patch.object(mp_codecs, "target", return_value=None):
            c = mp_codecs.Codecs(lambda *a: None, base=tempfile.mkdtemp(), run=lambda *a, **k: mock.Mock(stdout=""))
            s = c.status()
            self.assertFalse(s["supported"])
            self.assertTrue(s["reason"])
            self.assertFalse(s["can_install"])
            with self.assertRaises(ApiError) as e:
                c.action({"action": "install"})
            self.assertEqual(e.exception.status, 409)

    def test_target(self):
        with mock.patch.object(mp_codecs.sys, "platform", "win32"):
            self.assertIsNone(mp_codecs.target())
        with mock.patch.object(mp_codecs.sys, "platform", "linux"), \
                mock.patch.object(mp_codecs.platform, "machine", return_value="x86_64"):
            self.assertEqual(mp_codecs.target(), "linux64")


class Profiler(unittest.TestCase):
    def test_ffmpeg_changed_forgets_facts(self):
        import mp_tradeoff
        p = mp_tradeoff.Profiler(os.path.join(tempfile.mkdtemp(), "p.json"), lambda: [], lambda on: None,
                                 lambda: True, lambda: (4, None), lambda *a: None)
        p.facts = {"version": "4.4", "encoders": [], "vmaf": False}
        p._hw = (time.time(), {})
        p.ffmpeg_changed()
        self.assertIsNone(p.facts)
        self.assertIsNone(p._hw)


if __name__ == "__main__":
    unittest.main()
