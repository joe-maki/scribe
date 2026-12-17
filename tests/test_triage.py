"""R1, the locate rung (triage.py): packets carry no filer reading, every quote is checked by code, and R1 closes a
case alone only for a class group the profile lists in `clues.may_close`.
Run: python3 -m unittest discover tests"""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_scribe import _Base  # noqa: E402
from scribe import clues as K, triage as T  # noqa: E402
from scribe.store import Store  # noqa: E402


def _ans(q1=None, q2=None):
    d = {"q1": {"answer": "found" if q1 else "none", "quotes": q1 or []}}
    if q2 is not None:
        d["q2"] = {"answer": "found" if q2 else "none", "quotes": q2}
    return json.dumps(d)


class PacketTests(unittest.TestCase):
    def setUp(self):
        r = {"path": "~/x/REPORT.md", "start": 10, "end": 12, "origin": "cited", "changed": "2026-12-01",
             "lines": [(10, "Hedge words: human 6.9 vs AI 0.4 per 1k."), (11, "AUC 0.12 on 300 scenes."),
                       (12, "Only romance; other genres untested.")]}
        self.pk = T.make("p1", "overstated", "Hedges are rarer in AI dialogue", "F-001 …", [r], "F-001")

    def test_render_never_carries_the_filers_reading(self):
        text = T.render(self.pk)
        for word in ("refutes", "supports", "settle", "filed by", "confidence"):
            self.assertNotIn(word, text.lower())
        self.assertIn("S1 · ~/x/REPORT.md", text)
        self.assertIn("q2.", text)                                # qualifier: two locate questions

    def test_quote_check(self):
        ok = {"file": "S1", "line": 12, "text": "other genres untested"}
        self.assertTrue(T.quote_ok(self.pk, ok))
        self.assertTrue(T.quote_ok(self.pk, dict(ok, line=10)))   # within the window
        self.assertFalse(T.quote_ok(self.pk, dict(ok, file="S2")))          # no such file
        self.assertFalse(T.quote_ok(self.pk, dict(ok, text="all genres tested")))   # invented
        self.assertFalse(T.quote_ok(self.pk, {"file": "S1", "line": 11, "text": "0.12"}))   # too short to prove
        self.assertTrue(T.quote_ok(self.pk, {"file": "S1", "line": 11, "text": "AUC 0.12 … 300 scenes"}))

    def test_outcome_rules_use_checked_quotes_only(self):
        real = [{"file": "S1", "line": 12, "text": "Only romance; other genres untested."}]
        fake = [{"file": "S1", "line": 12, "text": "only in pilot data, never replicated"}]
        got = T.check(self.pk, _ans(real, []))
        self.assertEqual(T.outcome("qualifier", got), "corroborated")
        got = T.check(self.pk, _ans(fake, []))
        self.assertEqual((got["_failed"], got["_quotes"]), (1, 1))
        self.assertEqual(T.outcome("qualifier", got), "not-corroborated")   # an invented quote proves nothing
        self.assertEqual(T.outcome("qualifier", T.check(self.pk, "no json here")), "error")
        num = [{"file": "S1", "line": 10, "text": "human 6.9 vs AI 0.4"}]
        self.assertEqual(T.outcome("numeric", T.check(self.pk, _ans(num, []))), "not-corroborated")
        self.assertEqual(T.outcome("numeric", T.check(self.pk, _ans([], []))), "corroborated")   # value not stated

    def test_parse_fenced_and_combine(self):
        self.assertEqual(T.parse('Sure.\n```json\n{"q1": {"answer": "none"}}\n```')["q1"]["answer"], "none")
        self.assertEqual(T.combine(["not-corroborated", "not-corroborated"]), "not-corroborated")
        self.assertEqual(T.combine(["not-corroborated", "corroborated"]), "split")
        self.assertEqual(T.combine(["corroborated", "error"]), "error")


class LiveTests(_Base):
    def _case(self):
        st = Store(self.cfg).load()
        _, cid, _, _ = K.file_clue(self.cfg, st, {"target": "F-002", "class": "stale", "quote": "not the tell",
                                                  "evidence": [f"{self.src}:3#refutes"]}, "model:test")
        return cid

    def test_build_reads_cites_and_evidence_blind(self):
        cid = self._case()
        st = Store(self.cfg).load()
        (c, pk), = T.open_packets(self.cfg, st, cid)
        self.assertEqual(pk["group"], "status")
        self.assertEqual(len(pk["files"]), 1)                     # cite (line 4) and evidence (line 3) merged
        self.assertEqual(pk["files"][0]["origin"], "cited")
        self.assertNotIn("refutes", T.render(pk))

    def test_log_closes_only_where_the_profile_allows(self):
        none = _ans([])
        cid = self._case()
        st = Store(self.cfg).load()
        T.log(self.cfg, st, cid, "H", none, "model:a")
        _, r1 = T.log(self.cfg, Store(self.cfg).load(), cid, "D", none, "model:b")
        self.assertEqual(r1, "not-corroborated")
        _, cases = K.load(self.cfg)
        self.assertEqual(cases[cid]["status"], "open")            # may_close is empty: R1 only escalates
        self.assertEqual(sum(1 for e in cases[cid]["events"] if e.get("event") == "triage"), 2)

        cid2 = K.file_clue(self.cfg, Store(self.cfg).load(), {"target": "F-001", "class": "stale",
                                                               "quote": "rarer in AI dialogue",
                                                               "evidence": [f"{self.src}:4#refutes"]}, "model:test")[1]
        self.cfg.data.setdefault("clues", {})["may_close"] = ["status"]
        T.log(self.cfg, Store(self.cfg).load(), cid2, "H", none, "model:a")
        _, cases = K.load(self.cfg)
        self.assertEqual(cases[cid2]["status"], "open")           # one arm is never enough
        T.log(self.cfg, Store(self.cfg).load(), cid2, "D", none, "model:b")
        _, cases = K.load(self.cfg)
        self.assertEqual((cases[cid2]["status"], cases[cid2]["outcome"]), ("closed", "unfounded"))


if __name__ == "__main__":
    unittest.main()
