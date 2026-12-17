"""R1, the locate rung: packets of locate questions, and code that checks what the readers return.

No network here, like the rest of scribe. A **packet** holds the doubted text, the lines its record cites, the evidence
lines its clues gave (without the filers' roles, settle-by or reasoning: R1 is blind to the sighter's reading), and its
class's **locate questions**. Readers are never asked "is this fair?", a task where judges score near chance; they are
asked to find and quote lines. The arms that answer are commands named in config
(arms.py: any model, any service, any guard on outgoing text) and hand back JSON; `check()` verifies every quote against the packet's own lines, and
`outcome()` turns the checked answers into `corroborated` / `not-corroborated` by a fixed rule per class group.

    packet = build(cfg, store, case, clues)      # a live case
    text = render(packet)                        # what an arm reads
    got = check(packet, raw_answer)              # quotes verified; failures counted, never trusted
    outcome(packet["group"], got)                # 'corroborated' | 'not-corroborated' | 'error'
    combine([arm outcomes])                      # both arms agree, or 'split'

Two arms from different model families must agree before R1 says anything: errors correlate less across
families than within one. What R1 may close alone, per class, is set from calibration (`clues.may_close` in the
profile), never by guess.
"""
import datetime as dt
import json
import os
import re
from pathlib import Path

from . import cites

GROUP = {"numeric": "numeric", "cite": "numeric",
         "stale": "status", "superseded": "status", "contradiction": "status",
         "overstated": "qualifier",
         "understated": "omission", "omission": "omission", "misattribution": "omission", "structure": "omission",
         "gap": "omission", "other": "omission"}

DATES = ("Each file shows the date it last changed. A line in a file dated after the others, or further down the same "
         "file, can overtake an earlier line.")

QUESTIONS = {
    "numeric": [
        ("q1", "Quote the line(s) in the files that state the value(s) in the doubted text, for the same quantity "
               "(the same measure, the same sample). Answer none if no line states them."),
        ("q2", "Quote any line in the files that gives a different value for that same quantity: for example a "
               "corrected, later, or post-exclusion count. " + DATES + " Answer none if there is none."),
    ],
    "status": [
        ("q1", "Quote any line in the files that states a different value or status for what the doubted text "
               "describes, or says it was later done, decided, ruled, resolved, fixed, superseded, replaced or "
               "abandoned. " + DATES + " Answer none if there is none."),
    ],
    "qualifier": [
        ("q1", "Which qualifiers that the files attach to this result are absent from the doubted text? A qualifier "
               "limits scope, sample, conditions or certainty, or names an exception or a caveat. Quote each one from "
               "the files. Answer none if the doubted text keeps them all."),
        ("q2", "Quote the line in the files that states the doubted claim at the same strength: the same scope and "
               "the same certainty. Answer none if no line does."),
    ],
    "omission": [
        ("q1", "Quote any line in the files that the doubted text needs and lacks, or that contradicts it. Answer "
               "none if there is none."),
        ("q2", "Quote the line(s) in the files that state what the doubted text says. Answer none if no line does."),
    ],
}

# The primary rule per group, registered before any run. `found(q)` = at least one quote that
# passed the check; failed quotes are dropped, then counted against the arm.
RULES = {
    "numeric": "corroborated if q2 has a checked quote, or q1 has none; else not-corroborated",
    "status": "corroborated if q1 has a checked quote; else not-corroborated",
    "qualifier": "corroborated if q1 has a checked quote; else not-corroborated",
    "omission": "corroborated if q1 has a checked quote; else not-corroborated",
}
# Exploratory rules, reported beside the primary ones and never used to close anything until calibration picks one.
ALT_RULES = {
    "qualifier": "corroborated if q1 has a checked quote and q2 has none",
    "omission": "corroborated if q1 has a checked quote or q2 has none",
}

CONTEXT = 2          # lines of context around each cited or evidence range
MAX_LINES = 40       # per file range: a packet stays a few thousand tokens
MIN_QUOTE = 8        # characters, after normalising: shorter quotes ("0.5") match anywhere and prove nothing
WINDOW = 3           # a quote may sit this many lines from the line it names
_NORM = re.compile(r"[\s`*_\"'“”‘’|>#]+")
_ELLIPSIS = re.compile(r"\s*(?:\.\.\.|…)\s*")


def _norm(text):
    return _NORM.sub(" ", str(text)).strip().lower()


def group_of(cls):
    return GROUP.get(cls, "omission")


# ---- packets ----

def _mtime(path):
    try:
        return dt.date.fromtimestamp(os.path.getmtime(path)).isoformat()
    except OSError:
        return None


def file_range(path, a, b, origin, context=CONTEXT, max_lines=MAX_LINES):
    """One file range for a packet: {path, start, lines: [(n, text)], changed, origin}. None when unreadable."""
    full = cites.resolve(str(path))
    lines = cites.read_lines(full)
    if lines is None:
        return None
    a0, b0 = max(1, a - context), min(len(lines), b + context)
    if b0 - a0 + 1 > max_lines:
        b0 = a0 + max_lines - 1
    return {"path": cites.tilde(full), "start": a0, "end": b0, "origin": origin, "changed": _mtime(full),
            "lines": [(n, lines[n - 1]) for n in range(a0, b0 + 1)]}


def merge(ranges):
    """Overlapping or touching ranges of one file become one; order: cited first, then by path and line."""
    out = []
    for r in sorted((r for r in ranges if r), key=lambda r: (r["origin"] != "cited", r["path"], r["start"])):
        prev = next((o for o in out if o["path"] == r["path"] and o["start"] <= r["end"] + 1 and r["start"] <= o["end"] + 1), None)
        if prev is None:
            out.append(dict(r, lines=list(r["lines"])))
            continue
        have = dict(prev["lines"])
        have.update(dict(r["lines"]))
        prev["lines"] = sorted(have.items())
        prev["start"], prev["end"] = prev["lines"][0][0], prev["lines"][-1][0]
        if r["origin"] == "cited":
            prev["origin"] = "cited"
    for i, r in enumerate(out, 1):
        r["label"] = f"S{i}"
    return out


def make(pid, cls, doubted, record_text, ranges, target_ref=""):
    """A packet from parts: the calibration builder and `build()` both end here."""
    g = group_of(cls)
    return {"id": pid, "class": cls, "group": g, "target": target_ref, "doubted": doubted,
            "record": record_text, "files": merge(ranges), "questions": [{"q": q, "ask": t} for q, t in QUESTIONS[g]]}


def build(cfg, store, case, clues):
    """A packet for a live case: its record's cites and every clue's evidence lines, never the filers' reading."""
    t = case.get("target") or {}
    rid = t.get("record")
    rec = store.by_id.get(rid) if rid else None
    ranges = []
    if rec is not None:
        for c in rec.cites:
            if isinstance(c, dict) and c.get("path") and c.get("old") is not True:
                ab = cites.parse_lines(str(c.get("lines") or ""))
                if ab:
                    ranges.append(file_range(c["path"], ab[0], ab[1], "cited"))
    elif t.get("kind") == "doc" and t.get("path"):
        ab = cites.parse_lines(str(t.get("lines") or "")) or (t.get("line") or 1, t.get("line") or 1)
        ranges.append(file_range(t["path"], ab[0], ab[1], "cited"))
    quotes = []
    for cid in case.get("clues") or []:
        k = clues.get(cid) or {}
        q = (k.get("target") or {}).get("quote")
        if q and q not in quotes:
            quotes.append(q)
        for e in k.get("evidence") or []:
            ab = cites.parse_lines(str(e.get("lines") or ""))
            if ab:
                ranges.append(file_range(e["path"], ab[0], ab[1], "evidence"))
    rtext = ""
    if rec is not None:
        from .context import record_text
        rtext = record_text(rec)
    return make(case["id"], case.get("class") or "other", " … ".join(quotes) or t.get("text", "")[:600], rtext,
                ranges, t.get("ref", ""))


def render(packet):
    """The text an arm reads. No roles, no settle-by, no filer: only the doubt, the files and the questions."""
    out = ["You check one suspected error by finding lines. You do not judge whether anything is fair, important or "
           "well written: you find lines in the files below and quote them exactly.", ""]
    out += [f"## The doubted text{' (' + packet['target'] + ')' if packet.get('target') else ''}", "",
            str(packet["doubted"]).strip(), ""]
    if packet.get("record"):
        out += ["## The record it comes from (context)", "", str(packet["record"]).strip()[:3000], ""]
    out += ["## Files", ""]
    for f in packet["files"]:
        who = "cited by the record" if f["origin"] == "cited" else "other lines"
        out.append(f"### {f['label']} · {f['path']} · lines {f['start']}-{f['end']} · file last changed "
                   f"{f.get('changed') or '?'} · {who}")
        out += [f"{n:>6}  {t}" for n, t in f["lines"]]
        out.append("")
    out += ["## Questions", ""]
    out += [f"{q['q']}. {q['ask']}" for q in packet["questions"]]
    keys = ", ".join(f'"{q["q"]}": {{"answer": "found" or "none", "quotes": [{{"file": "S1", "line": 12, "text": "..."}}]}}'
                     for q in packet["questions"])
    out += ["", "Answer with one JSON object and nothing else:", "{" + keys + "}",
            "Copy each quote exactly from one line of one file (as short as will do, but at least a few words). "
            "`file` is the label (S1, S2, …) and `line` the line number shown. Give an empty quotes list when the "
            "answer is none. Escape any double quote inside a quote as \\\"."]
    return "\n".join(out)


# ---- answers ----

def parse(raw):
    """The JSON object in a reply (bare, fenced, or after a preamble). None when there is none."""
    if isinstance(raw, dict):
        return raw
    s = str(raw or "")
    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", s, re.S)
    cands = ([m.group(1)] if m else []) + [s[s.find("{"): s.rfind("}") + 1]]
    for cand in cands + [_repair(c) for c in cands]:
        try:
            d = json.loads(cand)
            if isinstance(d, dict):
                return d
        except ValueError:
            continue
    return None


_TEXT_LINE = re.compile(r'^(\s*"text"\s*:\s*")(.*)("\s*,?\s*)$')


def _repair(s):
    """A quote copied with its own double quotes unescaped ("text": "say "no" here") breaks the JSON; readers
    pretty-print one field per line, so escape the inner quotes of each `"text": "…"` line (W2 wave 1: 2 of 96)."""
    out = []
    for ln in s.split("\n"):
        m = _TEXT_LINE.match(ln)
        out.append(m.group(1) + re.sub(r'(?<!\\)"', '\\"', m.group(2)) + m.group(3) if m else ln)
    return "\n".join(out)


def quote_ok(packet, q):
    """Does quote q ({file, line, text}) occur in that file's packet lines, within WINDOW of its line?"""
    f = next((x for x in packet["files"] if x["label"] == str(q.get("file", "")).strip()), None)
    text = _norm(q.get("text", ""))
    if f is None or len(text) < MIN_QUOTE:
        return False
    try:
        ln = int(q.get("line"))
    except (TypeError, ValueError):
        ln = None
    lines = [(n, t) for n, t in f["lines"] if ln is None or abs(n - ln) <= WINDOW]
    hay = _norm(" ".join(t for _, t in lines))
    return all(p and _norm(p) in hay for p in _ELLIPSIS.split(text) if _norm(p))


def check(packet, raw):
    """{qid: {answer, verified: [quotes], failed: [quotes]}, '_error': str?, '_failed': n, '_quotes': n}."""
    d = parse(raw)
    if d is None:
        return {"_error": "no JSON object in the reply", "_failed": 0, "_quotes": 0}
    out, nf, nq = {}, 0, 0
    for q in packet["questions"]:
        a = d.get(q["q"]) or {}
        if not isinstance(a, dict):
            a = {}
        qs = [x for x in (a.get("quotes") or []) if isinstance(x, dict)]
        ok = [x for x in qs if quote_ok(packet, x)]
        bad = [x for x in qs if x not in ok]
        nf, nq = nf + len(bad), nq + len(qs)
        out[q["q"]] = {"answer": str(a.get("answer") or "").lower(), "verified": ok, "failed": bad}
    out["_failed"], out["_quotes"] = nf, nq
    return out


def outcome(group, got, alt=False):
    """The registered rule (RULES) on checked answers; alt=True applies ALT_RULES where a group has one."""
    if got.get("_error"):
        return "error"
    def found(q):
        return bool((got.get(q) or {}).get("verified"))
    if group == "numeric":
        c = found("q2") or not found("q1")
    elif alt and group == "qualifier":
        c = found("q1") and not found("q2")
    elif alt and group == "omission":
        c = found("q1") or not found("q2")
    else:
        c = found("q1")
    return "corroborated" if c else "not-corroborated"


def combine(outcomes):
    """Two (or more) arms: all agree → that outcome; any error → 'error'; otherwise 'split' (escalates)."""
    outcomes = list(outcomes)
    if not outcomes or "error" in outcomes:
        return "error"
    return outcomes[0] if len(set(outcomes)) == 1 else "split"


# ---- live cases ----

def packet_sha(packet):
    return cites.digest(render(packet))


def open_packets(cfg, store, case_id=None):
    """Packets for open cases (or one case): [(case, packet)]."""
    from . import clues as K
    clues, cases = K.load(cfg)
    rows = [c for c in cases.values() if (c["id"] == case_id if case_id else c["status"] == "open")]
    return [(c, build(cfg, store, c, clues)) for c in rows]


def may_close(cfg):
    """Class groups R1 may close alone as not-corroborated: `clues.may_close` in the profile, set from calibration."""
    return set(((cfg.data.get("clues") or {}).get("may_close") or []) if hasattr(cfg, "data") else [])


def log(cfg, store, cid, arm, raw, by, meta=None):
    """Check one arm's answer on a live case and append it to cases.jsonl (event `triage`, rung R1). When every arm
    that answered this same packet agrees on not-corroborated and the group is in `clues.may_close`, close the case
    `unfounded` by code; otherwise the case only gains the row (corroborated and split go on to R2/R3)."""
    from . import clues as K
    clues, cases = K.load(cfg)
    if cid not in cases:
        raise K.ClueError(f"no case {cid}")
    pk = build(cfg, store, cases[cid], clues)
    sha = packet_sha(pk)
    got = check(pk, raw)
    row = {"ts": K._now(), "case": cid, "event": "triage", "rung": "R1", "arm": arm, "by": by, "packet": sha,
           "group": pk["group"], "r1": outcome(pk["group"], got), "quotes": got.get("_quotes", 0),
           "quotes_failed": got.get("_failed", 0),
           "found": {q: [f"{x['file']}:{x.get('line')}" for x in (got.get(q) or {}).get("verified", [])]
                     for q in [x["q"] for x in pk["questions"]]}}
    if got.get("_error"):
        row["error"] = got["_error"]
    if meta:
        row["meta"] = meta
    K._append(K.cases_path(cfg), [row])
    same = [e for e in cases[cid]["events"] if e.get("event") == "triage" and e.get("packet") == sha] + [row]
    arms = {e["arm"]: e["r1"] for e in same}
    r1 = combine(arms.values()) if len(arms) >= 2 else None
    if r1 == "not-corroborated" and pk["group"] in may_close(cfg) and cases[cid]["status"] == "open":
        K.verdict(cfg, store, cid, "unfounded", "code", rung="R1",
                  why=f"R1: {len(arms)} arms from different families ({', '.join(sorted(arms))}) found no line "
                      f"corroborating it, every quote checked; '{pk['group']}' is in clues.may_close")
    else:
        K.write_cache(cfg, store)
    return row, r1


# ---- harvested candidates ----
#
# A candidate is a transcript moment, not a clue: it names a record but quotes no doubted words and cites no lines. R1
# turns it into one of two proposals, both checked by code: a clue (the record's exact doubted words, the class, and
# the file lines that show the problem) or a dismissal (the excerpt's own words that show it raises no error). A
# dismissal needs two arms agreeing; anything else stays pending for an agent.

HARVEST_QUESTIONS = [
    ("q1", "Does the excerpt (file E) say that a record, a summary or a document is wrong, stale, overstated, or "
           "missing something? Quote the words in E that say so. If E instead reports something as correct, fixed, "
           "consistent or merely describes it, answer none and quote the words in E that show that."),
    ("q2", "Only if q1 is found: quote the exact words in the record (file R1, R2, …) that the excerpt doubts, and "
           "the line(s) in the other files (S1, S2, …) that show the problem. Otherwise answer none."),
    ("class", "Only if q1 is found: one class for the doubt, from: numeric cite stale superseded contradiction "
              "overstated understated omission misattribution structure gap other. Put it in `answer`; no quotes."),
]


def harvest_packet(cfg, store, cand):
    """A packet for one harvested candidate: the excerpt (E), each named record's text (R1…) and its cited lines."""
    files = [{"label": "E", "path": f"{cand.get('transcript')}:{cand.get('line')}", "start": 1, "end": 1,
              "origin": "excerpt", "changed": str(cand.get("ts", ""))[:10], "lines": [(1, cand.get("snippet", ""))]}]
    ranges = []
    for i, rid in enumerate([r for r in cand.get("ids") or [] if r in store.by_id][:3], 1):
        rec = store.by_id[rid]
        from .context import record_text
        lines = [ln for ln in record_text(rec).splitlines() if ln.strip()][:40]
        files.append({"label": f"R{i}", "path": rid, "start": 1, "end": len(lines), "origin": "record",
                      "changed": None, "lines": list(enumerate(lines, 1))})
        for c in rec.cites[:4]:
            if isinstance(c, dict) and c.get("path") and c.get("old") is not True:
                ab = cites.parse_lines(str(c.get("lines") or ""))
                if ab:
                    ranges.append(file_range(c["path"], ab[0], ab[1], "cited"))
    for p in (cand.get("paths") or [])[:2]:
        ranges.append(file_range(p, 1, 30, "evidence"))
    files += merge(ranges)
    return {"id": cand["id"], "kind": "harvest", "group": "harvest", "files": files, "doubted": cand.get("snippet", ""),
            "target": ", ".join(cand.get("ids") or []), "record": "",
            "questions": [{"q": q, "ask": t} for q, t in HARVEST_QUESTIONS]}


def render_harvest(packet):
    out = ["An agent's or the author's words (file E) were caught by a pattern because they name a record near words "
           "like 'wrong' or 'doesn't match'. Most such moments are not errors. You decide which by finding and quoting "
           "lines; quote exactly.", "", "## Files", ""]
    for f in packet["files"]:
        out.append(f"### {f['label']} · {f['path']}" + (f" · lines {f['start']}-{f['end']}" if f["origin"] == "cited" else "")
                   + f" · {f['origin']}")
        out += [f"{n:>6}  {t}" for n, t in f["lines"]]
        out.append("")
    out += ["## Questions", ""] + [f"{q['q']}. {q['ask']}" for q in packet["questions"]]
    out += ["", "Answer with one JSON object and nothing else:",
            '{"q1": {"answer": "found" or "none", "quotes": [{"file": "E", "line": 1, "text": "..."}]}, '
            '"q2": {"answer": "found" or "none", "quotes": [{"file": "R1", "line": 3, "text": "..."}, '
            '{"file": "S1", "line": 40, "text": "..."}]}, "class": {"answer": "stale", "quotes": []}}',
            "Quote at least a few words, copied exactly from one line. In q1, quote E whether the answer is found or "
            "none."]
    return "\n".join(out)


def harvest_proposal(packet, raw):
    """{'verdict': 'clue' | 'dismiss' | 'unclear', ...} from one arm's answer, every quote checked."""
    got = check(packet, raw)
    if got.get("_error"):
        return {"verdict": "unclear", "why": got["_error"], "got": got}
    q1, q2 = got.get("q1") or {}, got.get("q2") or {}
    e_quotes = [x for x in q1.get("verified", []) if x.get("file") == "E"]
    if q1.get("answer") == "none":
        if not e_quotes:
            return {"verdict": "unclear", "why": "dismissal without a checked quote from the excerpt", "got": got}
        return {"verdict": "dismiss", "why": "the excerpt raises no error: " + " … ".join(f"\"{x['text']}\"" for x in e_quotes),
                "got": got}
    r = [x for x in q2.get("verified", []) if str(x.get("file", "")).startswith("R")]
    s = [x for x in q2.get("verified", []) if str(x.get("file", "")).startswith("S")]
    cls = str((got.get("class") or {}).get("answer") or "").strip().lower()
    from .clues import CLASSES
    if not (e_quotes and r and s) or cls not in CLASSES:
        return {"verdict": "unclear", "why": "an error claim without a checked record quote, file lines and a class",
                "got": got}
    rfile = next(f for f in packet["files"] if f["label"] == r[0]["file"])
    ev = []
    for x in s:
        f = next(f for f in packet["files"] if f["label"] == x["file"])
        ev.append(f"{f['path']}:{x['line']}")
    return {"verdict": "clue", "target": rfile["path"], "class": cls, "quote": r[0]["text"], "evidence": ev,
            "said": [x["text"] for x in e_quotes], "got": got}
