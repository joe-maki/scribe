"""Triggers: notice new write-ups and changed sources without anyone asking, and say so once.

A tool nobody is prompted to use isn't used (sieve's project graph: 0 real uses in its first audit). So scribe runs
from hooks:

- `scribe watch` (a Stop or SessionEnd hook; quiet, quick when nothing changed):
  1. scans `watch.roots` for files named like a write-up (`watch.names`) that are new or changed since the last run,
     and queues them in `review/queue.jsonl`. A queued file is `covered` when it sits in a folder the records already
     cite (it may change or add to them); otherwise `elsewhere` (a candidate for a new chain).
  2. when a records file or any cited source changed since the last run, runs every check, renders the pages, and
     keeps a summary in `review/watch.json`: counts, and the problems that are new since the previous run.
- `scribe notice` (a SessionStart hook): at most one line, only when there is something to act on: covered write-ups
  waiting, errors, or problems new since the last run. Silent otherwise, so it costs nothing on a quiet day.
- `scribe queue [--all]` lists what waits; `scribe queue done PATH... --by NAME` marks a write-up handled. A write-up
  that a record cites (with a stamp dated on or after it was queued) counts as handled without being marked.

    watch:
      roots: [~/notes/work]                      # folders to watch (default: the trackers' roots)
      names: ["REPORT*.md", "RESULTS*.md"]       # file names that are write-ups
      exclude: ["*/packets/*"]
      since: 2026-12-14                          # on the first run, older files are seen, not queued
"""
import datetime as dt
import fnmatch
import json
import os
import time
from pathlib import Path

from . import cites

SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", ".cache"}
# state and queue list hundreds of paths: the mark keeps search indexes from reading them as a document citing them all
MARK = {"_": "sieve:generated (scribe watch state; not a source document)"}


def conf(cfg):
    return (cfg.data.get("watch") or {}) if hasattr(cfg, "data") else {}


def _review(cfg):
    d = Path(cfg.storage["review"])
    d.mkdir(parents=True, exist_ok=True)
    return d


def _state_path(cfg):
    return _review(cfg) / "watch.json"


def _queue_path(cfg):
    return _review(cfg) / "queue.jsonl"


def load_state(cfg):
    p = _state_path(cfg)
    try:
        return json.loads(p.read_text())
    except (OSError, ValueError):
        return {}


def roots(cfg):
    c = conf(cfg)
    rs = c.get("roots")
    if not rs:
        rs = []
        for spec in (cfg.data.get("trackers") or {}).values():
            rs += list(spec.get("roots") or [])
    return [cfg.path(r) for r in rs]


def _sha(path):
    import hashlib
    try:
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()[:16]
    except OSError:
        return None


def scan(cfg, newer_than=0.0):
    """Write-ups under the roots changed after `newer_than` (epoch seconds): {path: mtime}."""
    c = conf(cfg)
    names = c.get("names") or ["*.md"]
    exclude = [os.path.expanduser(g) for g in c.get("exclude") or []]
    own = [str(p) for k, p in cfg.storage.items() if k in ("pages", "review", "records")]
    out = {}
    for root in roots(cfg):
        if not root.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".")
                           and not any(fnmatch.fnmatch(os.path.join(dirpath, d), g) for g in exclude)
                           and not any(os.path.join(dirpath, d) == o for o in own)]
            for fn in filenames:
                if not any(fnmatch.fnmatch(fn, g) for g in names):
                    continue
                p = os.path.join(dirpath, fn)
                if any(fnmatch.fnmatch(p, g) for g in exclude):
                    continue
                try:
                    m = os.path.getmtime(p)
                except OSError:
                    continue
                if m > newer_than:
                    out[str(Path(p).resolve())] = m
    return out


def cited(store):
    """Every source path the records cite (resolved), and the folders they sit in: {path: [ids]}, {folder}."""
    paths = {}
    for rec in store.records:
        base = Path(rec.path).parent
        for c in rec.cites:
            if isinstance(c, dict) and c.get("path"):
                p = str(cites.resolve(c["path"], base).resolve())
                paths.setdefault(p, []).append(rec.id)
    return paths, {str(Path(p).parent) for p in paths}


def _inputs_changed(cfg, store, since):
    """Records files and cited sources modified after `since`."""
    files = [r for r in store.files] + list(cited(store)[0])
    rv = Path(cfg.storage["review"])                 # reads, verdicts and stamps change what the checks say too
    if rv.is_dir():
        files += [str(f) for f in rv.iterdir() if f.is_file() and f.name not in ("watch.json", "queue.jsonl",
                                                                                  "harvest.jsonl")]
    out = []
    for p in files:
        try:
            if os.path.getmtime(p) > since:
                out.append(str(p))
        except OSError:
            out.append(str(p))         # a cited file that vanished is a change too
    return out


def queued(cfg):
    """The queue as it stands: {path: entry}, with `done` set by a mark or by a record citing it since."""
    out = {}
    p = _queue_path(cfg)
    if not p.exists():
        return out
    for ln in p.read_text().splitlines():
        try:
            e = json.loads(ln)
        except ValueError:
            continue
        if not isinstance(e, dict) or "path" not in e:
            continue                          # the header line
        if e.get("done"):
            if e["path"] in out:
                out[e["path"]]["done"] = e["done"]
                out[e["path"]]["done_by"] = e.get("by", "")
            continue
        prev = out.get(e["path"])
        out[e["path"]] = dict(e, done=None) if not prev or prev.get("done") else dict(prev, sha=e["sha"], why="changed")
    return out


def handled_by_cite(store, entries):
    """Mark entries a record cites with a stamp on or after the day the entry was queued."""
    stamps = {}
    for rec in store.records:
        base = Path(rec.path).parent
        for c in rec.cites:
            if isinstance(c, dict) and c.get("path"):
                p = str(cites.resolve(c["path"], base).resolve())
                stamps.setdefault(p, []).append((str(c.get("read") or ""), rec.id))
    for path, e in entries.items():
        if e.get("done"):
            continue
        hits = [rid for day, rid in stamps.get(str(Path(path).resolve()), []) if day and day >= e.get("queued", "")]
        if hits:
            e["done"], e["done_by"] = e.get("queued"), "cited by " + ", ".join(sorted(set(hits)))
    return entries


def _append(cfg, rows):
    if rows:
        p = _queue_path(cfg)
        if not p.exists() or p.stat().st_size == 0:
            p.write_text(json.dumps(MARK) + "\n")
        with p.open("a") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")


def mark_done(cfg, paths, by, today=None):
    have = queued(cfg)
    rows, missing = [], []
    for p in paths:
        key = str(Path(os.path.expanduser(p)).resolve())
        hit = next((k for k in have if str(Path(k).resolve()) == key), None)
        if hit:
            rows.append({"path": hit, "done": str(today or dt.date.today()), "by": by})
        else:
            missing.append(p)
    _append(cfg, rows)
    return len(rows), missing


def run(cfg, store_cls, today=None, force=False, render=True):
    """One watch pass. Returns the new state (also written to review/watch.json)."""
    from . import rules as RU, render as R
    today = str(today or dt.date.today())
    t0 = time.time()
    state = load_state(cfg)
    first = "last" not in state
    last = float(state.get("last") or 0.0)
    store = store_cls(cfg).load()
    paths, folders = cited(store)
    since = conf(cfg).get("since")
    floor = last if not first else (dt.datetime.fromisoformat(str(since)).timestamp() if since else time.time())
    seen = state.get("seen") or {}
    rows = []
    for p, m in sorted(scan(cfg, 0.0 if first else last).items()):
        sha = _sha(p)
        if not sha or seen.get(p) == sha:
            continue
        old = seen.get(p)
        seen[p] = sha
        if first and m <= floor:
            continue                   # existing write-ups: seen, not queued
        rows.append({"path": p, "sha": sha, "queued": today, "why": "changed" if old else "new",
                     "where": "covered" if str(Path(p).resolve().parent) in folders else "elsewhere",
                     "cited_by": sorted(set(paths.get(str(Path(p).resolve()), [])))})
    _append(cfg, rows)
    overtaken = []
    try:                                  # clues.py R0: a case whose doubted text changed since is overtaken
        from . import clues as K
        overtaken = K.sweep(cfg, store)
    except Exception:
        pass                              # a hook never fails on the case log; `scribe case check` shows the error
    harvested = 0
    try:                                  # harvest.py: candidate clues from what sessions wrote since the last pass
        from . import harvest as H
        harvested = len(H.run(cfg, store)[0])
    except Exception:
        pass
    changed = _inputs_changed(cfg, store, last) if not first else ["(first run)"]
    from . import graph as G
    if not changed and not G.export_path(cfg).exists():
        changed = ["(no export for sieve yet)"]
    out = {"last": t0, "date": today, "seen": seen, "queued_now": len(rows), "overtaken": overtaken, "harvested": harvested,
           "checked_on": state.get("checked_on"), "problems": state.get("problems") or [], "new": state.get("new") or []}
    if changed or force:
        RU.validate(cfg)
        vs = RU.run(cfg, store)
        keys = problem_keys(vs)
        before = set(state.get("problems") or [])
        out["problems"] = keys
        out["new"] = [k for k in keys if k not in before] if not first else []
        out["counts"] = {s: sum(1 for v in vs if v.severity == s) for s in RU.SEVERITIES}
        out["checked_on"] = today
        out["changed"] = changed[:20]
        if render:
            out["pages"] = len(R.render(cfg, store))
        from . import graph as G
        G.write_export(cfg, store, vs)        # sieve's find reads this for its RECORDED block
    else:
        out["counts"] = state.get("counts") or {}
    out["map"] = map_refresh(cfg)
    out["seconds"] = round(time.time() - t0, 2)
    _state_path(cfg).write_text(json.dumps(dict(MARK, **out), indent=1))
    return out


MAP_CHECK_EVERY = 1800        # seconds between freshness checks: each loads the map (~6 MB of JSON)


def map_refresh(cfg, now=None, spawn=None):
    """Keep the map current without anyone running `scribe map build`: when map/store.freshness says the map is
    stale (7 days old, 10 % of its projects changed, new folders, units gone), start a build in the background.
    At most one check per MAP_CHECK_EVERY, and none while a build holds the lock. A build takes ~25 s and the Stop
    hook that runs this pass has 60 s shared with everything else, so the build is detached, never waited on.
    Returns what it did, for watch.json. Never raises."""
    cache = Path(cfg.storage.get("cache") or Path.home() / ".cache" / "scribe")
    stamp = cache / "map.checked"
    now = now or time.time()
    try:
        if stamp.exists() and now - stamp.stat().st_mtime < MAP_CHECK_EVERY:
            return "checked recently"
        from .map import settings as MS, store as TS
        MS.configure(cfg.data.get("map"), cache, cfg)
        if TS.building():
            return "build running"
        if not os.path.exists(TS.store_path()):
            return "no map: the first build is by hand (scribe map build)"
        cache.mkdir(parents=True, exist_ok=True)
        stamp.touch()
        from sieve import core
        f = TS.freshness(TS.load(), core.connect()[0])
        if not f["stale"]:
            return "fresh"
        why = (f"{f['changed']} of {f['tops']} projects changed, {f['new_dirs']} new folders, {f['gone']} gone, "
               f"{f['age_days']:.1f} d old")
        (spawn or _spawn_map_build)(cfg, cache)
        return f"rebuild started ({why})"
    except Exception as e:                    # a hook never fails on the map
        return f"error: {type(e).__name__}: {e}"


def _spawn_map_build(cfg, cache):
    import subprocess, sys
    args = [sys.executable, "-m", "scribe"] + (["--config", str(cfg.source)] if cfg.source else []) + ["map", "build"]
    with open(cache / "map.build.log", "a") as log:
        log.write(f"\n--- {dt.datetime.now().isoformat(timespec='seconds')} watch: {' '.join(args)}\n")
        log.flush()
        subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, start_new_session=True,
                         cwd=str(cfg.base), env=os.environ.copy())


def problem_keys(vs):
    return sorted({f"{v.severity}|{v.rule}|{v.record}|{v.message}" for v in vs if v.severity != "info"})


def seen(cfg, vs, today=None):
    """Someone ran the checks and saw the output: nothing is 'new' any more. A no-op before the first watch run."""
    st = load_state(cfg)
    if not st:
        return
    st["problems"], st["new"] = problem_keys(vs), []
    from .rules import SEVERITIES
    st["counts"] = {s: sum(1 for v in vs if v.severity == s) for s in SEVERITIES}
    st["checked_on"] = str(today or dt.date.today())
    _state_path(cfg).write_text(json.dumps(dict(MARK, **{k: v for k, v in st.items() if k != "_"}), indent=1))


def waiting(cfg, store):
    return {p: e for p, e in handled_by_cite(store, queued(cfg)).items() if not e.get("done")}


def notice(cfg, store):
    """One line when there's something to act on, else ''."""
    st = load_state(cfg)
    if not st:
        return ""
    w = waiting(cfg, store)
    cov = [p for p, e in w.items() if e.get("where") == "covered"]
    errs = (st.get("counts") or {}).get("error", 0)
    new = st.get("new") or []
    bits = []
    if cov:
        names = ", ".join(cites.tilde(p) for p in sorted(cov)[:3]) + (" …" if len(cov) > 3 else "")
        bits.append(f"{len(cov)} new write-up(s) in folders the records cite ({names}): `scribe queue`")
    if errs:
        bits.append(f"{errs} error(s): `scribe check`")
    if new:
        bits.append(f"{len(new)} problem(s) new since the last run: `scribe check`")
    try:
        from . import clues as K
        week = str(dt.date.today() - dt.timedelta(days=7))
        recent = [c for c in K.open_cases(cfg) if str(c.get("opened") or "")[:10] >= week]
        if recent:
            bits.append(f"{len(recent)} case(s) opened this week on suspected errors: `scribe case`")
        from . import harvest as H
        pend = [r for r in H.load(cfg).values() if r["status"] == "pending"]
        if pend:
            hi = sum(1 for r in pend if r.get("priority") == "high")
            bits.append(f"{len(pend)} harvested candidate clue(s) to file or dismiss"
                        + (f", {hi} from the author's pushback" if hi else "") + ": `scribe harvest list`")
    except Exception:
        pass
    try:                                          # the weekly check-in's attention lines (written by a scheduled job)
        ck = json.loads((Path(cfg.storage["review"]) / "triage" / "checkin-latest.json").read_text())
        if ck.get("attention") and str(ck.get("date", "")) >= str(dt.date.today() - dt.timedelta(days=8)):
            bits.append(f"check-in {ck['date']}: {len(ck['attention'])} item(s) — {ck['attention'][0][:140]}"
                        + (f" (+{len(ck['attention']) - 1} more: {cites.tilde(ck['report'])})" if len(ck["attention"]) > 1 else ""))
    except (OSError, ValueError, KeyError):
        pass
    if not bits:
        return ""
    return f"scribe ({Path(cfg.storage['records']).parent}): " + "; ".join(bits) + "."
