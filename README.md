# scribe

A cited, self-checking record of what was learned. You declare the kinds of records you keep (findings,
decisions, open questions, anything), the rules they must meet, the open items to track and the pages to
generate, all in a YAML config. scribe checks every record against its sources and tells you when a source
changes under it.

- **Records live inside ordinary markdown.** A record is a heading plus a `<!--scribe … -->` header, so the
  file a person reads and edits is the file the engine checks. There is no database and no second copy.
- **Every cite pins the text it rests on**, not the whole file: a hash of the cited lines. Reformatting the
  lines doesn't count as a change. If the lines move, scribe finds them again; if they change, the record is
  flagged as drifted.
- **The vocabulary is config.** The engine knows kinds, fields, cites, rules, trackers and views, and nothing
  about any domain. A config can `extends:` a profile (`research`, `decision-log`) and change or add anything.
  A test makes sure no profile's names leak into engine code.
- **Code checks, people (or models) write.** scribe never computes a number or writes a claim. It checks the
  claims it is given and generates pages from them.
- **Exact cites don't make a faithful summary.** Checks keep numbers and cites exact; they can't tell whether a
  sentence *about* the records says more than they do (wider scope, firmer certainty, a dropped caveat). So
  interpretive text is kept apart and handled differently (below): graded from fields, flagged by wording rules,
  checked for omission, and closed only by a reviewer's verdict on its exact wording.

Python ≥ 3.9, PyYAML, and [sieve](https://github.com/joe-maki/sieve) (the map reads its index). No network: the
readers that triage suspected errors are commands you name in config (see *Clues and triage*), never built in.

## Install

```sh
git clone https://github.com/joe-maki/sieve
git clone https://github.com/joe-maki/scribe   # beside sieve: bin/scribe looks for ../sieve/src
python3 -m pip install pyyaml
ln -s "$PWD/scribe/bin/scribe" ~/bin/scribe    # runs from the checkout; SCRIBE_SRC / SIEVE_SRC override
```

## Run

```sh
scribe --help
scribe init ~/notes/scribe --profile research
cd ~/notes/scribe
scribe kinds                                  # what the config declares
scribe cite ~/notes/report.md:30-34           # a stamped cite to paste into a record
scribe new finding "Hedges lean human" --append
scribe check --write                          # every check; review/review.md lists what to look at
scribe render                                 # pages/ from the views
scribe track                                  # open items, and where they were settled
scribe review packet CH-001                   # interpretive sentences beside their records, for a verdict
scribe review apply review/packets/F.md --by author   # log the verdicts; nothing is rewritten
scribe review status | stats                  # what is reviewed; reviewers vs the author; how revisions fared
scribe trust                                  # per record: values rechecked against data / only in a report / unbacked
scribe extract packet --chain CH-001          # a BLIND packet for a second reader: sources + schema, no record
scribe extract apply F --by model:sonnet      # store the reads; `scribe extract report` compares them by code
scribe data try CANDIDATES.yaml               # test data pointers against stated values, without touching records
scribe put CHANGES.yaml --by model:claude     # add / amend records through the gate (checked first, logged)
scribe history F-033                          # a record's changes, field by field
scribe graph stale                            # text resting on a record that changed since it was written
scribe ack CH-001 --by author                 # CH-001 was re-read against what changed: re-stamp those edges
scribe context "do AI models hedge less" --budget 1500   # a cited bundle of records for a fresh session
scribe watch                                  # (Stop hook) queue new write-ups; re-check when records or sources changed
scribe notice                                 # (SessionStart hook) one line when something waits, else nothing
scribe queue                                  # write-ups waiting for a records pass
scribe registry detector hedge                # entries of the registries read in place (detectors, corpora, ...)
scribe graph export                           # the record graph as JSON Graph Format; sieve's find reads it
scribe brief paragraph contract step 7        # what the records say on a topic, open items, what isn't recorded yet
scribe related F-117                          # one graph: what it rests on, what rests on it, projects, linking docs
scribe related "warmup latency" --from 2026-01-12-warmup --users   # the map's rows plus the records in them
scribe map build | units | hop UNIT | hubs | tools | report        # the project map (moved from sieve's cartographer)
scribe clue F-117 --class overstated --quote "…" -e PATH:A-B#refutes   # file a suspected error; never writes a record
scribe case list | show case-1                # clues on the same record and class join one case
scribe triage ask                             # the configured arms answer each open case's locate packet
```

## Provenance: how far is each claim from the data?

Summaries degrade each time they are rewritten. So scribe's trust doesn't come from anyone *reading* a summary and
approving it. It comes from how directly a claim can be traced back to the original data, and rechecked by a method
that doesn't depend on a reader:

| Level | The claim is… | Checked by | Proven? |
|---|---|---|---|
| 1 | a value in an output data file | `data:` pointers, re-read on every `scribe check` | yes |
| 2 | a verbatim quote | the cite's hash | yes |
| 3 | a number found in a cited report line | numbers-in-cite | the report could be wrong |
| 4 | a structured field (n, scope, direction…) | blind double extraction: two independent reads compared by code | measured |
| 5 | prose about the records | nothing mechanical: labelled as interpretation, kept small | no |

- **Data pointers** (`provenance.py`). A record's `data:` list names, for a stated value, the output file and key
  (JSON path, a JSONL/CSV row and column, or a row count) that holds it. `scribe check` re-reads the file and compares
  at the precision the value is stated in: `0.12` matches 0.1204, and `64%` matches 0.640 with `scale: 100`. A
  mismatch is an error (`data-mismatch`).
- **Trust** (`scribe trust`, and the `trust` column). It counts, per record, the values rechecked against data, the
  values only found in a report line, the unbacked values, and the fields a blind second read agreed on.
- **Blind double extraction** (`extract.py`). `scribe extract packet` gives a second reader the cited passages (with
  context) and the field schema, never the record. `scribe extract apply` stores the reads, and `scribe extract
  report` compares them with the records as they are now: values by number, enums exactly, text loosely. It shows
  each disagreement with its source for a third look at the source, not at either reading. Reads are kept, not
  verdicts, so a corrected record is re-compared with the same independent read. A changed cite makes a read stale.

- **Recomputed pointers.** Where the experiment wrote rows but only its report holds the summary, a pointer may
  declare one operation that code repeats on every check: `agg` (count, sum, mean, median, min, max) over rows
  filtered by `where` (a row file, a glob of JSON files, or `at:` a list inside a JSON file), or `times` / `over` a
  second pointer. The pointer must reproduce the experiment's own computation (cite the script line in a `how:` key),
  never an operation that merely lands on the stated number.
- **What each value measures** (`provenance.defs`, e.g. `numbers_what`). One line per value name. Without one, a
  reader can take `human_low` for a band edge when it is the lowest per-source median. Blind readers see the
  definitions; `value-def-leaks` keeps a definition from containing a stated value, and packets mask any that do.

## Structured fields

A field that mixes several things in one line of prose can't be compared or checked. A `group` field declares its
parts, each typed (`scope: {texts: [...], genre: [romance], grain: window, length: ...}`), and a `list` with `values`
is a multi-choice field. Blind reads compare a group part by part: choices exactly, free text loosely and only
reported. Limits on reading a result go in their own list field (`caveats` in the research profile), not in scope.

## Cite roles: what a passage is for

A cite may say what its passage is (`role: prediction`). Roles are declared in config (`cite_roles`), with the label
a blind packet prints beside the passage and what the packet says when a record has none. Rules test them with the
`cite.roles` condition field: the research profile warns on a `direction` against a prediction with no cite of the
prediction (written before the result), because two rounds of blind reads showed that "as predicted" can't be read
off a result, only off the prediction. A field listed in `extract.role_fields` counts a blind read only if its packet
marked that role. A cite with a role is left out of the record's `(cites)` hash: the field it backs carries the change.

## The graph: when a record changes, what rests on it is flagged

`graph.py` builds edges from every field that holds record ids, plus `cites` / `data` edges to files. Some edges mean
"this text was written from that record" (`graph.rests_on`, e.g. a chain's `stands` sentences on the findings they
name). Each such edge is stamped with a hash per field of the target. When the target changes, the citer is flagged
(`rests-on-changed`, naming the fields that changed) until someone re-reads it and runs `scribe ack`. What rests on
the citer is told too (`rests-on-pending`, info, with the path), so a correction travels up a chain one re-read at a
time, and stops where a re-read finds nothing to change. Bookkeeping fields (`graph.omit`) don't count as change.
`scribe graph trace|impact|stale` walk it.

## The gate: every change checked first, every change logged

`scribe put` takes new records or amends (`set`, `unset`, `data_add`, `cite`, `body`), builds the candidate records
in memory, and runs every check on them. If the candidate has an error the records on disk didn't, the whole change
is refused and nothing is written. Every decision, refusals included, goes to `review/gate.jsonl`; every accepted
change goes to `review/changes.jsonl` with each field's old and new value (`scribe history ID`). Cites given as
`PATH:A-B` are stamped on the way in.

## Triggers: hooks, not memory

A tool nobody is prompted to use isn't used. `scribe watch` (a Stop hook, async) scans the watched roots for new or
changed write-ups (`watch.names`), queues them (`covered` when they sit in a folder the records cite), and re-runs the
checks and pages when a records file, a cited source or a review log changed; it also refreshes the export sieve
reads and logs script runs for the map. `scribe notice` (SessionStart) prints
one line only when write-ups in covered folders wait, errors stand, or problems are new since the last check; running
`scribe check` by hand marks them seen. A write-up a record cites after it was queued counts as handled.

## One graph: the map, the records, and sieve

The project map (units from folder markers, edges from sieve's link table, script runs from transcripts) moved here
from sieve's cartographer (`scribe/map/`, [docs/map.md](docs/map.md)); scribe imports sieve as a library to read its
index (`bin/scribe` puts `SIEVE_SRC`, default a `sieve` checkout beside scribe's, on the path). Its settings are a `map:` block,
its files live in `storage.cache`, and `scribe watch` logs script runs as sieve's hook used to.

`scribe related` joins the map with the records per query, on absolute paths (`linked.py`): from a **record**, what
it points at and what points at it, the projects its cites fall in, other records on the same files, documents
elsewhere that link to those files (sieve's link table), and the projects the cited ones link with; from a **file**,
the records citing it and which lines; from **wordings** or `--from UNIT`, the map's rows plus the records citing
into each project, with live status.

`scribe brief TOPIC` (`brief.py`) is the briefing call: the page that gathers the matching records (its view's `lead`
sentences, with ⚑ on any sentence whose records have problems, and its open sections), the best records, the projects
they cite, and **Not recorded yet**: write-ups (`watch.names`) in those projects no record cites, or that changed after
their newest cite was read. That list is where the records stop and document search takes over.

sieve's side: `scribe watch` writes `storage.cache/graph.json` (record text, live checks, pages and members, cite
lines, and the folders scribe owns). sieve's `find` reads it, prints a RECORDED block of the matching records before
its results and tags results that records cite, and stops indexing the owned folders, so record text never outranks
the documents it describes. Neither imports the other's internals: scribe → sieve as a library, sieve ← scribe as a file.

## Clues and triage: suspected errors, checked before anything changes

An agent (or a person) that doubts a record files a **clue** (`scribe clue`): the record, a class (`numeric`,
`stale`, `overstated`, `omission` …), the doubted words quoted exactly, and the evidence lines. A clue never edits
anything. Clues on the same record and class join one **case** (`scribe case`), and `scribe check`, briefs and
sieve's RECORDED block mark records with an open case (⚠).

Triage climbs a ladder of cheap checks before anyone's time is spent. R0 is code: quotes verified, duplicates
joined. R1 asks readers to **locate**, never to judge: `scribe triage r1` builds a packet with the doubted text,
the cited lines and the evidence lines, and asks for quoted lines that state or contradict it. Every quote is
checked against the packet by code. Two arms from different model families must agree, and R1 may close a case
alone only for a class group listed in `clues.may_close`, which a calibration sets, not a guess.

The readers (**arms**) are commands you name in config. Each one reads a packet on stdin and prints its answer;
which model it asks, through which service, and under what guard on outgoing text is up to the command:

```yaml
triage:
  arms:
    A:
      cmd: [my-arm-a, --system, "{system}"]   # {system}: the reader's instructions (also $SCRIBE_SYSTEM)
      output: text                           # stdout is the answer
    B:
      cmd: [~/bin/my-arm-b]
      output: json                           # stdout is {"answer": "…", "meta": {"usd": …, "error": …}}
      timeout: 600
```

`scribe triage arms` lists them; `scribe triage ask [--case ID] [--arm A,B]` runs them on open cases and logs each
answer. A failed, refused or empty answer is logged as an error, never as a verdict. Without arms configured,
`scribe triage r1` writes the packets and `scribe triage log` takes answers you got some other way.

## Registries: read in place, never copied

`registries:` declares lists kept elsewhere: a `command` that prints a JSON list (the registry's own loader, so its
patches apply; cached on `depends_on` mtimes), the `frontmatter` of a set of files, or a YAML/JSON `file`. Entries
come in read-only as `NAME:ID` (`corpus:drafts`, `detector:hedge-rate`): ref fields may point at them (`kinds: [corpus]`),
a pointer to a missing entry is an error, and their fields are hashed, so a registry changing an entry's verdict
flags the records resting on it. `scribe registry` lists and searches them.

## Context bundles

`scribe context "question"` ranks records by BM25 over their text, adds graph neighbours (score halves per hop), and
packs them to a token budget: in full while it fits, by one identity line after. Each full record carries its
certainty, its trust line, its cites, and any open problem `scribe check` reports on it. Superseded records are
never seeds. No clock, no randomness, no model: the same records and question give the same bundle.

The graph, the gate and context packing are ported from context-atlas (`core/src/graph`, `gate/`, `node/src/
write-engine.ts`, `core/src/retrieval`), each with a change atlas lacks: transitive staleness with field-level stamps,
logged refusals and amend history, and trust signals in the bundle.

## Interpretive text

Config `interpretation.fields` names, per kind, the fields that hold sentences written about the records
(`stands`, `steps.why_next`, a finding's `statement`, a record's prose `body`). Each sentence is a *unit*
(`units.py`):
- A `claims` field holds `[{say, refs}]`: one sentence per item, naming the records it rests on. A sentence with
  no refs is flagged (`claim-unreferenced`).
- **Grade from fields, not prose.** An enum with `labels` (the research profile's `certainty`, GRADE-style) is
  printed in fixed wording. A page shows each summary sentence with the weakest grade among its records.
  `when` rules cap the grade from the record's own fields (no "high" on explore evidence or post hoc results).
- **Wording rules** (`type: wording`) highlight words for a reviewer, such as settled verbs over weaker
  evidence, generic claims, or advice. They never rewrite.
- **Omission is a set difference.** `type: covers` and a view's `uncovered:` list records on the page that no
  summary sentence names.
- **A cite marked `old: true`** holds a figure that was later corrected; numbers-in-cite ignores its text.
- **Review** (`review.py`): `scribe review packet` lays each sentence beside its records and their quoted cited
  lines, quoting each record once. `scribe review apply` logs verdicts (`ok overstated understated wrong omits
  unclear`) against a hash of the exact wording. Change a word and the sentence is unreviewed again, as a
  changed source makes a cite drift. The authority's verdict (default `author`) outranks any `model:NAME`
  reviewer's. `scribe check` reports standing objections; `scribe review stats` measures each reviewer against
  the authority, and how often a revision after an objection was objected to again. `--for write` gives the
  same layout as a brief for whoever revises the text, from the sources and never from a reviewer's wording.


The config is found from `--config`, `$SCRIBE_CONFIG`, a `scribe.yaml` in the working folder or above it, or
`~/.config/scribe/config.yaml`.

## A record

```markdown
## N-012 · The cache is rebuilt on every start
<!--scribe
kind: note
summary: Startup always rebuilds the cache.
cite:
  - path: ~/notes/startup.md
    lines: 30-34
    sha: 3f9a1c2b4d5e6f70
    head: On start the cache is
    read: 2026-12-13
-->
Free prose, as long as it needs to be.
```

The id is the kind's `id_prefix` plus a number (`scribe new` allocates it). The heading's headline is optional;
without one it comes from the kind's `headline` template.

## Config

```yaml
extends: research                 # profiles merge first; mappings merge key by key

storage: {base: ., records: records, pages: pages, review: review, cache: ~/.cache/scribe}

common_fields:                    # added to every kind
  owner: {type: string}

kinds:
  note:
    id_prefix: N                  # N-001, N-002, …
    cite: required                # required | optional | none
    headline: "{summary}"
    fields:
      summary: {type: text, required: true}
      status: {type: enum, values: [current, retired, removed]}
      replaces: {type: ref, kinds: [note]}

rules:
  retired-needs-successor:
    type: when                    # or numbers-in-cite
    kinds: [note]
    if: {all: [{field: status, eq: retired}, {field: replaces, missing: true}]}
    message: retired, but nothing replaces it
    severity: warn                # error | warn | review | info

checks: {field-unknown: info}     # change or switch off ("off") a built-in check

trackers: { … }                   # see src/scribe/track.py
views: { … }                      # see src/scribe/render.py
tombstone: {field: status, value: removed}   # records the checks and views skip
```

Field types: `string text int number bool date enum list ref refs map any steps claims`. A `when` rule's condition
language is documented in `src/scribe/conditions.py`; the built-in checks in `src/scribe/rules.py`.

## Profiles

- `research`: findings with evidence levels, experiments, chains of inquiry, rulings, tools, corpora,
  concepts, flags; rigor rules (lever without control, dev-only stated as current, AUC without zone error,
  rate without length control, null without manipulation check, memory-only cites, numbers not in the cited
  lines); an `owed` tracker for rulings, verdicts, reads and walks.
- `decision-log`: decisions and open questions, as a minimal second example.

## Further reading

- [docs/overview.md](docs/overview.md): sieve, scribe and the map, and how the three fit together.
- [docs/summary-faithfulness-research/](docs/summary-faithfulness-research/): the literature behind scribe's design
  choices. It covers how LLM summaries drift from their sources ([error types](docs/summary-faithfulness-research/error_types.md),
  [citation and attribution](docs/summary-faithfulness-research/citation_attribution.md)), how reliable LLM judges are
  ([judge reliability](docs/summary-faithfulness-research/judge_reliability.md)), and which mitigations have measured
  evidence ([mitigations](docs/summary-faithfulness-research/mitigations.md)).
- [docs/map.md](docs/map.md): the project map.

## Tests

```sh
/usr/bin/python3 -m unittest discover tests
```
