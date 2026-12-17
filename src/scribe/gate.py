"""The write-gate: every change to records goes through the same checks `scribe check` runs, BEFORE anything is
written. A change that would add an error is refused whole, and nothing is written. Every decision is logged, refusals
included, and every accepted change logs the fields it changed, old and new, so a record's history can be read back.

    scribe put CHANGES.yaml --by NAME [--why TEXT] [--dry-run]
    scribe history ID

CHANGES.yaml is a list (or one mapping) of changes:

    - kind: finding                  # a new record: no id (one is allocated), or an id not yet used
      headline: Hedges lean human
      set: {statement: …, evidence: explore, status: current}
      cite: [{path: …, lines: 3-4}]   # stamped on the way in (sha, head, read)
      body: optional prose
      file: optional records file (default: the kind's file)
    - id: F-033                      # an amend: only what is named changes
      set: {statement: …}            # fields replaced whole
      unset: [zone_error]
      data_add: [{name: q_share, path: …, key: …}]
      cite_add: [{path: …, lines: 12, role: prediction}]   # appended and stamped; a `role` says what the passage is
      headline: …                    # also cite (replaces), data (replaces), body (replaces)

The rule: a change is refused when the candidate records have an error that the records on disk did not, of a
severity in `gate.deny` (default [error]). Errors that were already there don't block an unrelated change.

Logs (under `storage.review`): `gate.jsonl` (one line per decision: accepted / refused, with the reasons) and
`changes.jsonl` (one line per changed record: id, action, fields old → new, by, why, date).

Ported from context-atlas's WriteEngine + buildWriteGate (node/src/write-engine.ts, gate/src/index.ts), with two
things atlas lacks: refusals are logged, and amends keep a field-level history.
"""
import copy
import datetime as dt
import json
import os
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from . import blocks, cites
from . import rules as RU
from .store import Store

CHANGE_KEYS = {"id", "kind", "headline", "set", "unset", "cite", "cite_add", "data", "data_add", "body", "file"}


@dataclass
class Result:
    accepted: bool
    changes: list = field(default_factory=list)     # [{id, action, fields: {f: [old, new]}}]
    refused: list = field(default_factory=list)     # [Violation] that caused a refusal
    problems: list = field(default_factory=list)    # malformed change requests
    texts: dict = field(default_factory=dict)       # path → candidate text


def conf(cfg):
    return (cfg.data.get("gate") or {}) if hasattr(cfg, "data") else {}


def _key(v):
    return (v.rule, v.record, v.message)


def _stamp_cites(raw, base, problems):
    out = []
    for c in raw or []:
        if cites.needs_stamp(c):
            try:
                c = cites.complete(c, base)
            except ValueError as e:
                problems.append(f"cite {c!r}: {e}")
        out.append(c)
    return out


def _block_text(rec_id, kind, headline, fields, cite, data, body, level):
    return blocks.serialize(rec_id, kind, headline, fields, cite, body or "", level, data or None)


def _replace_block(text, path, rid, new_block):
    """Swap the block `rid` (heading through body) in `text` for `new_block`."""
    parsed = blocks.parse(text, path)
    recs = [r for r in parsed.records if r.id == rid]
    if len(recs) != 1:
        return None
    r = recs[0]
    lines = text.split("\n")
    start = r.line - 1
    end = r.header[1] + 1                       # line after `-->`
    if r.body:
        # the body runs to the next heading of the same or a higher level, or the next block
        b = end
        while b < len(lines):
            hm = blocks.ANY_HEAD_RE.match(lines[b])
            if hm and (len(hm.group(1)) <= r.level or blocks.HEAD_RE.match(lines[b])):
                break
            b += 1
        while b > end and not lines[b - 1].strip():
            b -= 1
        end = b
    new_lines = new_block.rstrip("\n").split("\n")
    return "\n".join(lines[:start] + new_lines + lines[end:])


def build(cfg, store, changes):
    """The candidate texts for a list of changes, without checking or writing anything."""
    res = Result(False)
    texts = {}
    taken = {r.id for r in store.records}

    def text_of(path):
        if path not in texts:
            p = Path(path)
            texts[path] = p.read_text(encoding="utf-8") if p.exists() else ""
        return texts[path]

    for i, ch in enumerate(changes, 1):
        if not isinstance(ch, dict):
            res.problems.append(f"change {i}: not a mapping")
            continue
        odd = set(ch) - CHANGE_KEYS
        if odd:
            res.problems.append(f"change {i}: unknown keys {sorted(odd)} (known: {', '.join(sorted(CHANGE_KEYS))})")
            continue
        rid = ch.get("id")
        rec = store.by_id.get(rid) if rid else None
        if rec is not None:                                           # amend
            if ch.get("kind") and ch["kind"] != rec.kind:
                res.problems.append(f"{rid}: kind can't change ({rec.kind} → {ch['kind']}); make a new record")
                continue
            # read the record as it stands in the candidate text (an earlier change in this batch may have touched it)
            cur = [r for r in blocks.parse(text_of(rec.path), rec.path).records if r.id == rid]
            base_rec = cur[0] if cur else rec
            fields = copy.deepcopy(base_rec.fields)
            before = copy.deepcopy(fields)
            for f, v in (ch.get("set") or {}).items():
                fields[f] = v
            for f in ch.get("unset") or []:
                fields.pop(f, None)
            base = Path(rec.path).parent
            cite = _stamp_cites(ch["cite"], base, res.problems) if "cite" in ch else list(base_rec.cites)
            cite += _stamp_cites(ch.get("cite_add") or [], base, res.problems)
            data = list(ch["data"]) if "data" in ch else list(base_rec.data)
            data += list(ch.get("data_add") or [])
            headline = ch.get("headline", base_rec.headline)
            body = ch.get("body", base_rec.body)
            block = _block_text(rid, rec.kind, headline, fields, cite, data, body, base_rec.level)
            new = _replace_block(text_of(rec.path), rec.path, rid, block)
            if new is None:
                res.problems.append(f"{rid}: can't find its block in {rec.path}")
                continue
            texts[rec.path] = new
            diff = {f: [before.get(f), fields.get(f)] for f in sorted(set(before) | set(fields))
                    if before.get(f) != fields.get(f)}
            for name, old, newv in (("(headline)", base_rec.headline, headline), ("(body)", base_rec.body, body),
                                    ("(cite)", base_rec.cites, cite), ("(data)", base_rec.data, data)):
                if old != newv:
                    diff[name] = [old, newv]
            res.changes.append({"id": rid, "action": "amend", "fields": diff})
        else:                                                         # new
            kind = cfg.kinds.get(ch.get("kind") or "")
            if not kind:
                res.problems.append(f"change {i}: a new record needs a known `kind` (one of {', '.join(cfg.kinds)})")
                continue
            if rid and rid in taken:
                res.problems.append(f"{rid}: id already used")
                continue
            if not rid:
                pre = kind.id_prefix + "-"
                nums = [int(x[len(pre):]) for x in taken if x.startswith(pre) and x[len(pre):].isdigit()]
                rid = f"{kind.id_prefix}-{(max(nums) + 1 if nums else 1):03d}"
            taken.add(rid)
            target = str(Path(ch["file"]).expanduser()) if ch.get("file") else str(store.default_file(kind))
            base = Path(target).parent
            fields = dict(ch.get("set") or {})
            cite = _stamp_cites(ch.get("cite") or [], base, res.problems)
            data = list(ch.get("data") or []) + list(ch.get("data_add") or [])
            block = _block_text(rid, kind.id, ch.get("headline", ""), fields, cite, data, ch.get("body", ""), 2)
            prev = text_of(target)
            texts[target] = (prev.rstrip("\n") + "\n\n" if prev.strip() else "") + block
            res.changes.append({"id": rid, "action": "new", "fields": {f: [None, v] for f, v in fields.items()}})
    res.texts = texts
    return res


def check(cfg, store, res):
    """Refuse when the candidate has errors (of `gate.deny` severities) that the records on disk don't."""
    deny = set(conf(cfg).get("deny") or ["error"])
    before = {_key(v) for v in RU.run(cfg, store) if v.severity in deny}
    cand = Store(cfg).load(res.texts)
    after = [v for v in RU.run(cfg, cand) if v.severity in deny]
    res.refused = [v for v in after if _key(v) not in before]
    res.accepted = not res.refused and not res.problems
    return res


def _write_atomic(path, text):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(p.parent), prefix=".scribe-", suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(text if text.endswith("\n") else text + "\n")
    os.replace(tmp, p)


def _log(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False, default=str) + "\n")


def put(cfg, store, changes, by, why="", today=None, dry=False):
    today = str(today or dt.date.today())
    res = check(cfg, store, build(cfg, store, changes))
    review = Path(cfg.storage["review"])
    if dry:
        return res
    decision = {"date": today, "by": by, "why": why, "accepted": res.accepted,
                "ids": [c["id"] for c in res.changes], "problems": res.problems,
                "refused": [f"{v.rule} {v.record}: {v.message}" for v in res.refused]}
    _log(review / "gate.jsonl", [decision])
    if not res.accepted:
        return res
    for path, text in res.texts.items():
        _write_atomic(path, text)
    _log(review / "changes.jsonl", [{"date": today, "by": by, "why": why, **c} for c in res.changes])
    return res


def history(cfg, rid):
    p = Path(cfg.storage["review"]) / "changes.jsonl"
    out = []
    if p.exists():
        for ln in p.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(ln)
            except json.JSONDecodeError:
                continue
            if r.get("id") == rid:
                out.append(r)
    return out
