"""Arms (arms.py): a triage reader is a command from config; scribe pipes the packet in and never trusts a failure.
Run: python3 -m unittest discover tests"""
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from scribe import arms as A  # noqa: E402
from scribe.config import Config  # noqa: E402


def _cfg(arms):
    return Config({"triage": {"arms": arms}})


class ArmTests(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())

    def script(self, name, body):
        p = self.d / name
        p.write_text(textwrap.dedent(body))
        return [sys.executable, str(p)]

    def test_text_arm_gets_packet_and_system(self):
        cmd = self.script("echo.py", """
            import os, sys
            print(os.environ["SCRIBE_ARM"], sys.argv[1], sys.stdin.read().upper())
        """) + ["{system}"]
        raw, meta = A.ask(_cfg({"a": {"cmd": cmd}}), "a", "packet", system="SYS")
        self.assertEqual(raw.strip(), "a SYS PACKET")
        self.assertIn("secs", meta)

    def test_json_arm_reports_its_own_meta(self):
        cmd = self.script("j.py", """
            import json, sys
            sys.stdin.read()
            print(json.dumps({"answer": "{}", "meta": {"usd": 0.001, "model": "m"}}))
        """)
        raw, meta = A.ask(_cfg({"b": {"cmd": cmd, "output": "json"}}), "b", "x")
        self.assertEqual(raw, "{}")
        self.assertEqual(meta["usd"], 0.001)

    def test_an_arm_that_declines_is_an_error_not_a_verdict(self):
        cmd = self.script("refuse.py", """
            import json, sys
            sys.stdin.read()
            print(json.dumps({"answer": None, "meta": {"error": "guard-refused"}}))
        """)
        raw, meta = A.ask(_cfg({"b": {"cmd": cmd, "output": "json"}}), "b", "x")
        self.assertIsNone(raw)
        self.assertEqual(meta["error"], "guard-refused")

    def test_failures_come_back_as_errors(self):
        bad = self.script("bad.py", "import sys; sys.stdin.read(); sys.exit(3)\n")
        slow = self.script("slow.py", "import time; time.sleep(5)\n")
        empty = self.script("empty.py", "import sys; sys.stdin.read()\n")
        cfg = _cfg({"bad": {"cmd": bad}, "slow": {"cmd": slow, "timeout": 0.5}, "empty": {"cmd": empty},
                    "gone": {"cmd": ["no-such-arm-command-xyz"]}, "notjson": {"cmd": empty + ["x"], "output": "json"}})
        for name, want in (("bad", "exit 3"), ("slow", "timed out"), ("empty", "empty answer"),
                           ("gone", "command not found"), ("notjson", "not JSON")):
            raw, meta = A.ask(cfg, name, "x")
            self.assertIsNone(raw, name)
            self.assertIn(want, meta["error"], name)

    def test_config(self):
        cfg = _cfg({"a": {"cmd": ["x"]}, "off": {"cmd": ["y"], "enabled": False}})
        self.assertEqual(list(A.configured(cfg)), ["a"])
        with self.assertRaises(A.ArmError):
            A.ask(cfg, "off", "x")
        with self.assertRaises(A.ArmError):
            A.ask(_cfg({"a": {}}), "a", "x")
        self.assertEqual(A.configured(Config({})), {})


if __name__ == "__main__":
    unittest.main()
