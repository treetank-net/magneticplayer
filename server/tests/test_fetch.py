"""Videos downloaded from a link (mp_fetch, agent 1.45+) against a local HTTP server on loopback, temporary files only.

Run: python3 -m unittest discover -s server/tests   (from the repository root)
"""
import http.server
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import mp_fetch  # noqa: E402
import mp_upload  # noqa: E402

DATA = os.urandom(3 << 20)


class Site(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    seen, cut, tag, wait = [], 0, '"v1"', None

    def log_message(self, *a):
        pass

    def reply(self, code, body=b"", **head):
        self.send_response(code)
        for k, v in {"Content-Length": len(body), **head}.items():
            self.send_header(k.replace("_", "-"), str(v))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        cls, p = type(self), self.path.split("?")[0]
        cls.seen.append((self.path, self.headers.get("Range"), self.headers.get("If-Range")))
        if p == "/page":
            return self.reply(200, b"<html>log in</html>", Content_Type="text/html; charset=utf-8")
        if p == "/fake.mkv":
            return self.reply(200, b"\n<!DOCTYPE html><p>no</p>", Content_Type="application/octet-stream")
        if p == "/gone.mkv":
            return self.reply(404)
        if p == "/busy.mkv":
            return self.reply(503)
        if p == "/notes.txt":
            return self.reply(200, b"text", Content_Type="text/plain")
        if p == "/moved":
            return self.reply(302, Location="/get?id=7")
        if p == "/inside":
            return self.reply(302, Location="http://192.168.1.1/film.mkv")
        if p == "/loop":
            return self.reply(302, Location="/loop")
        if p == "/get":
            return self.reply(200, DATA, Content_Type="video/mp4",
                              Content_Disposition="attachment; filename*=UTF-8''..%2FBig%20Buck%20Bunny.mp4")
        rng, start = self.headers.get("Range"), 0
        if rng and self.headers.get("If-Range") == cls.tag:
            start = int(rng[6:-1])
        body = DATA[start:]
        self.send_response(206 if start else 200)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("ETag", cls.tag)
        if start:
            self.send_header("Content-Range", f"bytes {start}-{len(DATA) - 1}/{len(DATA)}")
        self.end_headers()
        if cls.wait:
            self.wfile.write(body[:1 << 20])
            self.wfile.flush()
            cls.wait.wait(10)
            body = body[1 << 20:]
        if cls.cut:
            self.wfile.write(body[:cls.cut])
            cls.cut = 0
            self.close_connection = True
            return
        self.wfile.write(body)


class FetchTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = os.path.join(self.tmp.name, "in")
        os.makedirs(self.dir)
        Site.seen, Site.cut, Site.tag, Site.wait = [], 0, '"v1"', None
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Site)
        srv.daemon_threads = True
        srv.handle_error = lambda *a: None  # we hang up on it on purpose
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        self.base = f"http://127.0.0.1:{srv.server_port}"
        real = mp_fetch.public_address
        p = mock.patch.object(mp_fetch, "public_address", lambda ip: ip == "127.0.0.1" or real(ip))
        p.start()
        self.addCleanup(p.stop)
        self.logs = []
        self.up = mp_upload.Uploads({"upload_dir": self.dir}, None, self.log, os.path.join(self.tmp.name, "uploads.json"))
        self.f = self.fetches()

    def log(self, *a):
        self.logs.append(" ".join(map(str, a)))

    def fetches(self):
        return mp_fetch.Fetches(self.up, os.path.join(self.tmp.name, "fetches.json"), self.log)

    def run_one(self, path):
        self.f.add(self.base + path, "Phone")
        j = self.f.items[0]
        self.f.step(j)
        return j

    def read(self, name):
        with open(os.path.join(self.dir, name), "rb") as f:
            return f.read()

    def test_whole_file_joins_the_uploads(self):
        self.run_one("/films/Sintel%202010.mkv?secret=abc")
        self.assertEqual(self.read("Sintel 2010.mkv"), DATA)
        self.assertEqual(self.f.list(), [])
        h = self.up.list()[0]
        self.assertEqual((h["name"], h["state"], h["device"], h["host"]), ("Sintel 2010.mkv", "new", "Phone", "127.0.0.1"))
        self.assertNotIn("secret", " ".join(self.logs))

    def test_name_from_header_after_redirect_without_folders(self):
        self.run_one("/moved")
        self.assertEqual(self.read("Big Buck Bunny.mp4"), DATA)

    def test_same_name_gets_a_number(self):
        self.run_one("/a/film.mkv")
        self.run_one("/b/film.mkv")
        self.assertEqual(self.read("film (2).mkv"), DATA)

    def test_dropped_connection_resumes(self):
        Site.cut = 1 << 20
        j = self.run_one("/film.mkv")
        self.assertEqual((j["state"], j["error"][0]), ("waiting", "net"))
        self.assertEqual(self.f.list()[0]["received"], 1 << 20)
        self.f = self.fetches()  # the agent restarted meanwhile
        self.assertEqual(self.f.items[0]["state"], "queued")
        self.f.step(self.f.items[0])
        self.assertEqual(Site.seen[-1][1:], (f"bytes={1 << 20}-", '"v1"'))
        self.assertEqual(self.read("film.mkv"), DATA)

    def test_changed_file_starts_over(self):
        Site.cut = 1 << 20
        j = self.run_one("/film.mkv")
        Site.tag = '"v2"'
        self.f.step(j)
        self.assertEqual(self.read("film.mkv"), DATA)

    def test_not_a_video(self):
        for path, code in (("/page", "page"), ("/fake.mkv", "page"), ("/notes.txt", "type"), ("/gone.mkv", "http"),
                           ("/inside", "private"), ("/loop", "redirects")):
            with self.subTest(path):
                j = self.run_one(path)
                self.assertEqual((j["state"], j["error"][0]), ("error", code))
                self.assertTrue(self.f.list()[0]["error"])
                self.f.action(j["id"], "remove")
        self.assertEqual([n for n in os.listdir(self.dir) if not n.startswith(".")], [])
        self.assertEqual(os.listdir(os.path.join(self.dir, ".mp-upload")), [])

    def test_busy_site_is_retried_then_given_up(self):
        j = self.run_one("/busy.mkv")
        self.assertEqual(j["state"], "waiting")
        for _ in mp_fetch.RETRY:
            self.f.step(j)
        self.assertEqual(j["state"], "error")
        self.f.action(j["id"], "retry")
        self.assertEqual((j["state"], j["tries"]), ("queued", 0))

    def test_no_space(self):
        with mock.patch.object(mp_fetch, "RESERVE", 1 << 60):
            self.assertEqual(self.run_one("/film.mkv")["error"][0], "space")

    def test_missing_disk_is_not_created(self):
        self.f.add(self.base + "/film.mkv")
        j = self.f.items[0]
        j["dir"] = os.path.join(self.tmp.name, "unmounted")
        self.f.step(j)
        self.assertEqual(j["error"][0], "disk")
        self.assertFalse(os.path.exists(j["dir"]))

    def test_home_address_is_refused_at_once(self):
        with self.assertRaises(mp_upload.UploadError):
            self.f.add("http://192.168.1.1/film.mkv")
        self.assertEqual(self.f.list(), [])

    def test_same_link_once(self):
        a, b = self.f.add(self.base + "/film.mkv"), self.f.add(self.base + "/film.mkv#x")
        self.assertEqual(a["id"], b["id"])
        self.assertNotIn("url", a)

    def test_removed_while_running(self):
        Site.wait = threading.Event()
        self.f.start()
        fid = self.f.add(self.base + "/film.mkv")["id"]
        for _ in range(100):
            if self.f.active() and self.f.list()[0]["received"]:
                break
            time.sleep(0.05)
        self.f.action(fid, "remove")
        Site.wait.set()
        for _ in range(100):
            if not self.f.active():
                break
            time.sleep(0.05)
        self.assertEqual((self.f.list(), self.up.list()), ([], []))
        self.assertEqual(os.listdir(os.path.join(self.dir, ".mp-upload")), [])

    def test_queue_file_is_private(self):
        self.f.add(self.base + "/film.mkv?k=1")
        path = os.path.join(self.tmp.name, "fetches.json")
        if os.name == "posix":
            self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
        with open(path) as f:
            self.assertEqual(len(json.load(f)), 1)


class AddressTest(unittest.TestCase):
    def test_public_only(self):
        for ip in ("127.0.0.1", "10.0.0.5", "192.168.1.1", "172.16.0.1", "169.254.169.254", "100.64.0.1", "0.0.0.0",
                   "224.0.0.1", "::1", "fe80::1%eth0", "fd00::1", "::ffff:192.168.1.1", "64:ff9b::c0a8:101", "2002:c0a8:101::1"):
            self.assertFalse(mp_fetch.public_address(ip), ip)
        for ip in ("1.1.1.1", "2606:4700:4700::1111", "::ffff:1.1.1.1", "64:ff9b::101:101"):
            self.assertTrue(mp_fetch.public_address(ip), ip)

    def test_urls(self):
        for bad in ("", "film.mkv", "ftp://example.org/a.mkv", "file:///etc/passwd", "http://", "http://a:b/x", "magnet:?xt=x"):
            with self.assertRaises(mp_fetch.FetchError, msg=bad):
                mp_fetch.check_url(bad)
        with self.assertRaises(mp_fetch.FetchError) as e:
            mp_fetch.check_url("https://me:pw@example.org/a.mkv")
        self.assertEqual(e.exception.code, "login")
        self.assertEqual(mp_fetch.check_url(" https://żółw.example/a b%20c.mkv?x=1&y=ż#t "),
                         "https://xn--w-uga1v8h.example/a%20b%20c.mkv?x=1&y=%C5%BC")
        with self.assertRaises(mp_fetch.FetchError) as e:
            mp_fetch.open_url("http://127.0.0.1:9/film.mkv", {})
        self.assertEqual(e.exception.code, "private")


if __name__ == "__main__":
    unittest.main()
