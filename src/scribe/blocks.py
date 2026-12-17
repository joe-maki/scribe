"""Records live as blocks inside ordinary markdown, so the file a person reads is the file the engine checks.

    ## N-012 · The cache is rebuilt on every start
    <!--scribe
    kind: note
    summary: Startup always rebuilds the cache; nothing is read from disk.
    cite:
      - {path: ~/notes/startup.md, lines: 30-34, sha: 3f9a1c2b4d5e6f70, head: "On start the cache is"}
    -->
    Free prose body, as long as it needs to be.

A block is a heading whose text starts with a record id (`PREFIX-number`, then an optional `·`, `:` or `—`
and the headline), followed on the next non-blank line by a `<!--scribe` header that runs to a `-->` line.
The header is YAML: `kind`, `cite`, `data` (pointers to values in output files, provenance.py) and the kind's fields. The body runs to the next heading of the same or a
higher level, or to the next block. Everything outside blocks is left alone.
"""
import re
from dataclasses import dataclass, field

import yaml

ID_RE = re.compile(r"^[A-Z][A-Z0-9]{0,7}-\d+$")
REF_RE = re.compile(r"^(?:[A-Z][A-Z0-9]{0,7}-\d+|[a-z][a-z0-9_-]*:\S+)$")   # a record id, or `registry:entry`
HEAD_RE = re.compile(r"^(#{1,6})\s+([A-Z][A-Z0-9]{0,7}-\d+)\b\s*(?:[·:—–-]\s*)?(.*?)\s*$")
ANY_HEAD_RE = re.compile(r"^(#{1,6})\s")
OPEN = "<!--scribe"
CLOSE = "-->"


@dataclass
class Record:
    id: str
    kind: str
    headline: str
    fields: dict
    cites: list
    body: str
    path: str
    line: int            # 1-based line of the heading
    level: int = 2
    error: str = ""      # a header that could not be read
    header: tuple = ()   # 0-based (first, last) line of the `<!--scribe` ... `-->` header
    data: list = field(default_factory=list)   # data pointers: where a stated value lives in an output file

    def get(self, name, default=None):
        return self.fields.get(name, default)


@dataclass
class Parsed:
    records: list = field(default_factory=list)
    orphans: list = field(default_factory=list)   # (line, reason): a `<!--scribe` header with no block heading


def parse(text, path=""):
    lines = text.split("\n")
    out = Parsed()
    claimed = set()
    i, n = 0, len(lines)
    while i < n:
        m = HEAD_RE.match(lines[i])
        if not m:
            i += 1
            continue
        j = i + 1
        while j < n and not lines[j].strip():
            j += 1
        if j >= n or not lines[j].strip().startswith(OPEN):
            i += 1
            continue
        level, rid, headline = len(m.group(1)), m.group(2), m.group(3)
        first = lines[j].strip()[len(OPEN):]
        hdr, k = ([first] if first.strip() else []), j + 1
        while k < n and lines[k].strip() != CLOSE:
            hdr.append(lines[k])
            k += 1
        claimed.add(j)
        if k >= n:
            out.records.append(Record(rid, "", headline, {}, [], "", path, i + 1, level, "header never closed (`-->`)",
                                      (j, n - 1)))
            break
        error, data = "", {}
        try:
            data = yaml.safe_load("\n".join(hdr)) or {}
            if not isinstance(data, dict):
                error, data = "header is not a mapping", {}
        except yaml.YAMLError as e:
            error = f"header is not valid YAML: {str(e).splitlines()[0]}"
        b = k + 1
        while b < n:
            hm = ANY_HEAD_RE.match(lines[b])
            if hm and (len(hm.group(1)) <= level or HEAD_RE.match(lines[b])):
                break
            b += 1
        body = "\n".join(lines[k + 1:b]).strip("\n")
        kind = data.pop("kind", "") if isinstance(data, dict) else ""
        cites = data.pop("cite", None) or []
        if isinstance(cites, dict):
            cites = [cites]
        if not isinstance(cites, list):
            error = error or "cite must be a list"
            cites = []
        ptrs = data.pop("data", None) or [] if isinstance(data, dict) else []
        if isinstance(ptrs, dict):
            ptrs = [ptrs]
        if not isinstance(ptrs, list):
            error = error or "data must be a list of pointers"
            ptrs = []
        out.records.append(Record(rid, str(kind or ""), headline, data, cites, body, path, i + 1, level, error, (j, k),
                                  ptrs))
        i = b
    for idx, ln in enumerate(lines):
        if ln.strip().startswith(OPEN) and idx not in claimed:
            out.orphans.append((idx + 1, "a `<!--scribe` header with no `## ID · headline` heading right above it"))
    return out


def dump_yaml(data):
    return _dump(data)


def _dump(data):
    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=1000, default_flow_style=False).rstrip("\n")


def header_lines(kind, fields=None, cites=None):
    """The `<!--scribe` ... `-->` header as lines."""
    hdr = {"kind": kind}
    hdr.update({k: v for k, v in (fields or {}).items()})
    if cites:
        hdr["cite"] = cites
    return [OPEN] + _dump(hdr).split("\n") + [CLOSE]


def serialize(rid, kind, headline="", fields=None, cites=None, body="", level=2, data=None):
    hdr = {"kind": kind}
    hdr.update({k: v for k, v in (fields or {}).items()})
    if data:
        hdr["data"] = data
    if cites:
        hdr["cite"] = cites
    head = f"{'#' * level} {rid}" + (f" · {headline}" if headline else "")
    parts = [head, OPEN, _dump(hdr), CLOSE]
    if body:
        parts.append(body.rstrip("\n"))
    return "\n".join(parts) + "\n"
