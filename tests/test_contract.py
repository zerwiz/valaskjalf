#!/usr/bin/env python3
"""The app contract: every setting the code reads is named in the env example, and a fresh install works."""
import glob
import os
import re
import stat
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SETTING = re.compile(r"""["']((?:VALASKJALF|VEXA|GIMLE|YMIR|PLANE)_[A-Z0-9_]*[A-Z0-9])["']""")
HANDED_BY_YMIR = {"YMIR_APP_CONFIG_DIR", "YMIR_APP_STATE_DIR"}
NOT_SETTINGS = {"GIMLE_ASSIGN_JSON"}


def read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as fh:
        return fh.read()


class Contract(unittest.TestCase):
    def test_every_setting_read_is_in_the_example(self):
        used = set()
        for path in glob.glob(os.path.join(ROOT, "*.py")):
            used |= set(SETTING.findall(read(os.path.basename(path))))
        named = set(re.findall(r"^#? ?([A-Z][A-Z0-9_]+)=", read("valaskjalf.env.example"), re.M))
        self.assertEqual(sorted(used - named - HANDED_BY_YMIR - NOT_SETTINGS), [])

    def test_a_fresh_install_writes_a_private_config_and_never_overwrites_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ, YMIR_APP_CONFIG_DIR=os.path.join(tmp, "config"),
                       YMIR_APP_STATE_DIR=os.path.join(tmp, "state"))
            run = lambda *a: subprocess.run(["bash", os.path.join(ROOT, "install.sh"), *a], env=env,
                                            capture_output=True, text=True, timeout=60)
            self.assertEqual(run().returncode, 0)
            path = os.path.join(tmp, "config", "valaskjalf.env")
            self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o600)
            with open(path, "w") as fh:
                fh.write("VALASKJALF_OPERATOR=ada\n")
            self.assertEqual(run().returncode, 0)
            with open(path) as fh:
                self.assertEqual(fh.read(), "VALASKJALF_OPERATOR=ada\n")
            checked = run("--check")
            self.assertEqual(checked.returncode, 0, checked.stderr)

    def test_the_env_file_is_read_as_systemd_reads_it(self):
        sys.path.insert(0, ROOT)
        import start
        with tempfile.NamedTemporaryFile("w", suffix=".env") as fh:
            fh.write('# a comment\nVALASKJALF_ROOM_SYNC="a b c"\nVALASKJALF_PORT=1\n\n')
            fh.flush()
            self.assertEqual(start.env_lines(fh.name), {"VALASKJALF_ROOM_SYNC": "a b c", "VALASKJALF_PORT": "1"})


if __name__ == "__main__":
    unittest.main()
