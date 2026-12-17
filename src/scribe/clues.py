"""Clues and cases: suspected errors, filed by anyone, investigated before anything changes.

A **clue** is something an agent (or the author) noticed that suggests a record, a summary sentence, a document or the
map is wrong: the exact words doubted, the source lines that raised the doubt, and the check that would settle it.
Clues never touch the records, the pages or the map. Each one joins a **case**: one per (target, class), so five agents
who notice the same bad sentence open one investigation that holds all their evidence, not five arguments.

    scribe clue F-017 --class overstated --quote "contractions lean AI" \\
        -e ~/work/x/REPORT.md:40-44#refutes --settle-by "REPORT:40 gives the CI; does it cross 0.5?"

Storage (`storage.review`, append-only, never edited):
- `clues.jsonl`: one row per clue, with its target, quoted evidence (stamped like a cite) and how it was found;
- `cases.jsonl`: one row per event on a case: open, join, reopen, re-raise, verdict, close. A case's state is derived
  from its events, as review verdicts are, so the log is the whole history.
- `storage.cache/cases.json`: open cases by record id and by path, for sieve's RECORDED block and hit tags.

Targets: a record id (`F-017`), one interpretive sentence (`CH-101#stands.3`, a unit key from units.py), a document
range (`PATH:A-B`), or a map unit (a folder the map knows, `unit:PATH`).

R0, the free rung (this module): the doubted words must be in the target and every evidence quote in its lines; a
clue joins the open case on its (target, class), and one that repeats a rejected case with no new evidence is closed
as a re-raise; a data pointer with a proposed value settles a number by code; notes record what code can see (numbers
in the doubted text missing from the evidence, open flags about the target, checks already firing). A case whose
doubted text has since changed is `overtaken`. Later rungs (cheap locate-only readers, the gate, a cross-family panel,
the author) log their verdicts here too; docs/ has the design.
"""
import datetime as dt
import json
import os
import re
from pathlib import Path

from . import blocks, cites

CLASSES = ("numeric", "cite", "stale", "superseded", "contradiction", "overstated", "understated", "omission",
           "misattribution", "structure", "gap", "other")
ROLES = ("refutes", "supports", "newer", "context")
OPS = ("set", "unset", "add-caveat", "lower-certainty", "supersede", "new-flag", "new-record", "revise",
       "map-override", "none")
CONFIDENCE = ("low", "medium", "high")
# a verdict either leaves the case open at a stage, or closes it with an outcome
STAGES = ("confirmed", "inconclusive", "contested", "parked")
OUTCOMES = ("fixed", "flagged", "unfounded", "overtaken", "invalid")
RUNGS = ("R0", "R1", "R2", "R3", "R4")
MARK = {"_": "sieve:generated (scribe clues and cases log; not a source document)"}
SENT_RE = re.compile(r"^([A-Z][A-Z0-9]{0,7}-\d+)(?:#|/)([A-Za-z_][\w.]*?)(?:[./](\d+))?$")
_STRIP = re.compile(r"[\s`*_\"'“”‘’]+")


class ClueError(ValueError):
    pass


def _norm(text):
    return _STRIP.sub(" ", str(text)).strip().lower()


def _review(cfg):
    d = Path(cfg.storage["review"])
    d.mkdir(parents=True, exist_ok=True)
    return d


def clues_path(cfg):
    return _review(cfg) / "clues.jsonl"


def cases_path(cfg):
    return _review(cfg) / "cases.jsonl"


def cache_path(cfg):
    return Path(cfg.storage.get("cache") or "~/.cache/scribe").expanduser() / "cases.json"


def _read(p):
    out = []
    if not p.exists():
        return out
    for ln in p.read_text(encoding="utf-8").splitlines():
        try:
            row = json.loads(ln)
        except ValueError:
            continue
        if isinstance(row, dict) and "_" not in row:
            out.append(row)
    return out


def _append(p, rows):
    if not rows:
        return
    new = not p.exists()
    with open(p, "a", encoding="utf-8") as fh:
        if new:
            fh.write(json.dumps(MARK) + "\n")
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False, default=str) + "\n")


def _now():
    return dt.datetime.now().isoformat(timespec="seconds")


# ---- targets ----

def _record_hay(rec):
    from .context import record_text
    return record_text(rec)


def _units_of(cfg, store, rec):
    from . import units as U
    return U.units(cfg, store, rec)


def _map_units():
    p = Path("~/.cache/scribe/map.json").expanduser()
    try:
        return (json.loads(p.read_text()).get("graph") or {}).get("nodes") or {}
    except (OSError, ValueError):
        return None


def resolve(cfg, store, ref, base=None):
    """The target a ref names: {kind, ref, text, sha, path, line[, lines]}. Raises ClueError when it names nothing."""
    ref = str(ref).strip()
    m = SENT_RE.match(ref)
    if m and m.group(1) in store.by_id and (m.group(3) or "#" in ref or "/" in ref):
        rec = store.by_id[m.group(1)]
        field, idx = m.group(2), int(m.group(3) or 1)
        us = [u for u in _units_of(cfg, store, rec) if u.field == field]
        if not us:
            raise ClueError(f"{rec.id} has no interpretive field '{field}' "
                            f"(its fields: {', '.join(sorted({u.field for u in _units_of(cfg, store, rec)})) or 'none'})")
        u = next((u for u in us if u.index == idx), None)
        if u is None:
            raise ClueError(f"{rec.id}.{field} has {len(us)} sentence(s); there is no {idx}")
        return {"kind": "sentence", "ref": f"{rec.id}#{field}.{idx}", "record": rec.id, "text": u.text, "sha": u.sha,
                "path": str(Path(rec.path).resolve()), "line": rec.line}
    if blocks.ID_RE.match(ref) or (blocks.REF_RE.match(ref) and ref in store.by_id):     # a record or registry entry
        rec = store.by_id.get(ref)
        if rec is None:
            raise ClueError(f"no record {ref}")
        hay = _record_hay(rec)
        return {"kind": "record", "ref": ref, "record": ref, "text": hay, "sha": cites.digest(hay),
                "path": str(Path(rec.path).resolve()), "line": rec.line}
    if ref.startswith("unit:") or (Path(ref).expanduser().is_dir() and ":" not in ref):
        p = str(Path(ref[5:] if ref.startswith("unit:") else ref).expanduser().resolve())
        nodes = _map_units()
        if nodes is not None and p not in nodes:
            raise ClueError(f"the map has no unit {cites.tilde(p)} (`scribe map units` lists them)")
        meta = ((nodes or {}).get(p) or {}).get("metadata") or {}
        text = json.dumps({k: meta.get(k) for k in ("kind", "role", "role_why", "parent", "first", "last")},
                          ensure_ascii=False, default=str)
        return {"kind": "unit", "ref": "unit:" + cites.tilde(p), "text": text, "sha": cites.digest(text), "path": p,
                "line": 0}
    try:
        path, a, b = cites.parse_spec(ref)
    except ValueError:
        raise ClueError(f"'{ref}' is not a record id, ID#field.N, PATH:A-B or unit:PATH")
    full = cites.resolve(path, base)
    try:
        st = cites.stamp(full, a, b)
    except ValueError as e:
        raise ClueError(str(e))
    text = "\n".join(cites.read_lines(full)[a - 1:b])
    return {"kind": "doc", "ref": f"{cites.tilde(full)}:{st['lines']}", "text": text, "sha": st["sha"],
            "path": str(full.resolve()), "line": a, "lines": st["lines"], "head": st["head"]}


def _evidence(spec, base=None):
    """One evidence item from 'PATH:A-B[#role]' or a mapping {path, lines, quote?, role?}: stamped, quote checked."""
    if isinstance(spec, str):
        ref, _, role = spec.partition("#")
        given = None
    elif isinstance(spec, dict) and spec.get("path"):
        ref = f"{spec['path']}:{spec.get('lines', '')}"
        role, given = spec.get("role") or "", spec.get("quote")
    else:
        raise ClueError(f"evidence {spec!r}: give PATH:A-B[#role] or {{path, lines, quote, role}}")
    role = role or "context"
    if role not in ROLES:
        raise ClueError(f"evidence role '{role}': one of {', '.join(ROLES)}")
    try:
        path, a, b = cites.parse_spec(ref)
        full = cites.resolve(path, base)
        st = cites.stamp(full, a, b)
    except ValueError as e:
        raise ClueError(f"evidence {ref}: {e}")
    text = "\n".join(cites.read_lines(full)[a - 1:b])
    if given and _norm(given) not in _norm(text):
        raise ClueError(f"evidence {ref}: the quote given is not in those lines: {str(given)[:80]!r}")
    return {"path": cites.tilde(full), "lines": st["lines"], "sha": st["sha"], "role": role,
            "quote": (str(given) if given else cites.normalise(text))[:1500],
            "mtime": dt.datetime.fromtimestamp(os.path.getmtime(full)).isoformat(timespec="seconds")}


def _proposed(spec):
    """'OP' or 'OP:FIELD=VALUE' or a mapping → {op, field?, value?}."""
    if spec in (None, ""):
        return None
    if isinstance(spec, dict):
        p = dict(spec)
    else:
        op, _, rest = str(spec).partition(":")
        p = {"op": op}
        if rest:
            f, eq, v = rest.partition("=")
            p["field"] = f
            if eq:
                p["value"] = v
    if p.get("op") not in OPS:
        raise ClueError(f"proposed op '{p.get('op')}': one of {', '.join(OPS)}")
    if p["op"] == "revise" and p.get("value"):
        raise ClueError("a `revise` proposal carries no wording: say what is wrong (the class) and where (the "
                        "evidence); a writer rewrites from the sources, never from a reviewer's words")
    return p


# ---- cases ----

def load(cfg):
    """(clues by id, cases by id). A case: {id, key, target, class, clues, status, stage, outcome, events, ...}."""
    cl = {r["id"]: r for r in _read(clues_path(cfg)) if r.get("id")}
    cs = {}
    for ev in _read(cases_path(cfg)):
        cid = ev.get("case")
        if not cid:
            continue
        c = cs.get(cid)
        if ev.get("event") == "open" or c is None:
            c = cs[cid] = {"id": cid, "key": ev.get("key"), "target": ev.get("target") or {}, "class": ev.get("class"),
                           "opened": ev.get("ts"), "prior": ev.get("prior"), "clues": [], "events": [],
                           "status": "open", "stage": "new", "outcome": None}
        c["events"].append(ev)
        c["updated"] = ev.get("ts")
        e = ev.get("event")
        if ev.get("clue") and ev["clue"] not in c["clues"] and e in ("open", "join", "reopen", "reraise"):
            c["clues"].append(ev["clue"])
        if e == "reopen":
            c["status"], c["stage"], c["outcome"] = "open", "reopened", None
        elif e == "verdict":
            out = ev.get("outcome")
            if out in OUTCOMES:
                c["status"], c["outcome"] = "closed", out
            elif out in STAGES:
                c["status"], c["stage"] = "open", out
    return cl, cs


def _next(rows, prefix):
    nums = [int(r["id" if prefix == "clue" else "case"].split("-")[1]) for r in rows
            if str(r.get("id" if prefix == "clue" else "case", "")).startswith(prefix + "-")]
    return f"{prefix}-{(max(nums) + 1) if nums else 1}"


def key_of(target, cls):
    return f"{target['ref']}|{cls}"


def _evidence_keys(ev):
    return {f"{e['path']}:{e['lines']}" for e in ev or []}


# ---- R0 ----

def _numbers(text):
    from .rules import _tokens
    return [w for w, _ in _tokens(str(text))]


def _already_open(cfg, store, rid):
    """Records that already carry this target as an open question (config `clues.already_open`: kinds, the ref field
    naming the target, and a condition such as status = open)."""
    from . import conditions
    spec = ((cfg.data.get("clues") or {}).get("already_open") or {}) if hasattr(cfg, "data") else {}
    kinds, fld, where = set(spec.get("kinds") or []), spec.get("field"), spec.get("where")
    if not kinds or not fld:
        return []
    out = []
    for r in store.records:
        if r.kind in kinds and not r.error and rid in (r.fields.get(fld) or []) \
                and (not where or conditions.evaluate(where, r)):
            out.append(r.id)
    return out


def _export_checks(cfg, rid):
    from . import graph as G
    try:
        j = json.loads(G.export_path(cfg).read_text())
    except (OSError, ValueError):
        return None
    for n in ((j.get("graph") or {}).get("nodes") or {}).values():
        m = n.get("metadata") or {}
        if m.get("record") == rid:
            return m.get("checks")
    return None


def r0_notes(cfg, store, clue):
    """What code can see about a clue, without judging it: [(note, verdict or None)]. A verdict here is only ever
    one code proves: a data pointer agreeing with the proposed value and not the doubted one (confirmed), or with the
    doubted one (unfounded)."""
    from . import provenance as P
    out = []
    t = clue["target"]
    rid = t.get("record")
    nums_q = _numbers(t.get("quote", ""))
    if nums_q and clue.get("evidence"):
        ev = " ".join(e.get("quote", "") for e in clue["evidence"])
        nums_e = set(_numbers(ev))
        missing = [n for n in nums_q if n not in nums_e]
        if missing:
            out.append((f"numbers in the doubted words not found in the evidence lines: {', '.join(missing)}", None))
        else:
            out.append(("every number in the doubted words also appears in the evidence lines", None))
    if rid:
        fl = _already_open(cfg, store, rid)
        if fl:
            out.append((f"already open about {rid}: {', '.join(fl)}", None))
        ch = _export_checks(cfg, rid)
        if ch:
            out.append((f"`scribe check` already fires on {rid}: {', '.join(ch)}", None))
        rec = store.by_id.get(rid)
        reads = sorted(str(c.get("read")) for c in (rec.cites if rec else []) if isinstance(c, dict) and c.get("read"))
        newer = [e for e in clue.get("evidence") or [] if e.get("role") in ("newer", "refutes") and reads
                 and e.get("mtime", "")[:10] > reads[-1]]
        if newer:
            out.append((f"evidence changed after {rid}'s newest cite was read ({reads[-1]}): "
                        + ", ".join(f"{e['path']}:{e['lines']}" for e in newer), None))
    ptr, prop = clue.get("data"), clue.get("proposed") or {}
    if ptr:
        found, why = P.read_pointer(ptr, None)
        if found is None:
            out.append((f"data pointer unreadable: {why}", None))
        else:
            shown = f"{found:.6g}" if isinstance(found, float) else repr(found)
            said = prop.get("value")
            doubted = nums_q[0] if nums_q else None
            ok_prop = said is not None and P.matches(said, found, ptr.get("scale", 1))
            ok_doubt = doubted is not None and P.matches(doubted, found, ptr.get("scale", 1))
            if ok_prop and not ok_doubt:
                out.append((f"data says {shown}: matches the proposed {said}, not the doubted {doubted}", "confirmed"))
            elif ok_doubt and not ok_prop:
                out.append((f"data says {shown}: matches the doubted {doubted}"
                            + (f", not the proposed {said}" if said is not None else ""), "unfounded"))
            else:
                out.append((f"data says {shown} (doubted {doubted}, proposed {said}): code can't settle it", None))
    return out


def still_there(cfg, store, case, clues):
    """Is the doubted text still in the target? (False → overtaken.)"""
    t = case.get("target") or {}
    quotes = [clues[c]["target"].get("quote") for c in case.get("clues") or [] if c in clues]
    try:
        now = resolve(cfg, store, t["ref"]) if t.get("kind") != "sentence" else None
    except ClueError:
        return False
    if t.get("kind") == "sentence":
        rec = store.by_id.get(t.get("record"))
        if rec is None:
            return False
        return any(u.sha == t.get("sha") for u in _units_of(cfg, store, rec))
    if t.get("kind") == "doc":
        return now["sha"] == t.get("sha") or any(q and _norm(q) in _norm(now["text"]) for q in quotes)
    if t.get("kind") == "unit":
        return True
    return any(q and _norm(q) in _norm(now["text"]) for q in quotes)


# ---- intake ----

def file_clue(cfg, store, spec, by, today=None, dry=False):
    """Validate, run R0 and log one clue. Returns (clue, case id, event, notes). Raises ClueError on a bad clue:
    nothing is logged, so the filer fixes it at once."""
    spec = dict(spec or {})
    cls = spec.get("class")
    if cls not in CLASSES:
        raise ClueError(f"--class: one of {', '.join(CLASSES)}")
    if not spec.get("target"):
        raise ClueError("a clue needs a target: a record id, ID#field.N, PATH:A-B or unit:PATH")
    t = resolve(cfg, store, spec["target"])
    quote = spec.get("quote")
    if t["kind"] == "record" and not quote:
        raise ClueError(f"--quote: the exact words in {t['ref']} you doubt (a record holds many claims)")
    if quote and _norm(quote) not in _norm(t["text"]):
        raise ClueError(f"--quote is not in {t['ref']} (whitespace, case and quote marks are ignored): {quote[:80]!r}")
    quote = quote or cites.normalise(t["text"])[:600]
    ev = [_evidence(e) for e in spec.get("evidence") or []]
    settle = str(spec.get("settle_by") or "").strip()
    data = spec.get("data")
    if isinstance(data, str):
        path, _, k = data.partition("#")
        if not k:
            raise ClueError("--data: PATH#KEY (a dotted JSON key)")
        data = {"path": path, "key": k}
    if not ev and not settle and not data:
        raise ClueError("give the evidence (-e PATH:A-B[#role]) or how to settle it (--settle-by, --data): "
                        "a clue keeps the work that raised it")
    conf = spec.get("confidence")
    if conf and conf not in CONFIDENCE:
        raise ClueError(f"--confidence: one of {', '.join(CONFIDENCE)}")
    clues, cases = load(cfg)
    clue = {"id": _next(list(clues.values()), "clue"), "ts": _now(), "by": by,
            "session": spec.get("session") or os.environ.get("CLAUDE_CODE_SESSION_ID"),
            "doing": spec.get("doing"), "class": cls,
            "target": {k: t[k] for k in ("kind", "ref", "sha", "path", "line") if k in t}
                      | {"quote": quote} | ({"record": t["record"]} if t.get("record") else {}),
            "evidence": ev, "how_found": spec.get("how_found"), "proposed": _proposed(spec.get("proposed")),
            "data": data, "settle_by": settle or None, "confidence": conf, "harvested": bool(spec.get("harvested"))}
    notes = r0_notes(cfg, store, clue)
    key = key_of(t, cls)
    same = sorted((c for c in cases.values() if c.get("key") == key), key=lambda c: c.get("opened") or "")
    live = next((c for c in same if c["status"] == "open"), None)
    rejected = [c for c in same if c["status"] == "closed" and c.get("outcome") in ("unfounded", "invalid")]
    events = []
    if live:
        cid, event = live["id"], "join"
    elif rejected:
        old = rejected[-1]
        seen = set().union(*(_evidence_keys(clues[x].get("evidence")) for x in old["clues"] if x in clues))
        fresh = _evidence_keys(ev) - seen
        if fresh or (data and not any(clues.get(x, {}).get("data") for x in old["clues"])):
            cid, event = old["id"], "reopen"
        else:
            cid, event = old["id"], "reraise"
    else:
        cid = _next([{"case": c} for c in cases], "case")
        event = "open"
        prior = same[-1]["id"] if same else None
    clue["case"] = cid
    row = {"ts": clue["ts"], "case": cid, "event": event, "clue": clue["id"], "by": by}
    if event == "open":
        row.update({"key": key, "class": cls, "target": clue["target"], "prior": prior})
    events.append(row)
    for note, verdict in notes:
        if verdict:
            events.append({"ts": clue["ts"], "case": cid, "event": "verdict", "rung": "R0", "outcome": verdict,
                           "by": "code", "why": note, "clue": clue["id"]})
    if event == "reraise":
        events.append({"ts": clue["ts"], "case": cid, "event": "remark", "rung": "R0", "by": "code", "clue": clue["id"],
                       "why": f"re-raise of a case closed as {rejected[-1]['outcome']}, with no new evidence: not reopened"})
    if notes:
        events.append({"ts": clue["ts"], "case": cid, "event": "remark", "rung": "R0", "by": "code", "clue": clue["id"],
                       "remarks": [n for n, _ in notes]})
    if not dry:
        _append(clues_path(cfg), [clue])
        _append(cases_path(cfg), events)
        write_cache(cfg, store)
    return clue, cid, event, notes


def verdict(cfg, store, cid, outcome, by, why, rung=None, change=None, carried_by=None):
    """Log a verdict on a case: a stage (confirmed, inconclusive, contested, parked) or a closing outcome."""
    _, cases = load(cfg)
    if cid not in cases:
        raise ClueError(f"no case {cid}")
    if outcome not in STAGES + OUTCOMES:
        raise ClueError(f"--as: one of {', '.join(STAGES + OUTCOMES)}")
    if not str(why or "").strip():
        raise ClueError("--why: say what settled it (a verdict without a reason can't be audited)")
    if outcome == "fixed" and not change:
        raise ClueError("`fixed` needs --change: the `scribe put` change (or record id) that fixed it")
    if outcome == "flagged" and not carried_by:
        raise ClueError("`flagged` needs --flag: the record that now carries it as an open question")
    if rung and rung not in RUNGS:
        raise ClueError(f"--rung: one of {', '.join(RUNGS)}")
    row = {"ts": _now(), "case": cid, "event": "verdict", "outcome": outcome, "by": by, "why": why,
           "rung": rung or ("R4" if by == "author" else "R3")}
    if change:
        row["change"] = change
    if carried_by:
        row["carried_by"] = carried_by
    _append(cases_path(cfg), [row])
    write_cache(cfg, store)
    return row


def sweep(cfg, store):
    """R0 on open cases: those whose doubted text has changed since are closed as overtaken. Returns their ids."""
    clues, cases = load(cfg)
    rows = []
    for c in cases.values():
        if c["status"] != "open":
            continue
        if not still_there(cfg, store, c, clues):
            rows.append({"ts": _now(), "case": c["id"], "event": "verdict", "rung": "R0", "outcome": "overtaken",
                         "by": "code", "why": "the doubted text changed since the clue was filed: file a new clue "
                                              "if the new text is wrong too"})
    _append(cases_path(cfg), rows)
    write_cache(cfg, store)
    return [r["case"] for r in rows]


def write_cache(cfg, store=None):
    """storage.cache/cases.json: open cases by record id and by absolute path (sieve reads it beside graph.json)."""
    _, cases = load(cfg)
    by_rec, by_path = {}, {}
    for c in cases.values():
        if c["status"] != "open":
            continue
        t = c.get("target") or {}
        item = [c["id"], c.get("class"), c.get("stage"), len(c.get("clues") or [])]
        if t.get("record"):
            by_rec.setdefault(t["record"], []).append(item)
        elif t.get("path"):
            by_path.setdefault(t["path"], []).append(item)
    p = cache_path(cfg)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(dict(MARK, written=_now(), records=by_rec, paths=by_path), indent=1))
    tmp.replace(p)
    return p


def open_cases(cfg):
    _, cases = load(cfg)
    return [c for c in cases.values() if c["status"] == "open"]


def blast(store, cfg, case):
    """How far an error in the target would spread: records resting on it or pointing at it."""
    from . import graph as G
    rid = (case.get("target") or {}).get("record")
    if not rid:
        return 0
    g = G.build(cfg, store)
    return len({e.src for e in g.into.get(rid, [])})
