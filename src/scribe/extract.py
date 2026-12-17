"""Blind double extraction: a second reader, who never sees the record, reads the same sources and fills in the same
fields; code compares the two. This is double data entry, as clinical-trial data management uses it. It replaces the
judgment "is this summary faithful?", which people and models agree on poorly, with "do two independent reads of the
source match?", which code can count.

    scribe extract packet ID... [--out F]       a blind packet: the cited passages (with context) and the field schema,
                                               never the record's values, statement or headline
    scribe extract apply F --by NAME           store the reads (the reader's answers), not verdicts
    scribe extract report [ID...]              compare reads with the records now: agreement per field, and each
                                               disagreement with its source lines, for a third look

Reads are stored, not verdicts: the comparison is recomputed against the record as it is now, so a corrected record is
re-compared with the same independent read. A read goes stale when the record's cites change (a different source).

Config (top-level `extract:`):

    extract:
      kinds: [finding]
      fields: [n, scope, direction, evidence]   # what a reader extracts; the values named in `provenance.values` too
      context: 12                                # source lines shown around each cited range
      avoid: [~/notes/scribe]                    # folders the packet tells the reader not to open (where answers live)

The log is `<storage.review>/extract.jsonl`.
"""
import datetime as dt
import json
import re
from pathlib import Path

import yaml

from . import cites, provenance as P, rules as R, units as U

HEAD_RE = re.compile(r"^## (\d+)\. ([A-Z][A-Z0-9]{0,7}-\d+)\s*$")
ANSWER_RE = re.compile(r"```answer\n(.*?)```", re.S)
NOT_STATED = {"", "not stated", "none", "n/a", "unknown", "?", "-", "null"}
WORD_RE = re.compile(r"[a-z][a-z0-9-]+")
STOP = {"the", "and", "of", "in", "on", "a", "an", "to", "for", "with", "vs", "against", "from", "at", "by", "or", "per",
        "is", "are", "as", "not", "only", "all", "each"}


def conf(cfg):
    return (cfg.data.get("extract") or {}) if hasattr(cfg, "data") else {}


def log_path(cfg):
    return Path(cfg.storage["review"]) / "extract.jsonl"


def _mark(cfg):
    return conf(cfg).get("mark") or (cfg.data.get("review") or {}).get("mark") or "<!-- generated -->"


def cite_key(rec):
    return [str(c.get("sha")) for c in rec.cites if isinstance(c, dict) and c.get("sha")]


def _context(rec, c, n):
    """The cited lines with `n` lines around, the cited ones marked »."""
    base = Path(rec.path).parent if rec.path else None
    ab = cites.parse_lines(c.get("lines")) if isinstance(c, dict) else None
    lines = cites.read_lines(cites.resolve(c.get("path"), base)) if isinstance(c, dict) and c.get("path") else None
    if not ab or lines is None:
        return [f"(can't read `{c.get('path') if isinstance(c, dict) else c}`)"]
    a, b = ab
    lo, hi = max(1, a - n), min(len(lines), b + n)
    out = []
    for i in range(lo, hi + 1):
        ln = lines[i - 1]
        if len(ln) > 400:
            ln = ln[:400] + " …"
        out.append(f"{'»' if a <= i <= b else ' '} {i:4} | {ln}")
    return out


def packet(cfg, store, recs, today=None, only=None):
    """`only`: ask for these fields alone (the values field counts as one), e.g. to re-read one field after a change."""
    c = conf(cfg)
    n = int(c.get("context") or 12)
    fields = list(c.get("fields") or [])
    vf = P.values_field(cfg)
    if only:
        fields = [f for f in fields if f in only]
        vf = vf if vf in only else None
    avoid = [str(x) for x in (c.get("avoid") or [])]
    out = [_mark(cfg), "# Blind extraction packet", "",
           f"Generated {today or dt.date.today()} by `scribe extract packet`. {len(recs)} item(s).", "",
           "You are the second, independent reader. For each item, read the source passages (the cited lines are marked »; "
           "you may open the source file itself, and files in the same folder, when a field needs more). Fill in the "
           "`answer` block from what the SOURCE says.",
           "",
           "- Write values as the source writes them (keep %, ranges, and the number of decimals).",
           "- Write `not stated` when the source doesn't say. Never guess from a field's name or from what seems likely.",
           "- Don't open " + (", ".join(f"`{a}`" for a in avoid) if avoid else "any summary of these results")
           + ": that is where the first reading lives, and seeing it would make your read worthless.",
           "- If a passage reports several results, the value names say which one is meant.", ""]
    k = 0
    for rec in recs:
        kind = cfg.kinds.get(rec.kind)
        if not kind:
            continue
        k += 1
        names = list(P.stated_values(cfg, rec)) if vf else []
        defs = P.definitions(cfg, rec)
        out += ["", f"## {k}. {rec.id}", ""]
        if names and any(defs.get(x) for x in names):
            out.append("Values to find:")
            out += [f"- `{x}`: {_masked(P.stated_values(cfg, rec), defs[x])}" if defs.get(x) else f"- `{x}`" for x in names]
        elif names:
            out.append("Values to find: " + ", ".join(f"`{x}`" for x in names))
        out += ["", "Source passages:"]
        for ci in rec.cites:
            if isinstance(ci, dict) and ci.get("old") is True:
                continue
            out += ["", _cite_head(cfg, ci), "", "```"]
            out += _context(rec, ci, n) + ["```"]
        missing = _absent_roles(cfg, rec)
        if missing:
            out += [""] + missing
        out += ["", "Fields:"]
        ans = {}
        if names:
            ans[vf] = {x: "" for x in names}
        for f in fields:
            fs = kind.fields.get(f)
            if not fs:
                continue
            if fs.type == "group":
                out.append(f"- `{f}`: {fs.doc or ''}".rstrip(": "))
                for sn, ss in fs.sub.items():
                    out.append(f"  - `{f}.{sn}`: {_what(ss)}")
                ans[f] = {sn: ([] if ss.type == "list" else "") for sn, ss in fs.sub.items()}
                continue
            out.append(f"- `{f}`: {_what(fs)}")
            ans[f] = ""
        out += ["", "```answer", yaml.safe_dump(ans, sort_keys=False, allow_unicode=True).rstrip(), "```"]
    return "\n".join(out) + "\n"


def _cite_head(cfg, ci):
    """A passage's heading in a packet: its path and lines, and the role it plays when it has one."""
    if not isinstance(ci, dict):
        return f"`{ci}`"
    head = f"`{ci.get('path')}:{ci.get('lines')}`"
    role = ci.get("role")
    if role:
        label = (R.cite_roles(cfg).get(str(role)) or {}).get("label") or str(role)
        head += f" · **{role}**: {label}"
    return head


def _absent_roles(cfg, rec):
    """Lines saying which declared roles this record has no passage for, when the role says what that means."""
    have = {str(c.get("role")) for c in rec.cites if isinstance(c, dict) and c.get("role") and c.get("old") is not True}
    return [f"- No passage is marked **{r}**: {spec['absent']}" for r, spec in R.cite_roles(cfg).items()
            if r not in have and spec.get("absent")]


def _masked(values, text):
    """A definition with any stated value blanked out (`value-def-leaks` flags these; this keeps the packet blind)."""
    from .rules import leaks
    out = str(text)
    for w in sorted(leaks(values, text), key=len, reverse=True):
        out = re.sub(r"(?<![\d.])" + re.escape(w) + r"(?![\d])", "…", out)
    return out


def _what(fs):
    what = (fs.doc or "").rstrip(". ")
    sep = ". " if what else ""
    if fs.values:
        many = fs.type == "list"
        what += sep + ("Any of" if many else "One of") + ": " + ", ".join(map(str, fs.values))
    elif fs.type == "bool":
        what += sep + "true or false"
    return what


def _spec(cfg, rec, f):
    """The FieldSpec for a compared field name: `scope.grain` is a group's part; None for a stated value."""
    vf = P.values_field(cfg)
    if vf and f.startswith(vf + "."):
        return None
    kind = cfg.kinds.get(rec.kind)
    if not kind:
        return None
    top, _, part = f.partition(".")
    fs = kind.fields.get(top)
    if fs is not None and fs.type == "group" and part:
        return fs.sub.get(part)
    return fs


def _mine(cfg, rec, f):
    vf = P.values_field(cfg)
    if vf and f.startswith(vf + "."):
        return P.stated_values(cfg, rec).get(f[len(vf) + 1:])
    top, _, part = f.partition(".")
    v = rec.fields.get(top)
    if part:
        return v.get(part) if isinstance(v, dict) else None
    return v


def parse(text):
    """{record id: answer mapping} from a filled packet."""
    out = {}
    parts = re.split(r"(?m)^(?=## \d+\. )", text)
    for part in parts:
        m = HEAD_RE.match(part.split("\n", 1)[0])
        a = ANSWER_RE.search(part)
        if not m or not a:
            continue
        try:
            data = yaml.safe_load(a.group(1)) or {}
        except yaml.YAMLError:
            continue
        if isinstance(data, dict):
            out[m.group(2)] = data
    return out


def apply(cfg, store, text, by, today=None, source=""):
    today = str(today or dt.date.today())
    vf = P.values_field(cfg)
    rows, problems = [], []
    shown = sorted(R.cite_roles(cfg))  # the roles packets label; a read without them answered an older question
    for rid, ans in parse(text).items():
        rec = store.by_id.get(rid)
        if not rec:
            problems.append(f"{rid}: no such record")
            continue
        kind = cfg.kinds.get(rec.kind)
        for f, v in ans.items():
            fs = kind.fields.get(f) if kind else None
            if fs is not None and fs.type == "group" and isinstance(v, dict):
                for sn, x in v.items():
                    rows.append({"record": rid, "field": f"{f}.{sn}", "read": _plain(x), "by": by, "date": today,
                                 "cites": cite_key(rec), "packet": source})
                continue
            if f == vf and isinstance(v, dict):
                for name, x in v.items():
                    rows.append({"record": rid, "field": f"{vf}.{name}", "read": _plain(x), "by": by, "date": today,
                                 "cites": cite_key(rec), "packet": source})
            else:
                rows.append({"record": rid, "field": f, "read": _plain(v), "by": by, "date": today,
                             "cites": cite_key(rec), "packet": source})
    for r in rows:
        r["roles"] = shown
    if rows:
        p = log_path(cfg)
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a", encoding="utf-8") as fh:
            for r in rows:
                fh.write(json.dumps(r, ensure_ascii=False, default=str) + "\n")
    return rows, problems


def _plain(v):
    if isinstance(v, (dt.date, dt.datetime)):
        return str(v)
    return v


_READS = {}


def reads(cfg):
    p = log_path(cfg)
    try:
        st = p.stat()
    except OSError:
        return []
    key = (str(p), st.st_mtime_ns, st.st_size)
    if key in _READS:
        return _READS[key]
    out = []
    if p.exists():
        for ln in p.read_text(encoding="utf-8").splitlines():
            if ln.strip():
                try:
                    out.append(json.loads(ln))
                except json.JSONDecodeError:
                    continue
    _READS[key] = out
    return out


def _empty(v):
    if v is False:
        return False
    if isinstance(v, list) and v and all(isinstance(x, str) and x.strip().lower() in NOT_STATED for x in v):
        return True                      # a multi-choice answer written as ['not stated']
    return v is None or (isinstance(v, str) and v.strip().lower() in NOT_STATED) or v == [] or v == {}


def _nums(v):
    from .rules import _numbers
    return {x[1] for x in _numbers(v)}


def _words(v):
    return {w for w in WORD_RE.findall(str(v).lower()) if w not in STOP}


def compare(fs, mine, theirs):
    """(outcome, how): agree | partial | differ | record-only | read-only | both-empty."""
    if fs is not None and fs.type == "bool":          # an unset flag means false
        mine = False if _empty(mine) else mine
        theirs = False if _empty(theirs) else theirs
    if _empty(mine) and _empty(theirs):
        return "both-empty", ""
    if _empty(theirs):
        return "record-only", "the second reader found it not stated"
    if _empty(mine):
        return "read-only", "the record leaves it empty"
    t = fs.type if fs else "value"
    if t == "list" and fs.values:                     # a multi-choice field: compare the sets
        norm = lambda x: {str(i).strip().lower() for i in (x if isinstance(x, list) else [x])}
        a, b = norm(mine), norm(theirs)
        if a == b:
            return "agree", "same choices"
        return ("partial" if a & b else "differ"), "choices overlap" if a & b else "different choices"
    if t == "bool":
        norm = lambda x: str(x).strip().lower() in ("true", "yes", "1")
        return ("agree" if norm(mine) == norm(theirs) else "differ"), "exact"
    if t == "enum":
        return ("agree" if str(mine).strip().lower() == str(theirs).strip().lower() else "differ"), "exact"
    if t == "value":
        a, da = P._stated_number(mine)
        b, db = P._stated_number(theirs)
        if a is None or b is None:
            return ("agree" if str(mine).strip() == str(theirs).strip() else "differ"), "as text"
        from decimal import Decimal
        tol = Decimal(5) * Decimal(10) ** (-(min(da, db) + 1))
        if abs(a - b) <= tol:
            pct = ("%" in str(mine)) != ("%" in str(theirs))
            return "agree", f"by value, at {min(da, db)} decimals" + ("; one writes %, the other not" if pct else "")
        return "differ", f"by value, at {min(da, db)} decimals"
    na, nb = _nums(mine), _nums(theirs)
    if na or nb:
        if na == nb:
            return "agree", "same numbers (loose: text)"
        if na and nb and (na <= nb or nb <= na):
            return "partial", "one reader's numbers are a subset of the other's (loose: text)"
        return "differ", "different numbers (loose: text)"
    wa, wb = _words(mine), _words(theirs)
    j = len(wa & wb) / max(1, len(wa | wb))
    return ("agree" if j >= 0.4 else "partial" if j >= 0.15 else "differ"), f"word overlap {j:.2f} (loose: text)"


def results(cfg, store, recs=None):
    """Every current read compared with its record as it is now: [(rec, field, mine, theirs, by, outcome, how)]."""
    vf = P.values_field(cfg)
    latest = {}
    for r in reads(cfg):
        latest[(r["record"], r["field"], r.get("by"))] = r
    want = {x.id for x in recs} if recs is not None else None
    out = []
    for (rid, f, by), r in sorted(latest.items()):
        rec = store.by_id.get(rid)
        if rec is None or (want is not None and rid not in want):
            continue
        if r.get("cites") != cite_key(rec):
            out.append((rec, f, None, r.get("read"), by, "stale", "the record's cites changed since this read"))
            continue
        need = (conf(cfg).get("role_fields") or {}).get(f.split(".")[0])
        if need and need not in (r.get("roles") or []):
            out.append((rec, f, None, r.get("read"), by, "stale",
                        f"read from a packet that didn't mark the {need} passage (or say there was none)"))
            continue
        mine, fs = _mine(cfg, rec, f), _spec(cfg, rec, f)
        if fs is not None and fs.type == "group":
            continue                     # a read of the field before it had parts: it answered another question
        o, how = compare(fs, mine, r.get("read"))
        out.append((rec, f, mine, r.get("read"), by, o, how))
    return out


def agreement(cfg, rec, store=None):
    """(fields compared, fields agreed) for one record, over its current reads."""
    class _S:
        by_id = {rec.id: rec}
    rows = [x for x in results(cfg, store or _S, [rec]) if x[5] not in ("both-empty", "stale")]
    return len(rows), sum(1 for x in rows if x[5] == "agree")


def report(cfg, store, recs=None, today=None):
    rows = [x for x in results(cfg, store, recs) if x[5] != "both-empty"]
    by_field = {}
    for rec, f, mine, theirs, by, o, how in rows:
        key = f.split(".")[0] if "." in f else f
        by_field.setdefault(key, {}).setdefault(o, 0)
        by_field[key][o] += 1
    order = ["agree", "partial", "differ", "record-only", "read-only", "stale"]
    out = [_mark(cfg), "# Blind double extraction: how the records compare with an independent read", "",
           f"Generated {today or dt.date.today()} by `scribe extract report`. {len({r[0].id for r in rows})} records, "
           f"{len(rows)} field comparisons.", "",
           "- **agree**: the same value. Values are compared by number at the coarser precision; enums and true/false "
           "exactly; text fields loosely (same numbers, or word overlap), so text agreement is weaker evidence.",
           "- **record-only**: the record states it; the second reader found it not stated in the source. The record may "
           "rest on something outside its cites, or add something.",
           "- **differ** and **partial**: the two reads disagree. Each is listed below with its source, for a third look.",
           "", "| field | " + " | ".join(order) + " | agree rate |", "|---|" + "---|" * (len(order) + 1)]
    tot = {}
    for f in sorted(by_field):
        c = by_field[f]
        n = sum(c.values()) - c.get("stale", 0)
        for o, v in c.items():
            tot[o] = tot.get(o, 0) + v
        rate = f"{c.get('agree', 0) / n:.0%}" if n else "–"
        out.append(f"| {f} | " + " | ".join(str(c.get(o, 0)) for o in order) + f" | {rate} |")
    n = sum(tot.values()) - tot.get("stale", 0)
    if n:
        out.append("| **all** | " + " | ".join(str(tot.get(o, 0)) for o in order) + f" | {tot.get('agree', 0) / n:.0%} |")
    counts, adj = adjudication_summary(cfg, store)
    if adj:
        out += ["", "## Adjudicated (a third look at the source, blind to which answer was the record's)", "",
                "| outcome | count | meaning |", "|---|---|---|",
                f"| upheld | {counts.get('upheld', 0)} | the source supports the record |",
                f"| overturned | {counts.get('overturned', 0)} | the source supports the second reader: the record is wrong |",
                f"| both | {counts.get('both', 0)} | the source supports both, or the field's name is ambiguous |",
                f"| neither | {counts.get('neither', 0)} | the source supports neither |",
                f"| split | {counts.get('split', 0)} | the adjudicators disagree: unresolved |", ""]
        for (rid, f), (o, es) in sorted(adj.items()):
            if o in ("overturned", "neither", "split"):
                says = " / ".join(f"{e.get('by')}: {e.get('says', '')[:200]}" for e in es)
                out.append(f"- **{rid} `{f}`: {o}**. {says}")
    bad = [x for x in rows if x[5] in ("differ", "partial", "record-only", "read-only")]
    if bad:
        out += ["", "## Disagreements", "",
                "Each needs a third look **at the source**, not at either reading. Which one does the source support?", ""]
        for rec, f, mine, theirs, by, o, how in bad:
            src = ", ".join(f"`{c.get('path')}:{c.get('lines')}`" for c in rec.cites if isinstance(c, dict)
                            and c.get("old") is not True)
            out += [f"### {rec.id} · `{f}`: {o}", "", f"- record: {_one(mine)}", f"- {by}: {_one(theirs)}",
                    f"- compared {how}" if how else "", f"- source: {src}", ""]
    return "\n".join(x for x in out if x is not None) + "\n"


def _one(v):
    s = json.dumps(v, ensure_ascii=False, default=str) if not isinstance(v, str) else v
    return " ".join(s.split())[:300]


# Adjudication: the third look. For each disagreement on a checkable field (a value, an enum, a true/false), a third
# reader sees the source and the two answers as A and B in a shuffled order, never knowing which is the record's.
# Free-text fields are not adjudicated: two prose readings that differ in wording can't be judged right or wrong
# by "which matches the source", and they are reported as not reproducible instead.

ADJ_RE = re.compile(r"^## (\d+)\. ([A-Z][A-Z0-9]{0,7}-\d+) `([^`]+)` \[(\w+)\]\s*$")
PICKS = ("A", "B", "both", "neither")


def _checkable(cfg, rec, f):
    """Fields whose disagreement means something: values, choices, flags, counts. Free text is only reported."""
    vf = P.values_field(cfg)
    if vf and f.startswith(vf + "."):
        return True
    fs = _spec(cfg, rec, f)
    return fs is not None and (fs.type in ("enum", "bool", "int", "number") or (fs.type == "list" and bool(fs.values)))


def adjudication_packet(cfg, store, recs=None, today=None, seed=0, skip=()):
    import hashlib
    n = int(conf(cfg).get("context") or 12)
    settled = {k for k, (o, _) in adjudications(cfg, store).items() if o in ("upheld", "both")}
    rows, seen = [], set()
    for x in results(cfg, store, recs):
        if x[5] not in ("differ", "record-only", "read-only") or not _checkable(cfg, x[0], x[1]):
            continue
        if x[1] in skip or x[1].split(".")[0] in skip:
            continue
        if (x[0].id, x[1]) in settled:
            continue                      # a third look already found the source supports the record
        key = (x[0].id, x[1], json.dumps(x[3], sort_keys=True, default=str).lower())
        if key in seen:
            continue                      # two readers who read the same thing: one question
        seen.add(key)
        rows.append(x)
    out = [_mark(cfg), "# Adjudication packet: which answer does the source support?", "",
           f"Generated {today or dt.date.today()} by `scribe extract adjudicate`. {len(rows)} item(s).", "",
           "Two readers answered the same question about a source and disagree. For each item, read the source passage "
           "(cited lines marked »; open the file for more if you need it) and write `pick:` A, B, both (the source "
           "supports both, e.g. the same number in two forms, or the question is ambiguous), or neither. Then `says:` "
           "what the source actually says, quoting it. You don't know which answer came from whom; don't try to find "
           "out, and don't open anything under the folders named below.", ""]
    avoid = [str(x) for x in (conf(cfg).get("avoid") or [])]
    if avoid:
        out += ["Don't open: " + ", ".join(f"`{a}`" for a in avoid), ""]
    for k, (rec, f, mine, theirs, by, o, how) in enumerate(rows, 1):
        flip = int(hashlib.sha256(f"{seed}{rec.id}{f}".encode()).hexdigest(), 16) % 2 == 1
        a, b = (theirs, mine) if flip else (mine, theirs)
        vf = P.values_field(cfg)
        if vf and f.startswith(vf + "."):
            name = f[len(vf) + 1:]
            d = P.definitions(cfg, rec).get(name)
            what = f"the value named `{name}`" + (f" ({d})" if d else "")
        else:
            fs = _spec(cfg, rec, f)
            what = f"`{f}`" + (f" ({fs.doc})" if fs and fs.doc else "") + (
                f", one of: {', '.join(map(str, fs.values))}" if fs and fs.values else "")
        out += ["", f"## {k}. {rec.id} `{f}` [{'ba' if flip else 'ab'}]", "", f"Question: {what}.", "",
                f"- **A:** {_one(a if not _empty(a) else 'not stated')}",
                f"- **B:** {_one(b if not _empty(b) else 'not stated')}", "", "Source:"]
        for ci in rec.cites:
            if isinstance(ci, dict) and ci.get("old") is not True:
                out += ["", _cite_head(cfg, ci), "", "```"] + _context(rec, ci, n) + ["```"]
        missing = _absent_roles(cfg, rec) if rec is not None else []
        if missing:
            out += [""] + missing
        out += ["", "pick: ", "says: "]
    return "\n".join(out) + "\n", len(rows)


def adjudication_apply(cfg, store, text, by, today=None, source=""):
    """Turn picks into outcomes for the record: upheld (the source supports the record's answer), overturned (it
    supports the other), both, neither. Logged to `<review>/adjudicate.jsonl`."""
    today = str(today or dt.date.today())
    rows, cur = [], None
    for ln in text.splitlines() + ["## 0. X-0 `x` [ab]"]:
        m = ADJ_RE.match(ln)
        if m:
            if cur and cur["pick"]:
                rows.append(cur)
            cur = {"record": m.group(2), "field": m.group(3), "order": m.group(4), "pick": "", "says": "", "A": None, "B": None}
            continue
        if cur and ln.startswith(("- **A:**", "- **B:**")):
            cur[ln[4]] = ln[8:].strip()
        elif cur and ln.startswith("pick:"):
            cur["pick"] = ln[5:].strip().strip("*").strip()
        elif cur and ln.startswith("says:"):
            cur["says"] = ln[5:].strip()
    out = []
    for r in rows:
        pick = r["pick"].split()[0].rstrip(".,:").upper() if r["pick"] else ""
        pick = {"BOTH": "both", "NEITHER": "neither"}.get(pick, pick)
        if pick not in PICKS:
            continue
        record_is = "A" if r["order"] == "ab" else "B"
        outcome = {"both": "both", "neither": "neither"}.get(pick) or ("upheld" if pick == record_is else "overturned")
        rec = store.by_id.get(r["record"])
        e = {"record": r["record"], "field": r["field"], "outcome": outcome, "says": r["says"], "by": by,
             "date": today, "cites": cite_key(rec) if rec else [], "packet": source}
        if pick in ("A", "B") and r.get(pick) is not None:
            e["value"] = r[pick]          # the answer the source supports, as the packet showed it
        out.append(e)
    if out:
        p = Path(cfg.storage["review"]) / "adjudicate.jsonl"
        with p.open("a", encoding="utf-8") as fh:
            for e in out:
                fh.write(json.dumps(e, ensure_ascii=False) + "\n")
    return out


def adjudications(cfg, store=None):
    """{(record, field): (outcome, [entries])}: one outcome when every adjudicator agrees, else 'split'.
    Entries whose record's cites changed since are dropped (stale)."""
    p = Path(cfg.storage["review"]) / "adjudicate.jsonl"
    groups = {}
    if p.exists():
        for ln in p.read_text(encoding="utf-8").splitlines():
            if not ln.strip():
                continue
            try:
                e = json.loads(ln)
            except json.JSONDecodeError:
                continue
            rec = store.by_id.get(e["record"]) if store is not None else None
            if rec is not None and e.get("cites") != cite_key(rec):
                continue
            latest = groups.setdefault((e["record"], e["field"]), {})
            latest[e.get("by")] = e
    out = {}
    for key, by in groups.items():
        es = list(by.values())
        outs = {e["outcome"] for e in es}
        out[key] = (outs.pop() if len(outs) == 1 else "split", es)
    return out


def settled_on(cfg, rec, f, adj):
    """True when every adjudicator picked an answer equal to what the record says now (after an overturn was applied,
    the reader who agreed with the old value no longer counts as a disagreement)."""
    es = (adj.get((rec.id, f)) or (None, []))[1]
    if not es or any("value" not in e for e in es):
        return False
    now = _one(_mine(cfg, rec, f))
    return all(str(e["value"]).strip().lower() == str(now).strip().lower() for e in es)


def adjudication_summary(cfg, store=None):
    rows = adjudications(cfg, store)
    counts = {}
    for (rid, f), (o, es) in rows.items():
        counts[o] = counts.get(o, 0) + 1
    return counts, rows
