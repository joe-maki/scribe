"""One graph: the map's projects and documents joined with scribe's records.

The map (`scribe map build`, from sieve's index) knows units (projects, studies, components, notes, tools) and which
document links to which. scribe's record graph knows records, what each rests on, and the exact lines each cites.
They join on absolute paths: a record's cite falls inside the unit that holds the cited file, and sieve's link table
says which other documents link to that same file. The join is made per query, so record status is always current;
only the map's half waits for a rebuild.

`scribe related` starts from any of the three:
- a record id: what it rests on, what rests on it, the projects its cites fall in, other records on the same files,
  documents elsewhere that link to those files, and the projects the cited ones link with;
- a document path: the records that cite it (which lines), the documents that link to it, and its project's links;
- wordings or `--from UNIT`: the map's related rows, each project row annotated with the records citing into it.
"""
import collections
import os
from pathlib import Path

from . import cites as CI, graph as G, rules as RU

SHOWN = ("error", "warn")


def _abs(rec, p):
    try:
        return str(CI.resolve(p, Path(rec.path).parent).resolve())
    except Exception:
        return str(Path(os.path.expanduser(str(p))).resolve())


class Joined:
    """scribe's records, with every cite resolved to an absolute path, joined to the map when one is built."""

    def __init__(self, cfg, store, mapg=None, conn=None, violations=None):
        self.cfg, self.store, self.mapg, self.conn = cfg, store, mapg, conn
        self.g = G.build(cfg, store)
        vs = RU.run(cfg, store) if violations is None else violations
        self.problems = collections.defaultdict(list)
        for v in vs:
            if v.record and v.severity in SHOWN:
                self.problems[v.record].append(v)
        self.cases = collections.defaultdict(list)            # rid → open case ids (clues.py)
        for v in vs:
            if v.record and v.rule == "case-open":
                self.cases[v.record].append(v.message.split(" ", 1)[0])
        self.cites = collections.defaultdict(list)            # rid → [(abs path, lines)]
        self.by_path = collections.defaultdict(set)           # abs path → {rid}
        for rec in store.records:
            if rec.error or store.is_tombstone(rec):
                continue
            for c in rec.cites:
                if not isinstance(c, dict) or not c.get("path") or c.get("old") is True:
                    continue
                p = _abs(rec, c["path"])
                self.cites[rec.id].append((p, str(c.get("lines") or "")))
                self.by_path[p].add(rec.id)
            for d in rec.data:
                if isinstance(d, dict) and d.get("path"):
                    p = _abs(rec, d["path"])
                    self.cites[rec.id].append((p, "data"))
                    self.by_path[p].add(rec.id)
        self.paths = sorted(self.by_path)

    # ---- labels ----
    def status(self, rid):
        ps = self.problems.get(rid) or []
        if not ps:
            return "checks clean"
        rules = collections.Counter(v.rule for v in ps)
        return "⚑ " + ", ".join(r + (f" ×{n}" if n > 1 else "") for r, n in rules.most_common(3))

    def ident(self, rid, width=80):
        rec = self.store.by_id.get(rid)
        if rec is None:
            return f"{rid} (missing)"
        st = rec.fields.get("status")
        head = rec.headline if len(rec.headline) <= width else rec.headline[:width - 1] + "…"
        cs = self.cases.get(rid) or []
        return f"{rid} · {head} · {rec.kind}" + (f" · {st}" if st else "") + f" · {self.status(rid)}" \
            + (f" · ⚠ {', '.join(cs)} open" if cs else "")

    # ---- the map's half ----
    def unit(self, path):
        """The project-level unit a path rolls up to, or None (no map, or outside every unit)."""
        if not self.mapg:
            return None
        from .map.related import unit_of
        u = unit_of(self.mapg.nodes, path)
        return self.mapg.nodes[u].get("top", u) if u else None

    def records_under(self, unit):
        """{rid: [(path, lines)]} for cites that fall inside `unit` (a path)."""
        out = collections.defaultdict(list)
        pre = unit.rstrip(os.sep) + os.sep
        for p in self.paths:
            if p == unit or p.startswith(pre):
                for rid in self.by_path[p]:
                    out[rid] += [(q, ln) for q, ln in self.cites[rid] if q == p]
        return out

    def own(self, path):
        """scribe's own files (records, pages, review), and data files: never shown as documents linking."""
        from .map.related import is_text
        mine = [str(Path(v).resolve()) + os.sep for k, v in self.cfg.storage.items() if k not in ("cache", "base") and v]
        return any(path.startswith(m) for m in mine) or not is_text(path)

    def linkers(self, path, limit=400):
        """Documents in sieve's index that link to exactly this path: [(doc, line, context)]."""
        if self.conn is None:
            return []
        rows = self.conn.execute("select d.path, l.line, l.ctx from links l join docs d on d.id = l.doc "
                                 "where l.target = ? limit ?", (path, limit)).fetchall()
        return [(d, ln, c or "") for d, ln, c in rows]


def _short(p):
    h = os.path.expanduser("~")
    return "~" + p[len(h):] if p.startswith(h) else p


def _cut(t, n=150):
    t = " ".join(str(t).split())
    return t if len(t) <= n else t[:n - 1] + "…"


def _tag(j, unit):
    if not j.mapg or unit not in j.mapg.nodes:
        return ""
    n = j.mapg.nodes[unit]
    return f" ({n.get('kind') or 'unit'})"


def _neighbours(j, units, n):
    """The map's related rows for these project units (no wordings: each row's summary document)."""
    if not (j.mapg and j.conn is not None and units):
        return []
    from .map import related as R
    try:
        return R.related(j.conn, j.mapg, [], n=n, start=list(units))[2]
    except Exception:
        return []


def show_record(j, rid, n=6):
    rec = j.store.by_id[rid]
    out = [j.ident(rid, 110)]
    if getattr(rec, "path", None) and rec.line:
        out.append(f"  in {_short(str(Path(rec.path).resolve()))}:{rec.line}")
    for v in (j.problems.get(rid) or [])[:4]:
        out.append(f"  ⚑ {v.severity} {v.rule}: {_cut(v.message, 140)}")
    outs = [e for e in j.g.out.get(rid, []) if not e.dst.startswith(("doc:", "data:"))]
    ins = j.g.into.get(rid, [])
    if outs:
        out.append("\npoints at (→):")
        out += [f"  → {e.rel}: {j.ident(e.dst)}" for e in outs[:20]]
    if ins:
        out.append("\npointed at by (←):")
        out += [f"  ← {e.rel}: {j.ident(e.src)}" for e in ins[:20]]
    cs = j.cites.get(rid) or []
    if cs:
        out.append("\ncites (project · file:lines):")
        units = collections.OrderedDict()
        for p, ln in cs:
            u = j.unit(p)
            if u:
                units.setdefault(u, None)
            where = _short(u) + _tag(j, u) if u else "(outside the map)"
            out.append(f"  {where} · {_short(p)}" + (f":{ln}" if ln and ln != "data" else " (data)" if ln else ""))
        same = collections.defaultdict(set)
        for p, _ in cs:
            for other in j.by_path.get(p, ()):
                if other != rid:
                    same[other].add(os.path.basename(p))
        if same:
            out.append("\nother records citing the same files:")
            for o in sorted(same, key=lambda o: (-len(same[o]), o))[:12]:
                out.append(f"  {j.ident(o, 70)}  [{', '.join(sorted(same[o])[:3])}]")
        mine = {p for p, _ in cs}
        seen_docs, link_rows = set(), []
        for p in sorted(mine):
            for d, ln, ctx in j.linkers(p):
                if d in mine or d in seen_docs or j.own(d):
                    continue
                seen_docs.add(d)
                link_rows.append((j.unit(d), d, ln, ctx, os.path.basename(p)))
        if link_rows:
            out.append("\ndocuments elsewhere linking to the cited files (sieve's index):")
            by_unit = collections.OrderedDict()
            for u, d, ln, ctx, b in link_rows:
                by_unit.setdefault(u, []).append((d, ln, ctx, b))
            for u, rows in list(by_unit.items())[:n]:
                out.append(f"  {_short(u) + _tag(j, u) if u else '(no unit)'}")
                for d, ln, ctx, b in rows[:2]:
                    out.append(f"     {_short(d)}:{ln} → {b}  “{_cut(ctx, 110)}”")
        rows = _neighbours(j, list(units), n)
        if rows:
            out.append("\nprojects the cited ones link with (map, strongest first; → they cite it · ← it cites them):")
            for r in rows:
                d = "↔" if len(r["dirs"]) == 2 else next(iter(r["dirs"]))
                k = len(j.records_under(r["unit"]))
                out.append(f"  {d} {_short(r['unit'])}{_tag(j, r['unit'])}" + (f" · {k} record(s)" if k else "")
                           + f"  open: {_short(r['doc'])}")
    return out


def show_doc(j, path, n=6):
    p = str(Path(path).expanduser().resolve())
    u = j.unit(p)
    out = [f"{_short(p)}" + (f"  (in {_short(u)}{_tag(j, u)})" if u else "")]
    rids = sorted(j.by_path.get(p, ()))
    if rids:
        out.append("\nrecords citing it:")
        for rid in rids:
            lines = sorted({ln for q, ln in j.cites[rid] if q == p and ln})
            out.append(f"  {j.ident(rid, 70)}" + (f"  [lines {', '.join(lines)}]" if lines else ""))
    else:
        out.append("\nno record cites it")
    ls = [x for x in j.linkers(p) if x[0] != p and not j.own(x[0])]
    if ls:
        out.append("\ndocuments linking to it (sieve's index):")
        out += [f"  {_short(d)}:{ln}  “{_cut(c, 110)}”" for d, ln, c in ls[:12]]
    rows = _neighbours(j, [u] if u else [], n)
    if rows:
        out.append(f"\nits project's links (map):")
        for r in rows:
            d = "↔" if len(r["dirs"]) == 2 else next(iter(r["dirs"]))
            k = len(j.records_under(r["unit"]))
            out.append(f"  {d} {_short(r['unit'])}{_tag(j, r['unit'])}" + (f" · {k} record(s)" if k else ""))
    return out


def records_block(j, units, n=12):
    """The records citing into these units: the record half of a map `related` answer."""
    out = []
    for u in units:
        recs = j.records_under(u)
        if not recs:
            continue
        out.append(f"  {_short(u)}{_tag(j, u)}: {len(recs)} record(s)")
        for rid in sorted(recs, key=lambda r: (not j.problems.get(r), r))[:n]:
            files = sorted({os.path.basename(p) for p, _ in recs[rid]})
            out.append(f"     {j.ident(rid, 70)}  [{', '.join(files[:3])}]")
    return out
