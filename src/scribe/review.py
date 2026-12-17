"""Review of interpretive text: packets for a reviewer or a writer, a log of verdicts, and what the log says.

A review never edits a record. A reviewer (the author, or a model named `model:NAME`) marks each sentence; the
verdict is logged against the sentence's exact wording (units.Unit: record, field, sha). Change the wording and the
sentence is unreviewed again, as a changed source passage makes a cite drift. The authority's verdict (config
`review.authority`, default `author`) outranks every other reviewer's.

Config (top-level `review:`), all optional:

    review:
      authority: author
      verdicts: [ok, overstated, understated, wrong, omits, unclear]
      ok: [ok]                                  # the verdicts that pass
      mark: "<!-- generated -->"                # first line of every packet, so search tools can skip packets
      quote_lines: 6                            # cited lines quoted per record in a packet
      show: [certainty, evidence, n, scope, status]   # fields shown for each record a sentence rests on
      write_rules: ["...", ...]                 # rules printed in a writer's packet

The log is `<storage.review>/log.jsonl`, one verdict per line.
"""
import datetime as dt
import json
import re
from pathlib import Path

from . import cites, rules as RU, units as U

VERDICTS = ["ok", "overstated", "understated", "wrong", "omits", "unclear"]
OK = {"ok"}
WIDTH = 220          # a quoted line is cut here: wide table rows carry the number early
HEAD_RE = re.compile(r"^## (\d+)\. (\S+) \[(\w+)\]\s*$")
FIELD_RE = re.compile(r"^(verdict|why):\s*(.*)$")


def conf(cfg):
    return (cfg.data.get("review") or {}) if hasattr(cfg, "data") else {}


def log_path(cfg):
    return Path(cfg.storage["review"]) / "log.jsonl"


class State:
    """The review log, read once."""

    def __init__(self, cfg):
        c = conf(cfg)
        self.authority = c.get("authority", "author")
        self.ok = set(c.get("ok") or OK)
        self.entries = []
        p = log_path(cfg)
        if p.exists():
            for ln in p.read_text(encoding="utf-8").splitlines():
                if ln.strip():
                    try:
                        self.entries.append(json.loads(ln))
                    except json.JSONDecodeError:
                        continue
        self.by_unit = {}
        for e in self.entries:
            self.by_unit.setdefault((e.get("record"), e.get("field"), e.get("sha")), []).append(e)

    def for_unit(self, u):
        return self.by_unit.get((u.record.id, u.field, u.sha), [])

    def current(self, u):
        """The verdict that stands for this exact wording: the authority's latest, else anyone's latest."""
        es = self.for_unit(u)
        mine = [e for e in es if e.get("by") == self.authority]
        pick = mine or es
        return pick[-1] if pick else None

    def mark(self, u):
        """A short mark for a page: ✓ reviewed, ⚑ objection, or '' (unreviewed)."""
        v = self.current(u)
        if not v:
            return ""
        who = "" if v.get("by") == self.authority else f" ({v.get('by')})"
        if v["verdict"] in self.ok:
            return f"✓ {v.get('by')} {v.get('date')}" if not who else f"✓{who}"
        return f"⚑ {v['verdict']}{who}"


def _lint(cfg, store, rec):
    """Wording-rule hits on this record, by unit key: {key: [message]}."""
    out = {}
    chk = RU.Checker(cfg, store)
    for rid, rule in cfg.rules.items():
        if rule.get("type") == "wording" and rec.kind in set(rule.get("kinds") or cfg.kinds):
            chk.wording(rid, rule, rec)
    for v in chk.out:
        key, _, msg = v.message.partition(": ")
        out.setdefault(key, []).append(f"{v.rule}: {msg}")
    return out


def _highlight(text, hits):
    for h in sorted(set(hits), key=len, reverse=True):
        text = re.sub(r"(?<![\w⚑])" + re.escape(h) + r"(?!\w)", f"**⚑{h}**", text)
    return text


def _quoted(rec, cite, n):
    base = Path(rec.path).parent if rec.path else None
    r = cites.verify(cite, base)
    where = f"{cite.get('path')}:{cite.get('lines')}" if isinstance(cite, dict) else str(cite)
    if not r.text:
        return [f"  - `{where}` ({r.state}: {r.note})"]
    lines = [ln.strip() for ln in r.text.split("\n") if ln.strip()]
    lines = [ln if len(ln) <= WIDTH else ln[:WIDTH] + " …" for ln in lines]
    more = f"  \n    > … ({len(lines) - n} more lines)" if len(lines) > n else ""
    old = " (the figure before a correction)" if isinstance(cite, dict) and cite.get("old") is True else ""
    body = "\n".join(f"    > {ln.strip()}" for ln in lines[:n])
    return [f"  - `{where}`{old} ({r.state}):", body + more]


def _record_block(cfg, store, rid, show, n, quote=True, where=None):
    t = store.by_id.get(rid)
    if not t:
        return [f"- {rid} (missing)"]
    kind = cfg.kinds.get(t.kind)
    vals = []
    for f in (show if where is None else []):
        v = t.fields.get(f)
        if v in (None, "", [], {}):
            continue
        fs = kind.fields.get(f) if kind else None
        vals.append(str(fs.label(v)) if fs is not None and fs.labels else f"{f}: {v}")
    out = [f"- **{t.id}** ({t.kind}) · {t.headline}" + (f"  \n  " + " · ".join(vals) if vals else "")]
    if quote and where is None:
        for c in t.cites[:2]:
            out += _quoted(t, c, n)
    elif quote:
        out.append(f"  - (fields and cited lines shown at {where})")
    return out


def packet(cfg, store, rec, mode="review", wide=False, today=None):
    """A markdown packet for one record's interpretive text. mode: review (verdict slots) or write (a brief)."""
    c = conf(cfg)
    today = today or dt.date.today()
    show = c.get("show") or ["status"]
    n = int(c.get("quote_lines") or 6)
    recs = [rec]
    page = U.page_records(cfg, store, rec)
    if wide:
        recs += [store.by_id[i] for i in sorted(page - {rec.id}) if i in store.by_id]
    lint = {}
    for r in recs:
        lint.update(_lint(cfg, store, r))
    out = [c.get("mark", "<!-- generated -->"),
           f"# {'Review' if mode == 'review' else 'Writing'} packet: {rec.id} · {rec.headline}", "",
           f"Generated {today} by `scribe review packet {rec.id}`."]
    if mode == "review":
        verdicts = c.get("verdicts") or VERDICTS
        out += ["",
                "For each sentence below: read it against the records it rests on and their quoted source lines, then fill "
                f"in `verdict:` ({' · '.join(verdicts)}) and, when it isn't ok, a `why:` that quotes the record or source "
                "line that decides it. Mark; don't rewrite. ⚑ words are what the wording rules flagged: a pointer, not a "
                "verdict. Then run `scribe review apply THIS-FILE --by NAME`.", "",
                "- **overstated**: firmer, broader or more settled than the records (a dropped 'on one chapter', "
                "'partly' turned into 'turned out')", "- **understated**: weaker or narrower than the records",
                "- **wrong**: the records say otherwise", "- **omits**: leaves out something that changes the reading",
                "- **unclear**: can't tell from what is shown"]
    else:
        rules = c.get("write_rules") or []
        out += ["", "Write or revise the interpretive text of this record **from the records and quoted lines below**, "
                "not from an earlier wording or a reviewer's suggestion."] + ([""] + [f"- {r}" for r in rules] if rules else [])
    state = State(cfg)
    shown = {}               # record id → the section that quoted it first: each record is quoted once
    k = 0
    for r in recs:
        for u in U.units(cfg, store, r):
            k += 1
            hits = [m for msg in lint.get(u.key, []) for m in re.findall(r'"([^"]+)"', msg.split(" (rests on")[0])]
            out += ["", f"## {k}. {u.key} [{u.sha}]", "", "> " + _highlight(u.text, hits).replace("\n", "\n> ")]
            if lint.get(u.key):
                out += [""] + [f"⚑ {m}" for m in lint[u.key]]
            prev = state.current(u)
            if prev:
                out += ["", f"_Already reviewed: {prev['by']} said {prev['verdict']} on {prev['date']}._"]
            w, cnt = U.weakest(cfg, store, u.rests_on)
            if w:
                fs = _certainty_spec(cfg, store, u.rests_on)
                out += ["", f"Weakest grade it rests on: **{fs.label(w) if fs else w}** ({cnt} graded record(s))"]
            out += ["", "Rests on:"]
            for rid in u.refs or [r.id]:
                out += _record_block(cfg, store, rid, show, n, where=shown.get(rid))
                shown.setdefault(rid, f"§{k}")
            via = [i for i in u.rests_on if i not in u.refs and i in store.by_id]
            if via:
                out += ["", "Through them (headline and grade only; open the record for its lines):"]
                for rid in via:
                    t = store.by_id[rid]
                    gf = U.grade_field(cfg)
                    fs = cfg.kinds[t.kind].fields.get(gf) if gf else None
                    g = f" · {fs.label(t.fields.get(gf))}" if fs is not None and t.fields.get(gf) else ""
                    out.append(f"- {t.id} · {t.headline}{g}")
            if mode == "review":
                out += ["", "verdict: ", "why: "]
    named = {i for r in [rec] for u in U.units(cfg, store, r) for i in u.rests_on}
    left = sorted(i for i in page - named - {rec.id} if i in store.by_id and not store.is_tombstone(store.by_id[i]))
    if left:
        out += ["", "## Records on the page that no sentence names", "",
                "Is anything here needed for a fair reading? If so, mark the sentence that should carry it `omits`."
                if mode == "review" else "Each is on the page but named by no sentence. Leave one out only on purpose.", ""]
        for rid in left:
            out += _record_block(cfg, store, rid, show, n, quote=False)
    return "\n".join(out) + "\n"


def _certainty_spec(cfg, store, ids):
    f = U.grade_field(cfg)
    for i in ids:
        t = store.by_id.get(i)
        k = cfg.kinds.get(t.kind) if t else None
        if k and f in k.fields:
            return k.fields[f]
    return None


def parse_packet(text):
    """[(unit key, sha, verdict, why)] for every unit with a verdict filled in."""
    out, cur = [], None
    for ln in text.splitlines():
        m = HEAD_RE.match(ln)
        if m:
            if cur and cur[2]:
                out.append(tuple(cur))
            cur = [m.group(2), m.group(3), "", ""]
            continue
        f = FIELD_RE.match(ln)
        if f and cur:
            if f.group(1) == "verdict":
                cur[2] = f.group(2).strip().lower()
            else:
                cur[3] = f.group(2).strip()
    if cur and cur[2]:
        out.append(tuple(cur))
    return out


def apply(cfg, store, text, by, today=None, source=""):
    """Log the verdicts filled in a packet. Returns (logged, problems)."""
    c = conf(cfg)
    verdicts = set(c.get("verdicts") or VERDICTS)
    today = str(today or dt.date.today())
    units = {}
    for u in U.all_units(cfg, store):
        units.setdefault(u.key, u)
    logged, problems = [], []
    for key, sha, verdict, why in parse_packet(text):
        if verdict not in verdicts:
            problems.append(f"{key}: verdict '{verdict}' is not one of {sorted(verdicts)}")
            continue
        rid, fld, idx = key.split("/", 2) if key.count("/") >= 2 else (key, "", "0")
        u = units.get(key)
        if u is None or u.sha != sha:
            problems.append(f"{key}: the sentence changed since the packet was made; logged against the wording "
                            f"that was reviewed ({sha})")
        logged.append({"record": rid, "field": fld, "index": int(idx) if idx.isdigit() else 0, "sha": sha,
                       "verdict": verdict, "why": why, "by": by, "date": today, "packet": source})
    if logged:
        p = log_path(cfg)
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a", encoding="utf-8") as fh:
            for e in logged:
                fh.write(json.dumps(e, ensure_ascii=False) + "\n")
    return logged, problems


def status(cfg, store, recs=None):
    """Per record: (units, reviewed ok by the authority, objections, unreviewed)."""
    state = State(cfg)
    out = {}
    for u in U.all_units(cfg, store, recs):
        row = out.setdefault(u.record.id, [0, 0, 0, 0])
        row[0] += 1
        v = state.current(u)
        if not v:
            row[3] += 1
        elif v["verdict"] in state.ok and v.get("by") == state.authority:
            row[1] += 1
        elif v["verdict"] not in state.ok:
            row[2] += 1
        else:
            row[3] += 1                      # ok from a non-authority reviewer: still unreviewed by the authority
    return out


def stats(cfg):
    """What the log measures: each reviewer against the authority on the same wording, and how revisions fared."""
    state = State(cfg)
    auth = state.authority
    ok = state.ok
    out = {"reviewers": {}, "revisions": {"revised_after_objection": 0, "revision_objected_again": 0,
                                          "revision_ok": 0}}
    for key, es in state.by_unit.items():
        a = [e for e in es if e.get("by") == auth]
        if not a:
            continue
        a_bad = a[-1]["verdict"] not in ok
        for e in es:
            who = e.get("by")
            if who == auth:
                continue
            r = out["reviewers"].setdefault(who, {"both_flag": 0, "both_ok": 0, "false_flag": 0, "missed": 0})
            r_bad = e["verdict"] not in ok
            r["both_flag" if a_bad and r_bad else "both_ok" if not a_bad and not r_bad else
              "false_flag" if r_bad else "missed"] += 1
    for r in out["reviewers"].values():
        flagged = r["both_flag"] + r["false_flag"]
        bad = r["both_flag"] + r["missed"]
        r["precision"] = round(r["both_flag"] / flagged, 2) if flagged else None
        r["recall"] = round(r["both_flag"] / bad, 2) if bad else None
    # A revision: an objection to one wording, then the first verdict (by anyone) on a later wording of the same slot.
    # Log order breaks date ties, so a same-day review, rewrite and re-review count in the order they happened.
    by_slot = {}
    for e in state.entries:
        by_slot.setdefault((e.get("record"), e.get("field"), e.get("index")), []).append(e)
    checked = out["revisions"]["checked_by"] = {}
    for es in by_slot.values():
        es = sorted(es, key=lambda e: e.get("date", ""))
        counted = set()                                     # each objected wording counts once, however many objected
        for i, prev in enumerate(es):
            if prev["verdict"] in ok or prev["sha"] in counted:
                continue
            nxt = next((e for e in es[i + 1:] if e["sha"] != prev["sha"]), None)
            if nxt is None:
                continue
            counted.add(prev["sha"])
            out["revisions"]["revised_after_objection"] += 1
            key = "revision_objected_again" if nxt["verdict"] not in ok else "revision_ok"
            out["revisions"][key] += 1
            c = checked.setdefault(nxt.get("by"), {"revision_ok": 0, "revision_objected_again": 0})
            c[key] += 1
    return out
