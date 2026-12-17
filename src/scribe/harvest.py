"""Harvest: candidate clues found in session transcripts, with no model.

Agents rarely stop to file a report (sieve's miss log held 1 entry in 6 days; the map's first audit found 0 real uses).
So `scribe watch` (the Stop hook) reads what each session wrote since the last pass and keeps two kinds of moment:

- **the author pushing back** ("no, that's wrong", "we decided …", "that's not what I asked") in the author's own turns
  (tool results, system text and pasted material are skipped). Priority high, with the assistant's text just before
  it, which is usually the claim being pushed back on;
- **an agent saying a recorded thing is wrong**: a sentence naming a record id the store holds, or a document the
  records cite, next to contradiction words ("contradicts", "is wrong", "stale", "doesn't match", "overstated" …).

A candidate is **not a clue**. It names no exact words and cites no lines, so it opens no case and puts no ⚠ on any
record. It waits in `review/harvest.jsonl` until someone (an agent in a later session; the cheap locate rung later)
turns it into a clue with `scribe clue … --from h-N`, which supplies the quote and evidence and links the transcript
line as how it was found, or dismisses it with a reason. Precision matters little here; catching the real problems
noticed in passing matters more.

Config (optional, under `clues:`):

    clues:
      harvest:
        since: 2026-12-15        # ignore transcript lines older than this (default: the first harvest's date)
        subagents: false         # reviewers' and readers' transcripts hold verdicts already logged elsewhere
"""
import datetime as dt
import glob
import json
import os
import re
from pathlib import Path

from . import cites

MARK = {"_": "sieve:generated (scribe harvest: candidate clues from transcripts; not a source document)"}
DEFAULT_GLOBS = ["~/.claude/projects/*/*.jsonl", "~/.claude/projects/*/*/subagents/*.jsonl"]

AGENT_WORDS = re.compile(
    r"\b(contradict\w*|(?:is|was|are|were) wrong|wrongly|doesn'?t match|does not match|don'?t match|mismatch\w*|"
    r"disagree\w*|inconsisten\w*|stale|out of date|outdated|overstat\w*|understat\w*|overclaim\w*|no longer (?:true|holds?)|"
    r"superseded|actually (?:says?|shows?|is|was|holds?)|never (?:ran|run|happened|stated)|not what (?:it|the \w+) says|"
    r"misread\w*|mislabel\w*|misattribut\w*|(?:should|ought to) (?:say|read|be) |isn'?t (?:true|there|in the)|"
    r"not (?:in|backed by) the (?:data|source|report|cited lines)|unsupported|was corrected|corrected to)\b", re.I)
AUTHOR_START = re.compile(
    r"^\s*(?:no\b[,.!—-]?|nope\b|wrong\b|incorrect\b|not (?:right|true|correct|quite)\b|actually\b|wait\b[,.!]?|"
    r"that'?s (?:not|wrong|incorrect)|that is (?:not|wrong)|you(?:'re| are) (?:wrong|mistaken)|hold on\b)", re.I)
AUTHOR_ANY = re.compile(
    r"\b(that'?s not (?:right|true|correct|what (?:i|we) (?:asked|said|meant|decided))|that'?s (?:wrong|incorrect)|"
    r"you(?:'re| are) (?:wrong|mistaken)|we (?:already )?(?:decided|ruled|agreed)|i (?:already )?(?:said|told you|asked for)|"
    r"that (?:was|is) (?:never|not) (?:the case|true|decided)|didn'?t (?:say|ask|decide) that|isn'?t what (?:i|we)|"
    # provenance doubt and gap questions: the author's most common pushback in practice (12-13→15 transcripts)
    r"not sure (?:what|where) (?:that|this|it)(?:'s| is)? ?(?:is )?(?:based on|from|comes? from)|"
    r"what(?:'s| is) (?:that|this) based on|where did (?:that|this|you get)|are you sure|"
    r"(?:that|this) doesn'?t (?:sound|seem|look) right|i don'?t think (?:that'?s|this is) (?:right|true|correct)|"
    r"did we not \w+|i'?m not sure we (?:did|ran|tested|have|ever))", re.I)
TAGS = re.compile(r"<(system-reminder|pasted_content|command-[a-z-]+|local-command-[a-z-]+|ide_[a-z_]+)[^>]*>.*?</\1[^>]*>",
                  re.S)
SENT = re.compile(r"(?<=[.!?])\s+|\n+")
PATHISH = re.compile(r"(?:~|/Users/[^/\s]+)/[^\s`'\"),;]+")
ID_IN_TEXT = re.compile(r"\b[A-Z][A-Z0-9]{0,7}-\d+\b")


def conf(cfg):
    return ((cfg.data.get("clues") or {}).get("harvest") or {}) if hasattr(cfg, "data") else {}


def log_path(cfg):
    d = Path(cfg.storage["review"])
    d.mkdir(parents=True, exist_ok=True)
    return d / "harvest.jsonl"


def cursor_path(cfg):
    return Path(cfg.storage.get("cache") or "~/.cache/scribe").expanduser() / "harvest.cursor.json"


def transcript_files():
    """Claude Code transcripts, through sieve's own list (its config and exclusions) when sieve is importable."""
    try:
        from sieve import core, routes
        files = routes.transcript_files()
        projects, sessions, _ = routes._exclusions()
        import fnmatch
        out = []
        for p in files:
            project, session, _ = routes.where(p)
            if session in sessions or any(fnmatch.fnmatch(project, g) for g in projects):
                continue
            out.append(p)
        return out
    except Exception:
        return sorted({os.path.realpath(p) for g in DEFAULT_GLOBS for p in glob.glob(os.path.expanduser(g))})


def _where(path):
    p = Path(path)
    if p.parent.name == "subagents":
        return p.parent.parent.parent.name, p.parent.parent.name, True
    return p.parent.name, p.stem, False


def _texts(d):
    """('author'|'assistant', text) for a transcript line, or None: the author's own words and the assistant's prose
    only; tool calls, tool results, thinking, meta lines and system text are left out."""
    t = d.get("type")
    msg = d.get("message") or {}
    c = msg.get("content")
    if t == "assistant":
        parts = [b.get("text", "") for b in c or [] if isinstance(b, dict) and b.get("type") == "text"]
        who = "assistant"
    elif t == "user" and not d.get("isMeta") and not d.get("toolUseResult") and not d.get("isCompactSummary"):
        if isinstance(c, str):
            parts = [c]
        else:
            parts = [b.get("text", "") for b in c or [] if isinstance(b, dict) and b.get("type") == "text"]
        who = "author"
    else:
        return None
    text = TAGS.sub(" ", "\n".join(p for p in parts if p)).strip()
    if not text or (who == "author" and text.startswith(("[Request interrupted", "Caveat:", "<",
                                                          "This session is being continued"))):
        return None
    return who, text


def _window(sents, i, width=500):
    s = " ".join(sents[max(0, i - 1):i + 2]).strip()
    return s if len(s) <= width else s[:width - 1] + "…"


def scan_text(who, text, known_ids, known_paths):
    """Candidate moments in one message: [(trigger, snippet, ids, paths)]."""
    out = []
    if who == "author":
        m = AUTHOR_START.match(text) or AUTHOR_ANY.search(text)
        if m:
            ids = [x for x in dict.fromkeys(ID_IN_TEXT.findall(text)) if x in known_ids]
            out.append((m.group(0).strip()[:40], text[:600] + ("…" if len(text) > 600 else ""), ids, []))
        return out
    sents = [s for s in SENT.split(text) if s.strip()]
    for i, s in enumerate(sents):
        m = AGENT_WORDS.search(s)
        if not m:
            continue
        near = " ".join(sents[max(0, i - 1):i + 2])
        ids = [x for x in dict.fromkeys(ID_IN_TEXT.findall(near)) if x in known_ids]
        paths = [p for p in dict.fromkeys(PATHISH.findall(near))
                 if any(str(Path(os.path.expanduser(p.rstrip(".:"))).resolve()).startswith(k) for k in known_paths)]
        if ids or paths:
            out.append((m.group(0), _window(sents, i), ids, paths[:3]))
    return out


def _known(store):
    ids = {r.id for r in store.records}
    paths = set()
    for r in store.records:
        for c in r.cites:
            if isinstance(c, dict) and c.get("path"):
                try:
                    paths.add(str(cites.resolve(c["path"], Path(r.path).parent).resolve()))
                except Exception:
                    pass
    return ids, paths


def load(cfg):
    """{candidate id: row with status pending | filed | dismissed}."""
    out = {}
    p = log_path(cfg)
    if not p.exists():
        return out
    for ln in p.read_text(encoding="utf-8").splitlines():
        try:
            r = json.loads(ln)
        except ValueError:
            continue
        if not isinstance(r, dict) or "_" in r:
            continue
        if r.get("event"):
            if r.get("id") in out:
                out[r["id"]]["status"] = r["event"]
                out[r["id"]]["settled"] = r
            continue
        out[r["id"]] = dict(r, status="pending")
    return out


def _append(cfg, rows):
    if not rows:
        return
    p = log_path(cfg)
    new = not p.exists()
    with open(p, "a", encoding="utf-8") as fh:
        if new:
            fh.write(json.dumps(MARK) + "\n")
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")


def run(cfg, store, since=None, dry=False, files=None, full=False):
    """Read transcript bytes not read before (all of each file with full=True, as for a recall test), keep candidate
    moments dated on or after `since`. Returns (new candidates, files read)."""
    c = conf(cfg)
    cp = cursor_path(cfg)
    try:
        cursor = json.loads(cp.read_text())
    except (OSError, ValueError):
        cursor = {}
    first = not cursor
    since = str(since or c.get("since") or cursor.get("_since") or dt.date.today())
    offsets = cursor.get("files") or {}
    have = load(cfg)
    seen_keys = {(r.get("session"), r.get("line"), r.get("who")) for r in have.values()}
    nums = [int(k.split("-")[1]) for k in have if k.startswith("h-")]
    n = max(nums) if nums else 0
    ids, paths = _known(store)
    new, read = [], 0
    for path in files if files is not None else transcript_files():
        project, session, sub = _where(path)
        if sub and not c.get("subagents", False):
            continue
        try:
            size = os.path.getsize(path)
        except OSError:
            continue
        start = 0 if full else int(offsets.get(path, 0))
        if start > size:
            start = 0                                 # the file was replaced
        if start == size:
            continue
        if first and not full and since == str(dt.date.today()) and path not in offsets and files is None:
            offsets[path] = size                      # first pass: history is seen, not harvested
            continue
        read += 1
        line_no = 0 if start == 0 else int((cursor.get("lines") or {}).get(path, 0))
        last_assistant = None
        with open(path, "rb") as fh:
            fh.seek(start)
            pos = start
            for raw in fh:
                if not raw.endswith(b"\n"):
                    break                             # a line still being written: next pass
                pos += len(raw)
                line_no += 1
                try:
                    d = json.loads(raw)
                except ValueError:
                    continue
                got = _texts(d)
                if not got:
                    continue
                who, text = got
                if str(d.get("timestamp") or "")[:10] < since:
                    if who == "assistant":
                        last_assistant = text
                    continue
                for trigger, snippet, rids, rpaths in scan_text(who, text, ids, paths):
                    key = (session, line_no, who)
                    if key in seen_keys:
                        continue
                    seen_keys.add(key)
                    n += 1
                    row = {"id": f"h-{n}", "ts": d.get("timestamp"), "session": session, "project": project,
                           "transcript": cites.tilde(path), "line": line_no, "who": who, "trigger": trigger,
                           "snippet": snippet, "ids": rids, "paths": [cites.tilde(p) for p in rpaths],
                           "priority": "high" if who == "author" else "normal"}
                    if who == "author" and last_assistant:
                        row["before"] = last_assistant[-500:]
                    new.append(row)
                if who == "assistant":
                    last_assistant = text
        offsets[path] = pos
        cursor.setdefault("lines", {})[path] = line_no
    if not dry:
        _append(cfg, new)
        cursor.update({"files": offsets, "_since": cursor.get("_since") or since})
        cp.parent.mkdir(parents=True, exist_ok=True)
        cp.write_text(json.dumps(dict(MARK, **{k: v for k, v in cursor.items() if k != "_"})))
    return new, read


def settle(cfg, hid, event, by, why="", clue=None):
    have = load(cfg)
    if hid not in have:
        raise ValueError(f"no harvested candidate {hid}")
    if event == "dismissed" and not str(why).strip():
        raise ValueError("--why: say why it is not a clue")
    row = {"id": hid, "event": event, "by": by, "ts": dt.datetime.now().isoformat(timespec="seconds")}
    if why:
        row["why"] = why
    if clue:
        row["clue"] = clue
    _append(cfg, [row])
    return have[hid]
