"""The record graph, and staleness that travels along it.

Nodes are records, plus the documents and data files they cite (`doc:PATH`, `data:PATH`). Edges come from every field
that holds record ids (ref, refs, steps, claims, and group parts that do): `CH-001 --stands--> F-033`. Cites and data
pointers add `cites` and `data` edges to file nodes.

**Rests on.** Some edges mean "this text was written from that record": a chain's `stands` sentence rests on the
findings it names. When the record it rests on changes, the text above it may now be wrong, and nobody is told. So each
such edge is stamped with a hash of the target as it was when the citing text was written or last re-read. When the
target's hash moves, the edge goes stale: the citer is flagged (warn). What rests on the citer is told too (info, with the
path): it is waiting on that re-read. If the re-read changes the citer, the citer's own change flags the next layer up,
so a correction travels up the chain one re-read at a time, and a re-read that changes nothing stops it there. A human or
agent who re-reads the citing text against the target runs `scribe ack ID`, which re-stamps its edges.

Which edges rest: config `graph.rests_on: {kind: [field, ...]}`. A kind that is not listed rests on nothing; when
`graph.rests_on` is absent, every id-holding field rests.

    graph:
      rests_on: {chain: [stands, next, steps], flag: [about]}
      omit: [checked, read]          # fields left out of a record's hash (bookkeeping that changes nothing it says)
      unsound: {any: [{field: status, in: [superseded, retracted]}]}   # a condition: records nothing should rest on

The stamps live in `<storage.review>/stamps.json`. An edge seen for the first time is stamped as it stands (the
baseline): staleness is about change after that.

Ported from context-atlas (`core/src/graph/`: buildGraph, trace, citations.ts edge-baseline stamps) with two changes:
staleness propagates transitively (atlas flags direct citers only), and a stamp records a hash per field, so a stale
edge says which fields of the target changed.
"""
import hashlib
import json
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path

from . import cites, conditions


@dataclass
class Edge:
    src: str
    rel: str
    dst: str

    @property
    def key(self):
        return f"{self.src}/{self.rel}→{self.dst}"


@dataclass
class Graph:
    nodes: dict = field(default_factory=dict)      # id → record, or None for a file node
    edges: list = field(default_factory=list)
    out: dict = field(default_factory=dict)        # id → [Edge]
    into: dict = field(default_factory=dict)       # id → [Edge]

    def add(self, e):
        self.edges.append(e)
        self.out.setdefault(e.src, []).append(e)
        self.into.setdefault(e.dst, []).append(e)
        self.nodes.setdefault(e.dst, None)


def conf(cfg):
    return (cfg.data.get("graph") or {}) if hasattr(cfg, "data") else {}


def _rests(cfg, kind, fname):
    r = conf(cfg).get("rests_on")
    if r is None:
        return True
    return fname in (r.get(kind) or [])


def _cite_path(c):
    return str(c.get("path")) if isinstance(c, dict) and c.get("path") else (str(c).split(":")[0] if c else "")


def build(cfg, store):
    """The graph of every record that is not a tombstone. Edge order follows file order, so rebuilds are stable."""
    g = Graph()
    for rec in store.records:
        if rec.error or store.is_tombstone(rec):
            continue
        g.nodes[rec.id] = rec
    for rid, rec in getattr(store, "external", {}).items():
        g.nodes.setdefault(rid, rec)            # registry entries: targets only, never citers
    for rec in store.records:
        if rec.id not in g.nodes or g.nodes[rec.id] is not rec:
            continue
        kind = cfg.kinds.get(rec.kind)
        if kind:
            for fname, fs in kind.fields.items():
                for dst in fs.refs_in(rec.fields.get(fname)):
                    g.add(Edge(rec.id, fname, dst))
        for c in rec.cites:
            p = _cite_path(c)
            if p:
                g.add(Edge(rec.id, "cites", "doc:" + p))
        for d in rec.data:
            if isinstance(d, dict) and d.get("path"):
                g.add(Edge(rec.id, "data", "data:" + str(d["path"])))
    return g


def rest_edges(cfg, g, src=None):
    """Edges along which a citer rests on a record (record → record only)."""
    out = []
    for e in (g.out.get(src, []) if src else g.edges):
        rec = g.nodes.get(e.src)
        if rec is not None and not e.dst.startswith(("doc:", "data:")) and _rests(cfg, rec.kind, e.rel):
            out.append(e)
    return out


def trace(g, start, direction="both", rels=None, depth=None):
    """Breadth-first walk from `start`: [(node, distance, edge)] in visit order. `forward` follows edges out (what it
    rests on / cites); `back` follows edges in (what rests on it)."""
    seen, out = {start}, []
    q = deque([(start, 0)])
    while q:
        node, d = q.popleft()
        if depth is not None and d >= depth:
            continue
        nxt = []
        if direction in ("forward", "both"):
            nxt += [(e, e.dst) for e in g.out.get(node, [])]
        if direction in ("back", "both"):
            nxt += [(e, e.src) for e in g.into.get(node, [])]
        for e, other in nxt:
            if rels and e.rel not in rels:
                continue
            if other in seen:
                continue
            seen.add(other)
            out.append((other, d + 1, e))
            q.append((other, d + 1))
    return out


# ---- hashes and stamps -------------------------------------------------------------------------------------------

def _norm(v):
    return json.dumps(v, sort_keys=True, default=str, ensure_ascii=False)


def field_hashes(cfg, rec):
    """{field: 8-hex} over the record's fields (minus `graph.omit`), its body, and its cites' shas (cites with a role aside)."""
    omit = set(conf(cfg).get("omit") or [])
    h = {k: hashlib.sha256(_norm(v).encode()).hexdigest()[:8] for k, v in sorted(rec.fields.items()) if k not in omit}
    h["(headline)"] = hashlib.sha256(" ".join(str(rec.headline).split()).encode()).hexdigest()[:8]
    h["(body)"] = hashlib.sha256(" ".join(rec.body.split()).encode()).hexdigest()[:8]
    # a cite with a `role` (a prediction, say) backs one field, whose own hash moves when it is used; adding one
    # doesn't change what the record claims, so it isn't counted here
    shas = [c.get("sha") for c in rec.cites if isinstance(c, dict) and not c.get("role")]
    h["(cites)"] = hashlib.sha256(_norm(shas).encode()).hexdigest()[:8]
    return h


def record_hash(fh):
    return hashlib.sha256(_norm(fh).encode()).hexdigest()[:12]


def stamps_path(cfg):
    return Path(cfg.storage["review"]) / "stamps.json"


def load_stamps(cfg):
    p = stamps_path(cfg)
    try:
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    except (OSError, ValueError):
        return {}


def save_stamps(cfg, stamps):
    p = stamps_path(cfg)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(stamps, indent=1, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")


def _stamp(cfg, g, e, today, by, target=None):
    fh = field_hashes(cfg, target or g.nodes[e.dst])
    return {"hash": record_hash(fh), "fields": fh, "date": str(today), "by": by}


def _changed(cfg, tgt, stamp):
    """Fields of `tgt` whose hash differs from the stamp, leaving out `graph.omit` (so omitting a field later doesn't
    make every stamp look stale)."""
    omit = set(conf(cfg).get("omit") or [])
    fh = field_hashes(cfg, tgt)
    old = {k: v for k, v in (stamp.get("fields") or {}).items() if k not in omit}
    # a parenthesised part ("(headline)") added to the hash after a stamp was taken is not a change to the record
    keys = (set(fh) | set(old)) - {k for k in fh if k.startswith("(") and k not in old}
    return sorted(k for k in keys if fh.get(k) != old.get(k))


@dataclass
class EdgeState:
    edge: Edge
    state: str            # current | changed | unstamped | dangling
    changed: list = field(default_factory=list)   # fields of the target that changed since the stamp
    since: str = ""       # the stamp's date


def edge_states(cfg, g, stamps):
    out = []
    for e in rest_edges(cfg, g):
        tgt = g.nodes.get(e.dst)
        if tgt is None:
            out.append(EdgeState(e, "dangling"))
            continue
        s = stamps.get(e.key)
        if not s:
            out.append(EdgeState(e, "unstamped"))
            continue
        changed = _changed(cfg, tgt, s)
        out.append(EdgeState(e, "changed" if changed else "current", changed, s.get("date", "")))
    return out


def baseline(cfg, g, stamps, today, by="baseline", as_of=None):
    """Stamp every unstamped resting edge. Returns how many were added. `as_of` ({id: Record}) stamps targets as they
    were in an earlier copy of the records, when the citing text is known to have been written against that copy."""
    n = 0
    for st in edge_states(cfg, g, stamps):
        if st.state == "unstamped":
            stamps[st.edge.key] = _stamp(cfg, g, st.edge, today, by, (as_of or {}).get(st.edge.dst))
            n += 1
    return n


def ack(cfg, g, stamps, rid, today, by, fields=None):
    """Re-stamp the resting edges out of `rid` (only those in `fields`, when given): its text was re-read against them."""
    keys = []
    for e in rest_edges(cfg, g, rid):
        if fields and e.rel not in fields:
            continue
        tgt = g.nodes.get(e.dst)
        if tgt is None:
            continue
        old = stamps.get(e.key)
        if old and not _changed(cfg, tgt, old):
            continue                                   # unchanged since its stamp: nothing was re-read
        stamps[e.key] = _stamp(cfg, g, e, today, by)
        keys.append(e.key)
    return keys


# ---- soundness ------------------------------------------------------------------------------------------------------

def unsound(cfg, rec):
    cond = conf(cfg).get("unsound")
    return bool(cond) and conditions.evaluate(cond, rec)


@dataclass
class Shaky:
    record: str
    why: str             # "changed" | "unsound"
    path: list           # [Edge, ...] from the shaky record down to the cause
    cause: str           # the record at the end of the path
    detail: str = ""


def shaky(cfg, g, states, extra_unsound=()):
    """Every record that rests, at any depth, on a changed edge or an unsound record: one entry per (record, cause),
    with the shortest path. `extra_unsound` adds record ids unsound for reasons computed elsewhere (failed checks)."""
    causes = {}                                     # edge key → (why, detail): an edge that is itself a problem
    for s in states:
        if s.state == "changed":
            causes[s.edge.key] = ("changed", f"{s.edge.dst} changed ({', '.join(s.changed)}) since {s.since}")
    bad = {rid for rid, rec in g.nodes.items() if rec is not None and unsound(cfg, rec)} | set(extra_unsound)
    rest = rest_edges(cfg, g)
    by_src = {}
    for e in rest:
        by_src.setdefault(e.src, []).append(e)
    out, seen = [], set()
    for rid in sorted(by_src):
        # BFS down the resting edges from rid; report the first path to each cause
        q = deque([(rid, [])])
        visited = {rid}
        while q:
            node, path = q.popleft()
            for e in by_src.get(node, []):
                p2 = path + [e]
                # one entry per (record, cause): BFS meets the shortest path first
                if e.key in causes and (rid, "~" + e.dst) not in seen:
                    seen.add((rid, "~" + e.dst))
                    out.append(Shaky(rid, "changed", p2, e.dst, causes[e.key][1]))
                if e.dst in bad and (rid, "!" + e.dst) not in seen:
                    seen.add((rid, "!" + e.dst))
                    out.append(Shaky(rid, "unsound", p2, e.dst))
                if e.dst not in visited and e.dst in g.nodes and g.nodes[e.dst] is not None:
                    visited.add(e.dst)
                    q.append((e.dst, p2))
    return out


def path_str(path):
    if not path:
        return ""
    s = path[0].src
    for e in path:
        s += f" -{e.rel}→ {e.dst}"
    return s


def export_path(cfg):
    """Where the export lives by default: storage.cache/graph.json (sieve reads it from there)."""
    return Path(cfg.storage.get("cache") or "~/.cache/scribe").expanduser() / "graph.json"


def write_export(cfg, store, violations=None, today=None, out=None):
    """Write the export (sieve's RECORDED block reads it). Returns (path, metadata)."""
    out = Path(out).expanduser() if out else export_path(cfg)
    out.parent.mkdir(parents=True, exist_ok=True)
    j = to_jgf(cfg, store, build(cfg, store), today, violations)
    tmp = out.with_suffix(".tmp")
    tmp.write_text(json.dumps(j, indent=1, ensure_ascii=False, default=str))
    tmp.replace(out)                       # a reader never sees half a file
    return out, j["graph"]["metadata"]


def _pages(cfg, store):
    """{record id: (page path, member ids)} for records a sequence view gives a page."""
    from . import render as RN
    out = {}
    for vid, spec in (cfg.data.get("views") or {}).items():
        if not isinstance(spec, dict) or spec.get("type") != "sequence":
            continue
        kinds = set(spec.get("kinds") or [])
        sf = spec.get("steps")
        for r in store.records:
            if r.kind in kinds and not r.error and not store.is_tombstone(r):
                page = Path(cfg.storage["pages"]) / (spec.get("dir") or vid) / f"{r.id}.md"
                mem = RN._closure(cfg, store, r, sf) if sf else {r.id}
                for name, sec in (spec.get("sections") or {}).items():
                    sec = RN._section_spec(sec)
                    if sec.get("gather"):
                        mem |= set(RN._gather(cfg, store, mem, sec))
                out[r.id] = (str(page.expanduser().resolve()), sorted(mem - {r.id}))
    return out


def to_jgf(cfg, store, g, today=None, violations=None):
    """The record graph as JSON Graph Format v2, the format sieve's cartographer keeps its graph in.

    Nodes: each record (`<records file>#ID`), each registry entry (`name:entry`), and the workspace folder records are
    part of. Edges: `isPartOf` (record → workspace), `cites` (record → absolute document path), `data` (record → data
    file), and one edge per reference field, its relation named after the field; resting fields carry `rests: true`.
    Document paths are absolute, as cartographer's node ids are, so its units can be found by longest prefix."""
    import datetime as _dt
    from .context import record_text
    checks = None
    if violations is not None:
        checks = {}
        for v in violations:
            if v.record and v.severity in ("error", "warn"):
                checks.setdefault(v.record, []).append(v.rule)
    pages = _pages(cfg, store)
    ws = str(Path(cfg.storage["records"]).resolve().parent)
    nodes = {ws: {"label": Path(ws).name, "metadata": {"kind": "scribe-workspace"}}}
    ids = {}
    for rid, rec in g.nodes.items():
        if rec is None:
            continue
        if rid in getattr(store, "external", {}):
            if not g.into.get(rid):
                continue                      # an entry no record points at is the registry's business, not ours
            nid = rid
            nodes[nid] = {"label": rec.headline, "metadata": {"kind": "registry-entry", "registry": rec.kind,
                                                              "path": str(rec.path)}}
        else:
            nid = f"{Path(rec.path).resolve()}#{rid}"
            meta = {"kind": rec.kind, "record": rid, "path": str(Path(rec.path).resolve()), "line": rec.line,
                    "status": rec.fields.get("status"), "headline": rec.headline, "text": record_text(rec)[:2000]}
            if checks is not None:
                meta["checks"] = sorted(set(checks.get(rid, [])))
            if rid in pages:
                meta["page"], meta["members"] = pages[rid]
            nodes[nid] = {"label": f"{rid} · {rec.headline}", "metadata": meta}
        ids[rid] = nid
    edges = []
    for rid, nid in ids.items():
        if "#" in nid:
            edges.append({"source": nid, "target": ws, "relation": "isPartOf", "directed": True, "metadata": {}})
    for e in g.edges:
        src = ids.get(e.src)
        if src is None:
            continue
        if e.dst.startswith(("doc:", "data:")):
            kind, p = e.dst.split(":", 1)
            dst = str(cites.resolve(p, Path(g.nodes[e.src].path).parent).resolve())
            lines = next((str(c.get("lines") or "") for c in g.nodes[e.src].cites if isinstance(c, dict)
                          and c.get("old") is not True and str(c.get("path")) == p), "") if kind == "doc" else ""
            edges.append({"source": src, "target": dst, "relation": "cites" if kind == "doc" else "data", "directed": True,
                          "metadata": {"lines": lines} if lines else {}})
            continue
        dst = ids.get(e.dst, e.dst)
        rec = g.nodes.get(e.src)
        edges.append({"source": src, "target": dst, "relation": e.rel, "directed": True,
                      "metadata": {"rests": bool(rec is not None and _rests(cfg, rec.kind, e.rel)),
                                   "missing": e.dst not in ids}})
    return {"_": "sieve:generated (scribe graph export)", "graph": {"id": f"scribe:{ws}", "type": "scribe-records", "directed": True,
                      "metadata": {"generator": "scribe graph export (sieve:generated)", "date": str(today or _dt.date.today()),
                                   "written": _dt.datetime.now().isoformat(timespec="seconds"),
                                   "owned": sorted(str(Path(cfg.storage[k]).expanduser().resolve())
                                                   for k in ("records", "pages", "review") if cfg.storage.get(k)),
                                   "with_checks": violations is not None,
                                   "workspace": ws, "nodes": len(nodes), "edges": len(edges)},
                      "nodes": nodes, "edges": edges}}
