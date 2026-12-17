"""scribe: config, kinds, blocks, cites, conditions, rules, trackers and views, on small made-up workspaces.
Run: python3 -m unittest discover tests"""
import contextlib
import datetime as dt
import io
import os
import re
import sys
import tempfile
import time
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from scribe import blocks, cites, conditions, config as C, render as R, rules as RU, track as T  # noqa: E402
from scribe.cli import main  # noqa: E402
from scribe.store import Store  # noqa: E402


def write(root, rel, text, age_days=0):
    p = Path(root) / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)
    if age_days:
        t = time.time() - age_days * 86400
        os.utime(p, (t, t))
    return p


def run_cli(*args):
    buf, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(err):
        code = main(list(args))
    return code, buf.getvalue(), err.getvalue()


class ConfigAndKinds(unittest.TestCase):
    def test_profiles_load_and_validate(self):
        for name in ("research", "decision-log"):
            cfg = C.load_data({"extends": name})
            RU.validate(cfg)
            self.assertTrue(cfg.kinds)

    def test_user_config_merges_over_profile(self):
        cfg = C.load_data({"extends": "research",
                           "rules": {"memory-only": {"enabled": False},
                                     "mine": {"type": "when", "if": {"field": "id", "eq": "F-001"}}},
                           "kinds": {"tool": {"enabled": False},
                                     "finding": {"fields": {"extra": {"type": "int"}}}}})
        self.assertNotIn("memory-only", cfg.rules)
        self.assertIn("mine", cfg.rules)
        self.assertNotIn("tool", cfg.kinds)
        self.assertIn("extra", cfg.kinds["finding"].fields)
        self.assertIn("statement", cfg.kinds["finding"].fields)      # profile fields kept
        self.assertIn("check", cfg.kinds["finding"].fields)          # common fields added

    def test_config_errors(self):
        bad = [
            {"kinds": {"a": {"id_prefix": "lower"}}},
            {"kinds": {"a": {"id_prefix": "A"}, "b": {"id_prefix": "A"}}},
            {"kinds": {"a": {"id_prefix": "A", "fields": {"x": {"type": "nope"}}}}},
            {"kinds": {"a": {"id_prefix": "A", "fields": {"x": {"type": "enum"}}}}},
            {"kinds": {"a": {"id_prefix": "A", "fields": {"x": {"type": "enum", "values": [True, "b"]}}}}},
            {"kinds": {"a": {"id_prefix": "A", "fields": {"x": {"type": "ref", "kinds": ["ghost"]}}}}},
            {"kinds": {"a": {"id_prefix": "A", "fields": {"cite": {}}}}},
            {"extends": "no-such-profile"},
        ]
        for data in bad:
            with self.assertRaises(C.ConfigError, msg=data):
                C.load_data(data)

    def test_rule_errors(self):
        base = {"kinds": {"a": {"id_prefix": "A"}}}
        for rule in ({"type": "bogus"}, {"type": "when"}, {"type": "when", "if": {"field": "x", "zap": 1}},
                     {"type": "when", "if": {"field": "x", "eq": 1}, "kinds": ["ghost"]},
                     {"type": "numbers-in-cite"}):
            cfg = C.load_data({**base, "rules": {"r": rule}})
            with self.assertRaises(RU.RuleError, msg=rule):
                RU.validate(cfg)

    def test_config_discovery_walks_up(self):
        with tempfile.TemporaryDirectory() as d:
            write(d, "scribe.yaml", "extends: decision-log\n")
            sub = Path(d) / "a" / "b"
            sub.mkdir(parents=True)
            old = os.environ.pop("SCRIBE_CONFIG", None)
            try:
                self.assertEqual(C.find_config(cwd=sub), Path(d).resolve() / "scribe.yaml")
            finally:
                if old is not None:
                    os.environ["SCRIBE_CONFIG"] = old

    def test_string_accepts_yaml_dates(self):
        import datetime as dt
        from scribe import kinds as K
        f = K.FieldSpec.from_config("concept", "first_used", {"type": "string"})
        self.assertIsNone(f.check(dt.date(2026, 11, 27), None))
        self.assertIn("single value", f.check(["a"], None))
        self.assertIn("one line", f.check("a\nb", None))

    def test_headline_template(self):
        cfg = C.load_data({"extends": "research"})
        self.assertEqual(cfg.kinds["flag"].headline_for({"type": "gap", "note": "x"}), "gap: x")
        self.assertEqual(cfg.kinds["flag"].headline_for({}), ":")


class Blocks(unittest.TestCase):
    DOC = """# Notes

Intro text, not a record.

## D-001 · Use YAML for config
<!--scribe
kind: decision
question: Which config format?
choice: YAML
status: decided
-->
Because people edit it by hand.

### a sub-heading inside the body
still body

## D-002: Second
<!--scribe
kind: decision
choice: [unclosed
-->

## Not a record
<!--scribe
kind: decision
-->
"""

    def test_parse(self):
        p = blocks.parse(self.DOC, "x.md")
        self.assertEqual([r.id for r in p.records], ["D-001", "D-002"])
        a, b = p.records
        self.assertEqual(a.kind, "decision")
        self.assertEqual(a.headline, "Use YAML for config")
        self.assertEqual(a.fields["choice"], "YAML")
        self.assertIn("still body", a.body)
        self.assertEqual(a.line, 5)
        self.assertTrue(b.error)
        self.assertEqual(len(p.orphans), 1)

    def test_serialize_round_trip(self):
        text = blocks.serialize("F-007", "finding", "A thing", {"statement": "A thing", "numbers": {"auc": 0.11}},
                                [{"path": "~/x.md", "lines": "3-4", "sha": "ab", "head": "h"}], "Body.")
        r = blocks.parse(text).records[0]
        self.assertEqual((r.id, r.kind, r.headline, r.body), ("F-007", "finding", "A thing", "Body."))
        self.assertEqual(r.fields["numbers"], {"auc": 0.11})
        self.assertEqual(r.cites[0]["lines"], "3-4")


class Cites(unittest.TestCase):
    def test_stamp_and_states(self):
        with tempfile.TemporaryDirectory() as d:
            src = write(d, "src.md", "title\n\nHedges are rarer in AI speech.\nAUC 0.12 on 303 windows.\nend\n")
            c = cites.stamp(src, 3, 4)
            self.assertEqual(c["lines"], "3-4")
            self.assertEqual(cites.verify(c).state, "clean")
            self.assertEqual(cites.verify(f"{src}:3").state, "unstamped")    # a string cite awaits `stamp`
            self.assertEqual(cites.verify("no-range").state, "invalid")
            # whitespace-only change stays clean
            src.write_text("title\n\n  Hedges are rarer   in AI speech.\nAUC 0.12 on 303 windows.\nend\n")
            self.assertEqual(cites.verify(c).state, "clean")
            # moved
            src.write_text("new line\ntitle\n\nHedges are rarer in AI speech.\nAUC 0.12 on 303 windows.\nend\n")
            v = cites.verify(c)
            self.assertEqual((v.state, v.new_lines), ("moved", (4, 5)))
            # drifted, first words still there
            src.write_text("title\n\nHedges are rarer in AI speech.\nAUC 0.15 on 303 windows.\nend\n")
            v = cites.verify(c)
            self.assertEqual(v.state, "drifted")
            self.assertIn("line 3", v.note)
            os.remove(src)
            self.assertEqual(cites.verify(c).state, "unreadable")
        self.assertEqual(cites.verify({"path": "x", "lines": "b"}).state, "invalid")
        self.assertEqual(cites.verify({"lines": "1"}).state, "invalid")

    def test_stamp_errors(self):
        with tempfile.TemporaryDirectory() as d:
            src = write(d, "s.md", "a\n\nb\n")
            with self.assertRaises(ValueError):
                cites.stamp(src, 2, 2)          # blank
            with self.assertRaises(ValueError):
                cites.stamp(src, 3, 9)          # out of range
        self.assertEqual(cites.parse_spec("/a/b.md:3-5"), ("/a/b.md", 3, 5))
        self.assertEqual(cites.parse_spec("/a/b.md:7"), ("/a/b.md", 7, 7))


class Conditions(unittest.TestCase):
    rec = blocks.Record("F-001", "finding", "h", {"control": "none", "lever": True, "tags": ["a"],
                                                  "numbers": {"auc": 0.12}, "n": 303}, [{"path": "~/m/x.md"}], "",
                        "p", 1)

    def test_ops(self):
        E = conditions.evaluate
        self.assertTrue(E({"field": "control", "eq": "none"}, self.rec))
        self.assertTrue(E({"field": "control", "in": ["none", "n/a"]}, self.rec))
        self.assertTrue(E({"field": "tags", "contains": "a"}, self.rec))
        self.assertTrue(E({"field": "missing_field", "missing": True}, self.rec))
        self.assertTrue(E({"field": "numbers", "matches": "auc"}, self.rec))
        self.assertTrue(E({"field": "n", "gte": 300, "lt": 400}, self.rec))
        self.assertTrue(E({"field": "cite.paths", "all_match": ["~/m/*"]}, self.rec))
        self.assertFalse(E({"field": "cite.paths", "all_match": ["~/other/*"]}, self.rec))
        self.assertTrue(E({"field": "cite.count", "eq": 1}, self.rec))
        self.assertTrue(E({"all": [{"field": "lever", "eq": True}, {"not": {"field": "control", "eq": "placebo"}}]},
                          self.rec))
        self.assertTrue(E({"any": [{"field": "kind", "eq": "x"}, {"field": "id", "matches": "^F-"}]}, self.rec))

    def test_check(self):
        for bad in ({}, {"field": "x"}, {"field": "x", "zap": 1}, {"all": "x"}, {"not": {"field": "x", "eq": 1},
                                                                             "field": "y"}):
            with self.assertRaises(conditions.ConditionError, msg=bad):
                conditions.check(bad)


class _Base(unittest.TestCase):
    """A research workspace: records citing a source doc, a tracker over two work folders."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = self.d = Path(self.tmp.name)
        self.src = write(d, "work/2026-12-01-alpha/REPORT.md",
                         "# Report\n\nHedge words in dialogue: human 6.9 vs AI 0.4 per 1k, AUC 0.12.\n"
                         "Contractions are not the tell (AUC 0.52).\n")
        c1 = cites.stamp(self.src, 3, 3)
        c2 = cites.stamp(self.src, 4, 4)
        write(d, "scribe.yaml", "extends: research\nstorage: {base: ., cache: .cache}\n")
        recs = [
            blocks.serialize("X-001", "experiment", "alpha", {"folder": "work/2026-12-01-alpha", "status": "done",
                                                             "findings": ["F-001", "F-002"]}, [c1]),
            blocks.serialize("F-001", "finding", "Hedges lean human",
                             {"statement": "Hedge words in speech are rarer in AI dialogue.",
                              "numbers": {"human": 6.9, "ai": 0.4, "auc": 0.12}, "evidence": "explore",
                              "numbers_what": {"human": "human hedge rate per 1k", "ai": "AI hedge rate per 1k",
                                               "auc": "AUC, hedge rate, human vs AI"},
                              "status": "current", "check": "matches-record", "experiment": "X-001",
                              "comparator": "AI romance", "models": "6 models", "length_control": "controlled",
                              "zone_error": "n/a", "certainty": "moderate"}, [c1]),
            blocks.serialize("F-002", "finding", "Contractions",
                             {"statement": "Contractions are not the tell.", "numbers": {"auc": 0.55},
                              "evidence": "explore", "status": "current", "lever": True, "certainty": "high"}, [c2]),
            blocks.serialize("F-003", "finding", "Memory only",
                             {"statement": "x", "evidence": "dev-only", "status": "superseded", "bogus": 1},
                             [{"path": "~/.claude/projects/p/memory/n.md", "lines": "1", "sha": "00"}]),
            blocks.serialize("RU-001", "ruling", "Settled already",
                             {"question": "q?", "status": "ruled", "ruling": "done"}, [c2]),
            blocks.serialize("RU-002", "ruling", "Still owed",
                             {"question": "q2?", "status": "open", "about": ["X-001"]}, [c2]),
            blocks.serialize("FL-001", "flag", "A gap",
                             {"type": "gap", "note": "check this", "status": "open", "about": ["F-001"]}),
            blocks.serialize("FL-002", "flag", "Elsewhere",
                             {"type": "gap", "note": "unrelated", "status": "open", "about": ["F-003"]}),
            blocks.serialize("C-001", "concept", "Hedge words",
                             {"definition": "maybe, perhaps", "term": "Hedges", "status": "current"}),
            blocks.serialize("CH-001", "chain", "Dialogue voice",
                             {"question": "Does dialogue carry a voice?", "status": "active", "open": ["F-002", "RU-001"],
                              "stands": [{"say": "Hedges clearly separate in every genre.", "refs": ["F-001"]},
                                         {"say": "Contractions don't.", "refs": ["F-002"]},
                                         {"say": "Nothing anchors this one."}],
                              "next": [{"say": "The author owes a ruling.", "refs": ["RU-002"]}],
                              "steps": [{"ref": "X-001", "why_next": "first look"},
                                        {"ref": "F-001", "why_next": "strongest measure"},
                                        {"ref": "F-404"}]}),
        ]
        write(d, "records/main.md", "# Records\n\n" + "\n".join(recs))
        self.cfg = C.load(str(d / "scribe.yaml"))
        self.store = Store(self.cfg).load()

    def tearDown(self):
        self.tmp.cleanup()

    def by(self, vs, rule, rec=None):
        return [v for v in vs if v.rule == rule and (rec is None or v.record == rec)]


class Workspace(_Base):

    def test_store(self):
        self.assertEqual(len(self.store.records), 10)
        self.assertEqual(self.store.next_id(self.cfg.kinds["finding"]), "F-004")
        self.assertEqual(self.store.next_id(self.cfg.kinds["tool"]), "T-001")

    def test_checks(self):
        vs = RU.run(self.cfg, self.store)
        self.assertFalse(self.by(vs, "numbers-in-cite", "F-001"), "6.9, 0.4 and .12 are all in the cited line")
        miss = self.by(vs, "numbers-in-cite", "F-002")
        self.assertTrue(miss and "0.55" in miss[0].message)
        self.assertTrue(self.by(vs, "lever-without-control", "F-002"))
        self.assertTrue(self.by(vs, "memory-only", "F-003"))
        self.assertTrue(self.by(vs, "superseded-without-successor", "F-003"))
        self.assertTrue(self.by(vs, "field-unknown", "F-003"))
        self.assertTrue(self.by(vs, "cite-unreadable", "F-003"))
        self.assertTrue(self.by(vs, "ref-missing", "CH-001"))
        self.assertFalse(self.by(vs, "auc-without-zone-error", "F-001"))
        self.assertTrue(self.by(vs, "auc-without-zone-error", "F-002"))
        self.assertTrue(self.by(vs, "current-but-unchecked", "F-002"))
        self.assertFalse([v for v in vs if v.record == "F-001" and v.severity in ("error", "warn")])

    def test_drift_is_caught(self):
        self.src.write_text(self.src.read_text().replace("AUC 0.12", "AUC 0.13"))
        vs = RU.run(self.cfg, Store(self.cfg).load())
        self.assertTrue(self.by(vs, "cite-drifted", "F-001"))
        nic = self.by(vs, "numbers-in-cite", "F-001")
        self.assertTrue(nic and "no readable cite" in nic[0].message)

    def test_refs_where_reads_the_target(self):
        vs = RU.run(self.cfg, self.store)
        stale = [v for v in vs if v.rule == "open-list-stale"]
        self.assertEqual([(v.record, v.severity) for v in stale], [("CH-001", "warn"), ("CH-001", "warn")])
        self.assertTrue(any(v.message.endswith("RU-001") for v in stale))   # ruled, still listed as open
        self.assertTrue(any(v.message.endswith("F-002") for v in stale))    # a finding has no `open` status
        bad = dict(self.cfg.rules)
        bad["x"] = {"type": "refs-where", "field": "open"}
        self.cfg.rules = bad
        with self.assertRaises(RU.RuleError):
            RU.validate(self.cfg)

    def test_checks_severity_override(self):
        cfg = C.load_data({"extends": "research", "checks": {"field-unknown": "off"},
                           "storage": {"base": str(self.d), "cache": ".cache"}})
        vs = RU.run(cfg, Store(cfg).load())
        self.assertFalse(self.by(vs, "field-unknown"))

    def test_render(self):
        pages = R.render(self.cfg, self.store, today=dt.date(2026, 12, 13))
        names = {p.relative_to(self.cfg.storage["pages"]).as_posix() for p in pages}
        self.assertIn("findings.md", names)
        self.assertIn("chains/CH-001.md", names)
        chain = pages[self.cfg.storage["pages"] / "chains" / "CH-001.md"]
        self.assertTrue(chain.startswith("---\nscribe: page\n"))
        self.assertIn("[**X-001**](../../records/main.md#L3) · alpha", chain)   # ids link to their record line
        self.assertIn("_why_next:_ strongest measure", chain)
        self.assertIn("F-404 (missing)", chain)
        self.assertIn("   - [**F-001**](../../records/main.md#L", chain)          # expand: the step's findings
        self.assertIn("evidence: explore", chain)
        stands = chain[chain.index("## Where it stands"):chain.index("## Next")]
        self.assertIn("0 of 3 sentence(s) reviewed by the author", stands)          # interpretation is labelled
        self.assertIn("- Hedges clearly separate in every genre. ([F-001](../../records/main.md#L", stands)
        self.assertIn("_moderate certainty_ · unreviewed", stands)                 # the label, from the field
        self.assertIn("_high certainty_", stands)
        self.assertIn("Nothing anchors this one. (⚑ names no record)", stands)
        unc = chain[chain.index('## On this page, but not in "Where it stands"'):]
        self.assertIn("FL-001**](", unc)                                       # omission made visible
        self.assertNotIn("F-001**](", unc.split("## Terms")[0])                 # named by a sentence
        self.assertNotIn("- **stands:**", chain)
        self.assertNotIn("- **open:**", chain)
        opened = chain[chain.index("## Open"):]
        self.assertIn("### Rulings the author owes", opened)                     # split_by kind, with labels
        self.assertIn("RU-001**](", opened)
        self.assertIn("⚑ listed here, but its status is ruled", opened)          # where: a stale open item is marked
        self.assertIn("RU-002**](", opened)                                     # gather: points at a step
        self.assertIn("FL-001**](", opened)                                     # gather: points at a step's finding
        self.assertIn("(gathered: points into this page)", opened)
        self.assertNotIn("FL-002", opened)                                      # points elsewhere
        self.assertIn("## Terms used on this page", chain)
        self.assertIn("C-001**](", chain)
        self.assertNotIn("⚑ 1 record", chain)
        self.src.write_text(self.src.read_text().replace("AUC 0.12", "AUC 0.13"))  # a cited passage changes
        R._DRIFT_CACHE.clear()
        again = R.render(self.cfg, Store(self.cfg).load(), today=dt.date(2026, 12, 13), write=False)
        chain2 = again[self.cfg.storage["pages"] / "chains" / "CH-001.md"]
        self.assertIn("record(s) on this page cite passages that changed", chain2)
        self.assertIn("⚑ 1 cite(s) drifted", chain2)
        findings = pages[self.cfg.storage["pages"] / "findings.md"]
        self.assertIn("## current", findings)
        self.assertIn("F-001", findings)
        exp = R.backlinks(self.cfg, self.store)
        self.assertIn("X-001", exp)

    def test_stamp(self):
        from scribe import cli
        rec = self.d / "records" / "new.md"
        src_rel = "../work/2026-12-01-alpha/REPORT.md"
        rec.write_text(
            "# New\n\n## F-010 · Short form\n<!--scribe\nkind: finding\nstatement: s\nevidence: explore\n"
            "status: current\ncite:\n  - " + str(self.src) + ":3\n  - {path: " + src_rel + ", lines: 4, note: kept}\n-->\n"
            "Body stays.\n\n## F-011 · Already stamped\n<!--scribe\nkind: finding\nstatement: t\nevidence: explore\n"
            "status: current\ncite:\n  - {path: " + str(self.src) + ", lines: 3, sha: deadbeefdeadbeef}\n-->\n", encoding="utf-8")
        before = rec.read_text()
        new, n, errs = cli.stamp_text(before, str(rec), today="2026-12-14")
        self.assertEqual((n, errs), (2, []))
        recs = {r.id: r for r in blocks.parse(new, str(rec)).records}
        c0, c1 = recs["F-010"].cites
        self.assertEqual(c0["sha"], cites.stamp(self.src, 3, 3)["sha"])
        self.assertEqual(c1["path"], src_rel)                        # relative paths stay relative
        self.assertEqual(c1["note"], "kept")                         # extra keys survive
        self.assertEqual(cites.verify(c1, rec.parent).state, "clean")
        rec.write_text(new, encoding="utf-8")                        # check reads a relative cite as stamp wrote it
        out = [v for v in RU.run(self.cfg, Store(self.cfg).load()) if v.record == "F-010"]
        self.assertFalse([v for v in out if v.rule.startswith("cite-")], out)
        self.assertEqual(recs["F-010"].body, "Body stays.")
        self.assertEqual(recs["F-011"].cites[0]["sha"], "deadbeefdeadbeef")  # never re-stamped: drift stays visible
        self.assertEqual(cli.stamp_text(new, str(rec))[1], 0)       # idempotent
        bad = before.replace(str(self.src) + ":3", str(self.src) + ":99")
        _, n2, errs2 = cli.stamp_text(bad, str(rec))
        self.assertEqual(n2, 1)
        self.assertTrue(errs2 and "out of range" in errs2[0])

    def test_stamp_rewrites_only_the_cites(self):
        from scribe import cli
        text = ("## F-020 · Kept as written\n<!--scribe\nkind: finding\n# why: the author's note\n"
                "statement: >\n  folded text\n  across lines\nevidence: explore   # tentative\n"
                "numbers: {auc: 0.10, version: 1.10}\nstatus: current\ncite:\n  - " + str(self.src) + ":3\n"
                "# trailing note\n-->\nBody.\n")
        new, n, errs = cli.stamp_text(text, str(self.d / "records" / "x.md"), today="2026-12-14")
        self.assertEqual((n, errs), (1, []))
        for keep in ("# why: the author's note", "  folded text", "evidence: explore   # tentative",
                     "numbers: {auc: 0.10, version: 1.10}", "# trailing note", "Body."):
            self.assertIn(keep, new)
        self.assertIn("sha:", new)
        two = text.replace("status: current\n", "status: current\ncite: []\n", 1)   # two cite keys: refuse
        new2, n2, errs2 = cli.stamp_text(two, "x.md")
        self.assertEqual((n2, new2), (0, two))
        self.assertTrue(errs2 and "by hand" in errs2[0])

    def test_numbers_match_by_value(self):
        cases = [(0.10, "AUC 0.10", True), ("6.90", "6.90 per 1k", True), ("0.10-0.21", "range 0.10-0.21", True),
                 ("12-13", "12-13", True), ("2026-12-14", "on 2026-12-14", True), (".91", "AUC 0.91", True),
                 ("0.91", "AUC .91", True), ("p < .05", "p < .05", True), ("GPT-4o", "gpt 4o", True),
                 (1234, "1\u2009234", True), (1234, "1,234", True), (303, "sizes 303,393", True),
                 ("1,2,3", "1, 2, 3", True), (1.0e-5, "1e-5", True), ("-0.12", "AUC \u22120.12", True),
                 ("6.9\u201310.5", "band 6.9\u201310.5", True),
                 (12, "AUC 12.5", False), (0.12, "AUC -0.12", False), ("6.9", "6.87", False),
                 ("0.9", "v0.9.1", False), (8100, "8 100 words", False)]
        for value, text, want in cases:
            nums, hay = RU._numbers(value), RU._haystack(text)
            got = bool(nums) and all(RU._found(x, hay) for x in nums)
            self.assertEqual(got, want, (value, text, nums, sorted(hay)))

    def test_cli(self):
        cfgp = str(self.d / "scribe.yaml")
        code, out, _ = run_cli("--config", cfgp, "ls", "finding")
        self.assertIn("3 records", out)
        code, out, _ = run_cli("--config", cfgp, "new", "finding", "Another")
        self.assertIn("## F-004 · Another", out)
        code, out, _ = run_cli("--config", cfgp, "cite", f"{self.src}:3")
        self.assertIn("sha:", out)
        code, out, _ = run_cli("--config", cfgp, "check", "--write")
        self.assertEqual(code, 1)                                  # F-003 and CH-001 carry errors
        self.assertTrue((self.d / "review" / "review.md").exists())
        code, out, _ = run_cli("--config", cfgp, "kinds", "finding")
        self.assertIn("*statement", out)
        code, out, _ = run_cli("--config", cfgp, "new", "finding", "Appended", "--append")
        self.assertIn("F-004 appended", out)
        self.assertEqual(Store(self.cfg).load().next_id(self.cfg.kinds["finding"]), "F-005")


class Tracker(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = self.d = Path(self.tmp.name)
        write(d, "work/2026-11-01-a/README.md",
              "# A\n\n- NT-Q2 ruling owed: two-sided bands\n- verdict owed on the hedge lexicon expansion\n"
              "- walk owed on the importer screen\n- NT-Q9 verdict owed on hedge lexicon scope\n"
              "- Author approved the importer screen walk plan in this same file\n", age_days=10)
        write(d, "work/2026-11-01-a/RULINGS.md", "- NT-Q2 ruled 11-20: bands are two-sided\n", age_days=2)
        write(d, "work/2026-11-01-a/HANDOFF.md",
              "Author approved the hedge lexicon expansion after the read.\n", age_days=1)
        write(d, "work/2026-11-01-a/OLD-RULINGS.md", "Author approved the importer screen walk.\n", age_days=30)
        write(d, "work/2026-11-02-b/README.md", "Rulings owed: see ../2026-11-01-a/README.md\n"
                                                "```\nverdict owed inside a fence\n```\n", age_days=5)
        write(d, "notes/n1.md", "The sampler ruling owed; START ~/x/none and "
              + str(d / "work/2026-11-01-a/README.md") + "\n", age_days=3)
        write(d, "work/2026-11-02-b/packets/p.md", "ruling owed in a packet\n")
        write(d, "scribe.yaml",
              "extends: research\nstorage: {base: ., cache: .cache}\n"
              "trackers:\n  owed:\n    roots: [work]\n    files: [" + str(d / "notes/*.md") + "]\n")
        self.cfg = C.load(str(d / "scribe.yaml"))

    def tearDown(self):
        self.tmp.cleanup()

    def test_run(self):
        items, written, tr = T.run(self.cfg, "owed", today=dt.date(2026, 12, 13))
        by = {(Path(i.path).parent.name + "/" + Path(i.path).name, i.line): i for i in items}
        self.assertNotIn(("packets/p.md", 1), by, "excluded folder")
        self.assertEqual(len([i for i in items if "fence" in i.text]), 0, "fenced lines are skipped")
        q2 = by[("2026-11-01-a/README.md", 3)]
        self.assertEqual((q2.status, q2.ids), ("settled", ["NT-Q2"]))
        self.assertTrue(q2.settle["path"].endswith("RULINGS.md"))
        hedge = by[("2026-11-01-a/README.md", 4)]
        self.assertEqual(hedge.status, "likely-settled")
        self.assertIn("hedge", hedge.settle["shared"])
        walk = by[("2026-11-01-a/README.md", 5)]
        self.assertEqual(walk.status, "open", "the only matching line is in a file older than the ask")
        q9 = by[("2026-11-01-a/README.md", 6)]
        self.assertEqual(q9.status, "open", "an ask with an id settles only by that id, not by shared words")
        self.assertEqual(walk.settle, None, "same-file word matches don't count")
        note = by[("notes/n1.md", 1)]
        self.assertEqual(note.unit, note.path)
        self.assertGreater(note.searched_files, 1, "follow_cited reaches the cited folder")
        b = by[("2026-11-02-b/README.md", 1)]
        self.assertGreater(b.searched_files, 1)
        page = written[0].read_text()
        self.assertTrue(page.startswith("---\nscribe: page\n"))
        self.assertIn("## open", page)
        self.assertTrue((Path(self.cfg.storage["cache"]) / "track-owed.json").exists())


class Faithfulness(_Base):
    """The V1 layer: certainty ceilings, claims, wording flags, omission, old cites, and the review log."""

    def test_claims_type(self):
        from scribe import kinds as K
        f = K.FieldSpec.from_config("chain", "stands", {"type": "claims"})
        self.assertIsNone(f.check([{"say": "a", "refs": ["F-001"]}, {"say": "b"}], blocks.ID_RE))
        self.assertIn("needs `say`", f.check([{"refs": ["F-001"]}], blocks.ID_RE))
        self.assertIn("unknown keys", f.check([{"say": "a", "ref": "F-001"}], blocks.ID_RE))
        self.assertIn("record ids", f.check([{"say": "a", "refs": "F-001"}], blocks.ID_RE))
        self.assertEqual(f.refs_in([{"say": "a", "refs": ["F-001", "F-002"]}, {"say": "b", "refs": ["F-001"]}]),
                         ["F-001", "F-002"])
        with self.assertRaises(C.ConfigError):        # labels belong to an enum's values
            C.load_data({"kinds": {"a": {"id_prefix": "A", "fields": {
                "x": {"type": "enum", "values": ["p"], "labels": {"q": "Q"}}}}}})

    def test_certainty_ceiling(self):
        vs = RU.run(self.cfg, self.store)
        self.assertTrue(self.by(vs, "certainty-above-evidence", "F-002"))     # high on explore evidence
        self.assertTrue(self.by(vs, "certainty-lever-uncontrolled", "F-002"))
        self.assertFalse(self.by(vs, "certainty-above-evidence", "F-001"))    # moderate on explore is fine

    def test_wording_and_omission(self):
        vs = RU.run(self.cfg, self.store)
        settled = self.by(vs, "settled-wording", "CH-001")
        self.assertTrue(any('CH-001/stands/1: "clearly"' in v.message and "rests on F-001" in v.message
                            for v in settled), [v.message for v in settled])
        self.assertTrue(any('"every genre"' in v.message for v in self.by(vs, "generic-wording", "CH-001")))
        self.assertFalse(any("stands/2" in v.message for v in settled))      # F-002 is high: settled wording is allowed
        un = self.by(vs, "claim-unreferenced", "CH-001")
        self.assertEqual([v.message.split()[0] for v in un], ["CH-001/stands/3"])
        cov = self.by(vs, "summary-covers", "CH-001")
        self.assertTrue(cov and "FL-001" in cov[0].message and "FL-002" not in cov[0].message)

    def test_old_cite_does_not_count(self):
        c1 = cites.stamp(self.src, 3, 3)
        c2 = dict(cites.stamp(self.src, 4, 4), old=True)
        rec = blocks.serialize("F-009", "finding", "Mixed", {"statement": "AUC 0.52 now.", "numbers": {"auc": 0.52},
                                                             "evidence": "explore", "status": "current"}, [c1, c2])
        write(self.d, "records/more.md", rec)
        vs = RU.run(self.cfg, Store(self.cfg).load())
        nic = self.by(vs, "numbers-in-cite", "F-009")
        self.assertTrue(nic and "0.52" in nic[0].message)                     # the number lives only in the old cite
        c2.pop("old")
        write(self.d, "records/more.md", blocks.serialize("F-009", "finding", "Mixed", {
            "statement": "AUC 0.52 now.", "numbers": {"auc": 0.52}, "evidence": "explore", "status": "current"}, [c1, c2]))
        self.assertFalse(self.by(RU.run(self.cfg, Store(self.cfg).load()), "numbers-in-cite", "F-009"))

    def test_review_cycle(self):
        from scribe import review as RV, units as U
        rec = self.store.by_id["CH-001"]
        pkt = RV.packet(self.cfg, self.store, rec, today=dt.date(2026, 12, 14))
        heads = [m.groups() for m in map(RV.HEAD_RE.match, pkt.splitlines()) if m]
        self.assertEqual([h[1] for h in heads], ["CH-001/stands/1", "CH-001/stands/2", "CH-001/stands/3",
                                                 "CH-001/next/1", "CH-001/steps.why_next/1",
                                                 "CH-001/steps.why_next/2"])
        self.assertIn("**⚑clearly**", pkt)                                     # lint hits highlighted
        self.assertIn("> Hedge words in dialogue: human 6.9 vs AI 0.4", pkt)   # the cited line, quoted
        self.assertIn("Weakest grade it rests on: **moderate certainty**", pkt)
        self.assertIn("## Records on the page that no sentence names", pkt)
        filled = pkt.replace("verdict: \nwhy: ", "VERDICT", 6)
        verdicts = iter([("overstated", "F-001 is explore-level, one corpus"), ("ok", ""), ("unclear", ""),
                         ("ok", ""), ("ok", ""), ("ok", "")])
        while "VERDICT" in filled:
            v, w = next(verdicts)
            filled = filled.replace("VERDICT", f"verdict: {v}\nwhy: {w}", 1)
        logged, problems = RV.apply(self.cfg, self.store, filled, "author", today=dt.date(2026, 12, 14))
        self.assertEqual((len(logged), problems), (6, []))
        vs = RU.run(self.cfg, self.store)
        obj = self.by(vs, "review-objection", "CH-001")
        self.assertEqual(sorted(v.message.split(":")[0] for v in obj), ["CH-001/stands/1", "CH-001/stands/3"])
        R._DRIFT_CACHE.clear()
        page = R.render(self.cfg, self.store, today=dt.date(2026, 12, 14), write=False)[
            self.cfg.storage["pages"] / "chains" / "CH-001.md"]
        self.assertIn("1 of 3 sentence(s) reviewed by the author", page)
        self.assertIn("⚑ overstated", page)
        self.assertIn("✓ author 2026-12-14", page)
        # a model reviewer: flag only, measured against the author
        mpkt = filled.replace("verdict: overstated", "verdict: ok").replace("verdict: unclear", "verdict: ok")
        mpkt = mpkt.replace("verdict: ok\nwhy: \n\n## 2.", "verdict: wrong\nwhy: \n\n## 2.")
        RV.apply(self.cfg, self.store, mpkt, "model:test", today=dt.date(2026, 12, 14))
        st = RV.stats(self.cfg)["reviewers"]["model:test"]
        self.assertEqual((st["missed"], st["false_flag"]), (2, 0))
        # revise the overstated sentence: it is new wording, so unreviewed; the author's ok closes it
        text = (self.d / "records/main.md").read_text().replace("Hedges clearly separate in every genre.",
                                                               "Hedges separate in this corpus (explore half).")
        (self.d / "records/main.md").write_text(text)
        st2 = Store(self.cfg).load()
        u = [x for x in U.units(self.cfg, st2, st2.by_id["CH-001"]) if x.key == "CH-001/stands/1"][0]
        self.assertIsNone(RV.State(self.cfg).current(u))
        self.assertFalse([v for v in self.by(RU.run(self.cfg, st2), "review-objection") if "stands/1" in v.message])
        pk2 = RV.packet(self.cfg, st2, st2.by_id["CH-001"], today=dt.date(2026, 12, 15))
        self.assertIn("_Already reviewed: author said ok", pk2)                # unchanged sentences keep their verdict
        one = pk2.split("## 1. ")[1].split("## 2. ")[0]
        RV.apply(self.cfg, st2, "## 1. " + one.replace("verdict: ", "verdict: ok"), "author",
                 today=dt.date(2026, 12, 15))
        rev = RV.stats(self.cfg)["revisions"]
        self.assertEqual((rev["revised_after_objection"], rev["revision_ok"]), (1, 1))   # two objections, one wording
        self.assertEqual(rev["checked_by"], {"author": {"revision_ok": 1, "revision_objected_again": 0}})

    def test_revision_checked_by_model_only(self):
        # review, rewrite and re-review all by models on one day: the loop still counts, by whoever checked the rewrite
        from scribe import review as RV
        RV.apply(self.cfg, self.store, RV.packet(self.cfg, self.store, self.store.by_id["CH-001"],
                                                 today=dt.date(2026, 12, 14)).replace("verdict: ", "verdict: wrong", 1),
                 "model:a", today=dt.date(2026, 12, 14))
        p = self.d / "records/main.md"
        p.write_text(p.read_text().replace("Hedges clearly separate in every genre.",
                                           "Hedges separate in this corpus (explore half)."))
        st2 = Store(self.cfg).load()
        RV.apply(self.cfg, st2, RV.packet(self.cfg, st2, st2.by_id["CH-001"], today=dt.date(2026, 12, 14))
                 .replace("verdict: \n", "verdict: ok\n"), "model:b", today=dt.date(2026, 12, 14))
        rev = RV.stats(self.cfg)["revisions"]
        self.assertEqual(rev["checked_by"], {"model:b": {"revision_ok": 1, "revision_objected_again": 0}})

    def test_review_cli(self):
        code, out, err = run_cli("--config", str(self.d / "scribe.yaml"), "review", "packet", "CH-001",
                                 "--for", "write")
        self.assertEqual(code, 0, err)
        p = next((self.d / "review" / "packets").glob("CH-001-write-*.md"))
        self.assertIn("from the records and quoted lines below", p.read_text())
        self.assertNotIn("verdict:", p.read_text())
        code, out, _ = run_cli("--config", str(self.d / "scribe.yaml"), "review", "status", "CH-001")
        self.assertIn("6 sentences · 0 reviewed ok", out)


class GraphTests(_Base):
    """Edges from id fields, and text that rests on a changed record flagged at any depth."""

    def test_edges_and_trace(self):
        from scribe import graph as G
        g = G.build(self.cfg, self.store)
        keys = {e.key for e in g.edges}
        self.assertIn("CH-001/stands→F-001", keys)
        self.assertIn("CH-001/steps→F-404", keys)                        # dangling, still an edge
        self.assertTrue(any(k.startswith("F-001/cites→doc:") for k in keys))
        back = [n for n, _, _ in G.trace(g, "F-001", "back")]
        self.assertIn("CH-001", back)
        self.assertIn("FL-001", back)
        fwd = {n for n, _, _ in G.trace(g, "CH-001", "forward", depth=1)}
        self.assertTrue({"F-001", "F-002", "RU-002", "X-001"} <= fwd)
        rests = {e.key for e in G.rest_edges(self.cfg, g)}
        self.assertIn("FL-001/about→F-001", rests)
        self.assertNotIn("X-001/findings→F-001", rests)                   # an experiment lists findings; it isn't written from them

    def test_changed_record_flags_what_rests_on_it(self):
        from scribe import graph as G
        g = G.build(self.cfg, self.store)
        stamps = {}
        n = G.baseline(self.cfg, g, stamps, "2026-12-14")
        self.assertGreater(n, 5)
        self.assertFalse(any(v.rule == "rests-on-changed" for v in RU.run(self.cfg, self.store)))
        G.save_stamps(self.cfg, stamps)
        self.assertFalse(any(v.rule == "rests-on-changed" for v in RU.run(self.cfg, self.store)))
        f = self.d / "records/main.md"
        f.write_text(f.read_text().replace("Hedge words in speech are rarer in AI dialogue.",
                                           "Hedge words in speech are rarer in AI dialogue, in romance only."))
        f.write_text(f.read_text().replace("q?\n", "q, reworded?\n", 1) if False else f.read_text())
        st = Store(self.cfg).load()
        vs = RU.run(self.cfg, st)
        ch = self.by(vs, "rests-on-changed", "CH-001")
        self.assertTrue(any("F-001" in v.message and "statement" in v.message for v in ch))
        self.assertTrue(self.by(vs, "rests-on-changed", "FL-001"))
        self.assertFalse(self.by(vs, "rests-on-changed", "RU-002"))      # RU-002 rests on X-001, which didn't change
        # a re-read clears it
        stamps = G.load_stamps(self.cfg)
        G.ack(self.cfg, G.build(self.cfg, st), stamps, "CH-001", "2026-12-15", "author")
        G.save_stamps(self.cfg, stamps)
        vs = RU.run(self.cfg, Store(self.cfg).load())
        self.assertFalse(self.by(vs, "rests-on-changed", "CH-001"))
        self.assertTrue(self.by(vs, "rests-on-changed", "FL-001"))       # FL-001 wasn't re-read

    def test_change_travels_down_a_chain(self):
        from scribe import graph as G
        stamps = {}
        G.baseline(self.cfg, G.build(self.cfg, self.store), stamps, "2026-12-14")
        G.save_stamps(self.cfg, stamps)
        f = self.d / "records/main.md"
        f.write_text(f.read_text().replace("folder: work/2026-12-01-alpha", "folder: work/2026-12-01-alpha-v2"))
        vs = RU.run(self.cfg, Store(self.cfg).load())
        self.assertTrue(self.by(vs, "rests-on-changed", "RU-002"))
        self.assertTrue(self.by(vs, "rests-on-changed", "CH-001"))       # CH-001's steps name X-001 directly
        pend = " ".join(v.message for v in self.by(vs, "rests-on-pending", "FL-001"))
        self.assertEqual(pend, "")                                       # FL-001 rests on F-001 only
        stamps = G.load_stamps(self.cfg)
        G.ack(self.cfg, G.build(self.cfg, Store(self.cfg).load()), stamps, "CH-001", "2026-12-15", "author", ["steps"])
        G.save_stamps(self.cfg, stamps)
        vs = RU.run(self.cfg, Store(self.cfg).load())
        self.assertFalse(self.by(vs, "rests-on-changed", "CH-001"))
        msgs = " ".join(v.message for v in self.by(vs, "rests-on-pending", "CH-001"))
        self.assertIn("CH-001 -next→ RU-002 -about→ X-001", msgs)          # two hops down: told, not warned
        self.assertIn("folder", msgs)

    def test_rests_on_unsound(self):
        vs = RU.run(self.cfg, self.store)
        self.assertTrue(any("F-003" in v.message for v in self.by(vs, "rests-on-unsound", "FL-002")))


class GateTests(_Base):
    """Changes go through the checks first; a refused change writes nothing; every decision and change is logged."""

    def test_amend_new_refuse_history(self):
        from scribe import gate as GT
        f = self.d / "records/main.md"
        before = f.read_text()
        # an amend: one field changes, the rest of the file is byte-identical outside the block
        res = GT.put(self.cfg, self.store, [{"id": "F-002", "set": {"statement": "Contractions are not the tell (AUC 0.55)."},
                                             "unset": ["lever"]}], "model:test", "reworded", today="2026-12-14")
        self.assertTrue(res.accepted, res.refused or res.problems)
        after = f.read_text()
        self.assertIn("Contractions are not the tell (AUC 0.55).", after)
        self.assertEqual(after.split("## F-002")[0], before.split("## F-002")[0])   # blocks before it untouched
        self.assertIn("## F-003", after)
        st = Store(self.cfg).load()
        self.assertNotIn("lever", st.by_id["F-002"].fields)
        self.assertEqual(st.by_id["F-002"].cites, self.store.by_id["F-002"].cites)
        # a new record gets the next id and stamped cites
        src = str(self.src)
        res = GT.put(self.cfg, st, [{"kind": "flag", "headline": "New gap", "set": {"type": "gap", "note": "n",
                                     "status": "open", "about": ["F-002"]}, "cite": [f"{src}:4"], "file": str(f)}],
                     "model:test", today="2026-12-14")
        self.assertTrue(res.accepted, res.refused or res.problems)
        st = Store(self.cfg).load()
        self.assertIn("FL-003", st.by_id)
        self.assertTrue(st.by_id["FL-003"].cites[0]["sha"])
        # a change that adds an error is refused whole: nothing is written
        snap = f.read_text()
        res = GT.put(self.cfg, st, [{"id": "F-001", "set": {"statement": "ok"}},
                                    {"id": "F-002", "set": {"evidence": "proven"}}], "model:test", today="2026-12-14")
        self.assertFalse(res.accepted)
        self.assertTrue(any(v.rule == "field-type" and v.record == "F-002" for v in res.refused))
        self.assertEqual(f.read_text(), snap)
        # errors already on disk (F-003's unknown field is only a warning; ref-missing F-404 is an error) don't block
        res = GT.put(self.cfg, st, [{"id": "F-001", "set": {"comparator": "AI romance, 6 models"}}], "author")
        self.assertTrue(res.accepted, res.refused)
        hist = GT.history(self.cfg, "F-002")
        self.assertEqual(hist[0]["fields"]["statement"][1], "Contractions are not the tell (AUC 0.55).")
        self.assertIn("lever", hist[0]["fields"])
        log = (self.d / "review/gate.jsonl").read_text().splitlines()
        self.assertEqual([json.loads(x)["accepted"] for x in log], [True, True, False, True])   # refusals logged too
        self.assertTrue(GT.build(self.cfg, st, [{"id": "F-001", "zap": 1}]).problems)

class NotStatedLists(unittest.TestCase):
    def test_list_not_stated_is_empty(self):
        from scribe import extract as E
        self.assertTrue(E._empty(["not stated"]))
        self.assertFalse(E._empty(["romance"]))
        self.assertFalse(E._empty(False))


class PredictionRoles(_Base):
    """A direction against a prediction needs the prediction's passage, cited with a role; packets label it."""

    def test_direction_needs_a_prediction_cite(self):
        from scribe import gate as GT, extract as E
        plan = write(self.d, "work/2026-12-01-alpha/PREREG.md", "# Prereg\n\nWe predict fewer hedges in AI dialogue.\n")
        res = GT.put(self.cfg, self.store, [{"id": "F-001", "set": {"direction": "as-predicted"}}], "model:test")
        self.assertTrue(res.accepted, res.refused)
        st = Store(self.cfg).load()
        vs = RU.run(self.cfg, st)
        self.assertTrue(self.by(vs, "direction-unpredicted", "F-001"))
        pk = E.packet(self.cfg, st, [st.by_id["F-001"]])
        self.assertIn("No passage is marked **prediction**", pk)
        res = GT.put(self.cfg, st, [{"id": "F-001", "cite_add": [{"path": str(plan), "lines": "3", "role": "prediction"}]}],
                     "model:test")
        self.assertTrue(res.accepted, res.refused or res.problems)
        st = Store(self.cfg).load()
        rec = st.by_id["F-001"]
        self.assertEqual(len(rec.cites), 2)
        self.assertEqual(rec.cites[1]["role"], "prediction")
        self.assertTrue(rec.cites[1]["sha"])
        vs = RU.run(self.cfg, st)
        self.assertFalse(self.by(vs, "direction-unpredicted", "F-001"))
        pk = E.packet(self.cfg, st, [rec])
        self.assertIn("· **prediction**:", pk)
        self.assertNotIn("No passage is marked **prediction**", pk)
        # an undeclared role is flagged
        res = GT.put(self.cfg, st, [{"id": "F-002", "cite_add": [{"path": str(plan), "lines": "3", "role": "hunch"}]}],
                     "model:test")
        self.assertTrue(res.accepted)
        self.assertTrue(self.by(RU.run(self.cfg, Store(self.cfg).load()), "cite-role-unknown", "F-002"))


class WatchTests(_Base):
    """The hooks: new write-ups are queued once, a cite of them settles them, checks rerun only when inputs change."""

    def test_watch_queue_notice(self):
        from scribe import watch as W
        cfg = C.load_data(dict(self.cfg.data, watch={"roots": [str(self.d / "work")], "names": ["REPORT*.md", "RESULTS*.md"],
                                                     "since": "2000-01-01"}), str(self.d / "scribe.yaml"))
        out = W.run(cfg, Store, today="2099-01-01", render=False)
        self.assertEqual(out["queued_now"], 1)                      # the existing REPORT.md, newer than `since`
        q = W.queued(cfg)
        self.assertEqual([e["where"] for e in q.values()], ["covered"])   # records cite its folder
        self.assertIn("1 new write-up", W.notice(cfg, Store(cfg).load()))
        again = W.run(cfg, Store, today="2099-01-01", render=False)
        self.assertEqual(again["queued_now"], 0)                    # seen: not queued twice
        new = write(self.d, "work/2026-12-02-beta/RESULTS.md", "# Results\n\nNothing.\n")
        os.utime(new, (time.time() + 5, time.time() + 5))
        out = W.run(cfg, Store, today="2099-01-02", render=False)
        self.assertEqual(out["queued_now"], 1)
        self.assertEqual(W.queued(cfg)[str(new.resolve())]["where"], "elsewhere")
        n, missing = W.mark_done(cfg, [str(new)], "author", today="2099-01-02")
        self.assertEqual((n, missing), (1, []))
        self.assertNotIn(str(new.resolve()), W.waiting(cfg, Store(cfg).load()))
        # a record citing a queued write-up, stamped on or after it was queued, settles it without a mark
        st = Store(cfg).load()
        e = W.handled_by_cite(st, {str(self.src): {"queued": "2000-01-01", "done": None}})
        self.assertTrue(e[str(self.src)]["done"])
        # a new problem since the last run is reported once
        f = self.d / "records/main.md"
        f.write_text(f.read_text().replace("evidence: explore\n", "evidence: proven\n", 1))
        os.utime(f, (time.time() + 10, time.time() + 10))
        out = W.run(cfg, Store, today="2099-01-02", render=False)
        self.assertTrue(any("field-type" in k for k in out["new"]))
        self.assertIn("error", W.notice(cfg, Store(cfg).load()))


class LinkedTests(_Base):
    """One graph: records joined to files (and, when built, the map). Without a map the record half still answers."""

    def test_record_and_doc_views(self):
        from scribe import linked as L
        j = L.Joined(self.cfg, self.store)
        src = str(Path(self.src).resolve())
        self.assertEqual(j.by_path[src], {"X-001", "F-001", "F-002", "RU-001", "RU-002"})
        out = "\n".join(L.show_record(j, "F-001"))
        self.assertIn("← stands: CH-001", out)                  # what rests on it
        self.assertIn("← about: FL-001", out)
        self.assertIn("other records citing the same files:", out)
        self.assertIn("X-001", out.split("other records citing the same files:")[1])
        self.assertIn("(outside the map)", out)                 # no map built: said, not hidden
        doc = "\n".join(L.show_doc(j, self.src))
        self.assertIn("records citing it:", doc)
        self.assertIn("F-001", doc)
        self.assertIn("[lines 3]", doc)
        self.assertEqual(sorted(j.records_under(str(Path(self.src).resolve().parent))),
                         ["F-001", "F-002", "RU-001", "RU-002", "X-001"])
        self.assertIn("⚑", j.status("F-003"))                   # problems ride along with every record named

    def test_brief(self):
        from scribe import brief as B, linked as L
        write(self.d, "work/2026-12-01-alpha/NOTES.md", "# later notes\n")
        j = L.Joined(self.cfg, self.store)
        out = "\n".join(B.brief(self.cfg, self.store, "hedges dialogue", j))
        self.assertIn("## CH-001", out)                                   # the page that gathers the matches
        self.assertIn("Hedges clearly separate in every genre.", out)    # its lead sentences, from the view's `lead`
        self.assertIn("RU-002", out.split("## Records")[0])               # an open item the view's section gathers
        self.assertIn("NOTES.md · no record cites it", out)               # where the records stop
        self.assertNotIn("REPORT.md · no record", out)                    # cited and read since it changed
        self.assertIn("unrecorded", "\n".join(B.brief(self.cfg, self.store, "sourdough", j)))

    def test_export_contract_for_sieve(self):
        # what sieve's records.py reads: record text, live checks, the page and its members, cite lines, owned folders
        from scribe import graph as G
        out, m = G.write_export(self.cfg, self.store, RU.run(self.cfg, self.store))
        j = json.loads(out.read_text())["graph"]
        meta = {n["metadata"]["record"]: n["metadata"] for n in j["nodes"].values() if n["metadata"].get("record")}
        self.assertIn("Hedge words in speech", meta["F-001"]["text"])
        self.assertEqual(meta["F-001"]["checks"], [])
        self.assertTrue(meta["F-003"]["checks"])                              # its problems ride along
        self.assertTrue(meta["CH-001"]["page"].endswith("pages/chains/CH-001.md"))
        self.assertIn("F-001", meta["CH-001"]["members"])
        self.assertIn("RU-002", meta["CH-001"]["members"])                    # gathered by the view's open section
        cite = [e for e in j["edges"] if e["relation"] == "cites" and e["source"].endswith("#F-001")][0]
        self.assertEqual((cite["target"], cite["metadata"]["lines"]), (str(Path(self.src).resolve()), "3"))
        self.assertIn(str(Path(self.cfg.storage["records"]).resolve()), j["metadata"]["owned"])
        self.assertTrue(j["metadata"]["with_checks"])

    def test_related_cli_without_map(self):
        code, out, err = run_cli("--config", str(self.d / "scribe.yaml"), "related", "F-002")
        self.assertEqual(code, 0, err)
        self.assertIn("F-002 · Contractions", out)


class RegistryTests(_Base):
    """Registries are read in place: entries can be pointed at, a missing one is caught, a changed one flags its users."""

    def test_registry_refs_and_drift(self):
        from scribe import gate as GT, graph as G, registry as RG
        reg = write(self.d, "ext/detectors.yaml", "- {id: hedge-rate, name: Hedge rate, evidence: explore}\n"
                                                  "- {id: q-rate, name: Question rate, evidence: dev-only}\n")
        sheets = write(self.d, "ext/sheets/drafts.md", "---\nid: drafts\nname: drafts: the series in progress\nrole: subject\n---\n# drafts\n")
        data = dict(self.cfg.data)
        data["registries"] = {"detector": {"file": str(reg), "headline": "{name}"},
                              "corpus": {"frontmatter": str(self.d / "ext/sheets/*.md")}}
        data["kinds"] = dict(data["kinds"])
        data["kinds"]["finding"] = dict(data["kinds"]["finding"])
        data["kinds"]["finding"]["fields"] = dict(data["kinds"]["finding"]["fields"],
                                                  detectors={"type": "refs", "kinds": ["detector"]},
                                                  corpora={"type": "refs", "kinds": ["corpus"]})
        data["graph"] = dict(data.get("graph") or {})
        data["graph"]["rests_on"] = dict(data["graph"].get("rests_on") or {}, finding=["detectors"])
        cfg = C.load_data(data, str(self.d / "scribe.yaml"))
        st = Store(cfg).load()
        self.assertEqual(sorted(st.external), ["corpus:drafts", "detector:hedge-rate", "detector:q-rate"])
        self.assertEqual(st.external["corpus:drafts"].fields["name"], "drafts: the series in progress")   # not YAML: line-read
        self.assertNotIn("detector:hedge-rate", [r.id for r in st.records])
        res = GT.put(cfg, st, [{"id": "F-001", "set": {"detectors": ["detector:hedge-rate"], "corpora": ["corpus:drafts"]}}],
                     "model:test")
        self.assertTrue(res.accepted, res.refused)
        st = Store(cfg).load()
        vs = RU.run(cfg, st)
        self.assertFalse(self.by(vs, "ref-missing", "F-001"))
        res = GT.put(cfg, st, [{"id": "F-001", "set": {"detectors": ["detector:nope"]}}], "model:test")
        self.assertFalse(res.accepted)                       # a pointer to no entry is an error: refused
        res = GT.put(cfg, st, [{"id": "F-001", "set": {"corpora": ["detector:q-rate"]}}], "model:test")
        self.assertTrue(any(v.rule == "ref-kind" for v in res.refused))
        G.save_stamps(cfg, (lambda s: (G.baseline(cfg, G.build(cfg, st), s, "2026-12-14"), s)[1])(G.load_stamps(cfg)))
        self.assertFalse(self.by(RU.run(cfg, Store(cfg).load()), "rests-on-changed", "F-001"))
        reg.write_text(reg.read_text().replace("evidence: explore", "evidence: failed-heldout"))
        self.assertTrue(self.by(RU.run(cfg, Store(cfg).load()), "rests-on-changed", "F-001"))   # the registry moved
        with self.assertRaises(RG.RegistryError):
            RG.specs(C.load_data(dict(self.cfg.data, registries={"doc": {"file": str(reg)}}), str(self.d / "scribe.yaml")))


class ContextTests(_Base):
    """A bundle for a question: ranked, expanded along the graph, packed to a budget, the same every time."""

    def test_pack_is_deterministic_and_budgeted(self):
        from scribe import context as CX
        vs = RU.run(self.cfg, self.store)
        order, used = CX.pack(self.cfg, self.store, "hedge words in dialogue", 400, violations=vs)
        self.assertIn("F-001", [x.id for x in order[:2]])                 # among the best matches
        ids = [x.id for x in order]
        self.assertNotIn("F-003", [x.id for x in order if x.why.startswith("seed")])   # superseded: never a seed
        self.assertIn("CH-001", ids)                                      # found, or reached along the graph
        self.assertLessEqual(used, 400)
        text = CX.bundle(self.cfg, self.store, "hedge words in dialogue", order, used, 400)
        self.assertIn("### F-001 · Hedges lean human", text)
        self.assertIn("trust:", text)
        self.assertIn("work/2026-12-01-alpha/REPORT.md:3", text)          # its cite, to go and check
        again = CX.bundle(self.cfg, self.store, "hedge words in dialogue",
                          *CX.pack(self.cfg, self.store, "hedge words in dialogue", 400, violations=vs), 400)
        self.assertEqual(text, again)
        small, _ = CX.pack(self.cfg, self.store, "hedge words in dialogue", 60, violations=vs)
        self.assertTrue(any(not x.full for x in small))                   # over budget: listed by identity only
        pinned, _ = CX.pack(self.cfg, self.store, "contractions", 10, pins=["RU-002"], violations=vs)
        self.assertTrue(pinned[0].pinned and pinned[0].full)              # a pin is always in full
        self.assertTrue(any("⚑" in x.text for x in order if x.id == "CH-001"))   # open problems travel with it


class Provenance(_Base):
    """Data pointers rechecked against output files, and blind double extraction compared by code."""

    def _rec(self, data, numbers, extra=None):
        c1 = cites.stamp(self.src, 3, 3)
        f = {"statement": "s", "numbers": numbers, "evidence": "explore", "status": "current", **(extra or {})}
        write(self.d, "records/prov.md", blocks.serialize("F-020", "finding", "Prov", f, [c1], data=data))
        return Store(self.cfg).load()

    def test_data_pointers(self):
        from scribe import provenance as P
        write(self.d, "work/2026-12-01-alpha/summary.json",
              '{"head": {"hedge in": {"auc": 0.12036, "out": 0.6402}}, "n": 1006}')
        write(self.d, "work/2026-12-01-alpha/rows.csv", "model,auc,split\nopus,0.093,dev\nglm,0.0933,dev\nqwen,0.127,test\n")
        ptrs = [{"name": "auc", "path": "../work/2026-12-01-alpha/summary.json", "key": ["head", "hedge in", "auc"]},
                {"name": "out", "path": "../work/2026-12-01-alpha/summary.json", "key": ["head", "hedge in", "out"],
                 "scale": 100},
                {"name": "n", "path": "../work/2026-12-01-alpha/summary.json", "key": "n"},
                {"name": "opus", "path": "../work/2026-12-01-alpha/rows.csv", "row": {"model": "opus"}, "key": "auc"},
                {"name": "dev", "path": "../work/2026-12-01-alpha/rows.csv", "count": {"split": "dev"}},
                {"name": "wrong", "path": "../work/2026-12-01-alpha/summary.json", "key": "n"},
                {"name": "gone", "path": "../work/2026-12-01-alpha/summary.json", "key": "head.nope"}]
        st = self._rec(ptrs, {"auc": "0.12", "out": "64%", "n": "1,006", "opus": "0.09", "dev": 2, "wrong": "1,060",
                              "gone": 1})
        states = {d.name: d.state for d in P.check_record(self.cfg, st.by_id["F-020"])}
        self.assertEqual(states, {"auc": "match", "out": "match", "n": "match", "opus": "match", "dev": "match",
                                  "wrong": "mismatch", "gone": "no-key"})
        vs = RU.run(self.cfg, st)
        self.assertTrue(any("1,060" in v.message and "1006" in v.message for v in self.by(vs, "data-mismatch", "F-020")))
        self.assertTrue(self.by(vs, "data-no-key", "F-020"))
        nic = " ".join(v.message for v in vs if v.rule.startswith("numbers") and v.record == "F-020")
        self.assertIn("1,060", nic)                      # a mismatched value still has to be in the cite
        self.assertNotIn("1,006", nic)                   # a value its data pointer matches does not
        t = P.trust(self.cfg, st, st.by_id["F-020"])
        self.assertEqual((t["values"], t["data"]), (7, 5))
        self.assertTrue(P.matches("0.12", 0.1249) and not P.matches("0.12", 0.1251) and not P.matches("12", 12.6))

    def test_recomputed_pointers(self):
        from scribe import provenance as P
        for i, (src, q) in enumerate([("human", 9.0), ("human", 7.0), ("human", 10.5), ("ai", 2.0)]):
            write(self.d, f"work/2026-12-01-alpha/docs/d{i}.json", f'{{"source": "{src}", "q_rate": {q}}}')
        write(self.d, "work/2026-12-01-alpha/audit.json", '{"w4": {"q_sent": 0.0023923, "sents": 418, "rows": [{"v": 1}, {"v": 3}]}}')
        a = "../work/2026-12-01-alpha/"
        ptrs = [{"name": "median", "path": a + "docs/*.json", "where": {"source": "human"}, "agg": "median", "col": "q_rate"},
                {"name": "docs", "path": a + "docs/*.json", "agg": "count"},
                {"name": "mean", "path": a + "audit.json", "at": ["w4", "rows"], "agg": "mean", "col": "v"},
                {"name": "questions", "path": a + "audit.json", "key": ["w4", "q_sent"], "times": {"key": ["w4", "sents"]}},
                {"name": "per", "path": a + "audit.json", "key": ["w4", "sents"], "over": {"key": ["w4", "sents"]}},
                {"name": "bad", "path": a + "docs/*.json", "agg": "mode", "col": "q_rate"}]
        st = self._rec(ptrs, {"median": "9.0", "docs": 4, "mean": "2", "questions": "1", "per": "1.00", "bad": 1})
        got = {d.name: d.state for d in P.check_record(self.cfg, st.by_id["F-020"])}
        self.assertEqual(got, {"median": "match", "docs": "match", "mean": "match", "questions": "match", "per": "match",
                               "bad": "no-key"})
        st = self._rec(ptrs[3:4], {"questions": "0"})                    # the F-033 case: 0.24 % of 418 is 1, not 0
        self.assertEqual(P.check_record(self.cfg, st.by_id["F-020"])[0].state, "mismatch")

    def test_value_definitions_and_groups(self):
        from scribe import kinds as K
        from scribe.config import ConfigError
        st = self._rec([], {"auc": "0.12", "ai": "0.4"}, {"numbers_what": {"auc": "AUC, hedge rate", "gone": "x"},
                                                          "scope": {"genre": ["romance", "poetry"], "grain": "window"}})
        vs = RU.run(self.cfg, st)
        self.assertTrue(any("ai" in v.message for v in self.by(vs, "value-undefined", "F-020")))
        self.assertTrue(any("gone" in v.message for v in self.by(vs, "value-def-orphan", "F-020")))
        self.assertTrue(any("poetry" in v.message for v in self.by(vs, "field-type", "F-020")))   # a list's choices
        st = self._rec([], {"auc": "0.12"}, {"scope": {"grain": "window", "mood": "x"}})
        self.assertTrue(any("mood" in v.message for v in self.by(RU.run(self.cfg, st), "field-type", "F-020")))
        with self.assertRaises(ConfigError):                              # `doc: a, b` unquoted in a flow map
            K.FieldSpec.from_config("k", "f", {"type": "string", "doc": "unit (author", "prompt": None})
        with self.assertRaises(ConfigError):
            K.FieldSpec.from_config("k", "f", {"type": "group"})

    def test_trust_counts_cite_and_unbacked(self):
        from scribe import provenance as P
        st = self._rec([], {"human": 6.9, "auc": "0.12", "ghost": "0.77"})
        t = P.trust(self.cfg, st, st.by_id["F-020"])
        self.assertEqual((t["data"], t["cite"], t["none"]), (0, 2, 1))
        self.assertIn("0/3 from data, 2 from a report line, 1 unbacked", P.trust_label(t))

    def test_blind_double_extraction(self):
        from scribe import extract as X
        st = self._rec([], {"auc": "0.12", "ai": "0.4"},
                       {"n": "303 human, 1,006 AI windows", "direction": "as-predicted",
                        "scope": {"texts": ["romance dialogue"], "genre": ["romance"], "grain": "window"},
                        "post_hoc": True})
        rec = st.by_id["F-020"]
        pkt = X.packet(self.cfg, st, [rec], today=dt.date(2026, 12, 14))
        self.assertIn("» ", pkt)                                          # the cited line, marked
        self.assertIn("Hedge words in dialogue", pkt)
        self.assertNotIn("303 human", pkt)                                # blind: no record value leaks
        self.assertNotIn("as-predicted\n", pkt.split("```answer")[1])
        self.assertIn("Values to find: `auc`, `ai`", pkt)
        self.assertIn("`scope.grain`: the unit each measurement is taken on (turn: one speaker's line of dialogue; exchange: a line and its reply). One of: word", pkt)   # a group, part by part
        self.assertIn("`scope.genre`: the genres of those texts. Any of: romance", pkt)
        filled = pkt.split("```answer")[0] + "```answer\n" + (
            "numbers: {auc: '0.120', ai: '0.5'}\nn: 303 human and 1006 AI windows\nunit: not stated\n"
            "direction: as-predicted\nscope: {texts: [dialogue in romance novels], genre: [romance], grain: paragraph}\n"
            "post_hoc: not stated\n```\n")
        rows, problems = X.apply(self.cfg, st, filled, "model:test", today=dt.date(2026, 12, 14))
        self.assertEqual(problems, [])
        got = {f: o for _, f, _, _, _, o, _ in X.results(self.cfg, st)}
        self.assertEqual(got["numbers.auc"], "agree")                     # 0.12 vs 0.120: same at 2 decimals
        self.assertEqual(got["numbers.ai"], "differ")
        self.assertEqual(got["n"], "agree")                               # same numbers, written differently
        self.assertEqual(got["direction"], "agree")
        self.assertEqual(got["post_hoc"], "differ")                       # the record says post hoc; the source read says not
        self.assertEqual((got["scope.texts"], got["scope.genre"], got["scope.grain"]), ("agree", "agree", "differ"))
        self.assertEqual(X.agreement(self.cfg, rec, st), (8, 5))
        vs = RU.run(self.cfg, st)
        self.assertTrue(any("numbers.ai" in v.message for v in self.by(vs, "read-disagree", "F-020")))
        self.assertTrue(any("scope.grain" in v.message for v in self.by(vs, "read-disagree", "F-020")))   # a choice: checkable
        self.assertFalse(any("scope.texts" in v.message for v in self.by(vs, "read-disagree", "F-020")))
        rep = X.report(self.cfg, st)
        self.assertIn("### F-020 · `numbers.ai`: differ", rep)
        # a corrected record is re-compared with the same read; a changed cite makes the read stale
        (self.d / "records/prov.md").write_text((self.d / "records/prov.md").read_text().replace("ai: '0.4'", "ai: '0.5'"))
        st2 = Store(self.cfg).load()
        self.assertEqual({f: o for _, f, _, _, _, o, _ in X.results(self.cfg, st2)}["numbers.ai"], "agree")
        st3 = self._rec([], {"auc": "0.12"}, {"direction": "as-predicted"})
        st3.by_id["F-020"].cites[0]["sha"] = "0000000000000000"
        self.assertTrue(all(o == "stale" for _, _, _, _, _, o, _ in X.results(self.cfg, st3)))

    def test_adjudication_is_blind_and_scored(self):
        from scribe import extract as X
        st = self._rec([], {"auc": "0.12", "ai": "0.4"}, {"direction": "as-predicted"})
        pkt = X.packet(self.cfg, st, [st.by_id["F-020"]])
        filled = pkt.split("```answer")[0] + "```answer\nnumbers: {auc: '0.12', ai: '0.5'}\ndirection: descriptive\n```\n"
        X.apply(self.cfg, st, filled, "model:r2")
        text, n = X.adjudication_packet(self.cfg, st)
        self.assertEqual(n, 2)                                            # ai and direction; auc agrees
        self.assertNotIn("model:r2", text)                                # blind: no attribution
        self.assertNotIn("record", text.split("## 1.")[1].split("Source:")[0].lower())
        heads = [m.groups() for m in map(X.ADJ_RE.match, text.splitlines()) if m]
        # pick the record's answer for the first item and the reader's for the second, whatever the shuffle
        picks = iter([("A" if h[3] == "ab" else "B") for h in heads[:1]] + [("B" if h[3] == "ab" else "A") for h in heads[1:]])
        filled2 = "\n".join((f"pick: {next(picks)}" if ln.startswith("pick:") else ln) for ln in text.splitlines())
        X.adjudication_apply(self.cfg, st, filled2, "model:j1")
        X.adjudication_apply(self.cfg, st, filled2.replace("pick: A", "pick: X").replace("pick: B", "pick: A")
                             .replace("pick: X", "pick: B"), "model:j2")       # j2 picks the opposite everywhere
        counts, rows = X.adjudication_summary(self.cfg, st)
        self.assertEqual(counts, {"split": 2})                            # two adjudicators disagree: unresolved
        X.adjudication_apply(self.cfg, st, filled2, "model:j2")           # j2 changes its mind: latest per adjudicator
        counts, rows = X.adjudication_summary(self.cfg, st)
        self.assertEqual(sorted(counts.items()), [("overturned", 1), ("upheld", 1)])

    def test_trust_and_extract_cli(self):
        code, out, err = run_cli("--config", str(self.d / "scribe.yaml"), "extract", "packet", "--chain", "CH-001")
        self.assertEqual(code, 0, err)
        self.assertIn("(2 records)", out)                                  # F-001, F-002 on the page; F-003 is not
        code, out, _ = run_cli("--config", str(self.d / "scribe.yaml"), "trust", "F-001")
        self.assertIn("0/3 from data, 3 from a report line", out)


class Generality(unittest.TestCase):
    """The engine holds no vocabulary: its logic never keys on a kind, field, rule, tracker or view id of a
    profile. A leak shows as the id written as a string literal in engine code."""

    def test_no_profile_words_in_engine(self):
        import yaml
        words = set()
        for prof in (ROOT / "src/scribe/profiles").glob("*.yaml"):
            data = yaml.safe_load(prof.read_text())
            for kid, k in data.get("kinds", {}).items():
                words.add(kid)
                words.update(k.get("fields") or {})
            words.update(data.get("common_fields") or {})
            for sect in ("trackers", "views", "rules"):
                words.update(data.get(sect) or {})
        # The engine's own names, which a profile may reuse as field names: field types, rule types and keys,
        # cite keys, tracker keys and statuses, CLI commands. Taken from the engine, not listed by hand.
        from scribe import kinds as K
        engine_names = set(K.TYPES) | set(RU.RULE_TYPES) | set(T.ORDER) | set(RU.SEVERITIES)
        engine_names |= {"type", "kinds", "if", "message", "severity", "lens", "why", "field", "enabled"}
        engine_names |= {"path", "lines", "sha", "head", "read", "role"}
        engine_names |= {"roots", "files", "include", "exclude", "ask", "ids", "settle_files", "settle_words",
                         "stopwords", "page", "title", "labels", "unit_depth", "follow_cited"}
        engine_names |= {"init", "config", "cite", "new", "ls", "check", "render", "track", "status"}
        engine_names |= {"tools", "unit"}                    # `scribe map tools`, `scribe map export --level unit`
        engine_names |= {"evidence"}                         # a clue's own field (clues.py), not the finding's
        engine_names |= {"answer"}                           # the R1 reply's key (triage.py), not the question kind's
        engine_names |= {"structure"}                        # a clue class (clues.py), not the structure kind
        engine_names |= {"arms"}                             # the triage.arms config key (arms.py), not an experiment's
        engine_names |= {"from", "to"}                       # English words in extract.py's stopwords and a log key
        words -= engine_names
        engine = "\n".join(p.read_text() for p in (ROOT / "src/scribe").glob("*.py"))
        hits = sorted(w for w in words if re.search(r"""["']""" + re.escape(w) + r"""["']""", engine))
        self.assertEqual(hits, [], f"profile vocabulary in engine code: {hits}")

    def test_tombstone_field_is_config(self):
        cfg = C.load_data({"kinds": {"a": {"id_prefix": "A", "fields": {"state": {"type": "string"}}}},
                           "tombstone": {"field": "state", "value": "gone"}})
        rec = blocks.Record("A-001", "a", "h", {"state": "gone"}, [], "", "p", 1)
        self.assertTrue(Store(cfg).is_tombstone(rec))

    def test_decision_log_end_to_end(self):
        with tempfile.TemporaryDirectory() as d:
            write(d, "scribe.yaml", "extends: decision-log\nstorage: {base: ., cache: .cache}\n")
            write(d, "records/log.md", blocks.serialize("D-001", "decision", "", {
                "question": "Format?", "choice": "YAML", "status": "decided"}) + "\n" + blocks.serialize(
                "Q-001", "question", "", {"text": "Hosting?", "status": "open"}))
            cfg = C.load(str(Path(d) / "scribe.yaml"))
            st = Store(cfg).load()
            vs = RU.run(cfg, st)
            self.assertEqual([v.rule for v in vs], ["decided-needs-date"])
            pages = R.render(cfg, st)
            self.assertIn("Hosting?", pages[cfg.storage["pages"] / "open-questions.md"])


if __name__ == "__main__":
    unittest.main()
