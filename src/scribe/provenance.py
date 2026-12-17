"""Provenance: how far each stated value is from the data, rechecked by code every time.

A record may carry data pointers (the reserved header key `data:`), each saying where one stated value lives in an output
file the experiment wrote:

    data:
    - name: auc                         # the entry of the values field it backs (config `provenance.values`)
      path: ../work/x/summary_w0.json   # relative paths read from the record file's folder, as cites are
      key: headline.hedge_in.auc        # JSON: a dotted path, or a list of keys/indexes when a key holds dots or spaces
      scale: 100                        # optional: multiply the data value first (0.64 → 64 for a stated "64%")
    - name: n_windows
      path: ../work/x/rows.jsonl        # JSONL / CSV / TSV: pick the row whose fields equal `row`, then `key` is the column
      row: {model: opus}
      key: auc
    - name: total
      path: ../work/x/rows.csv
      count: {split: dev}               # or count the rows that match (no key)

A pointer may also recompute a value from rows with one declared operation, where the experiment wrote rows but only its
report holds the summary:

    - name: human_median
      path: ../work/x/per_doc/*.json    # a glob: each file is one row (or a list of rows); `_file` holds its stem
      at: docs                          # JSON only: the key path to the list of rows inside the file
      where: {source: human}            # keep the rows whose fields equal these (optional)
      agg: median                       # count | sum | mean | median | min | max
      col: q_rate                       # the column (not for count)
    - name: questions
      path: ../work/x/audit.json
      key: [w4, q_sent]
      times: {key: [w4, sents]}         # or `over:`: multiply / divide by a second pointer (same path unless it gives one)

These are arithmetic the record declares and code repeats, every check: a value is never computed into a record.

Value names say what they measure only when someone writes it down. `provenance.defs` names a map field holding one
line per value name (`human_low: lower edge of the human p10–p90 band, per 1k words`); a value without one is flagged, and
blind readers are shown the definitions, so two reads of one source mean the same quantity.

The stated value (the record's values field at `name`) matches when it equals the data value rounded to the precision it is
stated in: "0.12" matches 0.1204, "64%" matches 0.6402 with scale 100, "1,006" matches 1006. A value with no pointer is only
as good as the document it was copied from.

Trust, per record (`trust` column): how many stated values were rechecked against data, how many are only found in a cited
report line, how many are found nowhere; and, when blind double reads exist (extract.py), how many fields two independent
readers agreed on.

Config:

    provenance:
      values: numbers                 # the map field holding stated values, by name
      defs: numbers_what              # optional: the map field defining each value name, in one line
"""
import csv
import glob
import json
import os
import statistics
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from . import cites


@dataclass
class DataCheck:
    name: str
    state: str           # match | mismatch | unreadable | no-key | no-value | invalid
    stated: str = ""
    found: object = None
    path: str = ""
    note: str = ""


def conf(cfg):
    return (cfg.data.get("provenance") or {}) if hasattr(cfg, "data") else {}


def values_field(cfg):
    return conf(cfg).get("values")


def defs_field(cfg):
    return conf(cfg).get("defs")


def definitions(cfg, rec):
    v = rec.fields.get(defs_field(cfg)) if defs_field(cfg) else None
    return v if isinstance(v, dict) else {}


def stated_values(cfg, rec):
    v = rec.fields.get(values_field(cfg)) if values_field(cfg) else None
    return v if isinstance(v, dict) else {}


_FILES = {}


def _load(path):
    """Parsed content of a data file: a JSON value, or a list of row dicts for JSONL/CSV/TSV. Cached per mtime."""
    try:
        st = os.stat(path)
    except OSError:
        return None, "file missing"
    key = (str(path), st.st_mtime_ns, st.st_size)
    if key in _FILES:
        return _FILES[key]
    suffix = Path(path).suffix.lower()
    try:
        if suffix == ".json":
            out = (json.loads(Path(path).read_text(encoding="utf-8")), "")
        elif suffix == ".jsonl":
            rows = []
            with open(path, encoding="utf-8") as fh:
                for ln in fh:
                    if ln.strip():
                        rows.append(json.loads(ln))
            out = (rows, "")
        elif suffix in (".csv", ".tsv"):
            with open(path, encoding="utf-8", newline="") as fh:
                out = (list(csv.DictReader(fh, delimiter="\t" if suffix == ".tsv" else ",")), "")
        else:
            out = (None, f"can't read {suffix or 'this'} files (json, jsonl, csv, tsv)")
    except (OSError, ValueError, UnicodeDecodeError) as e:
        out = (None, f"not readable: {str(e).splitlines()[0][:80]}")
    _FILES[key] = out
    return out


def _walk(obj, key):
    parts = key if isinstance(key, list) else str(key).split(".")
    for p in parts:
        if isinstance(obj, dict):
            if p in obj:
                obj = obj[p]
            elif str(p) in obj:
                obj = obj[str(p)]
            else:
                return None, f"no key '{p}'"
        elif isinstance(obj, list):
            try:
                obj = obj[int(p)]
            except (ValueError, IndexError):
                return None, f"no index '{p}'"
        else:
            return None, f"'{p}' is past a value"
    return obj, ""


def _rows(rows, where):
    return [r for r in rows if isinstance(r, dict) and all(str(r.get(k)) == str(v) for k, v in (where or {}).items())]


AGGS = ("count", "sum", "mean", "median", "min", "max")


def _load_glob(path):
    """Rows from every file a glob matches: a JSON object is one row, a JSON list or JSONL file adds its rows."""
    files = sorted(glob.glob(str(path)))
    if not files:
        return None, "no file matches the glob"
    rows = []
    for f in files:
        content, why = _load(f)
        if content is None:
            return None, f"{Path(f).name}: {why}"
        for r in (content if isinstance(content, list) else [content]):
            if isinstance(r, dict):
                rows.append({"_file": Path(f).stem, **r})
    return rows, ""


def _num(x):
    try:
        return float(str(x).replace(",", "")) if not isinstance(x, bool) else None
    except ValueError:
        return None


def _aggregate(rows, ptr):
    op = ptr.get("agg")
    if op not in AGGS:
        return None, f"agg must be one of {', '.join(AGGS)}"
    rows = _rows(rows, ptr.get("where"))
    if op == "count":
        return len(rows), ""
    col = ptr.get("col")
    if not col:
        return None, f"agg {op} needs `col`"
    vals = [_num(r.get(col)) for r in rows if r.get(col) not in (None, "")]
    if any(v is None for v in vals):
        return None, f"column '{col}' holds a non-number"
    if not vals:
        return None, f"no rows with '{col}'"
    fn = {"sum": sum, "mean": statistics.mean, "median": statistics.median, "min": min, "max": max}[op]
    return fn(vals), ""


def read_pointer(ptr, base):
    """(value, note): the value a pointer names, or (None, why not)."""
    if not isinstance(ptr, dict) or not ptr.get("path"):
        return None, "a data pointer needs a path"
    val, why = _read_one(ptr, base)
    for op in ("times", "over"):
        if val is None or op not in ptr:
            continue
        other = ptr[op]
        if not isinstance(other, dict):
            return None, f"`{op}` is a second pointer (a mapping)"
        b, why2 = _read_one({"path": ptr["path"], **other}, base)
        a, bn = _num(val), _num(b)
        if a is None or bn is None:
            return None, f"`{op}`: {why2 or 'not a number'}"
        if op == "over" and bn == 0:
            return None, "`over` is zero"
        val = a * bn if op == "times" else a / bn
    return val, why


def _read_one(ptr, base):
    path = cites.resolve(ptr["path"], base)
    if any(ch in str(ptr["path"]) for ch in "*?["):
        content, why = _load_glob(path)
    else:
        content, why = _load(path)
    if content is None:
        return None, why
    if "at" in ptr:
        content, why = _walk(content, ptr["at"])
        if content is None:
            return None, why
    if "agg" in ptr:
        if not isinstance(content, list):
            return None, "agg needs rows (a row file, a glob, or `at:` a list)"
        return _aggregate(content, ptr)
    if "count" in ptr:
        if not isinstance(content, list):
            return None, "count needs a row file (jsonl, csv, tsv)"
        return len(_rows(content, ptr.get("count") or {})), ""
    if "row" in ptr:
        if not isinstance(content, list):
            return None, "row needs a row file (jsonl, csv, tsv)"
        hits = _rows(content, ptr["row"])
        if len(hits) != 1:
            return None, f"{len(hits)} rows match {ptr['row']} (need exactly 1)"
        content = hits[0]
    if "key" not in ptr:
        return None, "a data pointer needs `key` (or `count`)"
    return _walk(content, ptr["key"])


def _stated_number(stated):
    """(value, decimals) of the first number in a stated value, or (None, 0)."""
    from .rules import _tokens
    toks = _tokens(str(stated))
    if not toks:
        return None, 0
    written, val = toks[0]
    body = written.replace(",", "").lstrip("-")
    dec = len(body.split(".", 1)[1]) if "." in body else 0
    return val, dec


def matches(stated, found, scale=1):
    """Does the stated value equal the found one, rounded to the precision it is stated in?"""
    if isinstance(found, bool) or found is None:
        return str(stated).strip().lower() == str(found).lower()
    if isinstance(found, str):
        try:
            found = float(found.replace(",", ""))
        except ValueError:
            return str(stated).strip() == found.strip()
    val, dec = _stated_number(stated)
    if val is None:
        return False
    data = Decimal(repr(float(found))) * Decimal(str(scale))
    return abs(data - val) <= Decimal(5) * Decimal(10) ** (-(dec + 1)) + Decimal("1e-12")


def check_record(cfg, rec):
    """The state of each of the record's data pointers."""
    base = Path(rec.path).parent if rec.path else cfg.base
    stated = stated_values(cfg, rec)
    out = []
    for ptr in rec.data:
        if not isinstance(ptr, dict):
            out.append(DataCheck("?", "invalid", note="a data pointer is a mapping"))
            continue
        name = str(ptr.get("name") or "")
        where = f"{ptr.get('path')}:{ptr.get('key') or ptr.get('count') or ''}"
        if name not in stated:
            out.append(DataCheck(name, "no-value", path=where, note=f"'{name}' is not among the stated values"))
            continue
        found, why = read_pointer(ptr, base)
        if found is None:
            state = "unreadable" if why.startswith(("file", "can't", "not readable")) else "no-key"
            out.append(DataCheck(name, state, str(stated[name]), None, where, why))
            continue
        ok = matches(stated[name], found, ptr.get("scale", 1))
        out.append(DataCheck(name, "match" if ok else "mismatch", str(stated[name]), found, where,
                             "" if ok else f"the data says {found}"))
    return out


def trust(cfg, store, rec, in_cite=None, reads=None):
    """{values, data, cite, none, read_fields, read_agree} for one record."""
    from . import rules as RU
    vals = stated_values(cfg, rec)
    checked = {d.name for d in check_record(cfg, rec) if d.state == "match"}
    out = {"values": len(vals), "data": len([n for n in vals if n in checked]), "cite": 0, "none": 0}
    if vals:
        texts = []
        for c in rec.cites:
            if isinstance(c, dict) and c.get("old") is True:
                continue
            r = cites.verify(c, Path(rec.path).parent if rec.path else None)
            if r.text:
                texts.append(r.text)
        hay = RU._haystack("\n".join(texts)) if texts else set()
        for n, v in vals.items():
            if n in checked:
                continue
            nums = RU._numbers(v)
            if nums and all(RU._found(x, hay) for x in nums):
                out["cite"] += 1
            else:
                out["none"] += 1
    if reads is not None:
        out["read_fields"], out["read_agree"] = reads
    return out


def trust_label(t):
    bits = []
    if t["values"]:
        bits.append(f"values: {t['data']}/{t['values']} from data, {t['cite']} from a report line"
                    + (f", {t['none']} unbacked" if t["none"] else ""))
    if t.get("read_fields"):
        bits.append(f"double-read: {t['read_agree']}/{t['read_fields']} fields agree")
    return "; ".join(bits)
