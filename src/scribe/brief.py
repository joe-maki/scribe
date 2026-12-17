"""scribe brief TOPIC: what the records say on a topic, how sure, what is open, and what they don't cover yet.

The deep call after sieve's RECORDED block, or the first call on a question about what was found or decided. One
screen, in this order:

1. **Pages**: records of a sequence view's kinds (in the research profile, chains) that match the topic or gather the
   matching records. Each shows its view's `lead` fields (the summary sentences, with the status of each record a
   sentence names) and its `sections` that gather open items (`where` + `gather`), exactly as the page does.
2. **Records**: the best matches, each with its live status (checks clean, or the rules that fire) and its first cite.
3. **Projects**: the units (the map's, or the cited folders when no map is built) the records' cites fall in.
4. **Not recorded yet**: write-ups (`watch.names`) in those projects that no record cites, or that changed after the
   newest cite of them was read, plus queued write-ups there. This is where the records stop and sieve takes over.

Everything is read from config: which views are pages, which fields lead, which sections are open items.
"""
import collections
import datetime as dt
import fnmatch
import os
from pathlib import Path

from . import context as CX, linked as L, render as RN, watch as W


def _pages(cfg, store, ranked, top):
    """[(view id, spec, record)] page records for the topic: ranked ones first, then those gathering the top records."""
    views = [(vid, spec) for vid, spec in (cfg.data.get("views") or {}).items()
             if isinstance(spec, dict) and spec.get("type") == "sequence"]
    out, seen = [], set()
    score = {rid: s for s, rid in ranked}
    cands = []
    for vid, spec in views:
        kinds = set(spec.get("kinds") or [])
        sf = spec.get("steps")
        for r in store.records:
            if r.kind not in kinds or r.error or store.is_tombstone(r):
                continue
            clo = RN._closure(cfg, store, r, sf) if sf else {r.id}
            hit = len(clo & set(top))
            s = score.get(r.id, 0.0)
            if hit or s:
                cands.append((-(hit + (1 if s else 0)), -s, r.id, vid, spec, r))
    for w, _, _, vid, spec, r in sorted(cands, key=lambda x: x[:3]):
        if r.id not in seen:
            seen.add(r.id)
            out.append((vid, spec, r, -w))
    return out


def _page_lines(cfg, store, j, vid, spec, r):
    kind = cfg.kinds.get(r.kind)
    page = Path(cfg.storage["pages"]) / (spec.get("dir") or vid) / f"{r.id}.md"
    out = [f"## {j.ident(r.id, 100)}", f"   page: {L._short(str(page.expanduser().resolve()))}"]
    for lf, heading in (spec.get("lead") or {}).items():
        v = r.fields.get(lf)
        if v in (None, "", [], {}):
            continue
        fs = kind.fields.get(lf) if kind else None
        out.append(f"   {heading}:")
        if fs is not None and fs.type == "claims":
            for c in v:
                if not isinstance(c, dict):
                    continue
                refs = c.get("refs") or []
                flags = [x for x in refs if j.problems.get(x)]
                out.append(f"   - {L._cut(c.get('say') or '', 230)}" + (f"  ({', '.join(refs)})" if refs else "")
                           + (f"  ⚑ problems: {', '.join(flags)}" if flags else ""))
        else:
            out.append(f"   {L._cut(v, 400)}")
    sf = spec.get("steps")
    clo = RN._closure(cfg, store, r, sf) if sf else {r.id}
    for name, sec in (spec.get("sections") or {}).items():
        sec = RN._section_spec(sec)
        if not sec.get("gather"):
            continue
        ids = list(dict.fromkeys(RN._gather(cfg, store, clo, sec) +
                                 [x for x in (kind.fields[name].refs_in(r.fields.get(name)) if kind and name in kind.fields else [])
                                  if store.by_id.get(x) is not None and (not sec.get("where") or
                                  RN.conditions.evaluate(sec["where"], store.by_id[x]))]))
        if ids:
            out.append(f"   {sec.get('title') or name} ({len(ids)}):")
            out += [f"   - {j.ident(x, 80)}" for x in ids[:10]]
            if len(ids) > 10:
                out.append(f"   - … {len(ids) - 10} more on the page")
    return out


def _reads(store):
    """{abs path: newest `read` date of any cite of it} (cites with no read date count as never read)."""
    out = {}
    for rec in store.records:
        for c in rec.cites:
            if isinstance(c, dict) and c.get("path") and c.get("old") is not True:
                p = L._abs(rec, c["path"])
                r = str(c.get("read") or "")
                if r > out.get(p, ""):
                    out[p] = r
    return out


def _unrecorded(cfg, store, j, folders, limit=10):
    """Write-ups in these folders that no record cites, or that changed after their newest cite was read."""
    names = W.conf(cfg).get("names") or ["*.md"]
    own = [str(Path(v).resolve()) for k, v in cfg.storage.items() if k != "cache" and v]
    reads = _reads(store)
    rows = []
    for f in folders:
        if not os.path.isdir(f):
            continue
        for dirpath, dirnames, filenames in os.walk(f):
            dirnames[:] = [d for d in dirnames if d not in W.SKIP_DIRS and not d.startswith(".")
                           and os.path.join(dirpath, d) not in own]
            for fn in filenames:
                if not any(fnmatch.fnmatch(fn, g) for g in names):
                    continue
                p = str(Path(dirpath, fn).resolve())
                try:
                    m = os.path.getmtime(p)
                except OSError:
                    continue
                day = dt.date.fromtimestamp(m).isoformat()
                if p not in j.by_path:
                    rows.append((m, p, f"no record cites it (changed {day})"))
                elif reads.get(p) and day > reads[p]:
                    rows.append((m, p, f"changed {day}, after its newest cite was read ({reads[p]})"))
    q = {p: e for p, e in W.queued(cfg).items() if not e.get("done")}
    for p, e in q.items():
        if any(p == f or p.startswith(f.rstrip(os.sep) + os.sep) for f in folders) and p not in {r[1] for r in rows}:
            rows.append((0, p, f"queued {e.get('queued')} ({e.get('why')})"))
    rows.sort(key=lambda r: -r[0])
    return rows[:limit], len(rows)


def brief(cfg, store, query, j, n=8, pages=2):
    ranked = CX.rank(cfg, store, query)
    if not ranked:
        return [f"no records match {query!r}: the topic is unrecorded. Search the documents: sieve find \"{query}\" …"]
    top = [rid for _, rid in ranked[:n]]
    out = [f"scribe brief · {query!r} · {len(ranked)} matching record(s) · status as of now"]
    ps = _pages(cfg, store, ranked, top)
    full = [p for p in ps[:pages] if p[3] * 2 >= ps[0][3]]          # a further page only on a close match
    for vid, spec, r, _ in full:
        out += [""] + _page_lines(cfg, store, j, vid, spec, r)
    rest = [p for p in ps if p not in full][:4]
    if rest:
        out += ["", "Other pages touching this topic: " + " · ".join(f"{r.id} ({w} matching)" for _, _, r, w in rest)
                + " (scribe brief with their words for the full page)"]
    shown = {r.id for _, _, r, _ in full}
    out += ["", "## Records (best match first)"]
    for rid in [x for x in top if x not in shown]:
        cs = j.cites.get(rid) or []
        first = f"{L._short(cs[0][0])}" + (f":{cs[0][1]}" if cs[0][1] and cs[0][1] != "data" else "") if cs else "no cite"
        out.append(f"- {j.ident(rid, 90)}")
        out.append(f"    {first}")
    folders = collections.Counter()
    for rid in top + [r.id for _, _, r, _ in full]:
        for p, _ in j.cites.get(rid) or []:
            u = j.unit(p) or str(Path(p).parent)
            if j.own(p):
                continue
            folders[u] += 1
    if folders:
        out += ["", "## Projects the records cite (cites from the records above)"]
        out += [f"- {L._short(u)}{L._tag(j, u)} · {k} cite(s) · {len(j.records_under(u))} record(s) in all"
                for u, k in folders.most_common(6)]
        rows, total = _unrecorded(cfg, store, j, [u for u, _ in folders.most_common(6)])
        if rows:
            out += ["", f"## Not recorded yet ({total}; newest first): read these with sieve, then record what holds"]
            out += [f"- {L._short(p)} · {why}" for _, p, why in rows]
        else:
            out += ["", "## Not recorded yet: nothing; every write-up in these projects is cited and read since it changed"]
    out += ["", "Next: scribe related ID (one record's links) · sieve find for anything below record grain "
                "(a table row, a procedure), outside these projects, or under \"Not recorded yet\" · "
                "verify a cite by opening path:lines"]
    out += ["Something here wrong, stale or overstated against its source? File it, don't fix it: "
            "scribe clue ID --class C --quote \"…\" -e PATH:A-B#refutes (a ⚠ case means one is already open)"]
    return out
