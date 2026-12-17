"""A small condition language over one record, for rules and view filters.

A condition is a mapping:
- combinators: `{all: [c, ...]}`, `{any: [c, ...]}`, `{not: c}`;
- a test: `{field: NAME, OP: VALUE, ...}`; several ops in one test must all hold.

NAME is a field of the record, or one of: `id`, `kind`, `headline`, `body`, `cite.count`, `cite.paths`, `cite.roles`
(the `role` of each cite that has one, e.g. a prediction written before the result).

Ops:
    eq, ne          equal / not equal
    in, nin         value is / is not in the given list
    contains        a list holds the value, or a string holds the substring (case-insensitive)
    present         true: the field is set and not empty; false: it is missing or empty
    missing         the reverse of present
    matches         a regular expression search on the text of the value
    gt, gte, lt, lte  numeric comparison
    all_match       every item of a list (or the one value) matches one of the given globs
    any_match       at least one item matches one of the given globs
    len_gte, len_lte  length of a list or string
"""
import fnmatch
import os
import re

OPS = {"eq", "ne", "in", "nin", "contains", "present", "missing", "matches", "gt", "gte", "lt", "lte",
       "all_match", "any_match", "len_gte", "len_lte"}


class ConditionError(Exception):
    pass


def value_of(rec, name):
    if name == "id":
        return rec.id
    if name == "kind":
        return rec.kind
    if name == "headline":
        return rec.headline
    if name == "body":
        return rec.body
    if name == "cite.count":
        return len(rec.cites)
    if name == "cite.paths":
        return [str(c.get("path", "")) for c in rec.cites if isinstance(c, dict)]
    if name == "cite.roles":
        return [str(c["role"]) for c in rec.cites if isinstance(c, dict) and c.get("role") and c.get("old") is not True]
    return rec.fields.get(name)


def _empty(v):
    return v is None or (isinstance(v, (str, list, dict, tuple)) and len(v) == 0)


def _as_list(v):
    return v if isinstance(v, (list, tuple)) else ([] if v is None else [v])


def _glob_hit(item, globs):
    s = os.path.expanduser(str(item))
    return any(fnmatch.fnmatch(s, os.path.expanduser(g)) or fnmatch.fnmatch(str(item), g) for g in globs)


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _test(op, v, arg):
    if op == "eq":
        return v == arg
    if op == "ne":
        return v != arg
    if op == "in":
        return v in (arg or [])
    if op == "nin":
        return v not in (arg or [])
    if op == "contains":
        if isinstance(v, (list, tuple)):
            return arg in v
        return v is not None and str(arg).lower() in str(v).lower()
    if op == "present":
        return (not _empty(v)) == bool(arg)
    if op == "missing":
        return _empty(v) == bool(arg)
    if op == "matches":
        return v is not None and re.search(str(arg), str(v)) is not None
    if op in ("gt", "gte", "lt", "lte"):
        a, b = _num(v), _num(arg)
        if a is None or b is None:
            return False
        return {"gt": a > b, "gte": a >= b, "lt": a < b, "lte": a <= b}[op]
    if op in ("all_match", "any_match"):
        items = _as_list(v)
        globs = _as_list(arg)
        if not items:
            return False
        hits = [_glob_hit(i, globs) for i in items]
        return all(hits) if op == "all_match" else any(hits)
    if op in ("len_gte", "len_lte"):
        n = 0 if v is None else len(v) if isinstance(v, (str, list, dict, tuple)) else 1
        return n >= arg if op == "len_gte" else n <= arg
    raise ConditionError(f"unknown op '{op}'")


def check(cond):
    """Raise ConditionError when a condition is malformed (run at config load, so a typo fails early)."""
    if not isinstance(cond, dict) or not cond:
        raise ConditionError(f"a condition must be a non-empty mapping, got {cond!r}")
    if "all" in cond or "any" in cond:
        key = "all" if "all" in cond else "any"
        if len(cond) != 1 or not isinstance(cond[key], list):
            raise ConditionError(f"`{key}` takes a list and stands alone")
        for c in cond[key]:
            check(c)
        return
    if "not" in cond:
        if len(cond) != 1:
            raise ConditionError("`not` stands alone")
        check(cond["not"])
        return
    if "field" not in cond:
        raise ConditionError(f"a test needs `field`: {cond!r}")
    ops = set(cond) - {"field"}
    if not ops:
        raise ConditionError(f"a test needs an op: {cond!r}")
    bad = ops - OPS
    if bad:
        raise ConditionError(f"unknown op(s) {sorted(bad)} (known: {sorted(OPS)})")


def evaluate(cond, rec):
    if "all" in cond:
        return all(evaluate(c, rec) for c in cond["all"])
    if "any" in cond:
        return any(evaluate(c, rec) for c in cond["any"])
    if "not" in cond:
        return not evaluate(cond["not"], rec)
    v = value_of(rec, cond["field"])
    return all(_test(op, v, arg) for op, arg in cond.items() if op != "field")
