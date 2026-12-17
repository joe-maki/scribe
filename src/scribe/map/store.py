"""Build the map (formerly sieve's cartographer) and keep it as a JSON Graph Format v2 file (https://jsongraphformat.info/)
in scribe's cache folder: `map.json`. Rebuildable; never inside index.sqlite.

Layout (all JGF v2; ours lives in `metadata`):
  graph.metadata  generator (carries sieve:generated), built, roots, counts, broadcasters, vocabulary
  graph.nodes     {path: {label, metadata: {id, kind, parent, top, why, docs, first, last, community, z, p,
                   role, betweenness, degree, strength, flag, flag_why, ext_in}}}; a tool (script) also carries
                   summary, lang, entry, qualified_by and, from captured runs, runs, sessions, first_run, last_run
  graph.edges     [{source, target, relation, directed, metadata: {level, weight, docs, links, first, last,
                    provenance, evidence: [[path, line], ...], weights (top level: {relation: weight})}}]
Edge relations borrow Dublin Core, SKOS and PROV terms: isPartOf (dcterms:isPartOf), references
(dcterms:references), related (skos:related), imports and wraps (dcterms:requires), wasDerivedFrom
(prov:wasDerivedFrom). level = "unit" (folder to folder) or "top" (rolled up to projects, studies, notes).
"""
import collections, datetime, fcntl, fnmatch, json, os, time

from sieve import core
from . import claims as C
from . import graph as G
from . import runs as R
from . import settings
from . import tools as T
from . import judge as J
from . import units as U

FORMAT = "JSON Graph Format v2"
VOCABULARY = {"isPartOf": "dcterms:isPartOf", "references": "dcterms:references", "related": "skos:related",
              "variantOf": "prov:alternateOf",
              "imports": "dcterms:requires", "wraps": "dcterms:requires", "wasDerivedFrom": "prov:wasDerivedFrom"}
SKIP_TOP = ("container", "log", "notes", "tooldir")


def store_path():
    p = settings.get()["store"]
    return os.path.expanduser(p) if p else os.path.join(os.path.dirname(str(core.CFG.index)), "map.json")


def short(path):
    h = os.path.expanduser("~")
    return "~" + path[len(h):] if path.startswith(h + os.sep) else path


def iso(t):
    return datetime.datetime.fromtimestamp(t).isoformat(timespec="seconds") if t else None


def _r(x, n=3):
    return None if x is None else round(x, n)


def building(out=None):
    """Is a build running now (someone holds the build lock)?"""
    try:
        with open((out or store_path()) + ".lock", "a") as fh:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
            fcntl.flock(fh, fcntl.LOCK_UN)
        return False
    except OSError:
        return True


def build(conn, out=None, quiet=False):
    """Build the map and write it to `out` (default: store_path()). One build at a time: a second build while one
    holds the lock returns None at once (the watch pass starts builds in the background)."""
    out = out or store_path()
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    with open(out + ".lock", "a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            if not quiet:
                print(f"map: another build is running ({short(out)}.lock); not starting a second")
            return None
        return _build(conn, out, quiet)


def _build(conn, out, quiet):
    t0 = time.time()
    cfg = core.CFG
    st = settings.get()
    ignore = settings.Globs(st["ignore"])
    own_dirs, _ = core.own_outputs()
    units = U.detect(cfg.roots, cfg.data["skip_dir_names"], bulk=cfg.data["bulk_threshold"], ignore=ignore,
                     own_dirs=own_dirs)
    xedges, tmeta = T.detect(units, conn, cfg.roots, cfg.data["skip_dir_names"], own_dirs, ignore, st["tool_dirs"])
    resolve = U.Resolver(units)
    ledges, stats = G.link_edges(conn, units, resolve, ignore)
    wedges = G.wiki_edges(units)
    edges = {}
    for src, rel in ((ledges, "references"), (wedges, "related")):
        for k, e in src.items():
            edges[(k[0], k[1], rel)] = e
    edges.update(xedges)
    runs_by = _runs_by_unit(st, resolve)
    doc = _assemble(units, edges, stats, st, tmeta, runs_by, cfg)
    if st.get("roles", True):
        # second pass: judge each folder's role from the first-pass graph, then roll the edges up again so
        # parts fold into their owner, hidden folders drop out, and units and resources stay nodes
        ev = J.Evidence(Graph(doc), conn)
        roles = {p: J.role(ev, p) for p, u in units.items() if u.kind not in ("note", "tool")}
        for p, why in resource_overrides(units, st).items():
            roles[p] = ("resource", 2, [why])
        doc = _assemble(units, edges, stats, st, tmeta, runs_by, cfg, roles)
        if st["same_line"].get("emit"):
            same_line(doc, units, ev, st["same_line"])
    _add_worktrees(doc, conn)
    C.apply(doc, C.load(), resolve)             # cited structural claims label (or add) edges; never move a folder
    meta = doc["graph"]["metadata"]
    meta["seconds"] = round(time.time() - t0, 1)
    tmp = out + ".tmp"
    with open(tmp, "w") as fh:
        json.dump(doc, fh, separators=(",", ":"), ensure_ascii=False)
    os.replace(tmp, out)
    if not quiet:
        sc = meta.get("claims") or {}
        print(f"map: {meta['units']} units ({meta['tools']} tools), {meta['top_nodes']} top-level nodes linked, "
              f"{meta['edges_top']} top-level edges, {meta['communities']} communities · {meta['seconds']}s → "
              f"{short(out)}" + (f"\n     structure claims: {sc['labelled']} label edges, {sc['added']} add edges, "
                                 f"{sc['nodes']} label folders, {len(sc['refused'])} refused" if sc.get("claims") else ""))
    return meta


def _assemble(units, edges, stats, st, tmeta, runs_by, cfg, roles=None):
    """The JGF document: unit-level edges, edges rolled up to top units, communities, hub roles, broadcasters.
    roles = {path: (role, margin, why)} from judge.role, or None for the first pass."""
    rname = {p: r[0] for p, r in roles.items()} if roles else None
    hidden = {p for p, r in (rname or {}).items() if r == "hidden"}
    top = {p: G.top_of(units, p, rname) for p in units}

    # project-level graph: roll every edge up to its top units, dropping pairs that are inside one top unit
    tedges = {}
    for (a, b, rel), e in edges.items():
        ta, tb = top[a], top[b]
        if ta == tb or ta in hidden or tb in hidden:
            continue
        t = tedges.setdefault((ta, tb), {"weight": 0.0, "n_docs": 0, "n_links": 0, "first": e["first"],
                                         "last": e["last"], "evidence": [], "rels": set(), "by_rel": {}})
        t["weight"] += e["weight"]
        t["by_rel"][rel] = t["by_rel"].get(rel, 0.0) + e["weight"]
        t["n_docs"] += e["n_docs"]
        t["n_links"] += e["n_links"]
        t["rels"].add(rel)
        for f, fn in (("first", min), ("last", max)):
            if e[f] is not None:
                t[f] = e[f] if t[f] is None else fn(t[f], e[f])
        t["evidence"] = (t["evidence"] + e["evidence"])[:3]
    tops = {p for p in units if top[p] == p and units[p].kind not in SKIP_TOP and p not in hidden}
    flags = broadcaster_flags(st, tedges, tops)
    citers = {}                                 # unit -> top units outside its own top that cite it (or below it)
    for (a, b, rel) in edges:
        if top[a] != top[b] and top[a] not in flags:
            q = b                               # b, its folders up to its top, and the top itself
            while q is not None:
                citers.setdefault(q, set()).add(top[a])
                if q == top[b]:
                    break
                q = units[q].parent
    adj = G.undirected(tedges, tops - set(flags))
    comm = G.louvain(adj, resolution=float(st["resolution"])) if adj else {}
    rl = G.roles(adj, comm) if adj else {}
    btw = G.betweenness(adj, min_weight=1.0) if adj else {}

    nodes = {}
    for p, u in units.items():
        s = stats.get(p, [0, None, None])
        r = rl.get(p, {})
        md = {"id": f"{u.kind}:{short(p)}", "kind": u.kind, "parent": u.parent, "top": top[p], "why": u.why,
              "docs": s[0], "first": iso(s[1]), "last": iso(s[2]), "community": comm.get(p), "z": _r(r.get("z")),
              "p": _r(r.get("p")), "hub_role": r.get("role"), "betweenness": _r(btw.get(p), 5),
              "degree": r.get("degree"), "strength": _r(r.get("strength")),
              "flag": "broadcaster" if p in flags else None, "flag_why": flags.get(p),
              "ext_in": len(citers.get(p, ())), "role": None, "role_margin": None, "role_why": None}
        if roles and p in roles:
            md["role"], md["role_margin"], md["role_why"] = roles[p][0], roles[p][1], list(roles[p][2])[:3]
        nodes[p] = {"label": os.path.basename(p) or p, "metadata": md}
    for p, m in tmeta.items():
        nodes[p]["metadata"].update({"summary": m["label"], "lang": m["lang"], "entry": m["entry"],
                                     "qualified_by": m["qualified_by"]})
    # runs: a tool keeps its own; any other script's runs count toward the unit that holds it
    for p, x in runs_by.items():
        nodes[p]["metadata"].update(x)
    for p, x in activity(units, stats, runs_by).items():
        nodes[p]["metadata"].update(x)

    def edge(a, b, rel, level, e):
        out = {"source": a, "target": b, "relation": rel, "directed": True, "metadata": {
            "level": level, "weight": _r(e["weight"]), "docs": e["n_docs"], "links": e["n_links"],
            "first": iso(e["first"]), "last": iso(e["last"]), "provenance": "EXTRACTED",
            "evidence": [list(x) for x in e["evidence"]]}}
        if "by_rel" in e:                       # a rolled-up edge keeps each relation's share of the weight
            out["metadata"]["weights"] = {k: _r(v) for k, v in sorted(e["by_rel"].items())}
        return out
    elist = [edge(a, b, rel, "unit", e) for (a, b, rel), e in edges.items()]
    elist += [edge(a, b, ",".join(sorted(e["rels"])), "top", e) for (a, b), e in tedges.items()]
    elist += [{"source": p, "target": u.parent, "relation": "isPartOf", "directed": True,
               "metadata": {"level": "unit", "provenance": "EXTRACTED"}} for p, u in units.items() if u.parent]
    roles_n = collections.Counter(rname.values()) if rname else {}
    meta = {"generator": f"{core.GENERATED_MARK} · scribe map", "format": FORMAT, "built": iso(time.time()),
            "roots": cfg.roots, "units": len(units), "tools": len(tmeta), "top_nodes": len(adj), "edges_unit": len(edges),
            "edges_top": len(tedges), "communities": len(set(comm.values())), "broadcasters": sorted(flags),
            "roles": dict(roles_n), "vocabulary": VOCABULARY, "seconds": None}
    return {"graph": {"id": "map", "type": "scribe map", "directed": True, "metadata": meta,
                      "nodes": nodes, "edges": elist}}


def _add_worktrees(doc, conn):
    """Indexed git worktrees (config "worktrees": true) as `worktree` nodes, each a variantOf (prov:alternateOf) the
    unit its trunk is; the worktree's documents (only those that differ from the trunk, or are new) fold into it.
    Its top is the trunk's top, so related treats a worktree's documents as the trunk's."""
    g = doc["graph"]
    try:
        rows = conn.execute("select path, trunk, name, branch, last_commit from worktrees").fetchall()
    except Exception:                                         # an index from before worktrees were kept
        return
    for wt, trunk, name, branch, last in rows:
        t = g["nodes"].get(trunk)
        if not t:
            continue
        docs = conn.execute("select count(*), min(mtime), max(mtime) from docs where path >= ? and path < ?",
                            (wt + "/", wt + "0")).fetchone()
        top = t["metadata"]["top"]
        g["nodes"][wt] = {"label": os.path.basename(wt), "metadata": {
            "id": f"worktree:{short(wt)}", "kind": "worktree", "parent": None, "top": top,
            "why": f"git worktree of {short(trunk)} (branch {branch})", "docs": docs[0], "first": iso(docs[1]),
            "last": iso(docs[2]), "community": t["metadata"].get("community"), "z": None, "p": None, "hub_role": None,
            "betweenness": None, "degree": None, "strength": None, "flag": None, "flag_why": None, "ext_in": 0,
            "role": "part", "role_margin": None, "role_why": ["git worktree"], "branch": branch,
            "last_commit": iso(last)}}
        g["edges"].append({"source": wt, "target": trunk, "relation": "variantOf", "directed": True, "metadata": {
            "level": "unit", "weight": 1.0, "docs": docs[0], "links": 0, "first": iso(docs[1]), "last": iso(docs[2]),
            "provenance": "EXTRACTED", "evidence": [[os.path.join(wt, ".git"), 1]], "branch": branch,
            "last_commit": iso(last)}})
    g["metadata"]["worktrees"] = len(rows)


def same_line(doc, units, ev, conf):
    """sameLineAs edges (skos:closeMatch, provenance INFERRED) between sibling dated studies that share a head word
    and that judge.relation calls one effort (S) with margin >= conf["min_margin"]: one line of work split across
    dated folders (a topic run five times, another six). Added after communities, roles and bridges, so they never weigh in
    there. Off unless map.same_line.emit; the margin comes from a blind precision check."""
    g = doc["graph"]
    by = collections.defaultdict(list)
    for p, u in units.items():
        if u.kind == "study" and u.parent and g["nodes"][p]["metadata"]["top"] == p:
            h = J.head(p)
            if h and h not in J.GENERIC_NAMES:
                by[(u.parent, h)].append(p)
    n = 0
    for mem in by.values():
        mem.sort()
        for i, a in enumerate(mem):
            for b in mem[i + 1:]:
                ans, margin, why = J.relation(ev, a, b)
                if ans != "S" or margin < conf.get("min_margin", 2):
                    continue
                g["edges"].append({"source": a, "target": b, "relation": "sameLineAs", "directed": False, "metadata": {
                    "level": "top", "weight": 1.0, "docs": 0, "links": 0, "first": None, "last": None,
                    "provenance": "INFERRED", "margin": margin, "why": list(why)[:4], "evidence": []}})
                n += 1
    g["metadata"]["same_line"] = n
    g["metadata"].setdefault("vocabulary", {})["sameLineAs"] = "skos:closeMatch"
    return n


def resource_overrides(units, st):
    """{unit: why} for units that are data whatever the judge says: those matching a `map.resources` glob, and the
    corpus folders the registries in `map.resources_from` name. A registry folder marks the unit it *is*, or, when it
    sits directly inside a plain top-level folder (a book series with its Books/ folder), that folder. Studies,
    repositories and grouping folders are never marked: a study that built a corpus is still a study. The judge's
    census counts .md and .html as prose, so a prose corpus never looks like data to it."""
    out = {}
    globs = st.get("resources") or []
    for p in units:
        if any(fnmatch.fnmatch(p, g) for g in globs):
            out[p] = "config: map.resources"
    for path, rid in settings.resource_paths(st):
        if not os.path.isdir(path):
            continue
        par = units.get(os.path.dirname(path))
        if par is not None and par.kind == "project" and par.why.startswith("child of a"):
            u = par.path                        # the series, not only its Books/ (which then folds into it)
        else:
            u = path if path in units else None
        if u and units[u].kind not in ("study", "repo", "container", "log", "notes", "tooldir"):
            out.setdefault(u, f"corpus registry ({rid}): {short(path)}")
    return out


def last_commit(path):
    """Epoch of the newest commit, merge, cherry-pick or rebase in a repository's HEAD reflog (None if unreadable)."""
    log = os.path.join(path, ".git", "logs", "HEAD")
    try:
        with open(log, "rb") as fh:
            fh.seek(0, 2)
            fh.seek(max(0, fh.tell() - 65536))
            lines = fh.read().decode("utf-8", "replace").splitlines()
    except OSError:
        return None
    for ln in reversed(lines):
        if "\t" not in ln:
            continue
        head, msg = ln.split("\t", 1)
        if msg.split(":", 1)[0].strip().split(" ")[0] in ("commit", "merge", "cherry-pick", "rebase"):
            bits = head.rsplit(" ", 2)
            try:
                return float(bits[-2])
            except (IndexError, ValueError):
                return None
    return None


def _epoch(ts):
    try:
        return datetime.datetime.fromisoformat(str(ts).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def activity(units, stats, runs_by):
    """{unit: {docs_all, first_all, last_all, last_commit}}: the unit's own documents' dates (first, last) say when
    *this folder* was written; these say when anything beneath it was: every descendant unit's documents, the
    newest commit of each repository in the subtree, and the newest captured script run. `scribe map` shows
    last_all as "activity"."""
    depth = {}

    def d(p):
        if p not in depth:
            q = units[p].parent
            depth[p] = 0 if q is None else d(q) + 1
        return depth[p]
    acc = {}
    for p in sorted(units, key=lambda p: -d(p)):
        u = units[p]
        s = stats.get(p, [0, None, None])
        a = acc.setdefault(p, [0, None, None, None])
        a[0] += s[0]
        for i, fn in ((1, min), (2, max)):
            if s[i] is not None:
                a[i] = s[i] if a[i] is None else fn(a[i], s[i])
        if u.kind == "repo":
            a[3] = last_commit(p)
        lr = _epoch((runs_by.get(p) or {}).get("last_run")) if runs_by.get(p) else None
        for t in (a[3], lr):
            if t is not None:
                a[2] = t if a[2] is None else max(a[2], t)
        if u.parent:
            b = acc.setdefault(u.parent, [0, None, None, None])
            b[0] += a[0]
            for i, fn in ((1, min), (2, max)):
                if a[i] is not None:
                    b[i] = a[i] if b[i] is None else fn(b[i], a[i])
    return {p: {"docs_all": a[0], "first_all": iso(a[1]), "last_all": iso(a[2]), "last_commit": iso(a[3])}
            for p, a in acc.items()}


def _runs_by_unit(st, resolve):
    """{unit: {runs, sessions, first_run, last_run}} from captured runs (metadata only; never a reason to be a
    tool). A script since deleted still counts toward its folder's unit; one outside every unit is left out."""
    if not st.get("capture_runs", True):
        return {}
    try:
        events = R.read_store()
    except OSError:
        return {}
    acc = collections.defaultdict(lambda: {"runs": 0, "sessions": set(), "first_run": None, "last_run": None})
    for e in events:
        u = resolve(R.script_path(e))
        if u is None:
            continue
        a = acc[u]
        a["runs"] += 1
        a["sessions"].add(e.get("session"))
        ts = e.get("ts")
        if ts:
            a["first_run"] = ts if a["first_run"] is None else min(a["first_run"], ts)
            a["last_run"] = ts if a["last_run"] is None else max(a["last_run"], ts)
    return {u: {**a, "sessions": len(a["sessions"])} for u, a in acc.items()}


def broadcaster_flags(st, tedges, tops):
    """{unit: why} from the automatic rule (map.broadcaster) plus the config's two override lists."""
    b = st["broadcaster"]
    flags = {}
    if b["auto"]:
        for p, (o, i) in G.broadcasters(tedges, floor=b["floor"], ratio=b["ratio"], sd=b["sd"]).items():
            flags[p] = f"auto: links to {o} units, linked from {i}"
    force, never = settings.Globs(st["broadcasters"]), settings.Globs(st["not_broadcasters"])
    for p in tops:
        if force and force(p):
            flags[p] = "config: map.broadcasters"
    for p in list(flags):
        if never and never(p):
            del flags[p]
    return flags


class Graph:
    """The JGF file loaded into memory, with lookups by node and by edge end."""

    def __init__(self, doc):
        g = doc["graph"]
        self.meta = g["metadata"]
        self.nodes = {k: {"path": k, "label": v.get("label"), **v["metadata"]} for k, v in g["nodes"].items()}
        self.edges = g["edges"]
        self.out = collections.defaultdict(list)
        self.inn = collections.defaultdict(list)
        for e in self.edges:
            if e["relation"] != "isPartOf":
                self.out[(e["metadata"]["level"], e["source"])].append(e)
                self.inn[(e["metadata"]["level"], e["target"])].append(e)


STALE_DAYS, STALE_SHARE = 7, 0.10      # graph older than this, or this share of its projects changed: say rebuild


def freshness(g, conn=None, now=None):
    """How far the disk has moved since the graph was built, from the index (no file walk): {built, age_days,
    tops, changed (top units with documents changed since), new_dirs (folders with new documents that the graph
    has no unit for), gone (units whose folder or file is gone), stale (worth a rebuild)}."""
    built = g.meta.get("built")
    out = {"built": built, "age_days": None, "tops": sum(1 for p, n in g.nodes.items() if n["top"] == p),
           "changed": 0, "new_dirs": 0, "gone": 0, "stale": True}
    if not built:
        return out
    bt = datetime.datetime.fromisoformat(built).timestamp() + 1      # stored to the second
    out["age_days"] = ((now or time.time()) - bt) / 86400
    out["gone"] = sum(1 for p, n in g.nodes.items() if n["top"] == p and not os.path.exists(p))
    changed, new_dirs = set(), set()
    if conn is not None:
        for (p,) in conn.execute("select path from docs where mtime > ?", (bt,)):
            q = os.path.dirname(p)
            u = p if p in g.nodes else None
            while u is None and q and q != os.path.dirname(q):
                if q in g.nodes:
                    u = q
                else:
                    q = os.path.dirname(q)
            if u is None:
                continue
            n = g.nodes[u]
            if n["kind"] in SKIP_TOP and os.path.dirname(p) != u:      # a new folder under a container
                new_dirs.add(os.path.join(u, os.path.relpath(p, u).split(os.sep)[0]))
            else:
                changed.add(n["top"])
    out["changed"], out["new_dirs"] = len(changed), len(new_dirs)
    out["stale"] = bool(out["gone"] or out["new_dirs"] or out["age_days"] >= STALE_DAYS or
                        out["changed"] >= STALE_SHARE * max(1, out["tops"]))
    return out


def load(path=None):
    p = path or store_path()
    if not os.path.exists(p):
        raise SystemExit(f"map: no graph at {short(p)}; run `scribe map build` first")
    with open(p) as fh:
        return Graph(json.load(fh))
