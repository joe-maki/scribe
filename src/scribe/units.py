"""Interpretive text: the sentences a model or a person wrote about the records, as units a rule, a page and a review
can each point at.

Config (top-level `interpretation:`):

    interpretation:
      fields:                       # per kind, the fields that hold interpretation, not data
        chain: [stands, next, steps.why_next]
        finding: [statement]
      follow: [findings]            # a unit resting on a record also rests on what that record's these fields name
      grade:                        # optional: the field that grades a record, weakest value first
        field: certainty
        order: [very-low, low, moderate, high]

A unit is one sentence of a `claims` field (`{say, refs}`), one `steps` entry's text field (`steps.why_next`, resting
on that step's record), or a whole text field (resting on the record ids written in it, or on the record itself).
The name `body` means the record's free prose under its header.
A unit's identity for review is (record, field, sha of its normalised text): reorder the sentences and nothing is
lost; change a word and the sentence is new, so an earlier verdict no longer applies.
"""
import hashlib
import re
from dataclasses import dataclass, field

from . import cites

ID_IN_TEXT = re.compile(r"\b[A-Z][A-Z0-9]{0,7}-\d+\b")


@dataclass
class Unit:
    record: object                 # the Record holding the text
    field: str                     # e.g. stands, steps.why_next, statement
    index: int                     # 1-based position within the field (1 for a whole text field)
    text: str
    refs: list = field(default_factory=list)       # ids it says it rests on
    rests_on: list = field(default_factory=list)   # refs plus the records they follow to

    @property
    def sha(self):
        return digest(self.text)

    @property
    def key(self):
        return f"{self.record.id}/{self.field}/{self.index}"


def digest(text):
    return hashlib.sha256(cites.normalise(str(text)).encode("utf-8")).hexdigest()[:12]


def spec(cfg):
    return (cfg.data.get("interpretation") or {}) if hasattr(cfg, "data") else {}


def fields_for(cfg, kind_id):
    return list((spec(cfg).get("fields") or {}).get(kind_id) or [])


def ids_in(text, store):
    return [m for m in dict.fromkeys(ID_IN_TEXT.findall(str(text))) if m in store.by_id]


def _follow(cfg, store, refs):
    """refs plus, for each, the ids its `follow` fields name (one level)."""
    out = list(refs)
    for rid in refs:
        t = store.by_id.get(rid)
        kind = cfg.kinds.get(t.kind) if t else None
        for f in spec(cfg).get("follow") or []:
            fs = kind.fields.get(f) if kind else None
            if fs:
                out += [x for x in fs.refs_in(t.fields.get(f)) if x not in out]
    return out


def units(cfg, store, rec, only=None):
    """The interpretive units of one record, in field order."""
    kind = cfg.kinds.get(rec.kind)
    if not kind or rec.error:
        return []
    out = []
    for name in fields_for(cfg, rec.kind):
        if only and name not in only:
            continue
        base, _, sub = name.partition(".")
        if name == "body":
            text = (rec.body or "").strip()
            if text:
                out.append(Unit(rec, name, 1, " ".join(text.split()), ids_in(text, store) or [rec.id]))
            continue
        fs = kind.fields.get(base)
        v = rec.fields.get(base)
        if fs is None or v in (None, "", []):
            continue
        if sub:                                    # steps.why_next: one unit per step that has the text
            for i, s in enumerate(v if isinstance(v, list) else [], 1):
                if isinstance(s, dict) and str(s.get(sub) or "").strip():
                    refs = [r for r in [s.get("ref")] if isinstance(r, str)]
                    refs += [x for x in ids_in(s[sub], store) if x not in refs]
                    out.append(Unit(rec, name, i, str(s[sub]).strip(), refs))
        elif fs.type == "claims":
            for i, c in enumerate(v if isinstance(v, list) else [], 1):
                if isinstance(c, dict) and str(c.get("say") or "").strip():
                    refs = [x for x in (c.get("refs") or []) if isinstance(x, str)]
                    out.append(Unit(rec, name, i, str(c["say"]).strip(), refs))
        else:
            text = str(v).strip()
            refs = ids_in(text, store) or [rec.id]
            out.append(Unit(rec, name, 1, text, refs))
    for u in out:
        u.rests_on = _follow(cfg, store, u.refs)
    return out


def all_units(cfg, store, recs=None):
    out = []
    for r in recs if recs is not None else store.records:
        if not store.is_tombstone(r):
            out += units(cfg, store, r)
    return out


def grade_field(cfg):
    return (spec(cfg).get("grade") or {}).get("field")


def weakest(cfg, store, ids):
    """The weakest certainty among the records `ids` that carry one: (value, how many carry one), or (None, 0)."""
    c = spec(cfg).get("grade") or {}
    f, order = c.get("field"), list(c.get("order") or [])
    if not f or not order:
        return None, 0
    vals = [store.by_id[i].fields.get(f) for i in ids if i in store.by_id]
    vals = [v for v in vals if v in order]
    if not vals:
        return None, 0
    return min(vals, key=order.index), len(vals)


def steps_fields(kind):
    return [n for n, fs in kind.fields.items() if fs.type == "steps"] if kind else []


def closure(cfg, store, rec):
    """What a record's page is about: the record, its steps, and every record those steps refer to (one level)."""
    ids = {rec.id}
    kind = cfg.kinds.get(rec.kind)
    for sf in steps_fields(kind):
        for s in rec.fields.get(sf) or []:
            t = store.by_id.get(s.get("ref")) if isinstance(s, dict) else None
            if not t:
                continue
            ids.add(t.id)
            tk = cfg.kinds.get(t.kind)
            for name, fs in (tk.fields.items() if tk else []):
                ids.update(fs.refs_in(t.fields.get(name)))
    return ids


def pointing_into(cfg, store, ids):
    """Records (not tombstoned) with any ref field naming one of `ids`."""
    out = []
    for t in store.records:
        if t.error or store.is_tombstone(t):
            continue
        kind = cfg.kinds.get(t.kind)
        refs = set()
        for name, fs in (kind.fields.items() if kind else []):
            refs.update(fs.refs_in(t.fields.get(name)))
        if refs & ids:
            out.append(t)
    return out


def page_records(cfg, store, rec):
    """Everything a record's page shows: its closure plus the records that point into it."""
    ids = closure(cfg, store, rec)
    ids |= {t.id for t in pointing_into(cfg, store, ids)}
    return ids
