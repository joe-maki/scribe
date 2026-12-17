"""Citations pin a line range by the hash of its text, so a claim notices when its source changes.

A cite is `{path, lines, sha, head, read}`:
- `lines` is `A-B` (or `A`), 1-based and inclusive, as read;
- `sha` is the first 16 hex digits of the SHA-256 of the cited lines after normalisation (each line stripped,
  inner whitespace collapsed, blank lines dropped), so re-wrapping or indenting doesn't count as a change;
- `head` is the first words of that text, to point at where the passage went when it changed;
- `read` is the date it was stamped.

Only the cited lines are hashed, never the whole file: working documents change every day, and a claim should
go stale only when the passage it rests on changes.

States from `verify`: `clean` (same text, same place), `moved` (same text found at other lines), `drifted`
(the text changed; `note` says where its first words are now, if anywhere), `unreadable` (file missing or not
text), `unstamped` (no sha) and `invalid` (no path, or lines that don't parse).
"""
import datetime as dt
import hashlib
import os
import re
from dataclasses import dataclass
from pathlib import Path

LINES_RE = re.compile(r"^\s*(\d+)\s*(?:[-–]\s*(\d+))?\s*$")
WS = re.compile(r"\s+")


def normalise(text):
    return "\n".join(WS.sub(" ", ln).strip() for ln in text.split("\n") if ln.strip())


def digest(text):
    return hashlib.sha256(normalise(text).encode("utf-8")).hexdigest()[:16]


def head_of(text, words=8):
    w = normalise(text).replace("\n", " ").split(" ")
    return " ".join(w[:words])[:80]


def parse_lines(value):
    m = LINES_RE.match(str(value if value is not None else ""))
    if not m:
        return None
    a = int(m.group(1))
    b = int(m.group(2) or a)
    return (a, b) if 1 <= a <= b else None


def tilde(path):
    p = str(Path(path).expanduser().resolve())
    home = str(Path.home())
    return "~" + p[len(home):] if p == home or p.startswith(home + os.sep) else p


def resolve(path, base=None):
    p = Path(os.path.expanduser(str(path)))
    if not p.is_absolute() and base is not None:
        p = Path(base) / p
    return p


_cache = {}


def read_lines(path):
    """The file's lines, or None. Cached per (path, mtime, size) for one process."""
    try:
        st = os.stat(path)
    except OSError:
        return None
    key = (str(path), st.st_mtime_ns, st.st_size)
    if key not in _cache:
        try:
            _cache[key] = Path(path).read_text(encoding="utf-8").split("\n")
        except (OSError, UnicodeDecodeError):
            _cache[key] = None
    return _cache[key]


def stamp(path, a, b=None, today=None):
    """A cite for lines a..b of `path`, ready to paste into a block."""
    b = b or a
    lines = read_lines(Path(path).expanduser())
    if lines is None:
        raise ValueError(f"{path}: cannot read")
    if not (1 <= a <= b <= len(lines)):
        raise ValueError(f"{path}: lines {a}-{b} out of range (the file has {len(lines)})")
    text = "\n".join(lines[a - 1:b])
    if not normalise(text):
        raise ValueError(f"{path}:{a}-{b} is blank")
    return {"path": tilde(path), "lines": f"{a}-{b}" if b != a else str(a), "sha": digest(text),
            "head": head_of(text), "read": str(today or dt.date.today())}


def needs_stamp(cite):
    """A bare 'PATH:A-B' string, or a mapping with a path and lines but no sha."""
    if isinstance(cite, str):
        return True
    return isinstance(cite, dict) and bool(cite.get("path")) and not cite.get("sha")


def complete(cite, base=None, today=None):
    """Stamp one cite that `needs_stamp`, keeping the path as it was written (relative paths stay relative)."""
    if isinstance(cite, str):
        path, a, b = parse_spec(cite)
        extra = {}
    else:
        path = str(cite["path"])
        ab = parse_lines(cite.get("lines"))
        if not ab:
            raise ValueError(f"{path}: lines '{cite.get('lines')}' don't parse (A-B)")
        a, b = ab
        extra = {k: v for k, v in cite.items() if k not in ("path", "lines", "sha", "head", "read")}
    out = stamp(resolve(path, base), a, b, today)
    out["path"] = path if not Path(os.path.expanduser(path)).is_absolute() else tilde(path)
    out.update(extra)
    return out


def parse_spec(spec):
    """'PATH:A-B' or 'PATH:A' → (path, a, b)."""
    path, _, rng = str(spec).rpartition(":")
    ab = parse_lines(rng)
    if not path or not ab:
        raise ValueError(f"'{spec}': expected PATH:A-B or PATH:A")
    return path, ab[0], ab[1]


@dataclass
class CiteCheck:
    state: str
    path: str = ""
    lines: tuple = ()
    new_lines: tuple = ()
    note: str = ""
    text: str = ""       # the cited text as it is now (clean or moved), for checks that read it


def verify(cite, base=None):
    if isinstance(cite, str):                       # 'PATH:A-B' as written, before `scribe stamp`
        try:
            path, a, b = parse_spec(cite)
        except ValueError as e:
            return CiteCheck("invalid", cite, note=str(e))
        cite = {"path": path, "lines": f"{a}-{b}"}
    if not isinstance(cite, dict) or not cite.get("path"):
        return CiteCheck("invalid", note="a cite needs a path")
    ab = parse_lines(cite.get("lines"))
    if not ab:
        return CiteCheck("invalid", str(cite.get("path")), note=f"lines '{cite.get('lines')}' don't parse (A-B)")
    path = resolve(cite["path"], base)
    lines = read_lines(path)
    if lines is None:
        return CiteCheck("unreadable", str(cite["path"]), ab, note="file missing or not text")
    a, b = ab
    here = "\n".join(lines[a - 1:b]) if b <= len(lines) else None
    sha = str(cite.get("sha") or "")
    if not sha:
        return CiteCheck("unstamped", str(cite["path"]), ab, note="no sha: stamp it with `scribe cite`",
                         text=here or "")
    if here is not None and digest(here) == sha:
        return CiteCheck("clean", str(cite["path"]), ab, text=here)
    width = b - a + 1
    for start in range(0, max(0, len(lines) - width + 1)):
        window = "\n".join(lines[start:start + width])
        if digest(window) == sha:
            return CiteCheck("moved", str(cite["path"]), ab, (start + 1, start + width),
                             note=f"now at lines {start + 1}-{start + width}", text=window)
    head = normalise(str(cite.get("head") or ""))
    note = "the cited text changed"
    if head:
        probe = head.split(" ")
        probe = " ".join(probe[:5])
        hits = [i + 1 for i, ln in enumerate(lines) if probe and probe in WS.sub(" ", ln)]
        note += f"; its first words are now at line {hits[0]}" if hits else "; its first words are gone"
    return CiteCheck("drifted", str(cite["path"]), ab, note=note)
