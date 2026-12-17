"""map (formerly sieve's cartographer): unit detection, edges, graph measures and the commands, on a small made-up workspace.
Run: python3 -m unittest discover tests"""
import contextlib, io, json, os, sqlite3, sys, tempfile, time, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
sys.path.insert(0, os.path.expanduser(os.environ.get("SIEVE_SRC", str(Path(__file__).resolve().parents[2] / "sieve" / "src"))))
from sieve import core  # noqa: E402
from scribe.map import settings as MS, commands as TC, export as X, graph as G, judge as JD, runs as R, store as TS, \
    tools as T, units as U  # noqa: E402


def write(root, rel, text):
    p = Path(root) / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)
    return str(p)


def reflog(root, rel, actions):
    lines = [f"{'0' * 40} {'1' * 40} A <a@example.com> 1700000000 +0000\t{a}: x\n" for a in actions]
    write(root, f"{rel}/.git/logs/HEAD", "".join(lines))


class Workspace(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        t = os.path.realpath(cls.tmp.name)
        ws = cls.ws = os.path.join(t, "ws")
        reflog(ws, "app", ["commit (initial)", "commit"])
        write(ws, "app/README.md", "# App\nUses [shared](../lib/README.md).\n")
        write(ws, "app/packages/core/package.json", "{}")
        write(ws, "app/docs/README.md", "# Docs\nSee ../../lab/2026-01-01-alpha-one/REPORT.md\n")
        reflog(ws, "vendor", ["clone"])
        write(ws, "vendor/README.md", "# someone else's code\n")
        reflog(ws, "Clone", ["clone"])                        # skipped for indexing, still a unit
        write(ws, "lib/pyproject.toml", "[project]\nname='lib'\n\n[project.scripts]\nlibcli = \"lib.cli:main\"\n")
        write(ws, "lib/src/lib/cli.py", '"""The lib command line."""\ndef main():\n    return 0\n')
        write(ws, "lib/README.md", "# Lib\n")
        write(ws, "lab/2026-01-01-alpha-one/REPORT.md", "# Alpha one\nresult 1, from `../../app/scripts/run_eval.py`\n")
        write(ws, "lab/2026-01-02-alpha-two/REPORT.md", "# Alpha two\nBuilds on ../2026-01-01-alpha-one/REPORT.md "
                                                       "and ../../lib/README.md\n")
        write(ws, "lab/2026-01-02-alpha-two/sub/deep/README.md", "# inside a study: not a unit\n")
        write(ws, "lab/2026-01-03-beta/REPORT.md", "# Beta\nalone\n")
        write(ws, "lab/2026-01-04-gamma/REPORT.md", "# Gamma\n")
        for i in range(10):
            stem = f"note_{i}"
            nxt = f"note-{(i + 1) % 10}"                    # hyphen vs underscore: still the same note
            write(ws, f"mem/{stem}.md", f"---\nname: {stem}\ndescription: d\n---\n\nsee [[{nxt}]]\n")
        # sieve's own outputs inside a root: the index's folder holds wide's run folders
        write(ws, "out/wide/run1/shelf.md", "# Shelf\n../../../lab/2026-01-03-beta/REPORT.md ../../../lib/README.md\n")
        # a generated listing copied into a study: carries the marker, so it is never indexed
        write(ws, "lab/2026-01-04-gamma/map.txt", f"# {core.GENERATED_MARK} (thread map)\n"
                                                  "../2026-01-03-beta/REPORT.md ../../lib/README.md\n")
        write(ws, "scratch/README.md", "# scratch\n../lab/2026-01-03-beta/REPORT.md\n")
        for i in range(25):                                   # a folder of records: data, by census
            write(ws, f"app/samples/s{i}.jsonl", "{}\n")
        # scripts: cited elsewhere (run_eval), imported across units (shared), copied (gamma's copy), an entry
        # point (lib's cli), a tool folder's wrapper (bin/mytool); lonely.py qualifies by nothing
        run_eval = '"""Run the eval over every case."""\nimport sys\n' + "# padding\n" * 30 + \
            'if __name__ == "__main__":\n    print(sys.argv)\n'
        write(ws, "app/scripts/run_eval.py", run_eval)
        write(ws, "lab/2026-01-04-gamma/run_eval_copy.py", run_eval)
        os.utime(os.path.join(ws, "app/scripts/run_eval.py"), (1600000000, 1600000000))   # the original is older
        write(ws, "app/scripts/lonely.py", '"""Never cited."""\nif __name__ == "__main__":\n    pass\n')
        write(ws, "app/scripts/shared.py", '"""Helpers the lab imports."""\ndef f():\n    return 1\n')
        write(ws, "lab/2026-01-02-alpha-two/analyze.py", f'import sys\nsys.path.insert(0, "{ws}/app/scripts")\n'
              'import shared\nif __name__ == "__main__":\n    shared.f()\n')
        os.chmod(write(t, "bin/mytool", '#!/bin/sh\n# mytool: runs the app\'s eval\n'
                                       'exec python3 "$HOME/ws/app/scripts/run_eval.py" "$@"\n'), 0o755)
        write(t, "bin/mytool.bak-2026-01-01", "#!/bin/sh\necho old\n")                   # a backup copy: never a tool
        # one transcript: a Bash call that runs two scripts (arguments are never stored)
        bash = {"type": "tool_use", "id": "tu1", "name": "Bash", "input": {"command":
                "cd app && python3 -u scripts/run_eval.py --token SECRET123 | head; python3 -c 'print(1)'; "
                "mytool x; bash /tmp/throwaway.sh; python3 $TMPDIR/y.py"}}
        write(t, "transcripts/proj/s1.jsonl", json.dumps({"type": "assistant", "sessionId": "s1", "cwd": ws,
              "timestamp": "2026-01-05T10:00:00Z", "message": {"content": [bash]}}) + "\n")
        cfgp = os.path.join(t, "config.json")
        Path(cfgp).write_text(json.dumps({"roots": [ws], "index": os.path.join(ws, "out", "i.sqlite"),
                                          "skip_dir_names": core.DEFAULTS["skip_dir_names"] + ["Clone"],
                                          "routes_transcripts": [os.path.join(t, "transcripts", "*", "*.jsonl")],
                                          }))
        MS.configure({"ignore": [os.path.join(ws, "scratch")], "broadcasters": [os.path.join(ws, "lib")],
                      "tool_dirs": [os.path.join(t, "bin")], "runs_store": os.path.join(t, "runs.jsonl")}, None)
        cls._home = core.HOME
        core.HOME = t
        core.reload(cfgp)
        cls.c, _ = core.connect()
        core.build(cls.c, verbose=False)
        cls.t = t
        cls.learned = R.learn(show=lambda m: None)
        cls.store = os.path.join(t, "map.json")
        cls.meta = TS.build(cls.c, out=cls.store, quiet=True)
        cls.db = TS.load(cls.store)
        cls.units = cls.db.nodes

    @classmethod
    def tearDownClass(cls):
        core.HOME = cls._home
        core.reload()
        cls.tmp.cleanup()

    def kind(self, rel):
        return self.units.get(os.path.join(self.ws, rel), {}).get("kind")

    def test_kinds_from_markers(self):
        self.assertEqual(self.kind(""), None)                  # the root itself is keyed without a trailing sep
        self.assertEqual(self.units[self.ws]["kind"], "container")
        self.assertEqual(self.kind("app"), "repo")
        self.assertEqual(self.kind("app/packages/core"), "package")
        self.assertEqual(self.kind("app/docs"), "component")
        self.assertEqual(self.kind("vendor"), "vendored")
        self.assertEqual(self.kind("Clone"), "vendored")       # kept although sieve skips it for indexing
        self.assertEqual(self.kind("lib"), "project")
        self.assertEqual(self.kind("lab"), "log")
        self.assertEqual(self.kind("lab/2026-01-02-alpha-two"), "study")
        self.assertIsNone(self.kind("lab/2026-01-02-alpha-two/sub/deep"))   # a study is a leaf
        self.assertEqual(self.kind("mem"), "notes")
        self.assertEqual(self.kind("mem/note_3.md"), "note")

    def test_own_outputs_and_generated_files_stay_out(self):
        docs = {r[0] for r in self.c.execute("select path from docs")}
        self.assertFalse(any("/out/wide/" in d for d in docs))               # wide's runs folder: never indexed
        self.assertNotIn(os.path.join(self.ws, "lab/2026-01-04-gamma/map.txt"), docs)   # marked listing
        self.assertIn(os.path.join(self.ws, "lab/2026-01-04-gamma/REPORT.md"), docs)
        self.assertNotIn(os.path.join(self.ws, "out/wide"), self.units)

    def test_config_ignore_and_forced_broadcaster(self):
        self.assertNotIn(os.path.join(self.ws, "scratch"), self.units)
        ends = {x for e in self.db.edges for x in (e["source"], e["target"])}
        self.assertFalse(any(x.startswith(os.path.join(self.ws, "scratch")) for x in ends))
        lib = self.units[os.path.join(self.ws, "lib")]
        self.assertEqual((lib["flag"], lib["flag_why"]), ("broadcaster", "config: map.broadcasters"))

    def test_not_broadcasters_overrides_the_rule(self):
        st = {"broadcaster": {"auto": True, "sd": 3.0, "floor": 20, "ratio": 10}, "broadcasters": [],
              "not_broadcasters": ["/x/eval*"]}
        edges = {("/x/eval", f"/x/n{i}"): {} for i in range(40)}
        edges.update({(f"/x/n{i}", f"/x/n{i + 1}"): {} for i in range(39)})
        self.assertEqual(TS.broadcaster_flags(st, edges, set()), {})
        st["not_broadcasters"] = []
        self.assertIn("auto:", TS.broadcaster_flags(st, edges, set())["/x/eval"])

    def test_top_rolls_components_into_their_repo(self):
        self.assertEqual(self.units[os.path.join(self.ws, "app/docs")]["top"], os.path.join(self.ws, "app"))
        self.assertEqual(self.units[os.path.join(self.ws, "lib")]["top"], os.path.join(self.ws, "lib"))

    def test_edges(self):
        rows = [e for e in self.db.edges if e["relation"] != "isPartOf"]
        pairs = {(os.path.relpath(e["source"], self.ws), os.path.relpath(e["target"], self.ws), e["metadata"]["level"])
                 for e in rows}
        self.assertIn(("lab/2026-01-02-alpha-two", "lab/2026-01-01-alpha-one", "top"), pairs)
        self.assertIn(("app/docs", "lab/2026-01-01-alpha-one", "unit"), pairs)
        self.assertIn(("app", "lab/2026-01-01-alpha-one", "top"), pairs)          # rolled up from app/docs
        self.assertIn(("mem/note_3.md", "mem/note_4.md", "unit"), pairs)          # [[note-4]] → note_4.md
        ev = [e["metadata"]["evidence"] for e in rows if e["relation"] == "references"]
        self.assertTrue(all(e and isinstance(e[0][1], int) for e in ev))          # path:line evidence on every edge

    def test_hop_and_units_print(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            TC.cmd_hop(self.db, os.path.join(self.ws, "lab/2026-01-01-alpha-one"))
        out = buf.getvalue()
        self.assertIn("alpha-two", out)
        self.assertIn("←", out)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            TC.cmd_units(self.db, self.ws, 1)
            TC.cmd_report(self.db)
        self.assertIn("vendored", buf.getvalue())
        self.assertIn("2026-01-03-beta", buf.getvalue())                          # listed as linked to nothing

    def test_file_is_json_graph_format(self):
        with open(self.store) as fh:
            head = fh.read(300)
            fh.seek(0)
            doc = json.load(fh)
        self.assertIn(core.GENERATED_MARK, head)                                  # never indexed if copied
        g = doc["graph"]
        self.assertTrue(g["directed"])
        self.assertIsInstance(g["nodes"], dict)                                   # JGF v2: nodes keyed by id
        e = g["edges"][0]
        self.assertTrue({"source", "target", "relation", "metadata"} <= set(e))
        self.assertTrue(all(x["source"] in g["nodes"] and x["target"] in g["nodes"] for x in g["edges"]))

    def test_graphml_export(self):
        import xml.etree.ElementTree as ET
        out = os.path.join(os.path.dirname(self.store), "g.graphml")
        n, m = X.graphml(self.db, out, "top")
        ns = {"g": "http://graphml.graphdrawing.org/xmlns"}
        root = ET.parse(out).getroot()
        self.assertEqual(len(root.findall(".//g:node", ns)), n)
        self.assertEqual(len(root.findall(".//g:edge", ns)), m)
        self.assertGreater(m, 0)
        with open(out) as fh:
            self.assertIn(core.GENERATED_MARK, fh.read(300))
        n2, m2 = X.graphml(self.db, out, "all")
        self.assertGreater(m2, m)                                                 # adds unit edges and isPartOf

    def tool(self, rel):
        return self.units.get(os.path.join(self.ws, rel)) or self.units.get(os.path.join(self.t, rel))

    def test_tools_qualify_without_runs(self):
        kinds = {rel: (self.tool(rel) or {}).get("kind") for rel in (
            "app/scripts/run_eval.py", "app/scripts/shared.py", "lab/2026-01-04-gamma/run_eval_copy.py",
            "lib/src/lib/cli.py", "bin/mytool", "app/scripts/lonely.py", "bin/mytool.bak-2026-01-01",
            "lab/2026-01-02-alpha-two/analyze.py")}
        self.assertEqual(kinds, {"app/scripts/run_eval.py": "tool", "app/scripts/shared.py": "tool",
                                 "lab/2026-01-04-gamma/run_eval_copy.py": "tool", "lib/src/lib/cli.py": "tool",
                                 "bin/mytool": "tool", "app/scripts/lonely.py": None,
                                 "bin/mytool.bak-2026-01-01": None, "lab/2026-01-02-alpha-two/analyze.py": None})
        r = self.tool("app/scripts/run_eval.py")
        self.assertEqual(r["summary"], "Run the eval over every case.")             # docstring, never executed
        self.assertTrue(any(q.startswith("cited by") for q in r["qualified_by"]))
        self.assertEqual(r["top"], os.path.join(self.ws, "app"))                     # folds into its repo
        self.assertEqual(self.tool("lib/src/lib/cli.py")["entry"], "libcli")
        self.assertEqual(self.tool("bin/mytool")["top"], os.path.join(self.t, "bin/mytool"))  # tool folder: itself
        self.assertEqual(self.units[os.path.join(self.t, "bin")]["kind"], "tooldir")

    def test_code_edges(self):
        rel = lambda p: os.path.relpath(p, self.t)
        got = {(rel(e["source"]), rel(e["target"]), e["relation"]) for e in self.db.edges
               if e["metadata"]["level"] == "unit" and e["relation"] != "isPartOf"}
        self.assertIn(("ws/lab/2026-01-02-alpha-two", "ws/app/scripts/shared.py", "imports"), got)
        self.assertIn(("ws/lab/2026-01-04-gamma/run_eval_copy.py", "ws/app/scripts/run_eval.py", "wasDerivedFrom"), got)
        self.assertIn(("bin/mytool", "ws/app/scripts/run_eval.py", "wraps"), got)
        self.assertIn(("ws/lab/2026-01-01-alpha-one", "ws/app/scripts/run_eval.py", "references"), got)  # lands on the tool
        top = {(rel(e["source"]), rel(e["target"])) for e in self.db.edges if e["metadata"]["level"] == "top"}
        self.assertIn(("ws/lab/2026-01-02-alpha-two", "ws/app"), top)              # imports roll up like links

    def test_runs_are_metadata_and_never_store_arguments(self):
        self.assertEqual(self.learned["runs"], 2)                 # run_eval and mytool; -c, /tmp and $TMPDIR skipped
        with open(os.path.join(self.t, "runs.jsonl")) as fh:
            text = fh.read()
        self.assertNotIn("SECRET123", text)
        self.assertNotIn("--token", text)
        ev = [json.loads(x) for x in text.splitlines()]
        self.assertEqual({e["script"] for e in ev}, {"~/ws/app/scripts/run_eval.py", "~/bin/mytool"})
        r = self.tool("app/scripts/run_eval.py")
        self.assertEqual((r["runs"], r["sessions"], r["last_run"]), (1, 1, "2026-01-05T10:00:00Z"))
        self.assertNotIn("runs", self.tool("lib/src/lib/cli.py"))  # never run, still a tool
        self.assertEqual(R.learn(show=lambda m: None)["runs"], 0)                    # nothing new: no duplicates
        # the run log lives in scribe's cache (outside sieve's roots), so sieve never indexes it
        self.assertFalse([r for r in self.c.execute("SELECT path FROM docs") if r[0].endswith("runs.jsonl")])

    def test_scripts_in_commands(self):
        f = lambda c, cwd="/w": R.scripts_in(c, cwd)
        self.assertEqual(f("cd sub && python3 a.py x"), ["/w/sub/a.py"])
        self.assertEqual(f("FOO=1 timeout 60 uv run --with x b.py"), ["/w/b.py"])
        self.assertEqual(f("python3 -m pkg.mod; python3 -c 'x'"), [])
        self.assertEqual(f("nohup bash ./go.sh > log 2>&1 &"), ["/w/go.sh"])
        self.assertEqual(f("cat x.py | python3 - "), [])
        self.assertEqual(f("/w/tools/run.py --n 3"), ["/w/tools/run.py"])

    def test_tools_command(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            TC.cmd_tools(self.db, "eval")
            TC.cmd_hop(self.db, os.path.join(self.ws, "app/scripts/run_eval.py"))
            TC.cmd_report(self.db)
        out = buf.getvalue()
        self.assertIn("Run the eval over every case.", out)
        self.assertIn("tool because:", out)
        self.assertIn("Tools (", out)

    def test_judge_kinds_and_relations(self):
        ev = JD.Evidence(self.db, self.c)
        k = lambda rel: JD.kind(ev, os.path.join(self.ws, rel))[0]
        self.assertEqual([k("app"), k("vendor"), k("app/samples"), k("out")], ["P", "V", "D", "J"])
        self.assertEqual(k("app/docs"), "C")                                 # one doc, nothing else: a part
        rel = lambda a, b: JD.relation(ev, os.path.join(self.ws, a), os.path.join(self.ws, b))
        self.assertEqual(rel("lab/2026-01-01-alpha-one", "lab/2026-01-02-alpha-two")[0], "S")   # same head word
        ans, margin, why = rel("lab/2026-01-03-beta", "app")
        self.assertEqual(ans, "U")
        self.assertTrue(any("cosine" in w for w in why))                    # every call shows its evidence
        self.assertEqual(JD.head("/x/2026-01-05-index-scan"), "index")

    def test_judge_roles(self):
        ev = JD.Evidence(self.db, self.c)
        r = lambda rel: JD.role(ev, os.path.join(self.ws, rel))[0]
        self.assertEqual([r("app"), r("vendor"), r("app/samples"), r("out")], ["unit", "resource", "resource", "part"])
        self.assertEqual([r("app/docs"), r("app/packages/core"), r("lab/2026-01-01-alpha-one")],
                         ["part", "part", "unit"])
        with tempfile.TemporaryDirectory() as d:                 # conventions, read from disk alone
            for rel in ("specs/feature-x/PLAN.md", "specs/feature-x/tasks/01.md", "archive/2025/notes.md",
                        "node_modules/x/index.js"):
                write(d, rel, "x\n")
            rr = lambda rel: JD.role(ev, os.path.join(d, rel))[0]
            self.assertEqual([rr("specs/feature-x"), rr("specs/feature-x/tasks"), rr("archive/2025"),
                              rr("node_modules")], ["unit", "part", "resource", "hidden"])

    def test_build_stores_roles_and_folds_parts(self):
        n = self.db.nodes
        p = lambda rel: n[os.path.join(self.ws, rel)]
        self.assertEqual((p("app/docs")["role"], p("app/docs")["top"]), ("part", os.path.join(self.ws, "app")))
        self.assertEqual((p("vendor")["role"], p("vendor")["top"]), ("resource", os.path.join(self.ws, "vendor")))
        self.assertTrue(p("app")["role_why"])                              # every role shows its evidence
        self.assertIn("roles", self.db.meta)
        self.assertTrue(all("hub_role" in r for r in n.values()))
        ev = JD.Evidence(self.db, self.c)
        self.assertIsNone(ev.named_note(os.path.join(self.ws, "app/scripts")))   # generic names never match

    def test_records_join_the_map(self):
        # a scribe workspace whose record cites alpha-one's REPORT: the record rolls up to alpha-one's unit, and
        # alpha-two's REPORT (which links to it) shows as a document elsewhere linking to the cited file
        from scribe import blocks, cites, config as C, linked as L
        from scribe.store import Store
        sw = os.path.join(self.t, "scribe-ws")
        rep = os.path.join(self.t, "ws", "lab", "2026-01-01-alpha-one", "REPORT.md")
        write(sw, "scribe.yaml", "extends: research\nstorage: {base: ., cache: .cache}\n")
        write(sw, "records/r.md", "# Records\n\n" + blocks.serialize(
            "F-001", "finding", "Alpha one's result", {"statement": "result 1", "evidence": "explore",
                                                      "status": "current"}, [cites.stamp(rep, 2, 2)]))
        cfg = C.load(os.path.join(sw, "scribe.yaml"))
        j = L.Joined(cfg, Store(cfg).load(), mapg=self.db, conn=self.c)
        unit = os.path.join(self.t, "ws", "lab", "2026-01-01-alpha-one")
        self.assertEqual(j.unit(os.path.realpath(rep)), unit)
        self.assertEqual(list(j.records_under(unit)), ["F-001"])
        out = "\n".join(L.show_record(j, "F-001"))
        self.assertIn("2026-01-01-alpha-one (study)", out)
        self.assertIn("2026-01-02-alpha-two/REPORT.md", out.split("documents elsewhere linking")[1])
        blk = "\n".join(L.records_block(j, [unit]))
        self.assertIn("1 record(s)", blk)

    def test_related_walks_from_find_to_linked_units(self):
        from scribe.map import related as RL
        seed_docs, seeds, rows = RL.related(self.c, self.db, ["Builds"])
        two, one = (os.path.join(self.ws, "lab", s) for s in ("2026-01-02-alpha-two", "2026-01-01-alpha-one"))
        self.assertEqual(list(seeds), [two])                              # find's hit sits in alpha-two
        by_unit = {r["unit"]: r for r in rows}
        self.assertIn(one, by_unit)                                       # alpha-two cites alpha-one
        self.assertEqual(by_unit[one]["doc"], os.path.join(one, "REPORT.md"))
        self.assertEqual(by_unit[one]["dirs"], {"→"})
        self.assertIsNone(by_unit[one]["rank"])                          # not a find hit: its summary document
        self.assertNotIn(os.path.join(self.ws, "lib"), by_unit)            # broadcasters sit out
        self.assertEqual(len(RL.related(self.c, self.db, ["Builds"], n=1)[2]), 1)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            TC.cmd_related(self.c, self.db, ["Builds"])
        self.assertIn("alpha-one/REPORT.md", out.getvalue())
        self.assertIn("“Alpha one”", out.getvalue())                     # the document's own title
        # steered: start from alpha-one, keep only who cites it; the quoted line is the citing sentence
        _, seeds, rows = RL.related(self.c, self.db, [], start=[one], direction="users")
        self.assertEqual(list(seeds), [one])
        by_unit = {r["unit"]: r for r in rows}
        self.assertEqual(set(by_unit), {two, os.path.join(self.ws, "app")})   # both cite alpha-one
        self.assertTrue(all(r["dirs"] == {"←"} for r in rows))
        self.assertIn("Builds on", by_unit[two]["links"][0][2])
        src = RL.related(self.c, self.db, [], start=[one], direction="sources")[2]          # what alpha-one cites
        self.assertEqual([(r["unit"], r["dirs"]) for r in src], [(os.path.join(self.ws, "app"), {"→"})])
        self.assertIn("run", src[0]["links"][0][2])

    def test_freshness_line(self):
        f = TS.freshness(self.db, self.c)
        self.assertEqual((f["changed"], f["new_dirs"], f["gone"], f["stale"]), (0, 0, 0, False))
        self.assertNotIn("stale", TC.freshness_line(self.db, self.c))
        new = write(self.ws, "lab/2026-01-09-new/REPORT.md", "# New study\n")       # a folder the graph lacks
        old = os.path.join(self.ws, "lab/2026-01-03-beta/REPORT.md")
        st = os.stat(old)
        os.utime(old, (st.st_atime, st.st_mtime + 86400 * 400))                       # an edit after the build
        os.utime(new, (st.st_atime, st.st_mtime + 86400 * 400))
        try:
            core.build(self.c, verbose=False)
            f = TS.freshness(self.db, self.c)
            self.assertEqual((f["new_dirs"], f["changed"], f["stale"]), (1, 1, True))
            line = TC.freshness_line(self.db, self.c)
            self.assertIn("1 new folder it doesn't know", line)
            self.assertIn("⚑ stale", line)
            self.assertIn("map build", line)
            self.assertTrue(TS.freshness(self.db, self.c, now=time.time() + 8 * 86400)["stale"])   # old enough
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                TC.cmd_related(self.c, self.db, ["Builds"])
                TC.cmd_units(self.db, None, 1, self.c)
            self.assertEqual(out.getvalue().count("graph built "), 2)        # both say it up front
        finally:
            os.remove(new)
            os.rmdir(os.path.dirname(new))
            os.utime(old, (st.st_atime, st.st_mtime))
            core.build(self.c, verbose=False)

    def test_resolve_prefers_exact_tail(self):
        v = TC.View(self.db)
        self.assertEqual(v.resolve("lab"), os.path.join(self.ws, "lab"))
        self.assertEqual(v.resolve("alpha-one"), os.path.join(self.ws, "lab/2026-01-01-alpha-one"))


class Measures(unittest.TestCase):
    def cliques(self):
        adj = {}

        def link(a, b, w=1.0):
            adj.setdefault(a, {})[b] = adj.get(a, {}).get(b, 0) + w
            adj.setdefault(b, {})[a] = adj.get(b, {}).get(a, 0) + w
        for grp in ("abcde", "vwxyz"):
            for i in grp:
                for j in grp:
                    if i < j:
                        link(i, j)
        link("e", "v", 0.5)                                    # one bridge
        return adj

    def test_louvain_splits_two_cliques(self):
        c = G.louvain(self.cliques())
        self.assertEqual(len(set(c.values())), 2)
        self.assertEqual(len({c[x] for x in "abcde"}), 1)
        self.assertNotEqual(c["a"], c["z"])
        self.assertEqual(c, G.louvain(self.cliques()))         # deterministic

    def test_bridge_nodes_have_top_betweenness(self):
        b = G.betweenness(self.cliques())
        top2 = sorted(b, key=lambda n: -b[n])[:2]
        self.assertEqual(set(top2), {"e", "v"})

    def test_roles_participation(self):
        adj = self.cliques()
        r = G.roles(adj, G.louvain(adj))
        self.assertGreater(r["e"]["p"], r["a"]["p"])
        self.assertEqual(r["a"]["p"], 0.0)

    def test_ppr_stays_near_seed(self):
        r = G.ppr(self.cliques(), ["a"])
        self.assertGreater(r["b"], r["z"])

    def test_broadcasters(self):
        edges = {("eval", f"n{i}"): {} for i in range(40)}
        edges.update({(f"n{i}", f"n{i + 1}"): {} for i in range(39)})
        edges[("n1", "eval")] = {}
        self.assertEqual(G.broadcasters(edges), {"eval": (40, 1)})
        self.assertEqual(G.broadcasters(edges, floor=50), {})                   # the thresholds are settings

    def test_git_kind(self):
        with tempfile.TemporaryDirectory() as t:
            reflog(t, "own", ["clone", "pull", "commit"])
            reflog(t, "theirs", ["clone", "pull", "checkout"])
            write(t, "wt/.git", "gitdir: elsewhere\n")
            self.assertEqual(U.git_kind(os.path.join(t, "own/.git"))[0], "repo")
            self.assertEqual(U.git_kind(os.path.join(t, "theirs/.git"))[0], "vendored")
            self.assertEqual(U.git_kind(os.path.join(t, "wt/.git"))[0], "repo")


class Worktrees(unittest.TestCase):
    """(moved from sieve) A git worktree beside a trunk under the roots: only documents that differ from the trunk are indexed, and
    the trunk's documents say when a worktree holds a newer copy. Git's files are made by hand (no git needed)."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        t = cls.t = os.path.realpath(cls.tmp.name)
        tr, wt = cls.trunk, cls.wt = os.path.join(t, "repo"), os.path.join(t, "repo-feature")
        meta = os.path.join(tr, ".git", "worktrees", "repo-feature")
        write(meta, "gitdir", os.path.join(wt, ".git") + "\n")
        write(meta, "HEAD", "ref: refs/heads/feature\n")
        write(meta, "logs/HEAD", "0 1 A <a@b> 1700000000 +0000\tcommit: first\n"
                                 "1 2 A <a@b> 1700000500 +0000\tcheckout: moving\n")
        write(wt, ".git", f"gitdir: {meta}\n")
        write(os.path.join(t, "sub"), ".git", "gitdir: ../.git/modules/sub\n")     # a submodule: not a worktree
        cls.same = write(tr, "specs/a/PLAN.md", "# Plan\nthe phase plan\n")
        write(wt, "specs/a/PLAN.md", "# Plan\nthe phase plan\n")                   # identical: not indexed
        cls.changed = write(tr, "specs/a/HANDOFF.md", "# Handoff\nNot yet executed.\n")
        cls.wt_changed = write(wt, "specs/a/HANDOFF.md", "# Handoff\nPhase 1 done.\n")
        cls.wt_new = write(wt, "specs/a/runs/P1.md", "# P1 record\nphase one executed\n")
        old = 1600000000
        for p in (cls.same, cls.changed):
            os.utime(p, (old, old))
        cfgp = os.path.join(t, "config.json")
        Path(cfgp).write_text(json.dumps({"roots": [tr], "index": os.path.join(t, "i.sqlite"), "worktrees": True}))
        cls._home = core.HOME
        core.HOME = t
        core.reload(cfgp)
        cls.c, _ = core.connect()
        core.build(cls.c, verbose=False)
        core.load_docs(cls.c)

    @classmethod
    def tearDownClass(cls):
        core.HOME = cls._home
        core.reload()
        cls.c.close()
        cls.tmp.cleanup()

    def test_graph_node(self):
        from scribe.map import store as TS
        out = os.path.join(self.t, "g.json")
        TS.build(self.c, out=out, quiet=True)
        g = TS.load(out)
        n = g.nodes[self.wt]
        self.assertEqual((n["kind"], n["branch"], n["top"]), ("worktree", "feature", g.nodes[self.trunk]["top"]))
        self.assertEqual([(e["target"], e["relation"]) for e in g.out[("unit", self.wt)]], [(self.trunk, "variantOf")])


DAY = 86400


class MapGaps(unittest.TestCase):
    """The map-gaps fixes (L1-L7), each on a toy case:
    a dotfile and a vendored cache copy that must not date their unit, a copy older than its dated study, a subtree
    newer than its root, a top unit cited from outside, a corpus folder, gate-log folders, a broadcaster hidden by
    bigger ones, and the watch pass's background rebuild."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        t = cls.t = os.path.realpath(cls.tmp.name)
        ws = cls.ws = os.path.join(t, "ws")
        cls.T0 = time.mktime((2026, 3, 1, 12, 0, 0, 0, 0, -1))
        def at(path, days):
            os.utime(path, (cls.T0 + days * DAY, cls.T0 + days * DAY))
            return path
        at(write(ws, "proj/README.md", "# Proj\nthe project\n"), 10)
        at(write(ws, "proj/notes.md", "# Notes\n"), 5)
        at(write(ws, "proj/.claude/settings.local.json", '{"a": 1}\n'), 40)          # touched by every session
        at(write(ws, "proj/vendor/cache/fd-extracted/old.md", "# a vendored copy\n"), -2000)
        at(write(ws, "proj/sub/README.md", "# Sub\nnewer work in a component\n"), 30)  # subtree newer than root
        at(write(ws, "lab/2026-03-01-study/REPORT.md", "# Study\nUses ../../proj/README.md\n"), 1)
        at(write(ws, "lab/2026-03-01-study/epub/ch1.md", "# extracted chapter\n"), -5000)   # a copy, 2012
        at(write(ws, "lab/2026-03-02-other/REPORT.md", "# Other\nalso ../../proj/README.md\n"), 2)
        at(write(ws, "lab/2026-03-03-third/REPORT.md", "# Third\n"), 3)
        for i in range(3):
            at(write(ws, f"Series/Books/b{i}.md", f"# Book {i}\nchapter text\n"), 4)
        at(write(ws, "Series/notes.md", "# Series notes\n"), 4)
        at(write(ws, "app-P1.gate-logs/copy/README.md", "# a phase copy\n../../proj/README.md\n"), 6)
        cfgp = os.path.join(t, "config.json")
        Path(cfgp).write_text(json.dumps({"roots": [ws], "index": os.path.join(t, "i.sqlite")}))
        cls._ms = (MS._USER, MS._CACHE, getattr(MS, "_CFG", None))
        cls.cache = os.path.join(t, "cache")
        MS.configure({"ignore": [os.path.join(ws, "*.gate-logs")], "resources_from": ["corpus"],
                      "runs_store": os.path.join(t, "runs.jsonl")}, cls.cache)
        cls._home = core.HOME
        core.HOME = t
        core.reload(cfgp)
        cls.c, _ = core.connect()
        core.build(cls.c, verbose=False)
        from unittest import mock
        with mock.patch.object(MS, "resource_paths", lambda st: [(os.path.join(ws, "Series", "Books"), "corpus:S")]):
            TS.build(cls.c, quiet=True)
        cls.g = TS.load()
        cls.n = cls.g.nodes

    @classmethod
    def tearDownClass(cls):
        core.HOME = cls._home
        core.reload()
        MS._USER, MS._CACHE, MS._CFG = cls._ms
        cls.c.close()
        cls.tmp.cleanup()

    def node(self, rel):
        return self.n[os.path.join(self.ws, rel)]

    def day(self, iso_s):
        import datetime
        return round((datetime.datetime.fromisoformat(iso_s).timestamp() - self.T0) / DAY)

    def test_l3_dotfiles_and_cache_copies_do_not_date_a_unit(self):
        p = self.node("proj")
        self.assertEqual((self.day(p["first"]), self.day(p["last"])), (5, 10))
        self.assertFalse(G.dates_count(os.path.join(self.ws, "proj/.claude/settings.local.json"),
                                       os.path.join(self.ws, "proj"), self.T0))
        self.assertFalse(G.dates_count(os.path.join(self.ws, "proj/vendor/cache/x.md"), os.path.join(self.ws, "proj"),
                                       self.T0))

    def test_l3_copies_older_than_their_study_do_not_date_it(self):
        s = self.node("lab/2026-03-01-study")
        self.assertEqual(self.day(s["first"]), 1)
        self.assertEqual(s["docs"], 2)                                   # still counted, only not dated

    def test_l2_activity_rolls_up_the_subtree(self):
        p = self.node("proj")
        self.assertEqual((self.day(p["last"]), self.day(p["last_all"])), (10, 30))
        self.assertGreaterEqual(p["docs_all"], p["docs"] + 1)
        root = self.n[self.ws]
        self.assertEqual(self.day(root["last_all"]), 30)
        self.assertIn("activity", TC.View(self.g).tag(os.path.join(self.ws, "proj")))

    def test_l5_a_top_unit_counts_its_own_outside_citers(self):
        self.assertEqual(self.node("proj")["top"], os.path.join(self.ws, "proj"))
        self.assertEqual(self.node("proj")["ext_in"], 2)                 # study and other; gate-logs ignored

    def test_l6_corpus_folder_marks_its_series_a_resource(self):
        self.assertEqual(self.node("Series")["role"], "resource")
        self.assertIn("corpus registry", self.node("Series")["role_why"][0])
        st = {"resources": [os.path.join(self.ws, "proj")]}
        with __import__("unittest").mock.patch.object(MS, "resource_paths", lambda st: [
                (os.path.join(self.ws, "lab/2026-03-01-study"), "corpus:X")]):
            units = U.detect([self.ws], core.CFG.data["skip_dir_names"])
            over = TS.resource_overrides(units, st)
        self.assertEqual(over, {os.path.join(self.ws, "proj"): "config: map.resources"})   # a study never is

    def test_l7_gate_logs_are_ignored(self):
        self.assertFalse([p for p in self.n if ".gate-logs" in p])

    def test_l4_cut_recomputed_without_flagged_senders(self):
        edges = {}
        for i in range(300):
            for k in (1, 2):
                edges[(f"n{i}", f"n{(i + k) % 300}")] = {}
        for b in ("big1", "big2"):
            for i in range(250):
                edges[(b, f"n{i}")] = {}
        for i in range(45):
            edges[("mid", f"n{i + 100}")] = {}
        got = G.broadcasters(edges)
        self.assertEqual(sorted(got), ["big1", "big2", "mid"])            # one pass flagged only big1, big2

    def test_m2_structure_records_label_or_add_edges(self):
        from scribe import blocks, cites, config as C, rules as RU
        from scribe.store import Store
        sw = os.path.join(self.t, "scribe-ws")
        lab = lambda s: os.path.join(self.ws, "lab", s)
        other, third, study = lab("2026-03-02-other"), lab("2026-03-03-third"), lab("2026-03-01-study")
        proj = os.path.join(self.ws, "proj")
        moving = write(self.ws, "lab/2026-03-03-third/NOTES.md", "# Notes\nthis continues the study\n")
        write(sw, "scribe.yaml", "extends: research\nstorage: {base: ., cache: .cache}\n")

        def st(rid, frm, claim, to, cite, status="current"):
            return blocks.serialize(rid, "structure", "", {"from": frm, "claim": claim, "to": to, "status": status},
                                    [cite])
        recs = [blocks.serialize("F-001", "finding", "", {"statement": "proj", "evidence": "explore",
                                                          "status": "current"}, [cites.stamp(proj + "/README.md", 1)]),
                st("ST-001", other, "builds-on", proj, cites.stamp(other + "/REPORT.md", 2)),      # edge exists
                st("ST-002", third, "continues", study, cites.stamp(moving, 2)),                     # no edge: add
                st("ST-003", study, "part-of", "F-001", cites.stamp(study + "/REPORT.md", 2)),       # record id
                st("ST-004", third, "builds-on", proj, cites.stamp(third + "/REPORT.md", 1), "retracted")]
        write(sw, "records/structure.md", "# Structure\n\n" + "\n".join(recs))
        cfg = C.load(os.path.join(sw, "scribe.yaml"))
        user = {**(cfg.data.get("map") or {}), "ignore": [os.path.join(self.ws, "*.gate-logs")]}
        MS.configure(user, self.cache, cfg)
        out = os.path.join(self.t, "m2.json")
        try:
            TS.build(self.c, out=out, quiet=True)
            g = TS.load(out)
            sc = g.meta["claims"]
            self.assertEqual((sc["claims"], sc["labelled"], sc["added"], sc["nodes"]), (4, 2, 1, 1))
            self.assertEqual([r[0] for r in sc["refused"]], ["ST-004"])
            e = [e for e in g.out[("top", other)] if e["target"] == proj][0]["metadata"]
            self.assertEqual((e["override"], e["override_by"], e["provenance"]), (["builds-on"], ["ST-001"], "EXTRACTED"))
            add = [e for e in g.out[("top", third)] if e["target"] == study][0]
            self.assertEqual((add["relation"], add["metadata"]["provenance"]), ("continues", "RECORDED"))
            self.assertEqual(g.nodes[study]["override"], [f"part-of {proj}"])                # F-001's folder
            self.assertIn("✓ part-of", TC.View(g).tag(study))
            self.assertEqual(g.nodes[study]["role"], "unit")                                  # never moves a folder
            # the cited lines change: scribe check flags the record, and the map refuses it until it is re-read
            Path(moving).write_text("# Notes\nrewritten: nothing about the study now\n")
            vs = RU.run(cfg, Store(cfg).load())
            self.assertIn(("cite-drifted", "ST-002"), {(v.rule, v.record) for v in vs})
            TS.build(self.c, out=out, quiet=True)
            sc = TS.load(out).meta["claims"]
            self.assertEqual(sorted(r[0] for r in sc["refused"]), ["ST-002", "ST-004"])
            self.assertIn("cite drifted", dict(sc["refused"])["ST-002"])
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                TC.cmd_report(TS.load(out))
            self.assertIn("refused ST-002", buf.getvalue())
        finally:
            MS.configure({"ignore": [os.path.join(self.ws, "*.gate-logs")], "resources_from": ["corpus"],
                          "runs_store": os.path.join(self.t, "runs.jsonl")}, self.cache)

    def test_m1_same_line_edges_only_when_enabled(self):
        out = os.path.join(self.t, "m1.json")
        base = {"ignore": [os.path.join(self.ws, "*.gate-logs")], "runs_store": os.path.join(self.t, "runs.jsonl")}
        w = os.path.join(self.t, "ws2")
        for i, (d, txt) in enumerate((("2026-04-01-probe-one", "# Probe one\nfirst round\n"),
                                      ("2026-04-05-probe-two", "# Probe two\nround two of ../2026-04-01-probe-one/"
                                                               "README.md\n"),
                                      ("2026-04-09-other", "# Other\n"))):
            write(w, f"lab/{d}/README.md", txt)
        try:
            for emit, want in ((False, 0), (True, 1)):
                MS.configure({**base, "same_line": {"emit": emit, "min_margin": 2}}, self.cache)
                core.CFG.roots.append(w) if w not in core.CFG.roots else None
                core.build(self.c, verbose=False)
                TS.build(self.c, out=out, quiet=True)
                g = TS.load(out)
                sl = [e for e in g.edges if e["relation"] == "sameLineAs"]
                self.assertEqual(len(sl), want)
            e = sl[0]
            self.assertEqual((os.path.basename(e["source"]), os.path.basename(e["target"]), e["directed"],
                              e["metadata"]["provenance"], e["metadata"]["margin"]),
                             ("2026-04-01-probe-one", "2026-04-05-probe-two", False, "INFERRED", 2))
            self.assertIsNone(g.nodes[e["source"]].get("flag"))
        finally:
            core.CFG.roots.remove(w)
            core.build(self.c, verbose=False)
            MS.configure({**base, "resources_from": ["corpus"]}, self.cache)

    def test_l1_watch_starts_a_background_build_when_stale(self):
        from scribe import watch as W
        from types import SimpleNamespace
        cfg = SimpleNamespace(storage={"cache": Path(self.cache)}, data={"map": dict(MS._USER)}, source=None,
                              base=Path(self.t))
        calls = []
        spawn = lambda cfg, cache: calls.append(cache)
        stamp = Path(self.cache) / "map.checked"
        if stamp.exists():
            stamp.unlink()
        with __import__("unittest").mock.patch.object(TS, "freshness", lambda g, conn=None: {
                "stale": True, "changed": 3, "tops": 9, "new_dirs": 1, "gone": 0, "age_days": 8.0}):
            self.assertTrue(W.map_refresh(cfg, spawn=spawn).startswith("rebuild started"))
            self.assertEqual(W.map_refresh(cfg, spawn=spawn), "checked recently")
            stamp.unlink()
            import fcntl
            with open(TS.store_path() + ".lock", "a") as lk:
                fcntl.flock(lk, fcntl.LOCK_EX)
                self.assertEqual(W.map_refresh(cfg, spawn=spawn), "build running")
                self.assertIsNone(TS.build(self.c, quiet=True))         # a second build never starts
        self.assertEqual(len(calls), 1)
        with __import__("unittest").mock.patch.object(TS, "freshness", lambda g, conn=None: {"stale": False}):
            self.assertEqual(W.map_refresh(cfg, spawn=spawn), "fresh")


if __name__ == "__main__":
    unittest.main()
