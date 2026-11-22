"""Plan 334 E: his line to a seat carries an ask id and the holder is told how to give the receipt; stale
machine chatter (review-watch) is folded out of the room."""
import importlib.util, json, os, pathlib, sys, tempfile, unittest
HERE = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
import doors  # noqa: E402

class Room(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(); os.environ["VALASKJALF_ROOM_DIR"] = self.d
        w = lambda name, rows: open(os.path.join(self.d, name + ".jsonl"), "w").write("".join(json.dumps(r) + "\n" for r in rows))
        w("review-watch", [{"ts": "2020-01-01T00:00:00Z", "text": "asks the lock owner: old [ask ask-20200101T000000Z-aaaa]"},
                           {"ts": "2999-01-01T00:00:00Z", "text": "asks the lock owner: fresh [ask ask-29990101T000000Z-bbbb]"}])
        w("allfather", [{"ts": "2026-11-22T06:00:00Z", "text": "@seat-a Hi  [ask ask-20261122T060000Z-cccc]"}])
        w("seat-a", [{"ts": "2026-11-22T06:01:00Z", "text": "answers ask-20261122T060000Z-cccc: RECEIVED — on it"}])
    def test_quiet_fold_and_receipt(self):
        r = doors.read_room()
        froms = [ln["text"][:30] for ln in r["lines"]]
        self.assertEqual(r["folded"], 1)
        self.assertFalse(any("old" in t for t in froms))
        self.assertTrue(any("fresh" in t for t in froms))
        self.assertEqual(r["open_asks"], 0)              # the fresh review-watch ask is chatter, not his
        self.assertEqual(r["asks"][0]["answers"][0]["text"].split(":")[1].strip()[:8], "RECEIVED")


class Waiting(unittest.TestCase):
    def test_wake_waits_for_the_arm(self):
        import server, acts
        os.environ["VALASKJALF_STATE"] = tempfile.mkdtemp()
        calls = {"n": 0, "up": False}
        def fake(machine, line):
            calls["n"] += 1
            if not calls["up"]:
                raise acts.Refused("arm-send.sh refused (exit 3): no arm is held", "down", 502)
            return "ok"
        acts.arm_send, acts.rune = fake, (lambda *a, **k: True)
        server.queue_wake("host-a", "the line", "seat-a")
        self.assertEqual(server.deliver_pending(), (0, 1))     # arm away: kept
        calls["up"] = True
        self.assertEqual(server.deliver_pending(), (1, 0))     # arm back: handed, queue empty

if __name__ == "__main__":
    unittest.main()
