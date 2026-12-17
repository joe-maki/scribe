"""Trackers: open items that one document asks for and a later one may have settled.

A tracker is declared in config. It harvests every line matching an `ask` pattern under its roots, then looks
for a line that settles each one: a line with a `settle_words` match that shares an id with the ask (status
`settled`), or enough of its key words (`likely-settled`). Nothing found: `open`. An ask line that itself
carries a settle word is `mixed` (read it). Where it looks, nearest first: the same file, files of the same
unit (the folder `unit_depth` levels under a root; a file directly in a root, or listed under `files`, is its
own unit), and, with `follow_cited`, the units of paths the ask cites nearby.

    trackers:
      decisions:
        roots: [~/notes]            # folders; each first-level folder is a unit
        files: [~/notes/inbox/*.md] # single files, each its own unit
        include: ["*.md"]
        exclude: ["*/archive/*"]
        dataset_files: 200          # a folder holding more matching files than this is data, not notes: skipped
        ask: ['(?i)\\bdecision (is )?needed\\b']
        ids: '\\bD-\\d+\\b'
        settle_files: ["DECISIONS*", "README.md"]   # besides the asking file itself
        settle_words: ['(?i)\\bdecided\\b']
        min_keywords: 2             # word matching: at least this many shared key words …
        min_share: 0.3              # … and this share of the ask's key words
        words_same_file: false      # word matches inside the asking file (neighbouring lines share a topic)
        words_when_ids: false       # word matches for an ask that carries an id (it should settle by that id)
        follow_cited: true
        path_bases: [~/notes]       # where relative paths in an ask resolve, besides the asking file's folder
        page: decisions.md          # written under storage.pages

Matching is lexical and deterministic. `likely-settled` is a pointer to read, not a verdict.
"""
import datetime as dt
import fnmatch
import json
import os
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

from . import cites

STOP = set("""
a about above after again against also although among an and any are aren't around as at be because been before
being below between both but by can cannot could did does doing done down during each either else even ever every
few first for from further had has have having here how however if in into is it its itself just last later least
less like made make many may might more most much must near need needs new next no nor not now of off on once one
only onto or other others our out over own per perhaps put rather same see seen should since so some still such
than that the their them then there these they this those though through thus to too two under until up upon us
use used using very via was way we well were what when where whether which while who whom whose why will with
within without would yet you your
""".split())
TOKEN = re.compile(r"[A-Za-z][A-Za-z0-9_]*(?:-[A-Za-z0-9_]+)*")
PATHLIKE = re.compile(r"(?:~|\.{1,2})?/[^\s`'\"()\[\]|,;<>]+|[\w.\-]+/[\w.\-/]+")
FENCE = re.compile(r"^\s*(```|~~~)")
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", ".cache"}


@dataclass
class Hit:
    path: str
    line: int
    text: str
    date: str
    how: str          # id | words
    overlap: int = 0
    shared: list = field(default_factory=list)


@dataclass
class Item:
    path: str
    line: int
    text: str
    date: str
    unit: str
    ids: list
    status: str = "open"
    settle: dict = None
    searched_files: int = 0


def _date(path):
    try:
        return dt.date.fromtimestamp(os.stat(path).st_mtime).isoformat()
    except OSError:
        return ""


def _compile(pats, what, tid):
    out = []
    for p in pats or []:
        try:
            out.append(re.compile(p))
        except re.error as e:
            raise ValueError(f"tracker '{tid}': bad {what} pattern {p!r}: {e}")
    return out


class Tracker:
    def __init__(self, cfg, tid, spec):
        self.cfg, self.id, self.spec = cfg, tid, spec
        self.roots = [cfg.path(r) for r in spec.get("roots") or []]
        self.file_globs = [os.path.expanduser(g) for g in spec.get("files") or []]
        self.unit_depth = int(spec.get("unit_depth", 1))
        self.include = spec.get("include") or ["*.md"]
        self.exclude = [os.path.expanduser(g) for g in spec.get("exclude") or []]
        self.max_bytes = int(spec.get("max_bytes", 2_000_000))
        self.dataset_files = int(spec.get("dataset_files", 200))
        self.skipped_dirs = []
        self.ask = _compile(spec.get("ask"), "ask", tid)
        if not self.ask:
            raise ValueError(f"tracker '{tid}': needs at least one `ask` pattern")
        self.ids = re.compile(spec["ids"]) if spec.get("ids") else None
        self.settle_files = spec.get("settle_files") or ["*"]
        self.settle_words = _compile(spec.get("settle_words"), "settle_words", tid)
        if not self.settle_words:
            raise ValueError(f"tracker '{tid}': needs at least one `settle_words` pattern")
        self.min_keywords = int(spec.get("min_keywords", 2))
        self.min_share = float(spec.get("min_share", 0.3))
        self.words_same_file = bool(spec.get("words_same_file", False))
        self.words_when_ids = bool(spec.get("words_when_ids", False))
        self.follow = bool(spec.get("follow_cited", True))
        self.path_bases = [cfg.path(b) for b in spec.get("path_bases") or []]
        self.stop = STOP | {w.lower() for w in spec.get("stopwords") or []}
        own = [p for k, p in cfg.storage.items() if k in ("pages", "review", "records")]
        self.own = [str(p) for p in own]
        self.units = {}       # unit key -> [paths]
        self.unit_of = {}     # path -> unit key
        self._settle_lines = {}

    # -- files and units ---------------------------------------------------------------------------------
    def _excluded(self, path):
        s = str(path)
        if any(s == o or s.startswith(o + os.sep) for o in self.own):
            return True
        return any(fnmatch.fnmatch(s, g) for g in self.exclude)

    def _wanted(self, path):
        name = os.path.basename(path)
        if not any(fnmatch.fnmatch(name, g) for g in self.include):
            return False
        try:
            return os.path.getsize(path) <= self.max_bytes
        except OSError:
            return False

    def _add(self, path, unit):
        self.units.setdefault(unit, []).append(path)
        self.unit_of[path] = unit

    def collect(self):
        for root in self.roots:
            if not root.is_dir():
                continue
            for dirpath, dirnames, filenames in os.walk(root):
                dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".")
                                     and not self._excluded(os.path.join(dirpath, d)))
                rel = Path(dirpath).relative_to(root).parts
                keep = [os.path.join(dirpath, fn) for fn in sorted(filenames)]
                keep = [p for p in keep if not self._excluded(p) and self._wanted(p)]
                if self.dataset_files and len(keep) > self.dataset_files:
                    self.skipped_dirs.append((dirpath, len(keep)))
                    continue
                for p in keep:
                    unit = str(root.joinpath(*rel[:self.unit_depth])) if len(rel) >= self.unit_depth else p
                    self._add(p, unit)
        import glob
        for g in self.file_globs:
            for p in sorted(glob.glob(g)):
                if os.path.isfile(p) and p not in self.unit_of and not self._excluded(p) and self._wanted(p):
                    self._add(p, p)
        return self

    # -- asks --------------------------------------------------------------------------------------------
    def _is_ask(self, text):
        return any(r.search(text) for r in self.ask)

    def _is_settle(self, text):
        return any(r.search(text) for r in self.settle_words)

    def keywords(self, text):
        t = PATHLIKE.sub(" ", text)
        for r in self.ask + self.settle_words:
            t = r.sub(" ", t)
        if self.ids:
            t = self.ids.sub(" ", t)
        return {w.lower() for w in TOKEN.findall(t) if len(w) >= 4 and w.lower() not in self.stop}

    def asks(self):
        out = []
        for unit, paths in self.units.items():
            for p in paths:
                try:
                    raw = Path(p).read_text(encoding="utf-8")
                except (OSError, UnicodeDecodeError):
                    continue
                if not any(r.search(raw) for r in self.ask):
                    continue
                lines = cites.read_lines(p) or []
                fenced = False
                for i, ln in enumerate(lines):
                    if FENCE.match(ln):
                        fenced = not fenced
                        continue
                    if fenced or not self._is_ask(ln):
                        continue
                    ids = sorted(set(self.ids.findall(ln))) if self.ids else []
                    out.append(Item(p, i + 1, ln.strip(), _date(p), unit, ids))
        return out

    # -- settling ----------------------------------------------------------------------------------------
    def settle_lines(self, path):
        if path not in self._settle_lines:
            rows = []
            for i, ln in enumerate(cites.read_lines(path) or []):
                if self._is_settle(ln) and not self._is_ask(ln):
                    ids = set(self.ids.findall(ln)) if self.ids else set()
                    rows.append((i + 1, ln.strip(), ids, self.keywords(ln)))
            self._settle_lines[path] = rows
        return self._settle_lines[path]

    def _cited_units(self, item):
        lines = cites.read_lines(item.path) or []
        if item.unit == item.path:
            ctx = lines                          # a single-file unit (a note): everything it points at
        else:
            ctx = lines[max(0, item.line - 4):item.line + 3]
        found = set()
        bases = [Path(item.path).parent] + self.path_bases
        for ln in ctx:
            for m in PATHLIKE.findall(ln):
                raw = Path(os.path.expanduser(m.rstrip(".:").split(":")[0]))
                for b in ([None] if raw.is_absolute() else bases):
                    p = raw if b is None else b / raw
                    try:
                        s = str(p.resolve())
                    except OSError:
                        continue
                    unit = self.unit_of.get(s) or next((u for u in self.units
                                                         if s == u or s.startswith(u + os.sep)), None)
                    if unit:
                        found.add(unit)
                        break
        found.discard(item.unit)
        return found

    def candidates(self, item):
        files = [item.path]
        units = [item.unit] + (sorted(self._cited_units(item)) if self.follow else [])
        for u in units:
            for p in self.units.get(u, []):
                if p != item.path and any(fnmatch.fnmatch(os.path.basename(p), g) for g in self.settle_files):
                    files.append(p)
        return list(dict.fromkeys(files))

    def resolve(self, item):
        if self._is_settle(item.text):
            item.status = "mixed"
        ask_kw = self.keywords(item.text)
        ask_ids = set(item.ids)
        best = None
        files = self.candidates(item)
        item.searched_files = len(files)
        for p in files:
            pdate = _date(p)
            for ln, text, ids, kw in self.settle_lines(p):
                if p == item.path and ln == item.line:
                    continue
                if ask_ids & ids:
                    hit = Hit(p, ln, text, pdate, "id", len(ask_ids & ids), sorted(ask_ids & ids))
                else:
                    if ask_ids and not self.words_when_ids:
                        continue
                    if p == item.path and not self.words_same_file:
                        continue
                    if p != item.path and pdate < item.date:
                        continue          # an older file can't settle a newer ask by words alone
                    shared = ask_kw & kw
                    if len(shared) < self.min_keywords or not ask_kw or len(shared) / len(ask_kw) < self.min_share:
                        continue
                    hit = Hit(p, ln, text, pdate, "words", len(shared), sorted(shared))
                rank = (hit.how == "id", hit.overlap, hit.date)
                if best is None or rank > (best.how == "id", best.overlap, best.date):
                    best = hit
        if best:
            if item.status != "mixed":
                item.status = "settled" if best.how == "id" else "likely-settled"
            item.settle = asdict(best)
        return item

    def run(self):
        self.collect()
        return [self.resolve(it) for it in self.asks()]


# -- output ------------------------------------------------------------------------------------------------
ORDER = ("open", "mixed", "likely-settled", "settled")


def _cell(s, n=220):
    s = " ".join(str(s).split())
    s = s if len(s) <= n else s[:n - 1] + "…"
    return s.replace("|", "\\|")


def page(cfg, tid, spec, items, today=None, skipped=()):
    labels = spec.get("labels") or {}
    lab = lambda s: labels.get(s, s)        # noqa: E731
    counts = {s: sum(1 for i in items if i.status == s) for s in ORDER}
    units = {i.unit for i in items}
    files = {i.path for i in items}
    mark = "\n".join(f"{k}: {v}" for k, v in (cfg.page_mark or {}).items())
    title = spec.get("title") or f"Tracker: {tid}"
    out = [f"---\n{mark}\ntracker: {tid}\ngenerated: {today or dt.date.today()}\n---", f"# {title}", "",
           f"{len(items)} items asked in {len(files)} files across {len(units)} units: " +
           " · ".join(f"{counts[s]} {lab(s)}" for s in ORDER) + ".", "",
           f"Generated by `scribe track {tid}`; edit the source documents, not this page. "
           f"`{lab('settled')}` = a later line shares the item's id and says it was settled; "
           f"`{lab('likely-settled')}` = a newer line shares its key words and a settle word (read it); "
           f"`{lab('mixed')}` = the asking line itself says both; `{lab('open')}` = nothing found where it looked.", ""]
    if skipped:
        out += [f"Not read: {len(skipped)} folders holding more files than `dataset_files` (data, not notes), "
                f"{sum(n for _, n in skipped)} files in all.", ""]
    for s in ORDER:
        rows = sorted((i for i in items if i.status == s), key=lambda i: (i.date, i.path, i.line))
        if not rows:
            continue
        out += [f"## {lab(s)} ({len(rows)})", "", "| asked | date | item | settled at |", "|---|---|---|---|"]
        for i in rows:
            st = ""
            if i.settle:
                h = i.settle
                st = f"`{cites.tilde(h['path'])}:{h['line']}` ({h['date']}, {h['how']}: " \
                     f"{', '.join(h['shared'])}) {_cell(h['text'], 140)}"
            out.append(f"| `{cites.tilde(i.path)}:{i.line}` | {i.date} | {_cell(i.text)} | {st} |")
        out.append("")
    return "\n".join(out) + "\n"


def run(cfg, tid, today=None, write=True, json_path=None):
    spec = cfg.trackers.get(tid)
    if spec is None:
        raise KeyError(f"no tracker '{tid}' (configured: {', '.join(cfg.trackers) or 'none'})")
    tr = Tracker(cfg, tid, spec)
    items = tr.run()
    written = []
    if write:
        pages = Path(cfg.storage["pages"])
        pages.mkdir(parents=True, exist_ok=True)
        target = pages / (spec.get("page") or f"tracker-{tid}.md")
        target.write_text(page(cfg, tid, spec, items, today, tr.skipped_dirs))
        written.append(target)
    data = {"tracker": tid, "generated": str(today or dt.date.today()), "units": len(tr.units),
            "skipped_dataset_dirs": [[d, n] for d, n in tr.skipped_dirs],
            "files": sum(len(v) for v in tr.units.values()), "items": [asdict(i) for i in items]}
    if json_path:
        Path(json_path).write_text(json.dumps(data, indent=1))
        written.append(Path(json_path))
    cache = Path(cfg.storage["cache"])
    try:
        cache.mkdir(parents=True, exist_ok=True)
        (cache / f"track-{tid}.json").write_text(json.dumps(data, indent=1))
    except OSError:
        pass
    return items, written, tr
