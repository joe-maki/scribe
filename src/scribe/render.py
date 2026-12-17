"""Views: pages generated from records, declared in config.

    views:
      open-items:
        type: table                  # one page listing records
        page: open.md
        title: Open items
        kinds: [question]
        where: {field: status, eq: open}
        group_by: owner              # optional: a section per value
        sort: -date                  # optional: a field, '-' for descending
        columns: [id, headline, owner, cite]
      threads:
        type: sequence               # one page per record, walking its `steps` field
        dir: threads                 # pages go to storage.pages/threads/<id>.md
        kinds: [thread]
        steps: steps
        show: [status, cite]         # fields shown for each step's record

Columns and `show` take field names plus `id`, `headline`, `kind`, `cite` (the first cite as path:lines),
`where` (the record's own file:line), `drift` (a mark when a cited passage changed since it was stamped) and `trust`
(how many stated values were rechecked against data, and what blind double reads agreed on). Every page opens with the config's `page_mark` front matter and says
it is generated, so nobody edits it by hand. Every record page ends with the records that point at it.
"""
import datetime as dt
import os
import re
from pathlib import Path

from . import cites, conditions, review, units as U


def _fmt(v):
    if v is None:
        return ""
    if isinstance(v, (list, tuple)):
        return ", ".join(_fmt(x) for x in v)
    if isinstance(v, dict):
        return "; ".join(f"{k} {_fmt(x)}" for k, x in v.items())
    return " ".join(str(v).split())


def _cite_str(c):
    if not isinstance(c, dict):
        return ""
    return f"`{c.get('path', '')}:{c.get('lines', '')}`"


_DRIFT_CACHE = {}


def cite_states(rec):
    """The state of each of the record's cites, read from the record file's folder as `check` reads them."""
    base = Path(rec.path).parent if rec.path else None
    out = []
    for c in rec.cites:
        key = (str(base), repr(sorted(c.items())) if isinstance(c, dict) else repr(c))
        if key not in _DRIFT_CACHE:
            _DRIFT_CACHE[key] = cites.verify(c, base).state
        out.append(_DRIFT_CACHE[key])
    return out


def _trust(rec):
    """How far the record's stated values are from the data, and what blind double reads found (provenance.py)."""
    if _CFG is None:
        return ""
    from . import extract as X, provenance as P
    reads = X.agreement(_CFG, rec)
    return P.trust_label(P.trust(_CFG, None, rec, reads=reads if reads[0] else None))


def drift(rec):
    bad = [s for s in cite_states(rec) if s != "clean"]
    return f"⚑ {len(bad)} cite(s) {'/'.join(sorted(set(bad)))}" if bad else ""


_CFG = None      # the config being rendered: lets a column print an enum's label


def column(rec, name):
    if name == "trust":
        return _trust(rec)
    if _CFG is not None and name not in ("id", "headline", "kind", "cite", "where", "drift"):
        kind = _CFG.kinds.get(rec.kind)
        fs = kind.fields.get(name) if kind else None
        if fs is not None and fs.labels:
            return _fmt(fs.label(rec.fields.get(name)))
    if name == "drift":
        return drift(rec)
    if name == "id":
        return rec.id
    if name == "headline":
        return rec.headline
    if name == "kind":
        return rec.kind
    if name == "cite":
        if not rec.cites:
            return ""
        more = f" (+{len(rec.cites) - 1})" if len(rec.cites) > 1 else ""
        return _cite_str(rec.cites[0]) + more
    if name == "where":
        return f"`{cites.tilde(rec.path)}:{rec.line}`"
    return _fmt(rec.fields.get(name))


def _cell(s):
    return str(s).replace("|", "\\|").replace("\n", " ")


def _front(cfg, vid, today):
    mark = "\n".join(f"{k}: {v}" for k, v in (cfg.page_mark or {}).items())
    return f"---\n{mark}\nview: {vid}\ngenerated: {today}\n---"


def _select(cfg, store, spec):
    kinds = set(spec.get("kinds") or cfg.kinds)
    where = spec.get("where")
    if where:
        conditions.check(where)
    recs = [r for r in store.records if r.kind in kinds and not r.error and not store.is_tombstone(r)
            and (not where or conditions.evaluate(where, r))]
    key = spec.get("sort") or "id"
    desc = key.startswith("-")
    key = key.lstrip("-")
    recs.sort(key=lambda r: (str(column(r, key)), r.id), reverse=desc)
    return recs


def backlinks(cfg, store):
    out = {}
    for r in store.records:
        kind = cfg.kinds.get(r.kind)
        if not kind:
            continue
        for name, fs in kind.fields.items():
            for ref in fs.refs_in(r.fields.get(name)):
                out.setdefault(ref, []).append((r, name))
    return out


def table(cfg, store, vid, spec, today):
    cols = spec.get("columns") or ["id", "headline", "kind"]
    recs = _select(cfg, store, spec)
    out = [_front(cfg, vid, today), f"# {spec.get('title') or vid}", "",
           f"{len(recs)} records. Generated by `scribe render {vid}` from the records; edit those, not this page.",
           ""]
    groups = {}
    g = spec.get("group_by")
    for r in recs:
        groups.setdefault(column(r, g) if g else "", []).append(r)
    for name in sorted(groups):
        if g:
            out += [f"## {name or '(none)'}", ""]
        out += ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
        out += ["| " + " | ".join(_cell(column(r, c)) for c in cols) + " |" for r in groups[name]]
        out.append("")
    return {Path(cfg.storage["pages"]) / (spec.get("page") or f"{vid}.md"): "\n".join(out) + "\n"}


def _refs(value):
    if isinstance(value, str):
        return [value]
    return [v for v in value if isinstance(v, str)] if isinstance(value, list) else []


def _link(rec, page_dir):
    """The record id as a link to its heading line in the records file (or plain, without a page folder)."""
    if page_dir is None or not rec.path:
        return f"**{rec.id}**"
    rel = os.path.relpath(os.path.expanduser(rec.path), page_dir)
    return f"[**{rec.id}**]({rel}#L{rec.line})"


def _labelled(rec, name):
    """True when the field prints a label that already says what it is ("low certainty")."""
    kind = _CFG.kinds.get(rec.kind) if _CFG is not None else None
    fs = kind.fields.get(name) if kind else None
    return bool(fs is not None and fs.labels)


def _ref_line(store, rid, cols, indent="", page_dir=None, note=""):
    t = store.by_id.get(rid)
    if not t:
        return [f"{indent}- {rid} (missing)"]
    vals = [(column(t, c) if _labelled(t, c) else f"{c}: {column(t, c)}") for c in cols if column(t, c)]
    return [f"{indent}- {_link(t, page_dir)} · {t.headline}{note}" + (f"  \n{indent}  " + " · ".join(vals) if vals else "")]


def _section_spec(v):
    return {"columns": v} if isinstance(v, list) else dict(v or {})


def _closure(cfg, store, r, field):
    """The page record, its steps and every record those steps refer to (one level): what a section gathers into."""
    ids = {r.id}
    for s in r.fields.get(field) or []:
        rid = s.get("ref") if isinstance(s, dict) else None
        t = store.by_id.get(rid)
        if not t:
            continue
        ids.add(t.id)
        kind = cfg.kinds.get(t.kind)
        for name, fs in (kind.fields.items() if kind else []):
            ids.update(fs.refs_in(t.fields.get(name)))
    return ids


def _gather(cfg, store, closure, spec):
    """Records of the gather kinds that meet `where` and point (any ref field) into the closure."""
    g = spec.get("gather") or {}
    kinds = set(g.get("kinds") or [])
    where = spec.get("where")
    out = []
    for t in store.records:
        if t.kind not in kinds or t.error or store.is_tombstone(t):
            continue
        if where and not conditions.evaluate(where, t):
            continue
        kind = cfg.kinds.get(t.kind)
        refs = set()
        for name, fs in (kind.fields.items() if kind else []):
            refs.update(fs.refs_in(t.fields.get(name)))
        if refs & closure:
            out.append(t.id)
    return out


def _terms(store, spec, text):
    """Concept-like records whose name appears in the page text: (record, the names found)."""
    kinds = set(spec.get("kinds") or [])
    fields = spec.get("names") or []
    out = []
    for t in store.records:
        if t.kind not in kinds or t.error or store.is_tombstone(t):
            continue
        names = []
        for f in fields:
            v = t.fields.get(f)
            names += [str(x) for x in (v if isinstance(v, list) else [v]) if x not in (None, "")]
        hit = [n for n in names if re.search(r"(?<![\w-])" + re.escape(n) + r"(?![\w-])", text)]
        if hit:
            out.append((t, hit))
    return out


def sequence(cfg, store, vid, spec, today):
    """One page per record: its fields, then its steps in order. Options:
    lead: {field: heading}      text fields of the page record shown first, each under its own heading
    show: [col]                 columns of each step's record
    expand: {field: [col]}      under each step, the records its `field` refers to, with these columns
    sections: {field: spec}     the page record's own ref field as a section. spec is a column list, or
        {columns: [col], title: str, where: condition, gather: {kinds: [kind]}, split_by: col, labels: {value: heading}}:
        `where` keeps the listed records that meet it and marks the ones that don't; `gather` adds records of those kinds
        that meet `where` and point into the page (the record, its steps and what they refer to); `split_by` groups.
    terms: {kinds: [kind], names: [field]}   a section listing those records whose names occur on the page
    Record ids link to their line in the records file. A banner counts cited passages that changed since stamping."""
    field = spec.get("steps") or "steps"
    show = spec.get("show") or []
    expand = spec.get("expand") or {}
    sections = {k: _section_spec(v) for k, v in (spec.get("sections") or {}).items()}
    lead = spec.get("lead") or {}
    back = backlinks(cfg, store)
    pages = {}
    for r in _select(cfg, store, spec):
        page = Path(cfg.storage["pages"]) / (spec.get("dir") or vid) / f"{r.id}.md"
        pdir = str(page.parent.expanduser().resolve())
        seen = [r]
        out = []
        kind = cfg.kinds.get(r.kind)
        state = review.State(cfg)
        marks = {(u.field, u.index): state.mark(u) for u in U.units(cfg, store, r)}
        for lf, heading in lead.items():
            v = r.fields.get(lf)
            if v in (None, "", [], {}):
                continue
            fs = kind.fields.get(lf) if kind else None
            if fs is not None and fs.type == "claims":
                graded = lf in (spec.get("graded") or lead)
                out += [f"## {heading}", ""] + _claims(cfg, store, r, lf, pdir, marks, state, graded) + [""]
            else:
                out += [f"## {heading}", "", str(v).strip(), ""]
        for k, v in r.fields.items():
            if k != field and k not in sections and k not in lead and v not in (None, "", [], {}):
                out.append(f"- **{k}:** {_fmt(v)}")
        for c in r.cites:
            out.append(f"- **cite:** {_cite_str(c)}")
        if r.body:
            m = marks.get(("body", 1), "")
            out += ["", r.body] + ([f"_({m})_" if m else "_(interpretation, unreviewed)_"]
                                   if ("body", 1) in marks else [])
        steps = r.fields.get(field) or []
        if steps:
            out += ["", f"## {field.capitalize()}", ""]
            for n, s in enumerate(steps, 1):
                if not isinstance(s, dict):
                    continue
                t = store.by_id.get(s.get("ref"))
                head = f"{_link(t, pdir)} · {t.headline}" if t else f"{s.get('ref')} (missing)"
                out.append(f"{n}. {head}" + (f" ({t.kind})" if t else ""))
                for k, v in s.items():
                    if k != "ref":
                        m = marks.get((f"{field}.{k}", n), "")
                        out.append(f"   - _{k}:_ {_fmt(v)}" + (f" · {m}" if m else ""))
                if t:
                    seen.append(t)
                    for c in show:
                        val = column(t, c)
                        if val:
                            out.append(f"   - {c}: {val}")
                    for ef, cols in expand.items():
                        for rid in _refs(t.fields.get(ef)):
                            out += _ref_line(store, rid, cols or [], "   ", pdir)
                            if rid in store.by_id:
                                seen.append(store.by_id[rid])
        closure = _closure(cfg, store, r, field)
        for sf, sec in sections.items():
            listed = _refs(r.fields.get(sf))
            where = sec.get("where")
            ids = list(dict.fromkeys(listed + [x for x in _gather(cfg, store, closure, sec) if x not in listed]))
            if not ids:
                continue
            out += ["", f"## {sec.get('title') or sf.replace('_', ' ').capitalize()}", ""]
            groups = {}
            for rid in ids:
                t = store.by_id.get(rid)
                key = column(t, sec["split_by"]) if t and sec.get("split_by") else ""
                groups.setdefault(key, []).append(rid)
            labels = sec.get("labels") or {}
            for key in sorted(groups):
                if key:
                    out += [f"### {labels.get(key, key)}", ""]
                for rid in groups[key]:
                    t = store.by_id.get(rid)
                    note = ""
                    if t and where and not conditions.evaluate(where, t):
                        note = f" ⚑ listed here, but its {_fmt(where.get('field', 'state'))} is {column(t, where.get('field', '')) or 'unset'}"
                    elif t and rid not in listed:
                        note = " (gathered: points into this page)"
                    out += _ref_line(store, rid, sec.get("columns") or [], "", pdir, note)
                    if t:
                        seen.append(t)
                out.append("")
        unc = spec.get("uncovered")
        if unc:
            out += _uncovered(cfg, store, r, unc, pdir)
            seen += [store.by_id[i] for i in U.page_records(cfg, store, r) if i in store.by_id]
        pts = back.get(r.id, [])
        if pts:
            out += ["", "## Pointing here", ""]
            out += [f"- {_link(p, pdir)} · {p.headline} ({p.kind}, via `{via}`)" for p, via in pts]
        terms = _terms(store, spec.get("terms") or {}, "\n".join(out))
        if terms:
            out += ["", "## Terms used on this page", ""]
            out += [f"- {_link(t, pdir)} ({', '.join(hit)}) · {t.headline}" for t, hit in terms]
        changed = [x for x in {id(x): x for x in seen}.values() if drift(x)]
        head = [_front(cfg, vid, today), "", f"# {r.id} · {r.headline}", ""]
        if changed:
            head += [f"> ⚑ {len(changed)} record(s) on this page cite passages that changed since they were written "
                     f"({', '.join(x.id for x in changed)}). Run `scribe check` before relying on them.", ""]
        head += [f"Generated by `scribe render {vid}` from `{cites.tilde(r.path)}:{r.line}`; edit the records, "
                 f"not this page.", ""]
        pages[page] = "\n".join(head + out) + "\n"
    return pages


def _claims(cfg, store, r, lf, pdir, marks, state, graded=True):
    """A claims field as a list: each sentence, the records it names (linked), the weakest certainty among them and
    its review mark. The first line says the text is interpretation and how much of it the authority has reviewed."""
    us = [u for u in U.units(cfg, store, r) if u.field == lf]
    done = sum(1 for u in us if (state.current(u) or {}).get("by") == state.authority
               and (state.current(u) or {}).get("verdict") in state.ok)
    cert = U.grade_field(cfg) if graded else None
    note = (f"_Interpretation, written from the records it names. {done} of {len(us)} sentence(s) reviewed by the "
            f"{state.authority}" + (f"; the label after each is the weakest `{cert}` among the records it names" if cert else "")
            + "._")
    out = [note, ""]
    for u in us:
        links = ", ".join(_link(store.by_id[i], pdir).replace("**", "") if i in store.by_id else f"{i} (missing)"
                          for i in u.refs) or "⚑ names no record"
        w, _ = U.weakest(cfg, store, u.rests_on) if cert else (None, 0)
        tag = ""
        if w:
            t = next(store.by_id[i] for i in u.rests_on if i in store.by_id and store.by_id[i].fields.get(cert) == w)
            fs = cfg.kinds[t.kind].fields.get(cert) if t.kind in cfg.kinds else None
            tag = f" · _{fs.label(w) if fs else w}_"
        m = marks.get((u.field, u.index), "")
        out.append(f"- {u.text} ({links}){tag}" + (f" · {m}" if m else " · unreviewed"))
    return out


def _uncovered(cfg, store, r, spec, pdir):
    """Omission made visible: records on the page that no unit of `spec.field` names."""
    named = set()
    for u in U.units(cfg, store, r, only=[spec["field"]]):
        named.update(u.rests_on)
    kinds = set(spec.get("kinds") or cfg.kinds)
    where = spec.get("where")
    ids = sorted(i for i in U.page_records(cfg, store, r) - named - {r.id}
                 if i in store.by_id and store.by_id[i].kind in kinds and not store.is_tombstone(store.by_id[i])
                 and (not where or conditions.evaluate(where, store.by_id[i])))
    if not ids:
        return []
    out = ["", f"## {spec.get('title') or 'Not named by ' + spec['field']}", ""]
    if spec.get("intro"):
        out += [spec["intro"], ""]
    for i in ids:
        out += _ref_line(store, i, spec.get("columns") or [], "", pdir)
    return out


def render(cfg, store, only=None, today=None, write=True):
    global _CFG
    _CFG = cfg
    today = today or dt.date.today()
    out = {}
    for vid, spec in cfg.views.items():
        if only and vid not in only:
            continue
        t = spec.get("type", "table")
        if t == "table":
            out.update(table(cfg, store, vid, spec, today))
        elif t == "sequence":
            out.update(sequence(cfg, store, vid, spec, today))
        else:
            raise ValueError(f"view '{vid}': type must be table or sequence")
    if write:
        for p, text in out.items():
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text)
    return out
