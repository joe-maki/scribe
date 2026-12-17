# sieve, scribe and the map: three tools for knowing what you already know

## The problem they share

Long-running work with AI agents leaves thousands of documents behind: plans, specs, reports, handoffs, run logs
and notes. At that scale, three things go wrong:

1. **You can't find things.** Keyword search returns hundreds of hits. An agent reads whichever few it opens
   first, and a document that uses different words from yours never turns up.
2. **Summaries drift from the record.** Results get summarised, and then the summaries get summarised. Each
   retelling widens a claim a little, firms up a hedge, or drops a caveat. The summaries rank first because they
   mention everything, so they are what everyone reads.
3. **Related work hides in other projects.** The study that built on yours, or the tool that reused your library,
   links to the thing you're asking about without using its words.

Each tool takes one of these problems:

| Tool | Holds | Answers | Analogy |
|---|---|---|---|
| **sieve** | documents | "Where is it written, and how close is that document to the evidence?" | a search engine that shows sources |
| **scribe** | claims | "What did we learn, and is it still true against its sources?" | a lab notebook whose citations check themselves |
| **the map** | structure | "What connects to what, across projects?" | a citation graph of your own work |

## sieve: search that knows where a document sits

**In one line:** sieve is a local keyword search over your working documents. It tags every result with where it
sits in the chain of evidence: whether it is the record, or a retelling of the record.

**How it works:**

- **Index by section, not by file.** Documents are split at their headings, so a hit points at the passage that
  answers, not at a 40-page file.
- **Several wordings per question, fused.** Matching is by word, so one question is searched several ways, in the
  vocabulary the documents tend to use. Documents that several wordings agree on rise to the top. This is the
  biggest single lever: it finds documents that share no words with the original question.
- **Lineage from links.** sieve resolves every reference inside every document to a real file. From those links it
  can tell four things about a document:
  - whether it sits beside its data or mostly cites other documents;
  - how many citation steps it is from data;
  - who cites it;
  - whether something newer calls it superseded.
- **Checks before trust.** Cheap commands put a document's claims next to what is on disk now and the newer
  documents around it. They also list what matched a search but was never read.
- **A playbook for the agent.** A skill tells the agent which mode the question needs (lookup, status, survey or
  audit) and which checks to run before relying on what it found.

**What sieve deliberately doesn't do:** it doesn't judge whether a document is right. Its tags say where a
document sits and how fresh it is. Correctness is a separate question, and scribe takes it on.

## scribe: claims that check themselves against their sources

**In one line:** scribe keeps what was learned as small, structured records (findings, decisions, open questions),
each pinned to the exact lines it rests on. It flags any record whose source changes underneath it.

**How it works:**

- **Records are plain markdown with a small header.** The file a person reads is the file the engine checks.
  There is no separate database.
- **Every citation pins the text, not the file.** A cite stores a fingerprint of the exact lines it quotes. If
  those lines move, scribe finds them again. If their content changes, the record is flagged as drifted.
- **Trust comes from provenance, not from someone reading the summary and approving it.** Each claim is placed on
  a ladder by how directly a machine can check it:
  1. a value re-read from an output data file on every check;
  2. a verbatim quote;
  3. a number found in a cited report line;
  4. a field two independent blind readers extracted the same way;
  5. prose interpretation, which is labelled as interpretation and kept small.
- **Dependencies propagate.** When a record changes, everything written from it is flagged, up the chain, until
  someone re-reads it. A correction travels as far as it actually matters.
- **Every change passes a gate.** New or edited records are checked before they are written. A change that would
  add an error is refused, and every decision is logged.
- **The vocabulary is configuration.** The engine knows only kinds, fields, cites, rules and views. "Finding",
  "ruling" and "experiment" come from a research profile, and a decision-log profile uses different words.
- **Suspected errors go to a queue, not to a quick fix.** Anyone (a person or an agent) who doubts a record files
  a "clue" with evidence and the check that would settle it. Clues join cases, which code triages first and
  models only as far as needed.
- **Hooks, not memory.** After each session, a hook queues new write-ups that no record covers yet and re-runs the
  checks. Nobody has to remember to call it.

**What scribe deliberately doesn't do:** it never computes a number or writes a claim itself. People and models
write; scribe checks and assembles.

## The map: your projects as a graph

**In one line:** the map is a citation graph of your projects. Folder structure says what the units of work are,
and the references people already wrote say how they connect. It is rebuilt from scratch in seconds, with no
model involved.

**How it works:**

- **Nodes by convention.** Projects, dated experiments, note collections and data folders are recognised from how
  people already organise things. Nobody declares them.
- **Edges from existing references.** When a document in one unit cites something in another, that becomes an
  edge. Every edge carries the line that creates it.
- **Selective citers count more.** A document that cites one thing is strong evidence. An index that cites fifty
  things is weak evidence for each of them, so each citer's vote is spread across everything it cites.
- **Granularity is settled in two passes.** A rough graph comes first. Each folder is then judged as standalone,
  part of something else, data, or noise, partly from what the rough graph shows (for example, "cited by three
  other projects"). The graph is then rebuilt at that resolution.
- **Noise out, then standard analysis.** "Broadcasters" are nodes that point at everything and are pointed at by
  nothing. They are set aside. The rest gets textbook network measures: clusters of related work, hubs within a
  cluster, and bridges between clusters.
- **Use: widening a search.** A search's top hits are the starting points. The map walks out to their strongest
  neighbours and shows, for each one, a document and the quoted line that links it. The reader can then tell
  real reuse from a passing mention without opening anything.

**What the map deliberately doesn't do:** it doesn't replace search. Measured with blind judges against a random
placebo, it adds documents search never shows, but only about one in five of its suggestions is useful.

## How they fit together

```
                 ┌────────────────────────────────────────┐
                 │      your documents (plans, reports,   │
                 │        logs, notes, data files)        │
                 └──────────────┬─────────────────────────┘
                                │ indexed, links resolved
                                ▼
   ┌─────────────────────────────────────────────────────────┐
   │ sieve: the DOCUMENT layer                               │
   │ search · lineage · staleness checks                     │
   └──────────┬──────────────────────────────▲───────────────┘
              │ index + link table           │ checked records, shown
              │ (read as a library)          │ inline in search results
              ▼                              │ (read as an exported file)
   ┌─────────────────────────────────────────┴───────────────┐
   │ scribe: the CLAIM layer                                 │
   │ cited records · drift checks · gate · clue queue        │
   │                                                         │
   │   the map: the STRUCTURE layer (lives inside scribe)    │
   │   built from sieve's links; cited "X builds on Y"       │
   │   records override its guesses                          │
   └─────────────────────────────────────────────────────────┘
```

- **sieve is the foundation.** The map's edges come from the link table sieve builds while indexing, and scribe
  reads sieve's index directly.
- **scribe feeds back into sieve, through a file and not through code.** scribe exports its records, and when a
  search touches recorded claims, sieve shows those checked records above the ordinary results. sieve also stops
  indexing scribe's own pages, so a summary can't outrank the evidence it summarises.
- **The map and the records correct each other.** The map's links are guesses made by rules. When someone records
  "this study builds on that one" with a citation, the record overrides the guess, and the override is withdrawn
  if the cited lines change. In the other direction, the map lists all existing work, which tells scribe what
  still needs recording.
- **One query reaches all three.** "What do we know about X?" gives documents (sieve), the checked claims about X
  (scribe), and the work in other projects linked to X (map), each with a line you can open.
- **Dependencies point one way in code.** scribe uses sieve as a library, and sieve only reads scribe's output
  file. Either tool can be changed without breaking the other.

## The principles underneath all three

- **Evidence on everything.** Every result, record and edge points at a file and a line, so any claim can be
  checked at its source.
- **Derived, not maintained.** Indexes, graphs and pages are rebuilt from the documents and never hand-edited.
  Each one says when it is stale.
- **Deterministic core, models at the edges.** Nothing in the core calls a model, so the same inputs give the same
  outputs. Models write, read blind, and triage disputes. Where a model was tested as the judge itself, it was more
  accurate but not consistent enough between runs to trust.
- **Trust from provenance, not from review.** A summary nobody can mechanically check is labelled as
  interpretation. People reading prose and approving it isn't treated as verification.
- **Measured honestly, failures included.** Each feature was tested against blind judges and placebo controls,
  and what didn't help is recorded beside what did.
- **Delivery matters as much as accuracy.** The map passed its evaluation and then went unused for days, because
  it was a separate command that had to be remembered. Since then, each layer reaches people inside a call they
  already make: records appear in search results, and checks run from session hooks.
