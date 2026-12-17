"""Deterministic context packing: what a fresh session should read about a question, from the records, within a budget.

    scribe context "words of the question" [--budget 1500] [--kinds K ...] [--pin ID ...] [--depth 1]

1. **Seeds.** Pinned ids first. Then records ranked by BM25 over their headline and text fields (stemmed lightly).
2. **Expansion.** Graph neighbours of the seeds (records only, both directions), scored `parent × 0.5` per hop, to `--depth`.
3. **Packing.** Sorted by pins first, then score, then id. Each record is rendered in full while the total stays within the
   budget (tokens ≈ characters / 4); the rest are listed by one identity line. Pins are always in full.
4. **What a reader can trust.** Each full record carries its check label, certainty and trust line (how many values are
   rechecked against data), its cites as `path:lines`, and any open problem `scribe check` reports on it (⚑). A
   superseded, retracted or removed record is never a seed: it appears only when something kept points at it, marked.

No clock, no randomness, no model: the same records and the same question give the same bundle. Each record says why it
is in (`seed`, score; or `via ID -rel→`).

Config (optional):

    context:
      fields: {finding: [statement, certainty, scope, caveats], flag: [note]}   # what a full entry shows, per kind
      skip_if: {field: status, in: [superseded, retracted, removed]}           # never a seed

Ported from context-atlas's retrieve / expandCandidates / packContext (core/src/retrieval/), scoring the record text
(atlas scores headlines only) and carrying the trust signals.
"""
import math
import re
from dataclasses import dataclass, field

from . import conditions, graph as G, provenance as P, units as U

WORD_RE = re.compile(r"[a-z0-9]+(?:[-'][a-z0-9]+)*")
STOP = set("""the and of in on a an to for with vs is are was were it its as at by or be that this what which how do does
did we our from not no but so about than then there their they has have had can""".split())


def conf(cfg):
    return (cfg.data.get("context") or {}) if hasattr(cfg, "data") else {}


def _stem(w):
    for suf in ("ingly", "edly", "ing", "ed", "es", "s"):
        if len(w) > len(suf) + 2 and w.endswith(suf):
            return w[: -len(suf)]
    return w


def terms(text):
    return [_stem(w) for w in WORD_RE.findall(str(text).lower()) if w not in STOP and len(w) > 1]


def _flat(v):
    if v is None:
        return ""
    if isinstance(v, dict):
        return " ".join(f"{k} {_flat(x)}" for k, x in v.items())
    if isinstance(v, (list, tuple)):
        return " ".join(_flat(x) for x in v)
    return str(v)


def record_text(rec):
    return f"{rec.id} {rec.headline} {_flat(rec.fields)} {rec.body}"


@dataclass
class Item:
    id: str
    score: float
    why: str
    pinned: bool = False
    full: bool = False
    text: str = ""
    ident: str = ""
    tokens: int = 0
    notes: list = field(default_factory=list)


def _skip(cfg, rec):
    cond = conf(cfg).get("skip_if") or {"field": "status", "in": ["superseded", "retracted", "removed"]}
    try:
        return conditions.evaluate(cond, rec)
    except Exception:                                   # a profile without `status` fields
        return False


def rank(cfg, store, query, kinds=None):
    """[(score, id)] by BM25 over each record's text, best first; ties by id."""
    recs = [r for r in store.records if not r.error and not store.is_tombstone(r)
            and (not kinds or r.kind in kinds) and not _skip(cfg, r)]
    docs = {r.id: terms(record_text(r)) for r in recs}
    q = list(dict.fromkeys(terms(query)))
    if not q or not docs:
        return []
    n = len(docs)
    avg = sum(len(d) for d in docs.values()) / n
    df = {t: sum(1 for d in docs.values() if t in d) for t in q}
    out = []
    for rid, d in docs.items():
        if not d:
            continue
        s = 0.0
        for t in q:
            f = d.count(t)
            if not f:
                continue
            idf = math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5))
            s += idf * f * 2.2 / (f + 1.2 * (0.25 + 0.75 * len(d) / avg))
        if s > 0:
            out.append((round(s, 6), rid))
    out.sort(key=lambda x: (-x[0], x[1]))
    return out


def _render(cfg, store, rec, problems):
    kind = cfg.kinds.get(rec.kind)
    want = (conf(cfg).get("fields") or {}).get(rec.kind)
    lines = [f"### {rec.id} · {rec.headline}"]
    fields = want if want else [f for f in (kind.fields if kind else rec.fields)]
    for f in fields:
        v = rec.fields.get(f)
        if v in (None, "", [], {}):
            continue
        fs = kind.fields.get(f) if kind else None
        if fs is not None and fs.type == "claims":
            lines.append(f"- {f}:")
            lines += [f"  - {c.get('say')}" + (f" ({', '.join(c.get('refs') or [])})" if c.get("refs") else "")
                      for c in v if isinstance(c, dict)]
            continue
        if fs is not None and fs.labels:
            v = fs.label(v)
        if isinstance(v, dict):
            parts = [f"{k}: {'; '.join(map(str, x)) if isinstance(x, list) else x}" for k, x in v.items()
                     if x not in (None, "", [])]
            lines.append(f"- {f}: " + " · ".join(parts))
        elif isinstance(v, list):
            lines.append(f"- {f}:")
            lines += [f"  - {_flat(x)}" for x in v]
        else:
            lines.append(f"- {f}: {v}")
    if P.stated_values(cfg, rec):
        t = P.trust(cfg, store, rec)
        lines.append(f"- trust: {P.trust_label(t)}")
    cites = [f"`{c.get('path')}:{c.get('lines')}`" for c in rec.cites if isinstance(c, dict) and c.get("old") is not True]
    if cites:
        lines.append("- cites: " + ", ".join(cites))
    for v in problems:
        lines.append(f"- ⚑ {v.severity} {v.rule}: {v.message[:220]}")
    return "\n".join(lines)


def _ident(cfg, rec):
    bits = [rec.id, rec.headline[:90]]
    for f in [x for x in (U.grade_field(cfg), "status") if x]:
        if rec.fields.get(f):
            kind = cfg.kinds.get(rec.kind)
            fs = kind.fields.get(f) if kind else None
            bits.append(fs.label(rec.fields[f]) if fs else str(rec.fields[f]))
    return " · ".join(bits)


def pack(cfg, store, query, budget=1500, kinds=None, pins=(), depth=1, breadth=8, violations=None):
    ranked = rank(cfg, store, query, kinds)
    items = {}
    for p in pins:
        if p in store.by_id:
            items[p] = Item(p, 1e9, "pinned", pinned=True)
    for s, rid in ranked[:breadth]:
        if rid not in items:
            items[rid] = Item(rid, s, f"seed, score {s:.2f}")
    g = G.build(cfg, store)
    frontier = list(items.values())
    for hop in range(1, depth + 1):
        nxt = []
        for it in sorted(frontier, key=lambda x: (-x.score, x.id)):
            nbrs = [(e.dst, e) for e in g.out.get(it.id, [])] + [(e.src, e) for e in g.into.get(it.id, [])]
            for other, e in nbrs:
                rec = g.nodes.get(other)
                if rec is None or other in items or (kinds and rec.kind not in kinds):
                    continue
                base = it.score if not it.pinned else (ranked[0][0] if ranked else 1.0)
                sc = round(base * 0.5 ** hop, 6)
                why = f"via {e.src} -{e.rel}→ {e.dst}"
                if _skip(cfg, rec):
                    why += f" (marked {rec.fields.get('status')})"
                items[other] = Item(other, sc, why)
                nxt.append(items[other])
        frontier = nxt
    probs = {}
    for v in violations or []:
        if v.severity in ("error", "warn") and v.record:
            probs.setdefault(v.record, []).append(v)
    order = sorted(items.values(), key=lambda x: (not x.pinned, -x.score, x.id))
    used = 0
    for it in order:
        rec = store.by_id[it.id]
        it.text = _render(cfg, store, rec, probs.get(it.id, []))
        it.ident = _ident(cfg, rec)
        it.tokens = math.ceil(len(it.text) / 4)
        if it.pinned or used + it.tokens <= budget:
            it.full = True
            if not it.pinned:
                used += it.tokens
    return order, used


def bundle(cfg, store, query, order, used, budget):
    full = [x for x in order if x.full]
    rest = [x for x in order if not x.full]
    out = [f"# Context: {query}", "",
           f"From the scribe records, by `scribe context` (deterministic: same records + question → same bundle). "
           f"{len(full)} in full (~{used} of {budget} tokens), {len(rest)} listed. Every line comes from the record "
           f"named in its heading; `trust` says how many of its numbers were rechecked against data; ⚑ marks an open "
           f"problem `scribe check` reports. Open the cites before relying on a number.", ""]
    for it in full:
        out += [it.text, f"  _(in because: {it.why})_", ""]
    if rest:
        out += ["## Also relevant (not shown in full)", ""]
        out += [f"- {it.ident}  _({it.why})_" for it in rest]
    return "\n".join(out) + "\n"
