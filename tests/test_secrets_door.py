#!/usr/bin/env python3
"""The secrets door: an emit that writes only to --out, an older one that prints, and a plain door. Fake values only."""
import os
import shlex
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import wires  # noqa: E402

NEW = """import sys
if "--out" not in sys.argv: sys.exit(2)
open(sys.argv[sys.argv.index("--out") + 1], "w").write("export FAKE_KEY=planted-fake\\n")
"""
OLD = """print("export FAKE_KEY=planted-fake")
"""


class SecretsDoor(unittest.TestCase):
    def read(self, script, *args):
        with tempfile.TemporaryDirectory() as tmp:
            door = os.path.join(tmp, "door.py")
            with open(door, "w") as fh:
                fh.write(script)
            line = shlex.join([sys.executable, door, *args])
            with mock.patch.dict(os.environ, {"VALASKJALF_SECRETS_DOOR": line}), \
                    mock.patch.object(wires, "ALLOWED_SECRETS", ("FAKE_KEY",)):
                os.environ.pop("FAKE_KEY", None)
                wires._SECRETS.update(at=0.0, keys={})
                try:
                    return wires.secret("FAKE_KEY")
                finally:
                    wires._SECRETS.update(at=0.0, keys={})

    def test_emit_that_writes_only_to_out(self):
        self.assertEqual(self.read(NEW, "emit"), "planted-fake")

    def test_older_emit_that_prints(self):
        self.assertEqual(self.read(OLD, "emit"), "planted-fake")

    def test_plain_door_is_given_no_extra_arguments(self):
        self.assertEqual(self.read(OLD), "planted-fake")


if __name__ == "__main__":
    unittest.main()
