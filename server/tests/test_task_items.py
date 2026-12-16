"""One file of a task: skip / retry (agent 1.42+) and the tasks touching a title's file."""
import os
import sys
import threading
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import mp_tasks  # noqa: E402
from mp_tasks_common import TaskError  # noqa: E402


def item(name, state="pending", root=0, size=100, **kw):
    return {"op": "shrink", "name": name, "path": f"Films/{name}", "root": root, "root_id": "r0", "size": size,
            "state": state, **kw}


def tasks(*ts):
    o = mp_tasks.Tasks.__new__(mp_tasks.Tasks)
    o.lock = threading.RLock()
    o.items = list(ts)
    o.saved = 0
    o.added = []
    o._save = lambda: setattr(o, "saved", o.saved + 1)
    o._roots = lambda: {}
    o._trash_size = lambda: 0

    def add(res, items):
        t = {"id": "new00001", "kind": res["kind"], "title": res["title"], "state": "queued", "items": items,
             "errors": 0, "saved": 0, "created": time.time()}
        o.added.append(t)
        o.items.append(t)
        return t
    o._add_task = add
    return o


def task(tid, state, items, **kw):
    return {"id": tid, "kind": "encode", "title": "Encode to AV1", "state": state, "items": items, "errors": 0,
            "saved": 0, "total": sum(i["size"] for i in items), "done_bytes": 0, "created": time.time(), **kw}


class Skip(unittest.TestCase):
    def test_skips_a_waiting_file_and_keeps_the_pace(self):
        t = task("aaaa0001", "running", [item("A", "done"), item("B", "running"), item("C")],
                 done_bytes=150, _run=(time.time() - 100, 50, 0), current="B")
        o = tasks(t)
        out = o.item_action("aaaa0001", 2, "skip")
        c = t["items"][2]
        self.assertEqual((c["state"], c["by_hand"]), ("skipped", True))
        self.assertTrue(c["error"])
        self.assertEqual((t["done_bytes"], t["_run"][1]), (250, 150))
        self.assertEqual(out["id"], "aaaa0001")
        self.assertEqual(o.saved, 1)

    def test_skip_in_a_queued_task(self):
        t = task("aaaa0002", "queued", [item("A"), item("B")])
        tasks(t).item_action("aaaa0002", 0, "skip")
        self.assertEqual(t["items"][0]["state"], "skipped")
        self.assertNotIn("_run", t)

    def test_refuses_running_done_and_finished(self):
        o = tasks(task("aaaa0003", "running", [item("A", "running"), item("B", "done")]),
                  task("aaaa0004", "done", [item("A")]))
        for tid, n in (("aaaa0003", 0), ("aaaa0003", 1), ("aaaa0004", 0)):
            with self.subTest(tid=tid, n=n), self.assertRaises(TaskError) as e:
                o.item_action(tid, n, "skip")
            self.assertEqual(e.exception.status, 409)

    def test_bad_index_and_action(self):
        o = tasks(task("aaaa0005", "queued", [item("A")]))
        for n in (-1, 1, "0", True, None):
            with self.subTest(n=n), self.assertRaises(TaskError) as e:
                o.item_action("aaaa0005", n, "skip")
            self.assertEqual(e.exception.status, 404)
        with self.assertRaises(TaskError):
            o.item_action("aaaa0005", 0, "delete")


class Retry(unittest.TestCase):
    def test_one_failed_file_becomes_a_new_task(self):
        t = task("bbbb0001", "running", [item("A", "error", error="boom", job="j1", _x=1), item("B", "running")])
        o = tasks(t)
        out = o.item_action("bbbb0001", 0, "retry")
        self.assertEqual(out["id"], "new00001")
        new = o.added[0]["items"]
        self.assertEqual(len(new), 1)
        self.assertEqual(new[0]["name"], "A")
        self.assertFalse({"state", "error", "job", "_x"} & set(new[0]))
        self.assertEqual(t["items"][0]["state"], "error")  # the old task keeps its record

    def test_a_skipped_file_too(self):
        o = tasks(task("bbbb0002", "done", [item("A", "skipped", error="no gain", by_hand=True)]))
        o.item_action("bbbb0002", 0, "retry")
        self.assertNotIn("by_hand", o.added[0]["items"][0])

    def test_refuses_done_and_pending(self):
        o = tasks(task("bbbb0003", "done", [item("A", "done"), item("B")]))
        for n in (0, 1):
            with self.subTest(n=n), self.assertRaises(TaskError) as e:
                o.item_action("bbbb0003", n, "retry")
            self.assertEqual(e.exception.status, 409)
        self.assertEqual(o.added, [])


class Touching(unittest.TestCase):
    def test_finds_waiting_and_running_tasks(self):
        run = task("cccc0001", "running", [item("A.mkv", "done"), item("B.mkv", "running")], pct=41, phase="encode",
                   current="B.mkv")
        q = task("cccc0002", "queued", [item("B.mkv")])
        done = task("cccc0003", "done", [item("B.mkv", "done")])
        other = task("cccc0004", "queued", [item("B.mkv", root=1)])
        o = tasks(run, q, done, other)
        out = o.touching(0, "Films/B.mkv")
        self.assertEqual([x["id"] for x in out], ["cccc0001", "cccc0002"])
        self.assertEqual((out[0]["item"], out[0]["pct"]), ("running", 41))
        self.assertEqual((out[1]["item"], out[1]["pct"], out[1]["queue"]), ("pending", None, 1))
        self.assertEqual(o.touching(0, "Films/A.mkv"), [])  # done in that task: nothing more happens to it

    def test_a_folder_and_a_file_in_it(self):
        t = task("cccc0005", "queued", [dict(item("x"), path="Films/Sintel (2010)/Sintel.mkv")])
        o = tasks(t)
        self.assertEqual(len(o.touching(0, "Films/Sintel (2010)")), 1)
        self.assertEqual(len(o.touching(0, "/Films/Sintel (2010)/Sintel.mkv")), 1)
        self.assertEqual(o.touching(0, "Films/Sintel"), [])
        self.assertEqual(o.touching(0, ""), [])


if __name__ == "__main__":
    unittest.main()
