"""Clues and cases (clues.py): filing changes nothing, clues join cases, R0 settles only what code proves.
Run: python3 -m unittest discover tests"""
import json
import os
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_scribe import _Base, run_cli, write  # noqa: E402
from scribe import clues as K, config as C, rules as RU  # noqa: E402
from scribe.store import Store  # noqa: E402


class ClueTests(_Base):
    def file(self, **spec):
        st = Store(self.cfg).load()
        return K.file_clue(self.cfg, st, spec, "model:test")

    def records_text(self):
        return (self.d / "records/main.md").read_text()

    def test_record_clue_needs_quote_in_target(self):
        before = self.records_text()
        with self.assertRaises(K.ClueError):                       # a whole record: say which words
            self.file(target="F-001", **{"class": "overstated"}, evidence=[f"{self.src}:3#refutes"])
        with self.assertRaises(K.ClueError):                       # words not in the record
            self.file(target="F-001", **{"class": "overstated"}, quote="hedges always win",
                      evidence=[f"{self.src}:3#refutes"])
        with self.assertRaises(K.ClueError):                       # no evidence and no way to settle it
            self.file(target="F-001", **{"class": "overstated"}, quote="rarer in AI dialogue")
        clue, cid, event, notes = self.file(target="F-001", **{"class": "overstated"},
                                            quote="Hedge words in speech are RARER in AI dialogue",
                                            evidence=[f"{self.src}:3#refutes"], settle_by="read REPORT:3")
        self.assertEqual((clue["id"], cid, event), ("clue-1", "case-1", "open"))
        self.assertEqual(clue["evidence"][0]["role"], "refutes")
        self.assertIn("AUC 0.12", clue["evidence"][0]["quote"])   # quoted from the lines, by code
        self.assertEqual(self.records_text(), before)              # filing never touches a record
        self.assertTrue(any("FL-001" in n for n, _ in notes))      # R0: an open flag is already about F-001
        cache = json.loads(K.cache_path(self.cfg).read_text())
        self.assertEqual(cache["records"]["F-001"][0][0], "case-1")

    def test_same_target_and_class_join_one_case(self):
        ev = [f"{self.src}:3#refutes"]
        _, c1, _, _ = self.file(target="F-001", **{"class": "overstated"}, quote="rarer in AI dialogue", evidence=ev)
        _, c2, e2, _ = self.file(target="F-001", **{"class": "overstated"}, quote="Hedge words", evidence=ev)
        _, c3, e3, _ = self.file(target="F-001", **{"class": "numeric"}, quote="0.12", evidence=ev)
        self.assertEqual((c2, e2), (c1, "join"))
        self.assertNotEqual(c3, c1)
        _, cases = K.load(self.cfg)
        self.assertEqual(len(cases[c1]["clues"]), 2)

    def test_rejected_stays_rejected_without_new_evidence(self):
        ev = [f"{self.src}:3#refutes"]
        _, cid, _, _ = self.file(target="F-002", **{"class": "contradiction"}, quote="not the tell", evidence=ev)
        st = Store(self.cfg).load()
        with self.assertRaises(K.ClueError):
            K.verdict(self.cfg, st, cid, "unfounded", "model:opus", "")          # a verdict needs a reason
        K.verdict(self.cfg, st, cid, "unfounded", "model:opus", "REPORT:4 says the same as F-002")
        _, again, ev2, _ = self.file(target="F-002", **{"class": "contradiction"}, quote="not the tell", evidence=ev)
        self.assertEqual((again, ev2), (cid, "reraise"))
        _, cases = K.load(self.cfg)
        self.assertEqual(cases[cid]["status"], "closed")
        _, again, ev3, _ = self.file(target="F-002", **{"class": "contradiction"}, quote="not the tell",
                                     evidence=[f"{self.src}:4#refutes"])
        self.assertEqual((again, ev3), (cid, "reopen"))
        _, cases = K.load(self.cfg)
        self.assertEqual(cases[cid]["status"], "open")

    def test_sentence_target_and_overtaken(self):
        clue, cid, _, _ = self.file(target="CH-001#stands.1", **{"class": "overstated"},
                                    evidence=[f"{self.src}:3#refutes"])
        self.assertEqual(clue["target"]["quote"], "Hedges clearly separate in every genre.")
        st = Store(self.cfg).load()
        self.assertEqual(K.sweep(self.cfg, st), [])
        f = self.d / "records/main.md"
        f.write_text(f.read_text().replace("Hedges clearly separate in every genre.",
                                           "Hedges separate in the one genre tested."))
        st = Store(self.cfg).load()
        self.assertEqual(K.sweep(self.cfg, st), [cid])
        _, cases = K.load(self.cfg)
        self.assertEqual((cases[cid]["status"], cases[cid]["outcome"]), ("closed", "overtaken"))

    def test_doc_target_and_evidence_quote_checked(self):
        clue, _, _, _ = self.file(target=f"{self.src}:4", **{"class": "stale"}, settle_by="newer report?")
        self.assertEqual(clue["target"]["kind"], "doc")
        with self.assertRaises(K.ClueError):
            self.file(target=f"{self.src}:4", **{"class": "stale"},
                      evidence=[{"path": str(self.src), "lines": "3", "quote": "a quote that isn't there"}])

    def test_data_pointer_settles_numbers_by_code(self):
        data = write(self.d, "work/2026-12-01-alpha/summary.json", json.dumps({"auc": 0.2}))
        _, cid, _, notes = self.file(target="F-001", **{"class": "numeric"}, quote="0.12",
                                     data=f"{data}#auc", proposed="set:numbers.auc=0.2")
        self.assertIn("confirmed", [v for _, v in notes])
        _, cases = K.load(self.cfg)
        self.assertEqual((cases[cid]["status"], cases[cid]["stage"]), ("open", "confirmed"))
        data.write_text(json.dumps({"auc": 0.12}))
        _, cid2, _, notes = self.file(target="F-002", **{"class": "numeric"}, quote="0.55",
                                      data=f"{data}#auc", proposed="set:numbers.auc=0.3")
        self.assertEqual([v for _, v in notes if v], [])          # data matches neither: code can't settle it
        self.assertTrue(any("can't settle" in n for n, _ in notes))
        data.write_text(json.dumps({"auc": 0.55}))
        _, cid3, _, notes = self.file(target="F-002", **{"class": "cite"}, quote="0.55",
                                      data=f"{data}#auc", proposed="set:numbers.auc=0.7")
        _, cases = K.load(self.cfg)
        self.assertEqual((cases[cid3]["status"], cases[cid3]["outcome"]), ("closed", "unfounded"))

    def test_revise_carries_no_wording(self):
        with self.assertRaises(K.ClueError):
            self.file(target="CH-001#stands.1", **{"class": "overstated"}, evidence=[f"{self.src}:3"],
                      proposed={"op": "revise", "value": "Hedges separate in one genre."})

    def test_check_shows_open_case_and_cli(self):
        code, out, err = run_cli("--config", str(self.d / "scribe.yaml"), "clue", "F-001", "--class", "overstated",
                                 "--quote", "rarer in AI dialogue", "-e", f"{self.src}:3#refutes",
                                 "--doing", "a test", "--by", "model:test")
        self.assertEqual(code, 0, err)
        self.assertIn("opened case-1", out)
        vs = RU.run(self.cfg, Store(self.cfg).load())
        self.assertTrue(self.by(vs, "case-open", "F-001"))
        code, out, _ = run_cli("--config", str(self.d / "scribe.yaml"), "case")
        self.assertIn("case-1", out)
        code, out, _ = run_cli("--config", str(self.d / "scribe.yaml"), "case", "show", "case-1")
        self.assertIn("refutes", out)
        self.assertIn("doing: a test", out)
        code, out, err = run_cli("--config", str(self.d / "scribe.yaml"), "case", "close", "case-1", "--as", "fixed",
                                 "--why", "x", "--by", "model:opus")
        self.assertEqual(code, 2)                                  # fixed needs the change that fixed it
        code, out, err = run_cli("--config", str(self.d / "scribe.yaml"), "case", "close", "case-1", "--as", "flagged",
                                 "--why", "can't settle", "--by", "model:opus", "--flag", "FL-001")
        self.assertEqual(code, 0, err)
        vs = RU.run(self.cfg, Store(self.cfg).load())
        self.assertFalse(self.by(vs, "case-open", "F-001"))



class HarvestTests(_Base):
    def transcript(self, lines):
        p = self.d / "projects" / "-proj" / "sess-1.jsonl"
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "a") as fh:
            for who, content, extra in lines:
                d = {"type": who, "timestamp": "2099-01-01T10:00:00", "message": {"content": content}}
                d.update(extra)
                fh.write(json.dumps(d) + "\n")
        return str(p)

    def test_harvest_candidates_and_filing(self):
        from scribe import harvest as H
        a = lambda t, **x: ("assistant", [{"type": "text", "text": t}], x)
        u = lambda c, **x: ("user", c, x)
        p = self.transcript([
            a("The report agrees. But F-001 is wrong: the report gives AUC 0.12 for one genre only."),
            a("The cache is stale, so I rebuilt it."),                                  # no record named: not kept
            a("Hedges clearly separate in every genre, per the records."),
            u("no, that's not what we decided"),                                        # the author pushing back
            u([{"type": "tool_result", "content": "that's wrong"}], toolUseResult={}),  # a tool result: skipped
            u("This session is being continued... you are wrong", isCompactSummary=True),
            u("Did we not calculate the genre bands?"),
        ])
        st = Store(self.cfg).load()
        new, read = H.run(self.cfg, st, since="2000-01-01", files=[p])
        whos = [(r["who"], r["ids"]) for r in new]
        self.assertIn(("assistant", ["F-001"]), whos)
        self.assertEqual(sum(1 for r in new if r["who"] == "author"), 2)
        self.assertEqual(len(new), 3)
        push = next(r for r in new if r["who"] == "author")
        self.assertEqual(push["priority"], "high")
        self.assertIn("every genre", push["before"])                              # the claim pushed back on
        again, _ = H.run(self.cfg, st, since="2000-01-01", files=[p])
        self.assertEqual(again, [])                                                # only new bytes are read
        self.assertFalse(K.open_cases(self.cfg))                                   # candidates open no case
        hid = next(r["id"] for r in new if r["who"] == "assistant")
        code, out, err = run_cli("--config", str(self.d / "scribe.yaml"), "clue", "F-001", "--class", "overstated",
                                 "--quote", "rarer in AI dialogue", "-e", f"{self.src}:3#refutes", "--from", hid,
                                 "--by", "model:test")
        self.assertEqual(code, 0, err)
        clue = list(K.load(self.cfg)[0].values())[0]
        self.assertTrue(clue["harvested"])
        self.assertIn(f"harvested {hid}", clue["how_found"])
        self.assertEqual(H.load(self.cfg)[hid]["status"], "filed")
        other = next(r["id"] for r in new if r["who"] == "author")
        code, _, _ = run_cli("--config", str(self.d / "scribe.yaml"), "harvest", "dismiss", other, "--by", "model:test")
        self.assertEqual(code, 2)                                                  # dismissing needs a reason
        code, _, _ = run_cli("--config", str(self.d / "scribe.yaml"), "harvest", "dismiss", other, "--by", "model:test",
                             "--why", "a scope question, not a claim")
        self.assertEqual(code, 0)


if __name__ == "__main__":
    unittest.main()
