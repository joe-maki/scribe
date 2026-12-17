"""scribe: a cited, self-checking record of what was learned. The vocabulary comes from config.

  scribe init [DIR] [--profile NAME]      write a scribe.yaml that extends a profile
  scribe config                           where the config came from, storage, kinds, rules, trackers, views
  scribe kinds [KIND]                     the kinds and their fields, from config
  scribe cite PATH:A-B [PATH:A-B ...]     stamp cites (path, lines, sha, head, read) to paste into a record
  scribe stamp [FILE ...]                 fill in sha / head / read for cites written as PATH:A-B or without a sha
  scribe new KIND [HEADLINE] [--append]   the next id and an empty block for KIND (--append: add it to the records)
  scribe ls [KIND] [--where FIELD=VALUE]  list records
  scribe check [--json FILE] [--write]    run every check and rule; --write puts flags on the review page
  scribe render [VIEW ...]                write the view pages
  scribe track [TRACKER ...] [--json F]   run trackers and write their pages
  scribe review packet ID [--for write] [--wide] [--out F]
                                          a packet of ID's interpretive sentences beside their records and cited
                                          lines: verdict slots for a reviewer, or a brief for a writer
  scribe review apply FILE --by NAME      log the verdicts filled in a packet (never edits a record)
  scribe review status [ID ...]           per record: sentences, reviewed, objections, unreviewed
  scribe review stats                     each reviewer against the authority; how revisions fared
  scribe extract packet ID... [--chain ID] [--fields F,G] [--out F]
                                          a BLIND packet: the cited sources and the field schema, never the record
  scribe extract apply FILE --by NAME     store a second reader's reads
  scribe extract report [ID...] [--out F] compare reads with the records now: agreement per field, disagreements
  scribe extract adjudicate [ID...]       a third reader's packet: source + the two answers as A/B, shuffled
  scribe extract adjudicate FILE --by N   log which answer the source supports (record upheld / overturned)
  scribe data try FILE                    try candidate data pointers ({ID: [pointer, ...]} in YAML) against each record's
                                          stated values, without touching the records: value found, match or not
  scribe put CHANGES.yaml --by NAME [--why T] [--dry-run]
                                          add or amend records through the gate: the change is checked first and
                                          refused whole if it adds an error; every decision and change is logged
  scribe history ID                       the logged changes to a record, field by field
  scribe context "QUESTION" [--budget N] [--pin ID] [--kinds K] [--depth N] [--out F]
                                          a deterministic, cited bundle of the records that bear on a question, packed
                                          to a token budget, each with its certainty, trust line and open problems
  scribe graph trace ID [--back|--forward] [--depth N]   what ID rests on and cites (forward), what rests on it (back)
  scribe graph impact ID|PATH             everything that rests on a record or cites a document, at any depth
  scribe graph export [FILE]              the record graph as JSON Graph Format (cartographer's format), default
                                          storage.cache/graph.json
  scribe graph stale                      records resting on something changed since they were written, with the path
  scribe ack ID [--field F] --by NAME     ID's text was re-read against what it rests on: re-stamp those edges
  scribe watch [--force] [--quiet]        (a Stop/SessionEnd hook) queue new or changed write-ups under the watched
                                          roots; when records or cited sources changed, check and render
  scribe notice                           (a SessionStart hook) one line when something waits, else nothing
  scribe queue [--all] | queue done PATH... --by NAME
                                          write-ups waiting for a records pass; mark some handled
  scribe registry [NAME] [WORDS] [--id ID] the entries of the registries read in place (registries:), filtered by words;
                                          --id shows one entry and the records that point at it
  scribe map build | units [PATH] | hop UNIT | hubs | tools [WORDS] | report | export --graphml F | learn
            | related WORDS [--from UNIT] [--users|--sources]
                                          the map of projects under sieve's roots (moved from sieve's cartographer):
                                          units from folder markers, edges from sieve's link table and script runs
  scribe brief TOPIC [-n N]               what the records say on a topic: the pages' summary sentences and open
                                          items, the best records with live status, the projects they cite, and the
                                          write-ups there that no record covers yet (where sieve takes over)
  scribe related ID | FILE | WORDS... [--from UNIT] [--users|--sources] [-n N]
                                          one graph, records and projects together: from a record, what it rests on
                                          and what rests on it, the projects its cites fall in, other records on the
                                          same files, documents elsewhere linking to them; from a file, the records
                                          citing it; from wordings or a unit, the map's rows plus the records in them
  scribe trust [ID...]                    per record: stated values rechecked against data, found in a report line,
                                          or unbacked; and fields a blind second read agreed on
  scribe clue TARGET --class C [--quote Q] [-e PATH:A-B[#role] ...] [--settle-by T] [--data PATH#KEY]
              [--propose OP[:FIELD=VALUE]] [--doing T] [--how T] [--confidence C] [--by NAME] | --file CLUE.yaml
                                          file a suspected error (a clue) about a record, a sentence (ID#field.N), a
                                          document range or a map unit. It changes nothing: it joins the case on that
                                          target and class, and free code checks run on it at once
  scribe harvest [run] [--since D] [--dry-run] [--full] | list [--all] | dismiss h-N --why T --by NAME
                                          candidate clues found in session transcripts (the author pushing back; an
                                          agent saying a recorded thing is wrong). They open no case until filed with
                                          `scribe clue … --from h-N`
  scribe case [list] [--all] | show ID | check | close ID --as OUTCOME --why T --by NAME [--change C] [--flag FL-N]
                                          the open cases (biggest blast radius first), one case's clues and events,
                                          the free re-check (doubted text changed → overtaken), a logged verdict
"""
import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path

import yaml

from . import blocks, cites, config as C, extract as X, provenance as P, render as R, review as RV, rules as RU, \
    track as T, units as U
from .store import Store

STARTER = """# scribe config. Everything here merges over the profiles named in `extends`.
extends: {profile}

storage:
  base: .              # records, pages and review resolve from here
  records: records
  pages: pages
  review: review
  cache: ~/.cache/scribe
"""


def _cfg(a):
    cfg = C.load(a.config)
    RU.validate(cfg)
    return cfg


def cmd_init(a):
    d = Path(a.dir or ".").expanduser()
    d.mkdir(parents=True, exist_ok=True)
    p = d / "scribe.yaml"
    if p.exists() and not a.force:
        print(f"{p} exists (use --force to overwrite)")
        return 1
    p.write_text(STARTER.format(profile=a.profile))
    for sub in ("records", "pages", "review"):
        (d / sub).mkdir(exist_ok=True)
    print(f"wrote {p} (extends {a.profile}); records go in {d / 'records'}")
    return 0


def cmd_config(a):
    cfg = _cfg(a)
    print(f"config: {cfg.source}")
    for k, v in cfg.storage.items():
        print(f"  {k:8} {v}")
    print(f"kinds ({len(cfg.kinds)}): " + ", ".join(f"{k.id} ({k.id_prefix})" for k in cfg.kinds.values()))
    print(f"rules ({len(cfg.rules)}): " + ", ".join(cfg.rules))
    print(f"trackers ({len(cfg.trackers)}): " + ", ".join(cfg.trackers))
    print(f"views ({len(cfg.views)}): " + ", ".join(cfg.views))
    return 0


def cmd_kinds(a):
    cfg = _cfg(a)
    ks = [cfg.kinds[a.kind]] if a.kind else list(cfg.kinds.values())
    for k in ks:
        print(f"{k.id}  ({k.id_prefix}-NNN, cite {k.cite})" + (f"  {k.doc}" if k.doc else ""))
        for f in k.fields.values():
            extra = f" [{' | '.join(map(str, f.values))}]" if f.values else ""
            extra += f" → {' | '.join(f.kinds)}" if f.kinds else ""
            req = "*" if f.required else " "
            print(f"   {req}{f.name:18} {f.type}{extra}" + (f"  {f.doc}" if f.doc else ""))
        print()
    return 0


def cmd_cite(a):
    out = []
    for spec in a.specs:
        try:
            path, s, e = cites.parse_spec(spec)
            out.append(cites.stamp(path, s, e))
        except ValueError as err:
            print(f"error: {err}", file=sys.stderr)
            return 1
    print(yaml.safe_dump({"cite": out}, sort_keys=False, allow_unicode=True, width=1000).rstrip())
    return 0


def stamp_text(text, path, today=None):
    """Stamp every unstamped cite in the blocks of `text`. Returns (new text, cites stamped, errors).
    Only headers holding an unstamped cite are rewritten; stamped cites are never re-stamped (that would hide drift)."""
    lines = text.split("\n")
    parsed = blocks.parse(text, path)
    done, errors = 0, []
    base = Path(path).parent
    for rec in reversed(parsed.records):
        if rec.error or not rec.header or not any(cites.needs_stamp(c) for c in rec.cites):
            continue
        new, here = [], 0
        for c in rec.cites:
            if not cites.needs_stamp(c):
                new.append(c)
                continue
            try:
                new.append(cites.complete(c, base, today))
                here += 1
            except ValueError as err:
                errors.append(f"{path}:{rec.line} {rec.id}: {err}")
                new.append(c)
        if here:
            first, last = rec.header
            body = _splice_cites(lines[first + 1:last], new) if lines[first].strip() == blocks.OPEN else None
            if body is None:
                errors.append(f"{path}:{rec.line} {rec.id}: can't rewrite only the `cite:` entry of this header "
                              f"(it must be one top-level `cite:` key); stamp it by hand with `scribe cite`")
                continue
            done += here
            lines[first + 1:last] = body
    return "\n".join(lines), done, errors


_CITE_KEY_RE = re.compile(r"^cite\s*:")


def _splice_cites(header, new_cites):
    """The header lines with only the top-level `cite:` entry replaced, so comments, number spellings and layout
    elsewhere survive. None when there isn't exactly one such entry, or when anything but the cites would read
    back differently."""
    starts = [i for i, ln in enumerate(header) if _CITE_KEY_RE.match(ln)]
    if len(starts) != 1:
        return None
    s = starts[0]
    e = s + 1
    while e < len(header) and (not header[e].strip() or header[e][:1] in (" ", "\t", "-")):
        e += 1
    while e > s + 1 and not header[e - 1].strip():
        e -= 1
    out = header[:s] + blocks.dump_yaml({"cite": new_cites}).split("\n") + header[e:]
    try:
        before = yaml.safe_load("\n".join(header)) or {}
        after = yaml.safe_load("\n".join(out)) or {}
    except yaml.YAMLError:
        return None
    if not (isinstance(before, dict) and isinstance(after, dict)):
        return None
    before.pop("cite", None)
    if after.pop("cite", None) != new_cites or after != before:
        return None
    return out


def cmd_stamp(a):
    cfg = _cfg(a)
    files = [Path(f) for f in a.files] or sorted(Path(cfg.storage["records"]).rglob("*.md"))
    total, errs = 0, []
    for f in files:
        text = f.read_text(encoding="utf-8")
        new, n, e = stamp_text(text, str(f))
        errs += e
        if n and new != text:
            f.write_text(new, encoding="utf-8")
            print(f"{f}: {n} cite(s) stamped")
        total += n
    for e in errs:
        print(f"error: {e}", file=sys.stderr)
    print(f"{total} cite(s) stamped in {len(files)} file(s)" + (f" · {len(errs)} error(s)" if errs else ""))
    return 1 if errs else 0


def cmd_new(a):
    cfg = _cfg(a)
    kind = cfg.kinds.get(a.kind)
    if not kind:
        print(f"unknown kind '{a.kind}' (known: {', '.join(cfg.kinds)})", file=sys.stderr)
        return 1
    st = Store(cfg).load()
    rid = st.next_id(kind)
    fields = {n: ([] if f.type in ("list", "refs", "steps") else None) for n, f in kind.fields.items()
              if f.required or a.all_fields}
    text = blocks.serialize(rid, kind.id, a.headline or "", fields)
    if a.append:
        target = Path(a.file).expanduser() if a.file else st.default_file(kind)
        target.parent.mkdir(parents=True, exist_ok=True)
        prev = target.read_text() if target.exists() else ""
        target.write_text(prev + ("\n" if prev and not prev.endswith("\n\n") else "") + text)
        print(f"{rid} appended to {target}")
    else:
        print(text, end="")
    return 0


def cmd_ls(a):
    cfg = _cfg(a)
    st = Store(cfg).load()
    recs = [r for r in st.records if (not a.kind or r.kind == a.kind)]
    for w in a.where or []:
        k, _, v = w.partition("=")
        recs = [r for r in recs if str(r.fields.get(k)) == v]
    for r in recs:
        tomb = " (removed)" if st.is_tombstone(r) else ""
        print(f"{r.id:10} {r.kind:12} {r.headline}{tomb}   {cites.tilde(r.path)}:{r.line}")
    print(f"{len(recs)} records")
    return 0


def _review_page(cfg, vs, today):
    mark = "\n".join(f"{k}: {v}" for k, v in (cfg.page_mark or {}).items())
    out = [f"---\n{mark}\nview: review\ngenerated: {today}\n---", "# Review: what `scribe check` found", "",
           f"{len(vs)} items. Generated; fix the records or the sources, then run `scribe check --write` again.", ""]
    for sev in RU.SEVERITIES:
        rows = [v for v in vs if v.severity == sev]
        if not rows:
            continue
        out += [f"## {sev} ({len(rows)})", "", "| record | rule | lens | message | where |", "|---|---|---|---|---|"]
        for v in rows:
            msg = v.message + (f" ({v.why})" if v.why else "")
            out.append(f"| {v.record} | {v.rule} | {v.lens} | {msg.replace('|', '/')} | "
                       f"`{cites.tilde(v.path)}:{v.line}` |")
        out.append("")
    return "\n".join(out) + "\n"


def cmd_check(a):
    cfg = _cfg(a)
    st = Store(cfg).load()
    vs = RU.run(cfg, st)
    from . import graph as G
    stamps = G.load_stamps(cfg)
    added = G.baseline(cfg, G.build(cfg, st), stamps, dt.date.today())
    if added:
        G.save_stamps(cfg, stamps)
    for v in vs:
        tag = f" [{v.lens}]" if v.lens else ""
        print(f"{v.severity:5} {v.rule}{tag}  {v.record or '-'}  {v.message}   {cites.tilde(v.path)}:{v.line}")
    counts = {s: sum(1 for v in vs if v.severity == s) for s in RU.SEVERITIES}
    print(f"{len(st.records)} records in {len(st.files)} files · " + " · ".join(f"{n} {s}" for s, n in counts.items())
          + (f" · {added} new resting edge(s) stamped as they stand" if added else ""))
    from . import watch as W
    W.seen(cfg, vs)                     # the output was shown: the SessionStart notice stops repeating it
    if a.json:
        Path(a.json).write_text(json.dumps([v.as_dict() for v in vs], indent=1))
    if a.write:
        d = Path(cfg.storage["review"])
        d.mkdir(parents=True, exist_ok=True)
        (d / "review.md").write_text(_review_page(cfg, vs, dt.date.today()))
        print(f"wrote {d / 'review.md'}")
    return 1 if counts["error"] else 0


def cmd_render(a):
    cfg = _cfg(a)
    st = Store(cfg).load()
    pages = R.render(cfg, st, only=a.views or None)
    for p in sorted(pages):
        print(f"wrote {p}")
    print(f"{len(pages)} pages")
    return 0


def cmd_track(a):
    cfg = _cfg(a)
    ids = a.trackers or list(cfg.trackers)
    if not ids:
        print("no trackers configured")
        return 0
    for tid in ids:
        items, written, tr = T.run(cfg, tid, json_path=a.json if len(ids) == 1 else None)
        counts = {s: sum(1 for i in items if i.status == s) for s in T.ORDER}
        labels = cfg.trackers[tid].get("labels") or {}
        print(f"{tid}: {len(items)} items from {sum(len(v) for v in tr.units.values())} files in {len(tr.units)} "
              f"units · " + " · ".join(f"{n} {labels.get(s, s)}" for s, n in counts.items()))
        if tr.skipped_dirs:
            print(f"  skipped {len(tr.skipped_dirs)} dataset folders ({sum(n for _, n in tr.skipped_dirs)} files)")
        for p in written:
            print(f"  wrote {p}")
    return 0


def cmd_review(a):
    cfg = _cfg(a)
    st = Store(cfg).load()
    if a.action == "packet":
        if len(a.args) != 1 or a.args[0] not in st.by_id:
            print("usage: scribe review packet ID (an existing record)", file=sys.stderr)
            return 2
        rec = st.by_id[a.args[0]]
        text = RV.packet(cfg, st, rec, mode=a.mode, wide=a.wide)
        out = Path(a.out).expanduser() if a.out else (
            Path(cfg.storage["review"]) / "packets" / f"{rec.id}-{a.mode}-{dt.date.today()}.md")
        out.parent.mkdir(parents=True, exist_ok=True)
        if out.exists() and not a.force:
            print(f"{out} exists (use --force, or --out another file)", file=sys.stderr)
            return 1
        out.write_text(text, encoding="utf-8")
        n = sum(1 for ln in text.splitlines() if RV.HEAD_RE.match(ln))
        print(f"wrote {out} ({n} sentences)")
        return 0
    if a.action == "apply":
        if len(a.args) != 1 or not a.by:
            print("usage: scribe review apply FILE --by NAME", file=sys.stderr)
            return 2
        f = Path(a.args[0]).expanduser()
        logged, problems = RV.apply(cfg, st, f.read_text(encoding="utf-8"), a.by, source=cites.tilde(f))
        for p in problems:
            print(f"note: {p}", file=sys.stderr)
        counts = {}
        for e in logged:
            counts[e["verdict"]] = counts.get(e["verdict"], 0) + 1
        print(f"logged {len(logged)} verdict(s) by {a.by} to {RV.log_path(cfg)}: "
              + (", ".join(f"{n} {v}" for v, n in sorted(counts.items())) or "none filled in"))
        return 0
    if a.action == "status":
        recs = [st.by_id[i] for i in a.args if i in st.by_id] or None
        rows = RV.status(cfg, st, recs)
        tot = [0, 0, 0, 0]
        for rid, (n, ok, bad, un) in rows.items():
            tot = [x + y for x, y in zip(tot, (n, ok, bad, un))]
            if recs or bad or ok:
                print(f"{rid:10} {n:3} sentences · {ok} reviewed ok · {bad} objection(s) · {un} unreviewed")
        print(f"{len(rows)} records · {tot[0]} sentences · {tot[1]} reviewed ok · {tot[2]} objections · "
              f"{tot[3]} unreviewed")
        return 0
    if a.action == "stats":
        print(json.dumps(RV.stats(cfg), indent=1))
        return 0
    print("review actions: packet, apply, status, stats", file=sys.stderr)
    return 2


def _targets(cfg, st, ids, chain=None):
    kinds = set(X.conf(cfg).get("kinds") or cfg.kinds)
    recs = [st.by_id[i] for i in ids if i in st.by_id]
    if chain:
        if chain not in st.by_id:
            raise ValueError(f"no record {chain}")
        recs += [st.by_id[i] for i in sorted(U.page_records(cfg, st, st.by_id[chain]))
                 if i in st.by_id and st.by_id[i].kind in kinds and not st.is_tombstone(st.by_id[i])]
    return list({r.id: r for r in recs}.values())


def cmd_extract(a):
    cfg = _cfg(a)
    st = Store(cfg).load()
    if a.action == "packet":
        recs = _targets(cfg, st, a.args, a.chain)
        if not recs:
            print("usage: scribe extract packet ID... or --chain ID", file=sys.stderr)
            return 2
        out = Path(a.out).expanduser() if a.out else (
            Path(cfg.storage["review"]) / "packets" / f"extract-{a.chain or recs[0].id}-{dt.date.today()}.md")
        out.parent.mkdir(parents=True, exist_ok=True)
        if out.exists() and not a.force:
            print(f"{out} exists (use --force, or --out another file)", file=sys.stderr)
            return 1
        only = [x.strip() for x in a.fields.split(",")] if a.fields else None
        out.write_text(X.packet(cfg, st, recs, only=only), encoding="utf-8")
        print(f"wrote {out} ({len(recs)} records)")
        return 0
    if a.action == "apply":
        if len(a.args) != 1 or not a.by:
            print("usage: scribe extract apply FILE --by NAME", file=sys.stderr)
            return 2
        f = Path(a.args[0]).expanduser()
        rows, problems = X.apply(cfg, st, f.read_text(encoding="utf-8"), a.by, source=cites.tilde(f))
        for p in problems:
            print(f"note: {p}", file=sys.stderr)
        print(f"stored {len(rows)} read(s) by {a.by} in {X.log_path(cfg)}")
        return 0
    if a.action == "report":
        recs = _targets(cfg, st, a.args, a.chain) or None
        text = X.report(cfg, st, recs)
        if a.out:
            Path(a.out).expanduser().write_text(text, encoding="utf-8")
            print(f"wrote {a.out}")
        else:
            print(text, end="")
        return 0
    if a.action == "adjudicate":
        if a.by:                                   # apply a filled adjudication packet
            if len(a.args) != 1:
                print("usage: scribe extract adjudicate FILE --by NAME", file=sys.stderr)
                return 2
            f = Path(a.args[0]).expanduser()
            rows = X.adjudication_apply(cfg, st, f.read_text(encoding="utf-8"), a.by, source=cites.tilde(f))
            counts = {}
            for r in rows:
                counts[r["outcome"]] = counts.get(r["outcome"], 0) + 1
            print(f"logged {len(rows)} adjudication(s): " + ", ".join(f"{n} {o}" for o, n in sorted(counts.items())))
            return 0
        skip = [x.strip() for x in a.skip.split(",")] if a.skip else ()
        text, n = X.adjudication_packet(cfg, st, _targets(cfg, st, a.args, a.chain) or None, skip=skip)
        out = Path(a.out).expanduser() if a.out else (
            Path(cfg.storage["review"]) / "packets" / f"adjudicate-{dt.date.today()}.md")
        out.parent.mkdir(parents=True, exist_ok=True)
        if out.exists() and not a.force:
            print(f"{out} exists (use --force, or --out another file)", file=sys.stderr)
            return 1
        out.write_text(text, encoding="utf-8")
        print(f"wrote {out} ({n} disagreements)")
        return 0
    print("extract actions: packet, apply, report, adjudicate", file=sys.stderr)
    return 2


def cmd_trust(a):
    cfg = _cfg(a)
    st = Store(cfg).load()
    vf = P.values_field(cfg)
    recs = [st.by_id[i] for i in a.ids if i in st.by_id] or [r for r in st.records if not r.error
                                                           and not st.is_tombstone(r) and (r.data or r.fields.get(vf))]
    tot = {"values": 0, "data": 0, "cite": 0, "none": 0, "rf": 0, "ra": 0}
    for r in recs:
        rf, ra = X.agreement(cfg, r, st)
        t = P.trust(cfg, st, r, reads=(rf, ra) if rf else None)
        for k in ("values", "data", "cite", "none"):
            tot[k] += t[k]
        tot["rf"] += rf
        tot["ra"] += ra
        print(f"{r.id:8} {P.trust_label(t) or '(no stated values)'}")
    print(f"{len(recs)} records · values: {tot['data']}/{tot['values']} rechecked against data, {tot['cite']} only in a "
          f"report line, {tot['none']} unbacked · double-read: {tot['ra']}/{tot['rf']} fields agree")
    return 0


def cmd_put(a):
    from . import gate as GT
    cfg = _cfg(a)
    st = Store(cfg).load()
    try:
        changes = yaml.safe_load(Path(a.file).read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as e:
        print(f"can't read {a.file}: {e}", file=sys.stderr)
        return 2
    if isinstance(changes, dict):
        changes = [changes]
    res = GT.put(cfg, st, changes or [], a.by, a.why or "", dry=a.dry_run)
    for p in res.problems:
        print(f"problem  {p}")
    for v in res.refused:
        print(f"refused  {v.rule}  {v.record}  {v.message}")
    for c in res.changes:
        fl = ", ".join(c["fields"]) if c["fields"] else "nothing"
        print(f"{'would ' if a.dry_run else ''}{c['action']:5} {c['id']}: {fl}")
    verdict = "accepted" if res.accepted else "REFUSED, nothing written"
    print(f"{len(res.changes)} change(s) · {verdict}" + (" (dry run)" if a.dry_run and res.accepted else ""))
    return 0 if res.accepted else 1


def cmd_history(a):
    from . import gate as GT
    cfg = _cfg(a)
    rows = GT.history(cfg, a.id)
    for r in rows:
        print(f"{r.get('date')}  {r.get('action')}  by {r.get('by')}" + (f"  — {r['why']}" if r.get("why") else ""))
        for f, (old, new) in (r.get("fields") or {}).items():
            short = lambda v: (json.dumps(v, ensure_ascii=False, default=str)[:90] if v is not None else "∅")
            print(f"    {f}: {short(old)} → {short(new)}")
    if not rows:
        print(f"no logged changes to {a.id}")
    return 0


def _map(cfg):
    """The map (sieve's cartographer, moved here): configured from scribe's `map:` block, files in scribe's cache."""
    from .map import settings as MS
    MS.configure(cfg.data.get("map"), cfg.storage.get("cache") or Path("~/.cache/scribe").expanduser(), cfg)
    from sieve import core
    return core


def cmd_map(a):
    cfg = _cfg(a)
    core = _map(cfg)
    from .map import commands as TC, store as TS, runs
    if a.action == "build":
        TS.build(core.connect()[0])
        return 0
    if a.action == "learn":
        runs.learn(a.full)
        return 0
    g = TS.load()
    if a.action == "related":
        if not a.target and not a.start:
            raise SystemExit('map related: give wordings, e.g. "shared-lib" "shared lib used by", or --from UNIT')
        return TC.cmd_related(core.connect()[0], g, a.target, a.n, a.start, a.way)
    target = " ".join(a.target) if a.target else None
    if a.action == "tools":
        return TC.cmd_tools(g, target, a.n if a.n != 15 else 40, a.sort)
    if a.action == "units":
        return TC.cmd_units(g, target, a.depth, core.connect()[0])
    if a.action == "hop":
        if not target:
            raise SystemExit("map hop: name a unit (a path, an id, or a unique part of a path)")
        return TC.cmd_hop(g, target, a.n, a.fine)
    if a.action == "export":
        if not a.graphml:
            raise SystemExit(f"map export: give --graphml FILE (the JSON Graph Format file is {TS.store_path()})")
        from .map import export
        n, m = export.graphml(g, a.graphml, a.level)
        print(f"map: {n} nodes, {m} edges → {a.graphml}")
        return 0
    return TC.cmd_hubs(g, a.n) if a.action == "hubs" else TC.cmd_report(g, a.n)


def _joined(cfg, st):
    """Records joined to the map when it can be loaded; records alone otherwise (with a note why)."""
    from . import linked as L
    mapg = conn = None
    note = None
    try:
        core = _map(cfg)
        from .map import store as TS
        conn = core.connect()[0]
        mapg = TS.load()
    except SystemExit as e:
        note = str(e)
    except Exception as e:
        note = f"map unavailable ({e}); records only"
    return L.Joined(cfg, st, mapg, conn), note


def cmd_brief(a):
    from . import brief as B
    cfg = _cfg(a)
    st = Store(cfg).load()
    j, note = _joined(cfg, st)
    if note:
        print(f"({note})")
    print("\n".join(B.brief(cfg, st, " ".join(a.topic), j, n=a.n)))
    return 0


def cmd_related(a):
    """One graph: start from a record id, a document path, wordings or --from UNIT."""
    import os
    from . import linked as L
    cfg = _cfg(a)
    st = Store(cfg).load()
    mapg = conn = None
    note = None
    try:
        core = _map(cfg)
        from .map import store as TS
        conn = core.connect()[0]
        mapg = TS.load()
    except SystemExit as e:
        note = str(e)
    except Exception as e:                       # sieve missing or its index unreadable: records still answer
        note = f"map unavailable ({e}); records only"
    j = L.Joined(cfg, st, mapg, conn)
    first = a.target[0] if a.target else None
    rec = st.by_id.get(first) if first else None
    if note:
        print(f"({note})")
    if rec is not None:
        print("\n".join(L.show_record(j, first, a.n)))
        return 0
    if first and len(a.target) == 1 and os.path.isfile(os.path.expanduser(first)):
        print("\n".join(L.show_doc(j, first, a.n)))
        return 0
    if mapg is None:
        print("related: wordings and --from need the map: run `scribe map build`", file=sys.stderr)
        return 2
    if not a.target and not a.start:
        print("related: give a record id, a file, wordings, or --from UNIT", file=sys.stderr)
        return 2
    from .map import commands as TC, related as R
    v = TC.View(mapg)
    starts = [v.resolve(s) for s in a.start] if a.start else None
    seed_docs, seeds, rows = R.related(conn, mapg, a.target, n=a.n, start=starts, direction=a.way)
    print(TC.freshness_line(mapg, conn))
    if not seeds:
        print("related: find returned nothing for these wordings")
        return 0
    print(("start" if starts else "find's top 15 sit in") + ": " + " · ".join(f"{v.s(t)} ({k})" for t, k in seeds.most_common()))
    if rows:
        print("\nLinked elsewhere, strongest link first (→ they cite it · ← it cites them). Each row: the unit, the"
              "\ndocument to open (its own title), and the line where the link is made. Open only rows whose link fits.")
        print("\n".join(TC.related_rows(v, rows)))
    blk = L.records_block(j, list(seeds) + [r["unit"] for r in rows], n=6)
    if blk:
        print("\nscribe records citing into these projects (status as of now; `scribe related ID` for one):")
        print("\n".join(blk))
    return 0


def cmd_graph(a):
    from . import graph as G
    cfg = _cfg(a)
    st = Store(cfg).load()
    g = G.build(cfg, st)
    if a.action == "export":
        out, m = G.write_export(cfg, st, RU.run(cfg, st), out=a.target)
        print(f"wrote {cites.tilde(out)}: {m['nodes']} nodes, {m['edges']} edges (JSON Graph Format; sieve's find reads "
              f"the default path for its RECORDED block)")
        return 0
    if a.action == "stale":
        states = G.edge_states(cfg, g, G.load_stamps(cfg))
        sh = G.shaky(cfg, g, states)
        for x in sh:
            print(f"{x.record:8} {x.why:8} {G.path_str(x.path)}" + (f"   ({x.detail})" if x.detail else ""))
        n = {k: sum(1 for s in states if s.state == k) for k in ("current", "changed", "unstamped", "dangling")}
        print(f"{len(sh)} shaky · resting edges: {n['current']} current, {n['changed']} changed, "
              f"{n['unstamped']} unstamped, {n['dangling']} dangling")
        return 0
    if not a.target:
        print("graph trace / impact need an ID or a path", file=sys.stderr)
        return 2
    start = a.target
    if start not in g.nodes:
        hits = [n for n in g.nodes if n.startswith(("doc:", "data:")) and (n.endswith(start) or start in n)]
        if len(hits) != 1:
            print(f"{start}: {'no such record or cited file' if not hits else 'several files match: ' + ', '.join(hits)}",
                  file=sys.stderr)
            return 1
        start = hits[0]
    direction = "back" if a.action == "impact" else ("back" if a.back else "forward" if a.forward else "both")
    for node, d, e in G.trace(g, start, direction, depth=a.depth):
        rec = g.nodes.get(node)
        label = f"{rec.headline[:70]}" if rec is not None else ""
        arrow = f"{e.src} -{e.rel}→ {e.dst}"
        print(f"{'  ' * (d - 1)}{node:10} {label}   [{arrow}]")
    return 0


def cmd_context(a):
    from . import context as CX
    cfg = _cfg(a)
    st = Store(cfg).load()
    vs = RU.run(cfg, st)
    order, used = CX.pack(cfg, st, a.query, a.budget, a.kinds or None, a.pin or (), a.depth, a.breadth, vs)
    text = CX.bundle(cfg, st, a.query, order, used, a.budget)
    if a.out:
        Path(a.out).write_text(text, encoding="utf-8")
        print(f"wrote {a.out} ({sum(1 for x in order if x.full)} in full, {len(order)} in all)")
    else:
        sys.stdout.write(text)
    return 0


def cmd_ack(a):
    from . import graph as G
    cfg = _cfg(a)
    st = Store(cfg).load()
    if a.id not in st.by_id:
        print(f"no record {a.id}", file=sys.stderr)
        return 1
    g = G.build(cfg, st)
    stamps = G.load_stamps(cfg)
    keys = G.ack(cfg, g, stamps, a.id, dt.date.today(), a.by, a.field or None)
    G.save_stamps(cfg, stamps)
    print(f"{len(keys)} edge(s) re-stamped for {a.id} by {a.by}")
    return 0


def cmd_data(a):
    import yaml
    cfg = _cfg(a)
    st = Store(cfg).load()
    try:
        cand = yaml.safe_load(Path(a.file).read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError) as e:
        print(f"can't read {a.file}: {e}")
        return 2
    n = ok = 0
    for rid, ptrs in cand.items():
        if not blocks.ID_RE.match(str(rid)):
            continue                                   # notes beside the pointers (mismatches, comments)
        rec = st.by_id.get(rid)
        if isinstance(ptrs, dict):
            ptrs = ptrs.get("pointers") or []
        if rec is None:
            print(f"{rid}: no such record")
            continue
        stated = P.stated_values(cfg, rec)
        base = Path(rec.path).parent
        for ptr in ptrs or []:
            name = str((ptr or {}).get("name") or "?")
            found, why = P.read_pointer(ptr, base)
            n += 1
            if name not in stated:
                print(f"{rid:7} {name:20} not a stated value (found {found!r})")
            elif found is None:
                print(f"{rid:7} {name:20} stated {stated[name]!s:>10}  ✗ {why}")
            else:
                m = P.matches(stated[name], found, ptr.get("scale", 1))
                ok += m
                sc = ptr.get("scale", 1)
                shown = found * sc if isinstance(found, (int, float)) and not isinstance(found, bool) and sc != 1 else found
                shown = f"{shown:.6g}" if isinstance(shown, float) else repr(shown)
                print(f"{rid:7} {name:20} stated {stated[name]!s:>10}  data {shown:<14} {'✓ match' if m else '✗ MISMATCH'}")
    print(f"{ok}/{n} pointers match")
    return 0


def cmd_watch(a):
    from . import watch as W
    cfg = _cfg(a)
    try:
        out = W.run(cfg, Store, force=a.force)
    except Exception as e:                       # a hook must never break the session; say why and stop
        if a.quiet:
            return 0
        raise
    try:                                         # the map's script runs ride on this hook (they used to ride on sieve's)
        if (cfg.data.get("map") or {}).get("capture_runs", True) and "map" in cfg.data:
            _map(cfg)
            from .map import runs
            out["runs"] = runs.learn(show=lambda m: None)["runs"]
    except (Exception, SystemExit):
        pass                                     # sieve missing or a transcript unreadable: the next pass catches up
    if not a.quiet:
        c = out.get("counts") or {}
        print(f"queued {out['queued_now']} write-up(s); checked {out.get('checked_on') or 'never'}: "
              + " · ".join(f"{n} {s}" for s, n in c.items()) + f"; {len(out.get('new') or [])} new problem(s)"
              + (f"; {out['runs']} new script run(s)" if out.get("runs") else "") + f"; {out['seconds']} s")
        for k in out.get("new") or []:
            print("  new: " + k.replace("|", "  ", 3))
    return 0


def cmd_notice(a):
    from . import watch as W
    try:
        cfg = C.load(a.config)
        line = W.notice(cfg, Store(cfg).load())
    except Exception:
        return 0
    if line:
        print(line)
    return 0


def cmd_queue(a):
    from . import watch as W
    cfg = _cfg(a)
    if a.paths and a.paths[0] == "done":
        if not a.by:
            print("error: `queue done` needs --by NAME", file=sys.stderr)
            return 2
        n, missing = W.mark_done(cfg, a.paths[1:], a.by)
        print(f"marked {n} handled" + (f"; not in the queue: {', '.join(missing)}" if missing else ""))
        return 0 if not missing else 1
    st = Store(cfg).load()
    q = W.handled_by_cite(st, W.queued(cfg))
    rows = [(p, e) for p, e in q.items() if a.all or not e.get("done")]
    for p, e in sorted(rows, key=lambda x: (x[1].get("where") != "covered", x[1].get("queued", ""), x[0])):
        done = f"  done {e['done']} ({e.get('done_by', '')})" if e.get("done") else ""
        cb = f"  cited by {', '.join(e['cited_by'])}" if e.get("cited_by") else ""
        print(f"{e.get('queued', '?')}  {e.get('where', '?'):9} {e.get('why', '?'):7} {cites.tilde(p)}{cb}{done}")
    print(f"{sum(1 for _, e in rows if not e.get('done'))} waiting ({sum(1 for _, e in rows if not e.get('done') and e.get('where') == 'covered')} covered)")
    return 0


def cmd_registry(a):
    from . import graph as G, registry as RG
    cfg = _cfg(a)
    st = Store(cfg).load()
    for e in st.registry_errors:
        print(f"error: {e}", file=sys.stderr)
    if a.id:
        rec = st.by_id.get(a.id)
        if rec is None or a.id not in st.external:
            print(f"no registry entry {a.id}", file=sys.stderr)
            return 1
        print(f"{rec.id} · {rec.headline}   ({cites.tilde(rec.path)})")
        for k, v in rec.fields.items():
            print(f"  {k}: {v}")
        users = sorted({f"{e.src} ({e.rel})" for e in G.build(cfg, st).into.get(rec.id, [])})
        print("pointed at by: " + (", ".join(users) if users else "no record"))
        return 0
    specs = RG.specs(cfg)
    names = [n for n in specs if not a.name or n == a.name]
    words = [w.lower() for w in (a.words or [])]
    if a.name and a.name not in specs:
        words.insert(0, a.name.lower())      # `scribe registry hedge`: a word, not a registry
        names = list(specs)
    n = 0
    for rid, rec in sorted(st.external.items()):
        if rec.kind not in names:
            continue
        text = (rid + " " + rec.headline + " " + " ".join(map(str, rec.fields.values()))).lower()
        if all(w in text for w in words):
            n += 1
            print(f"{rid:40} {rec.headline[:90]}")
    print(f"{n} entr{'y' if n == 1 else 'ies'} · registries: " + ", ".join(
        f"{k} ({sum(1 for r in st.external.values() if r.kind == k)})" for k in specs))
    return 0


def cmd_clue(a):
    from . import clues as K
    cfg = _cfg(a)
    st = Store(cfg).load()
    if a.file:
        try:
            spec = yaml.safe_load(Path(a.file).read_text(encoding="utf-8")) or {}
        except (OSError, yaml.YAMLError) as e:
            print(f"can't read {a.file}: {e}", file=sys.stderr)
            return 2
        specs = spec if isinstance(spec, list) else [spec]
    else:
        specs = [{"target": a.target, "class": a.cls, "quote": a.quote, "evidence": a.evidence or [],
                  "settle_by": a.settle_by, "data": a.data, "proposed": a.propose, "doing": a.doing,
                  "how_found": a.how, "confidence": a.confidence}]
    hv = None
    if a.from_h:
        from . import harvest as H
        hv = H.load(cfg).get(a.from_h)
        if hv is None:
            print(f"refused: no harvested candidate {a.from_h}", file=sys.stderr)
            return 2
        for s in specs:
            where = f"{hv['transcript']}:{hv['line']} ({hv['who']}, {str(hv.get('ts'))[:16]})"
            s["how_found"] = (s.get("how_found") + "; " if s.get("how_found") else "") + f"harvested {a.from_h}: {where}"
            s["harvested"] = True
            s.setdefault("session", hv.get("session"))
    by = a.by or (specs[0].get("by") if specs else None) or "agent"
    code = 0
    for s in specs:
        try:
            clue, cid, event, notes = K.file_clue(cfg, st, s, s.get("by") or by, dry=a.dry_run)
        except K.ClueError as e:
            print(f"refused: {e}", file=sys.stderr)
            code = 2
            continue
        verb = {"open": "opened", "join": "joined", "reopen": "reopened (new evidence)",
                "reraise": "closed as a re-raise of"}[event]
        print(f"{'would file ' if a.dry_run else ''}{clue['id']} → {verb} {cid} · {clue['class']} · {clue['target']['ref']}")
        for n, v in notes:
            print(f"   R0: {n}" + (f"  ⇒ {v}" if v else ""))
        if hv and not a.dry_run:
            from . import harvest as H
            H.settle(cfg, a.from_h, "filed", by, clue=clue["id"])
    if code == 0 and not a.dry_run:
        print("Nothing in the records changed. `scribe case show <case>` for the case; triage takes it from here.")
    return code


def cmd_harvest(a):
    from . import harvest as H
    cfg = _cfg(a)
    act = a.action or "run"
    if act == "run":
        st = Store(cfg).load()
        new, read = H.run(cfg, st, since=a.since, dry=a.dry_run, full=a.full)
        for r in new:
            print(f"{r['id']:6} {r['priority']:6} {r['who']:9} {str(r.get('ts'))[:10]}  {r['trigger']!r}  "
                  f"{r['snippet'][:150]!r}")
        print(f"{'would keep' if a.dry_run else 'kept'} {len(new)} candidate(s) from {read} transcript(s)")
        return 0
    if act == "list":
        rows = [r for r in H.load(cfg).values() if a.all or r["status"] == "pending"]
        rows.sort(key=lambda r: (r.get("priority") != "high", str(r.get("ts"))))
        for r in rows:
            print(f"\n{r['id']} · {r['status']} · {r['priority']} · {r['who']} · {str(r.get('ts'))[:16]} · "
                  f"{r['transcript']}:{r['line']}" + (f" · ids {', '.join(r['ids'])}" if r.get("ids") else ""))
            if r.get("before"):
                print(f"   before (assistant): {r['before'][-300:]!r}")
            print(f"   {r['snippet'][:500]!r}")
        print(f"\n{len(rows)} candidate(s). File one: scribe clue TARGET --class C --quote … -e PATH:A-B --from h-N · "
              f"or: scribe harvest dismiss h-N --why … --by NAME")
        return 0
    if act == "dismiss":
        if not (a.id and a.by):
            print("error: `harvest dismiss h-N --why T --by NAME`", file=sys.stderr)
            return 2
        try:
            H.settle(cfg, a.id, "dismissed", a.by, a.why or "")
        except ValueError as e:
            print(f"refused: {e}", file=sys.stderr)
            return 2
        print(f"{a.id}: dismissed")
        return 0
    return 2


def _case_line(c, b=None):
    stage = c["outcome"] if c["status"] == "closed" else c["stage"]
    t = c.get("target") or {}
    return (f"{c['id']:9} {c['status']:6} {stage:12} {c.get('class') or '?':13} {t.get('ref', '?')}"
            f"  · {len(c.get('clues') or [])} clue(s)" + (f" · rests-on/points-at {b}" if b else "")
            + f" · opened {str(c.get('opened'))[:10]}")


def cmd_case(a):
    from . import clues as K
    cfg = _cfg(a)
    st = Store(cfg).load()
    act = a.action or "list"
    try:
        if act == "list":
            clues, cases = K.load(cfg)
            rows = [c for c in cases.values() if a.all or c["status"] == "open"]
            scored = sorted(((K.blast(st, cfg, c), c) for c in rows), key=lambda x: (-x[0], x[1].get("opened") or ""))
            for b, c in scored:
                print(_case_line(c, b))
            n_open = sum(1 for c in cases.values() if c["status"] == "open")
            print(f"{n_open} open case(s) · {len(cases)} in all · {len(clues)} clue(s)")
            return 0
        if act == "show":
            if not a.id:
                print("error: `case show` needs a case id", file=sys.stderr)
                return 2
            clues, cases = K.load(cfg)
            c = cases.get(a.id)
            if c is None:
                print(f"no case {a.id}", file=sys.stderr)
                return 1
            print(_case_line(c, K.blast(st, cfg, c)))
            if c.get("prior"):
                print(f"   follows {c['prior']} (closed earlier on the same target and class)")
            for cid in c["clues"]:
                k = clues.get(cid) or {}
                t = k.get("target") or {}
                print(f"\n{cid} · {str(k.get('ts'))[:16]} · by {k.get('by')}" + (f" · {k['confidence']}" if k.get("confidence") else "")
                      + (" · harvested" if k.get("harvested") else ""))
                if k.get("doing"):
                    print(f"   doing: {k['doing']}")
                print(f"   doubted: {t.get('quote', '')[:300]!r}")
                for e in k.get("evidence") or []:
                    print(f"   {e['role']:8} {e['path']}:{e['lines']}  {e.get('quote', '')[:200]!r}")
                for f in ("settle_by", "how_found"):
                    if k.get(f):
                        print(f"   {f.replace('_', ' ')}: {k[f]}")
                if k.get("data"):
                    print(f"   data: {k['data']}")
                if k.get("proposed"):
                    print(f"   proposed: {k['proposed']}")
            print("\nevents:")
            for ev in c["events"]:
                what = ev.get("outcome") or ev.get("event")
                bits = [str(ev.get("ts"))[:16], ev.get("rung") or "", what, f"by {ev.get('by')}"]
                print("   " + " · ".join(b for b in bits if b) + (f" — {ev['why']}" if ev.get("why") else "")
                      + (f" (change {ev['change']})" if ev.get("change") else "") + (f" (carried by {ev['carried_by']})" if ev.get("carried_by") else ""))
                for n in ev.get("remarks") or []:
                    print(f"      {n}")
            return 0
        if act == "check":
            gone = K.sweep(cfg, st)
            print(f"{len(gone)} case(s) overtaken (the doubted text changed)" + (f": {', '.join(gone)}" if gone else ""))
            return 0
        if act == "close":
            if not (a.id and a.outcome and a.by):
                print("error: `case close ID --as OUTCOME --why T --by NAME`", file=sys.stderr)
                return 2
            row = K.verdict(cfg, st, a.id, a.outcome, a.by, a.why, rung=a.rung, change=a.change, carried_by=a.flag)
            print(f"{a.id}: {row['outcome']} ({row['rung']}, by {a.by})")
            return 0
    except K.ClueError as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    return 2


def cmd_triage(a):
    from . import clues as K
    from . import triage as T
    cfg = _cfg(a)
    st = Store(cfg).load()
    try:
        if a.action == "r1":
            pairs = T.open_packets(cfg, st, a.case)
            if not pairs:
                print("no open case" + (f" {a.case}" if a.case else "") + ": nothing to triage")
                return 0
            out = Path(a.out or (Path(cfg.storage["review"]) / "triage" / "r1")).expanduser()
            closable = T.may_close(cfg)
            for c, pk in pairs:
                text = T.render(pk)
                if a.dry_run:
                    print(f"=== {c['id']} · {pk['class']} ({pk['group']}) · {len(pk['files'])} file range(s) · "
                          f"{len(text)} chars · R1 {'may close' if pk['group'] in closable else 'can only escalate'}")
                    print(text if a.show else "\n".join(text.splitlines()[:6]) + "\n…")
                    continue
                out.mkdir(parents=True, exist_ok=True)
                (out / f"{c['id']}.md").write_text("<!-- sieve:generated -->\n" + text)
                (out / f"{c['id']}.json").write_text(json.dumps(dict(pk, sha=T.packet_sha(pk)), ensure_ascii=False, indent=1))
                print(f"{c['id']}: {out / (c['id'] + '.md')}")
            if not a.dry_run:
                print(f"{len(pairs)} packet(s). Answer each with two arms from different families, then: "
                      f"scribe triage log CASE --arm NAME --answer FILE --by model:NAME")
            return 0
        if a.action == "harvest":
            from . import harvest as H
            cands = [c for c in H.load(cfg).values() if c["status"] == "pending" and (not a.case or c["id"] == a.case)]
            if not cands:
                print("no pending harvested candidate" + (f" {a.case}" if a.case else ""))
                return 0
            out = Path(a.out or (Path(cfg.storage["review"]) / "triage" / "harvest")).expanduser()
            for c in cands:
                pk = T.harvest_packet(cfg, st, c)
                text = T.render_harvest(pk)
                if a.dry_run:
                    print(f"=== {c['id']} · {', '.join(c.get('ids') or [])} · {len(pk['files'])} file(s) · {len(text)} chars")
                    print(text if a.show else c.get("snippet", "")[:200] + "\n…")
                    continue
                out.mkdir(parents=True, exist_ok=True)
                (out / f"{c['id']}.md").write_text("<!-- sieve:generated -->\n" + text)
                (out / f"{c['id']}.json").write_text(json.dumps(dict(pk, sha=cites.digest(text)), ensure_ascii=False, indent=1))
                print(f"{c['id']}: {out / (c['id'] + '.md')}")
            return 0
        if a.action == "harvest-log":
            from . import harvest as H
            from . import clues as K2
            cand = H.load(cfg).get(a.case or "")
            if not (cand and a.arm and a.answer and a.by):
                print("error: `triage harvest-log --case h-N --arm NAME --answer FILE|- --by NAME [--apply]`", file=sys.stderr)
                return 2
            pk = T.harvest_packet(cfg, st, cand)
            sha = cites.digest(T.render_harvest(pk))
            raw = sys.stdin.read() if a.answer == "-" else Path(a.answer).expanduser().read_text()
            prop = T.harvest_proposal(pk, raw)
            plog = Path(cfg.storage["review"]) / "triage" / "harvest-proposals.jsonl"
            plog.parent.mkdir(parents=True, exist_ok=True)
            prev = [json.loads(l) for l in plog.read_text().splitlines()[1:]] if plog.exists() else []
            row = {"ts": dt.datetime.now().isoformat(timespec="seconds"), "id": cand["id"], "arm": a.arm, "by": a.by,
                   "packet": sha, **{k: v for k, v in prop.items() if k != "got"},
                   "quotes": prop["got"].get("_quotes", 0), "quotes_failed": prop["got"].get("_failed", 0)}
            with open(plog, "a", encoding="utf-8") as fh:
                if not prev:
                    fh.write(json.dumps(K2.MARK) + "\n")
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
            print(f"{cand['id']} · arm {a.arm}: {prop['verdict']}" + (f" — {prop.get('why')}" if prop.get("why") else "")
                  + (f" · {prop['class']} on {prop['target']}: {prop['quote']!r} · {prop['evidence']}" if prop["verdict"] == "clue" else ""))
            arms = {r["arm"]: r for r in prev if r["id"] == cand["id"] and r.get("packet") == sha}
            arms[a.arm] = row
            if len(arms) < 2:
                print("   waiting for a second arm")
                return 0
            vs = {r["verdict"] for r in arms.values()}
            if vs == {"dismiss"}:
                why = "R1 (" + " + ".join(sorted(arms)) + "): " + row["why"]
                print(f"   both arms: dismiss" + ("" if a.apply else f"  → apply: scribe harvest dismiss {cand['id']} --why {why!r} --by r1"))
                if a.apply:
                    H.settle(cfg, cand["id"], "dismissed", "r1:" + "+".join(sorted(arms)), why)
                    print(f"   {cand['id']} dismissed")
            elif vs == {"clue"} and len({(r["target"], r["class"]) for r in arms.values()}) == 1:
                spec = {"target": row["target"], "class": row["class"], "quote": row["quote"],
                        "evidence": sorted({e for r in arms.values() for e in r["evidence"]}),
                        "doing": f"R1 on harvested {cand['id']}", "how_found": f"{cand.get('transcript')}:{cand.get('line')}",
                        "from_h": cand["id"]}
                print(f"   both arms: clue ({row['class']} on {row['target']})" + ("" if a.apply else "  → --apply files it"))
                if a.apply:
                    clue, cid, ev, _ = K2.file_clue(cfg, st, {k: v for k, v in spec.items() if k != "from_h"},
                                                    "r1:" + "+".join(sorted(arms)))
                    H.settle(cfg, cand["id"], "filed", "r1:" + "+".join(sorted(arms)), clue=clue["id"])
                    print(f"   {clue['id']} → {ev} {cid}")
            else:
                said = ", ".join(k + ": " + v["verdict"] for k, v in sorted(arms.items()))
                print(f"   arms disagree ({said}): stays pending for an agent")
            return 0
        if a.action == "arms":
            from . import arms as A
            got = A.configured(cfg)
            if not got:
                print("no arms configured: add triage.arms to the config (see `scribe triage --help` and docs)")
            for n, s in got.items():
                print(f"{n}: {' '.join(s.get('cmd') if isinstance(s.get('cmd'), list) else [str(s.get('cmd'))])}"
                      f"  (output {s.get('output', 'text')}, timeout {s.get('timeout', 300)} s)")
            return 0
        if a.action == "ask":
            from . import arms as A
            names = a.arm.split(",") if a.arm else list(A.configured(cfg))
            if len(names) < 2:
                print("error: R1 needs two arms (configure triage.arms, or pass --arm A,B)", file=sys.stderr)
                return 2
            pairs = T.open_packets(cfg, st, a.case)
            if not pairs:
                print("no open case" + (f" {a.case}" if a.case else "") + ": nothing to triage")
                return 0
            for c, pk in pairs:
                text = T.render(pk)
                for n in names:
                    if a.dry_run:
                        print(f"would ask {n} on {c['id']} ({len(text)} chars)")
                        continue
                    raw, meta = A.ask(cfg, n, text)
                    if raw is None:
                        print(f"{c['id']} · arm {n}: error — {meta.get('error')}")
                        continue
                    row, r1 = T.log(cfg, st, c["id"], n, raw, a.by or f"arm:{n}", meta=meta)
                    print(f"{c['id']} · arm {n}: {row['r1']} ({row['quotes']} quote(s), {row['quotes_failed']} failed the check)"
                          + (f" · R1 with all arms: {r1}" if r1 else ""))
            return 0
        if a.action == "log":
            if not (a.case and a.arm and a.answer and a.by):
                print("error: `triage log --case ID --arm NAME --answer FILE|- --by NAME`", file=sys.stderr)
                return 2
            raw = sys.stdin.read() if a.answer == "-" else Path(a.answer).expanduser().read_text()
            row, r1 = T.log(cfg, st, a.case, a.arm, raw, a.by)
            print(f"{a.case} · arm {a.arm}: {row['r1']} ({row['quotes']} quote(s), {row['quotes_failed']} failed the check)"
                  + (f" · R1 with all arms: {r1}" if r1 else " · waiting for a second arm"))
            return 0
    except K.ClueError as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    return 2


USAGE_CMDS = ("brief", "related", "map", "context")


def _logged(fn, a):
    """Run a lookup command and append one line to storage.cache/usage.jsonl (local only): command, words, seconds,
    the Claude Code session id. The audit of whether these get used reads this, not transcripts."""
    import os
    import time
    t0 = time.time()
    code = fn(a)
    try:
        cfg = _cfg(a)
        p = Path(cfg.storage.get("cache") or "~/.cache/scribe").expanduser() / "usage.jsonl"
        words = getattr(a, "topic", None) or getattr(a, "target", None) or getattr(a, "query", None)
        row = {"ts": dt.datetime.now().isoformat(timespec="seconds"), "cmd": a.cmd,
               "action": getattr(a, "action", None) if a.cmd == "map" else None,
               "words": words if isinstance(words, list) else [words] if words else [],
               "from": getattr(a, "start", None), "seconds": round(time.time() - t0, 2),
               "session": os.environ.get("CLAUDE_CODE_SESSION_ID"), "cwd": os.getcwd()}
        with open(p, "a") as fh:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    except Exception:
        pass                                      # logging never breaks a lookup
    return code


def main(argv=None):
    ap = argparse.ArgumentParser(prog="scribe", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", help="config file (default: $SCRIBE_CONFIG, ./scribe.yaml upward, ~/.config/scribe)")
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("init")
    p.add_argument("dir", nargs="?")
    p.add_argument("--profile", default="research")
    p.add_argument("--force", action="store_true")
    sp.add_parser("config")
    p = sp.add_parser("kinds")
    p.add_argument("kind", nargs="?")
    p = sp.add_parser("cite")
    p.add_argument("specs", nargs="+", metavar="PATH:A-B")
    p = sp.add_parser("stamp")
    p.add_argument("files", nargs="*", metavar="FILE")
    p = sp.add_parser("new")
    p.add_argument("kind")
    p.add_argument("headline", nargs="?")
    p.add_argument("--append", action="store_true")
    p.add_argument("--file")
    p.add_argument("--all-fields", action="store_true", help="list every field, not only required ones")
    p = sp.add_parser("ls")
    p.add_argument("kind", nargs="?")
    p.add_argument("--where", action="append")
    p = sp.add_parser("check")
    p.add_argument("--json")
    p.add_argument("--write", action="store_true")
    p = sp.add_parser("render")
    p.add_argument("views", nargs="*")
    p = sp.add_parser("track")
    p.add_argument("trackers", nargs="*")
    p.add_argument("--json")
    p = sp.add_parser("review")
    p.add_argument("action", choices=["packet", "apply", "status", "stats"])
    p.add_argument("args", nargs="*")
    p.add_argument("--for", dest="mode", choices=["review", "write"], default="review")
    p.add_argument("--wide", action="store_true", help="also the interpretive text of every record on the page")
    p.add_argument("--out")
    p.add_argument("--force", action="store_true")
    p.add_argument("--by", help="who reviewed: the authority (default author) or model:NAME")
    p = sp.add_parser("extract")
    p.add_argument("action", choices=["packet", "apply", "report", "adjudicate"])
    p.add_argument("args", nargs="*")
    p.add_argument("--chain", help="every record of the extract kinds on this record's page")
    p.add_argument("--out")
    p.add_argument("--force", action="store_true")
    p.add_argument("--by", help="who read: e.g. model:sonnet, or a person's name")
    p.add_argument("--fields", help="packet: only these fields, comma-separated")
    p.add_argument("--skip", help="adjudicate: leave these fields out, comma-separated")
    p = sp.add_parser("put")
    p.add_argument("file")
    p.add_argument("--by", required=True)
    p.add_argument("--why")
    p.add_argument("--dry-run", action="store_true")
    p = sp.add_parser("history")
    p.add_argument("id")
    p = sp.add_parser("graph")
    p.add_argument("action", choices=["trace", "impact", "stale", "export"])
    p.add_argument("target", nargs="?")
    p.add_argument("--back", action="store_true")
    p.add_argument("--forward", action="store_true")
    p.add_argument("--depth", type=int)
    p = sp.add_parser("context")
    p.add_argument("query")
    p.add_argument("--budget", type=int, default=1500)
    p.add_argument("--pin", action="append")
    p.add_argument("--kinds", nargs="*")
    p.add_argument("--depth", type=int, default=1)
    p.add_argument("--breadth", type=int, default=8)
    p.add_argument("--out")
    p = sp.add_parser("ack")
    p.add_argument("id")
    p.add_argument("--field", action="append")
    p.add_argument("--by", required=True)
    p = sp.add_parser("data")
    p.add_argument("action", choices=["try"])
    p.add_argument("file")
    p = sp.add_parser("trust")
    p.add_argument("ids", nargs="*")
    p = sp.add_parser("watch")
    p.add_argument("--force", action="store_true", help="check and render even when nothing changed")
    p.add_argument("--quiet", action="store_true", help="print nothing and never fail (for hooks)")
    sp.add_parser("notice")
    p = sp.add_parser("registry")
    p.add_argument("name", nargs="?")
    p.add_argument("words", nargs="*")
    p.add_argument("--id")
    p = sp.add_parser("map", help="graph of projects, studies, components, notes and tools under sieve's roots")
    p.add_argument("action", choices=["build", "units", "hop", "hubs", "tools", "report", "export", "learn", "related"])
    p.add_argument("target", nargs="*")
    p.add_argument("--sort", choices=["cited", "runs", "recent"], default="cited")
    p.add_argument("--full", action="store_true")
    p.add_argument("-n", type=int, default=15)
    p.add_argument("--depth", type=int, default=2)
    p.add_argument("--fine", action="store_true")
    p.add_argument("--from", dest="start", action="append")
    dg = p.add_mutually_exclusive_group()
    dg.add_argument("--users", dest="way", action="store_const", const="users")
    dg.add_argument("--sources", dest="way", action="store_const", const="sources")
    p.add_argument("--graphml")
    p.add_argument("--level", choices=["top", "unit", "all"], default="top")
    p = sp.add_parser("related", help="one graph: a record id, a file, wordings or --from UNIT")
    p.add_argument("target", nargs="*")
    p.add_argument("-n", type=int, default=8)
    p.add_argument("--from", dest="start", action="append")
    dg = p.add_mutually_exclusive_group()
    dg.add_argument("--users", dest="way", action="store_const", const="users")
    dg.add_argument("--sources", dest="way", action="store_const", const="sources")
    p = sp.add_parser("brief", help="what the records say on a topic, how sure, what is open, what is not recorded yet")
    p.add_argument("topic", nargs="+")
    p.add_argument("-n", type=int, default=8)
    p = sp.add_parser("queue")
    p.add_argument("paths", nargs="*", help="`done PATH...` marks write-ups handled")
    p.add_argument("--all", action="store_true")
    p.add_argument("--by")
    p = sp.add_parser("clue", help="file a suspected error; it changes nothing and joins a case")
    p.add_argument("target", nargs="?", help="a record id, ID#field.N, PATH:A-B or unit:PATH")
    p.add_argument("--class", dest="cls")
    p.add_argument("--quote", help="the exact words doubted (required for a whole record)")
    p.add_argument("-e", "--evidence", action="append", metavar="PATH:A-B[#role]",
                   help="lines that raised the doubt; role refutes|supports|newer|context")
    p.add_argument("--settle-by", help="the check that would settle it")
    p.add_argument("--data", metavar="PATH#KEY", help="a data value that settles a number (with --propose set:F=V)")
    p.add_argument("--propose", metavar="OP[:FIELD=VALUE]")
    p.add_argument("--doing", help="the task you were on when you noticed")
    p.add_argument("--how", help="how you found it: commands, files opened")
    p.add_argument("--confidence", choices=["low", "medium", "high"])
    p.add_argument("--by", help="who files it: model:NAME, author, … (default: $SCRIBE_BY or agent)")
    p.add_argument("--file", help="a YAML clue (or a list of them)")
    p.add_argument("--from", dest="from_h", metavar="h-N", help="the harvested candidate this clue files")
    p.add_argument("--dry-run", action="store_true")
    p = sp.add_parser("harvest", help="candidate clues from session transcripts (no model)")
    p.add_argument("action", nargs="?", choices=["run", "list", "dismiss"])
    p.add_argument("id", nargs="?")
    p.add_argument("--since")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--full", action="store_true", help="reread whole transcripts (a recall test; with --dry-run)")
    p.add_argument("--all", action="store_true")
    p.add_argument("--why")
    p.add_argument("--by")
    p = sp.add_parser("triage", help="R1 locate packets for open cases, and logging the arms' answers")
    p.add_argument("action", choices=["r1", "ask", "arms", "log", "harvest", "harvest-log"],
                   help="ask: run the configured arms (triage.arms) on open cases and log their answers")
    p.add_argument("--apply", action="store_true", help="harvest-log: when two arms agree, dismiss or file it")
    p.add_argument("--case")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--show", action="store_true", help="with --dry-run: print whole packets")
    p.add_argument("--out", help="folder for packets (default storage.review/triage/r1)")
    p.add_argument("--arm")
    p.add_argument("--answer", help="the arm's reply (a file, or - for stdin)")
    p.add_argument("--by")
    p = sp.add_parser("case", help="cases built from clues: list, show, check, close")
    p.add_argument("action", nargs="?", choices=["list", "show", "check", "close"])
    p.add_argument("id", nargs="?")
    p.add_argument("--all", action="store_true")
    p.add_argument("--as", dest="outcome")
    p.add_argument("--why")
    p.add_argument("--by")
    p.add_argument("--rung")
    p.add_argument("--change")
    p.add_argument("--flag")
    a = ap.parse_args(argv)
    if a.cmd == "clue" and not a.by:
        import os
        a.by = os.environ.get("SCRIBE_BY")
    fn = {"init": cmd_init, "config": cmd_config, "kinds": cmd_kinds, "cite": cmd_cite, "stamp": cmd_stamp, "new": cmd_new,
          "ls": cmd_ls, "check": cmd_check, "render": cmd_render, "track": cmd_track, "review": cmd_review,
          "extract": cmd_extract, "trust": cmd_trust, "data": cmd_data, "graph": cmd_graph,
          "ack": cmd_ack, "put": cmd_put, "history": cmd_history,
          "context": cmd_context, "watch": cmd_watch, "notice": cmd_notice, "queue": cmd_queue,
          "registry": cmd_registry, "map": cmd_map,
          "related": cmd_related, "brief": cmd_brief, "clue": cmd_clue, "case": cmd_case, "harvest": cmd_harvest, "triage": cmd_triage}[a.cmd]
    try:
        if a.cmd in USAGE_CMDS:
            return _logged(fn, a)
        return fn(a)
    except (C.ConfigError, RU.RuleError, ValueError, KeyError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
