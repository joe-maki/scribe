"""Checks: the built-in structural ones, always on, plus the rules a config declares.

Built-in checks (severity can be changed, or set to "off", under `checks:` in config):
    block-parse, block-orphan, id-duplicate, kind-unknown, kind-prefix,
    field-required, field-type, field-unknown, ref-missing, ref-kind,
    cite-required, cite-forbidden, cite-invalid, cite-unstamped, cite-moved, cite-drifted, cite-unreadable

Config rule types (under `rules:`, keyed by rule id):
    when             {kinds: [...], if: CONDITION, message, severity, lens, why}
                     fires on every record of those kinds where the condition holds
    numbers-in-cite  {kinds: [...], field: NAME, severity}
                     every number in the field (a mapping, list or single value) must appear in the text the
                     record's cites point at now; a record whose cites have drifted is reported, not guessed
    refs-where       {kinds: [...], field: NAME, require: CONDITION, message, severity}
                     every record the field points at must meet the condition (a chain's `open` list holding a
                     ruling that has been ruled, say)
    wording          {kinds: [...], fields: [NAME], match: REGEX, rests_on: CONDITION, message, severity}
                     a flag on interpretive text (see units.py): fires on each unit whose text matches, when some
                     record it rests on meets `rests_on` (or it rests on none). It points at words; it never rewrites
    covers           {kinds: [...], field: NAME, must: CONDITION, message, severity}
                     omission as a set difference: every record on the page (units.page_records) that meets `must`
                     should be named by some unit of `field`

Built-in checks on data pointers (provenance.py): `data-mismatch` (the output file holds another value than the record
states), `data-unreadable`, `data-no-key`, `data-no-value`, `data-invalid`. `read-disagree`: a blind second reader
extracted a different value for a field (extract.py).

Built-in checks on interpretive text: `claim-unreferenced` (a sentence of a claims field that names no record) and
`review-objection` (a reviewer objected to the sentence as it reads now; see review.py).
A cite marked `old: true` holds a figure that was later corrected: numbers-in-cite does not count its text, so a
record that states the old figure fires.

Severities: error, warn, review (a question for a person: rigor, gaps), info.
"""
import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path

from . import blocks, cites, conditions, provenance, units as U

SEVERITIES = ("error", "warn", "review", "info")
BUILTIN = {
    "block-parse": "error", "block-orphan": "error", "id-duplicate": "error",
    "kind-unknown": "error", "kind-prefix": "error",
    "field-required": "error", "field-type": "error", "field-unknown": "warn",
    "ref-missing": "error", "ref-kind": "error",
    "cite-required": "error", "cite-forbidden": "warn", "cite-invalid": "error", "cite-unstamped": "warn",
    "cite-moved": "info", "cite-drifted": "warn", "cite-unreadable": "error", "cite-role-unknown": "warn",
    "claim-unreferenced": "warn", "review-objection": "warn",
    "data-mismatch": "error", "data-unreadable": "error", "data-no-key": "error", "data-no-value": "warn",
    "data-invalid": "error", "read-disagree": "warn",
    "value-undefined": "warn", "value-def-orphan": "warn", "value-def-leaks": "warn",
    "registry-unreadable": "warn",
    "rests-on-changed": "warn", "rests-on-unsound": "warn", "rests-on-pending": "info",
    "case-open": "review",
}
RULE_TYPES = ("when", "numbers-in-cite", "refs-where", "wording", "covers")


@dataclass
class Violation:
    rule: str
    severity: str
    message: str
    record: str = ""
    path: str = ""
    line: int = 0
    lens: str = ""
    why: str = ""

    def as_dict(self):
        return dict(self.__dict__)


class RuleError(Exception):
    pass


def cite_roles(cfg):
    """What a cite's `role` may say, and how a packet labels it: `{role: {label, absent}}` (a bare string is the label)."""
    out = {}
    for k, v in ((cfg.data.get("cite_roles") or {}) if hasattr(cfg, "data") else {}).items():
        out[str(k)] = v if isinstance(v, dict) else {"label": str(v)}
    return out


def validate(cfg):
    """Raise RuleError on a malformed rule, so a config mistake fails before any check runs."""
    for name, sev in cfg.checks.items():
        if name not in BUILTIN:
            raise RuleError(f"checks: unknown built-in check '{name}' (known: {', '.join(BUILTIN)})")
        if sev not in SEVERITIES + ("off",):
            raise RuleError(f"checks.{name}: severity must be one of {SEVERITIES + ('off',)}")
    for i, w in enumerate(((cfg.data.get("review") or {}).get("write_rules") or []) if hasattr(cfg, "data") else []):
        if not isinstance(w, str):
            raise RuleError(f"review.write_rules[{i}] is not a string (an unquoted ': ' inside it makes YAML read a "
                            f"mapping; quote the line): {w!r}")
    for rid, r in cfg.rules.items():
        t = r.get("type")
        if t not in RULE_TYPES:
            raise RuleError(f"rule '{rid}': type must be one of {RULE_TYPES}")
        if r.get("severity", "review") not in SEVERITIES:
            raise RuleError(f"rule '{rid}': severity must be one of {SEVERITIES}")
        for k in r.get("kinds") or []:
            if k not in cfg.kinds:
                raise RuleError(f"rule '{rid}': unknown kind '{k}'")
        if t == "when":
            if "if" not in r:
                raise RuleError(f"rule '{rid}': a `when` rule needs `if`")
            try:
                conditions.check(r["if"])
            except conditions.ConditionError as e:
                raise RuleError(f"rule '{rid}': {e}")
        if t == "numbers-in-cite" and not r.get("field"):
            raise RuleError(f"rule '{rid}': numbers-in-cite needs `field`")
        if t == "refs-where":
            if not r.get("field") or "require" not in r:
                raise RuleError(f"rule '{rid}': refs-where needs `field` and `require`")
            try:
                conditions.check(r["require"])
            except conditions.ConditionError as e:
                raise RuleError(f"rule '{rid}': {e}")
        if t == "wording":
            if not r.get("match"):
                raise RuleError(f"rule '{rid}': a wording rule needs `match` (a regular expression)")
            try:
                re.compile(r["match"])
                if "rests_on" in r:
                    conditions.check(r["rests_on"])
            except (re.error, conditions.ConditionError) as e:
                raise RuleError(f"rule '{rid}': {e}")
        if t == "covers":
            if not r.get("field") or "must" not in r:
                raise RuleError(f"rule '{rid}': covers needs `field` and `must`")
            try:
                conditions.check(r["must"])
            except conditions.ConditionError as e:
                raise RuleError(f"rule '{rid}': {e}")


# A number: an optional sign only where it can't be a hyphen (after a letter or digit, "-" joins a range,
# a date or a name like GPT-4o), comma-grouped thousands, an optional fraction or a bare ".91", an exponent.
# A token followed by ".digit" is part of a version string ("0.9.1") and is not a number.
NUM_RE = re.compile(r"(?<![\w.])(-)?((?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?|\.\d+)([eE][-+]?\d+)?(?!\.?\d)")
_GROUP_RE = re.compile("(?<=\\d)[,\u2009\u202f\u00a0](?=\\d{3}(?!\\d))")


def _norm(text):
    return text.replace("−", "-")


def _tokens(text):
    """(as written, value) for every number in `text`."""
    out = []
    for m in NUM_RE.finditer(_norm(text)):
        sign, body, exp = m.group(1) or "", m.group(2), m.group(3) or ""
        try:
            out.append((m.group(0), Decimal(sign + body.replace(",", "") + exp)))
        except InvalidOperation:
            continue
    return out


def _numbers(value):
    """Numbers stated in a field value: (as written, value) pairs the cited text should contain."""
    if value is None or isinstance(value, bool):
        return []
    if isinstance(value, dict):
        return [n for v in value.values() for n in _numbers(v)]
    if isinstance(value, (list, tuple)):
        return [n for v in value for n in _numbers(v)]
    if isinstance(value, (int, float)):
        s = repr(value) if isinstance(value, float) else str(value)
        return [(s[:-2] if s.endswith(".0") else s, Decimal(s))]
    return _tokens(str(value))


def _haystack(text):
    """Every number value the cited text holds, read both ways where a comma or a thin space could group
    thousands ("1,234" = 1234) or separate numbers ("303,393" = 303 and 393)."""
    t = _norm(text)
    readings = (t, _GROUP_RE.sub("", t), re.sub(r"(?<=\d),(?=\d)", ", ", t))
    return {v for r in readings for _, v in _tokens(r)}


def leaks(values, text):
    """Stated values (from a values map) that appear in `text`, by value. Small whole numbers (≤ 10), 0.5 and 100 are
    left out: they turn up in definitions as thresholds and scales ("p10", "0.5 = no separation")."""
    hay = _haystack(str(text or ""))
    out = []
    for written, v in _numbers(values):
        if v == v.to_integral_value() and (abs(v) <= 10 or v == 100):
            continue
        if v == Decimal("0.5"):
            continue
        if v in hay and written not in out:
            out.append(written)
    return out


def _found(num, hay):
    """Is the number in the cited text, by value? 0.10 = 0.1 = .1, but 12 is not 12.5 and 0.12 is not -0.12."""
    return num[1] in hay


class Checker:
    def __init__(self, cfg, store):
        self.cfg, self.store = cfg, store
        self.out = []
        self._cite_cache = {}

    def sev(self, name):
        return self.cfg.checks.get(name, BUILTIN[name])

    def add(self, name, msg, rec=None, path="", line=0):
        sev = self.sev(name)
        if sev == "off":
            return
        self.out.append(Violation(name, sev, msg, rec.id if rec else "", rec.path if rec else path,
                                  rec.line if rec else line))

    def cite(self, c, rec=None):
        """A cite's state. A relative path is read from the record file's folder, as `stamp` writes it."""
        base = Path(rec.path).parent if rec is not None and rec.path else self.cfg.base
        key = (str(base), repr(sorted(c.items())) if isinstance(c, dict) else repr(c))
        if key not in self._cite_cache:
            self._cite_cache[key] = cites.verify(c, base)
        return self._cite_cache[key]

    def run(self):
        st, cfg = self.store, self.cfg
        for path, ln, why in st.orphans:
            self.add("block-orphan", why, path=path, line=ln)
        for later, first in st.duplicates:
            self.add("id-duplicate", f"id also used at {first.path}:{first.line}", later)
        for why in getattr(st, "registry_errors", []):
            self.add("registry-unreadable", why + ": refs into it can't be checked")
        for rec in st.records:
            self.record(rec)
        for rid, rule in cfg.rules.items():
            kinds = set(rule.get("kinds") or cfg.kinds)
            for rec in st.records:
                if rec.error or rec.kind not in kinds or st.is_tombstone(rec):
                    continue
                if rule["type"] == "when":
                    if conditions.evaluate(rule["if"], rec):
                        msg = rule.get("message") or f"rule {rid} holds"
                        self._rule(rid, rule, msg, rec)
                elif rule["type"] == "numbers-in-cite":
                    self.numbers(rid, rule, rec)
                elif rule["type"] == "refs-where":
                    self.refs_where(rid, rule, rec)
                elif rule["type"] == "wording":
                    self.wording(rid, rule, rec)
                elif rule["type"] == "covers":
                    self.covers(rid, rule, rec)
        self.interpretation()
        from . import extract
        adj = extract.adjudications(cfg, st)
        for rec, f, mine, theirs, by, o, how in extract.results(cfg, st):
            # free text can't be judged right or wrong by matching; an adjudication that upholds the record closes it
            if o == "differ" and extract._checkable(cfg, rec, f) \
                    and adj.get((rec.id, f), ("",))[0] not in ("upheld", "both") \
                    and not extract.settled_on(cfg, rec, f, adj):
                self.add("read-disagree", f"`{f}`: the record says {mine!r}, {by} read {theirs!r} ({how})", rec)
        self.resting()
        self.cases()
        order = {s: i for i, s in enumerate(SEVERITIES)}
        self.out.sort(key=lambda v: (order.get(v.severity, 9), v.path, v.line, v.rule))
        return self.out

    def resting(self):
        """Text that rests on a record changed since it was written, or on a record nothing should rest on."""
        from . import graph as G
        cfg, st = self.cfg, self.store
        g = G.build(cfg, st)
        states = G.edge_states(cfg, g, G.load_stamps(cfg))
        failing = {v.record for v in self.out if v.severity == "error" and v.record}
        for sh in G.shaky(cfg, g, states, failing):
            rec = g.nodes.get(sh.record)
            if rec is None:
                continue
            if len(sh.path) > 1:
                first = sh.path[0].dst
                self.add("rests-on-pending", f"`{sh.path[0].rel}` rests on {first}, which waits on a re-read: "
                                             f"{G.path_str(sh.path)} ({sh.detail or sh.cause + ' is unsound'})", rec)
                continue
            if sh.why == "changed":
                self.add("rests-on-changed", f"`{sh.path[0].rel}` rests on {sh.cause}: {sh.detail}. Re-read the text "
                                             f"against {sh.cause}, fix it if needed, then `scribe ack {sh.record}`", rec)
            else:
                what = "fails a check" if sh.cause in failing else "is marked unsound (superseded, retracted …)"
                self.add("rests-on-unsound", f"`{sh.path[0].rel}` rests on {sh.cause}, which {what}", rec)

    def cases(self):
        """Open cases (clues.py): a suspected error is pending on this record or document. Nothing is wrong yet;
        the next reader is told the text is under investigation."""
        from . import clues as K
        for c in K.open_cases(self.cfg):
            t = c.get("target") or {}
            msg = (f"{c['id']} open ({c.get('class')}, {c.get('stage')}, {len(c.get('clues') or [])} clue(s)) on "
                   f"{t.get('ref')}: `scribe case show {c['id']}`")
            rec = self.store.by_id.get(t.get("record") or "")
            if rec is not None and rec.path:
                self.add("case-open", msg, rec)
            else:
                self.add("case-open", msg, path=t.get("path") or "", line=t.get("line") or 0)

    def _rule(self, rid, rule, msg, rec):
        self.out.append(Violation(rid, rule.get("severity", "review"), msg, rec.id, rec.path, rec.line,
                                  str(rule.get("lens", "")), str(rule.get("why", ""))))

    def record(self, rec):
        cfg, st = self.cfg, self.store
        if rec.error:
            self.add("block-parse", rec.error, rec)
            return
        kind = cfg.kinds.get(rec.kind)
        if not kind:
            self.add("kind-unknown", f"kind '{rec.kind}' is not declared" if rec.kind else "no kind", rec)
            return
        if not rec.id.startswith(kind.id_prefix + "-"):
            self.add("kind-prefix", f"a {kind.id} id starts with {kind.id_prefix}-", rec)
        if st.is_tombstone(rec):
            return
        for name, fs in kind.fields.items():
            v = rec.fields.get(name)
            if fs.required and (v is None or (isinstance(v, (str, list, dict)) and not v)):
                self.add("field-required", f"'{name}' is required", rec)
                continue
            why = fs.check(v, blocks.REF_RE)
            if why:
                self.add("field-type", f"'{name}' {why}", rec)
                continue
            for ref in fs.refs_in(v):
                target = st.by_id.get(ref)
                if not target:
                    self.add("ref-missing", f"'{name}' points at {ref}, which doesn't exist", rec)
                elif fs.kinds and target.kind not in fs.kinds:
                    self.add("ref-kind", f"'{name}' points at {ref}, a {target.kind}; expected "
                                         f"{' or '.join(fs.kinds)}", rec)
        for name in rec.fields:
            if name not in kind.fields:
                self.add("field-unknown", f"'{name}' is not a field of {kind.id}", rec)
        if kind.cite == "required" and not rec.cites:
            self.add("cite-required", f"a {kind.id} needs at least one cite", rec)
        if kind.cite == "none" and rec.cites:
            self.add("cite-forbidden", f"a {kind.id} takes no cites", rec)
        from . import provenance as P
        for d in P.check_record(cfg, rec):
            if d.state != "match":
                self.add(f"data-{d.state}", f"{d.name} = {d.stated or '?'}: {d.note} ({d.path})", rec)
        if P.defs_field(cfg) and kind.fields.get(P.defs_field(cfg)):
            vals, defs = P.stated_values(cfg, rec), P.definitions(cfg, rec)
            bare = [n for n in vals if not str(defs.get(n) or "").strip()]
            if bare:
                self.add("value-undefined", f"no `{P.defs_field(cfg)}` line for {', '.join(map(str, bare))}: say what "
                                            f"each measures, so a reader can't take it for another number", rec)
            for name, text in defs.items():
                leaked = leaks(vals, text)
                if leaked:
                    self.add("value-def-leaks", f"the definition of '{name}' contains stated value(s) {', '.join(leaked)}: "
                                                f"a definition says what is measured, never the result (blind readers see it)", rec)
            orphan = [n for n in defs if n not in vals]
            if orphan:
                self.add("value-def-orphan", f"`{P.defs_field(cfg)}` defines {', '.join(map(str, orphan))}, "
                                             f"which `{P.values_field(cfg)}` doesn't state", rec)
        roles = cite_roles(cfg)
        for c in rec.cites:
            if isinstance(c, dict) and c.get("role") and str(c["role"]) not in roles:
                self.add("cite-role-unknown", f"{c.get('path')}:{c.get('lines')}: role '{c['role']}' is not declared in "
                                              f"`cite_roles` ({', '.join(roles) or 'none declared'})", rec)
            r = self.cite(c, rec)
            where = f"{r.path}:{'-'.join(map(str, r.lines))}" if r.lines else r.path
            if r.state in ("invalid", "unstamped", "moved", "drifted", "unreadable"):
                self.add(f"cite-{r.state}", f"{where}: {r.note}", rec)

    def refs_where(self, rid, rule, rec):
        """Every record that `field` points at must meet `require` (a condition on the target record)."""
        kind = self.cfg.kinds.get(rec.kind)
        fs = kind.fields.get(rule["field"]) if kind else None
        if not fs:
            return
        for ref in fs.refs_in(rec.fields.get(rule["field"])):
            t = self.store.by_id.get(ref)
            if t is None or t.error or conditions.evaluate(rule["require"], t):
                continue
            msg = rule.get("message") or f"'{rule['field']}' points at {ref}, which doesn't meet the rule"
            self._rule(rid, rule, f"{msg}: {ref}", rec)

    def wording(self, rid, rule, rec):
        rx = re.compile(rule["match"])
        cond = rule.get("rests_on")
        for u in U.units(self.cfg, self.store, rec, only=rule.get("fields")):
            hits = list(dict.fromkeys(m.group(0) for m in rx.finditer(u.text)))
            if not hits:
                continue
            if cond is not None and u.rests_on:
                meet = [i for i in u.rests_on if i in self.store.by_id
                        and conditions.evaluate(cond, self.store.by_id[i])]
                if not meet:
                    continue
                tail = f" (rests on {', '.join(meet)})"
            else:
                tail = " (names no record)" if cond is not None else ""
            msg = rule.get("message") or f"rule {rid}"
            words = ", ".join(f'"{h}"' for h in hits)
            self._rule(rid, rule, f"{u.key}: {words}: {msg}{tail}", rec)

    def covers(self, rid, rule, rec):
        named = set()
        for u in U.units(self.cfg, self.store, rec, only=[rule["field"]]):
            named.update(u.rests_on)
        page = U.page_records(self.cfg, self.store, rec) - {rec.id}
        missing = sorted(i for i in page if i not in named and i in self.store.by_id
                         and not self.store.is_tombstone(self.store.by_id[i])
                         and conditions.evaluate(rule["must"], self.store.by_id[i]))
        if missing:
            msg = rule.get("message") or f"'{rule['field']}' leaves out records the page shows"
            self._rule(rid, rule, f"{msg}: {', '.join(missing)}", rec)

    def interpretation(self):
        """Built-in checks on interpretive units: unreferenced claims, and objections to the current wording."""
        from . import review
        for rec in self.store.records:
            if rec.error or self.store.is_tombstone(rec):
                continue
            kind = self.cfg.kinds.get(rec.kind)
            for name, fs in (kind.fields.items() if kind else []):
                if fs.type != "claims":
                    continue
                for i, c in enumerate(rec.fields.get(name) or [], 1):
                    if isinstance(c, dict) and c.get("say") and not c.get("refs"):
                        self.add("claim-unreferenced", f"{rec.id}/{name}/{i} names no record it rests on", rec)
        state = review.State(self.cfg)
        for u in U.all_units(self.cfg, self.store):
            v = state.current(u)
            if v and v["verdict"] not in review.OK:
                why = f": {v['why']}" if v.get("why") else ""
                self.add("review-objection", f"{u.key}: {v['by']} says {v['verdict']} ({v['date']}){why}", u.record)

    def numbers(self, rid, rule, rec):
        value = rec.fields.get(rule["field"])
        if isinstance(value, dict) and rec.data and rule["field"] == provenance.values_field(self.cfg):
            # a value that matches its data pointer is checked against the data itself: the cite needn't hold it
            ok = {d.name for d in provenance.check_record(self.cfg, rec) if d.state == "match"}
            value = {k: v for k, v in value.items() if k not in ok}
        nums = _numbers(value)
        if not nums:
            return
        texts, bad = [], []
        for c in rec.cites:
            if isinstance(c, dict) and c.get("old") is True:
                continue                                   # the figure before a correction: not evidence for now
            r = self.cite(c, rec)
            if r.state in ("clean", "moved", "unstamped") and r.text:
                texts.append(r.text)
            else:
                bad.append(r.path)
        if not texts:
            self._rule(rid, rule, f"cannot check the numbers in '{rule['field']}': no readable cite", rec)
            return
        hay = _haystack("\n".join(texts))
        missing = list(dict.fromkeys(n[0] for n in nums if not _found(n, hay)))
        if missing:
            tail = f" (cites not read: {', '.join(bad)})" if bad else ""
            self._rule(rid, rule, f"'{rule['field']}' states {', '.join(missing)}, not found in the cited "
                                  f"lines{tail}", rec)


def run(cfg, store):
    validate(cfg)
    return Checker(cfg, store).run()
