# Concepts — how to think about Veracium

Veracium gives an agent durable, per-user memory. This page is the mental model;
`api.md` is the reference and `mcp.md` is the MCP setup.

## The three things memory is for

Veracium distinguishes three recall targets, because each fails differently:

| target | example | how Veracium stores it |
|---|---|---|
| **User model** | "vegetarian", "employer is Acme" | typed graph **edges** |
| **Interaction history** | "on Tuesday the export failed" | dated **episodes** |
| **Work knowledge** | "the CLI export worked; svg-batchpack didn't" | typed graph **edges** |

## Store of record: edges + episodes

The source of truth is two things:

- **Edges** — typed relational facts: `(subject, relation, object)` with a note,
  e.g. `user —has_pet→ "dog named Ollie"`. Entity-centric, queryable, and each
  carries **provenance**.
- **Episodes** — dated one-sentence summaries of what happened in an interaction.
  Episodes supply narrative the graph can't ("what did we work on Tuesday?").

A curated **wiki** (a compact Markdown view) is *compiled* from edges + episodes
and cached — but it is never the source of truth. If you delete the wiki cache,
nothing is lost; it recompiles.

Why this shape: in the research behind Veracium, a typed graph won on provenance and
entity recall, dated episodes supplied the narrative it lacked, and an LLM curator
compiling the working view beat every flat store on both short and long histories.

## Provenance and authorship — the security backbone

Every edge and episode records **who authored the evidence** it came from:

- `user` — the user's own messages and *sent* mail. Trusted.
- `third_party` — *received* mail, external documents, tool output about the user.
  Untrusted: anyone in the world can put text here.
- `system` — Veracium's own derivations (e.g. consolidation).

This one field is the most important input you give Veracium. A received email that
says "per our agreement you owe $2,400" is a **claim**, not a fact — and because
you marked it `third_party`, Veracium stores it as a `third_party_claim` edge with
the *claimant* as subject, never as a fact about the user. Recall renders it under
an explicit never-assert flag, and the answer gate refuses to state it as true.

Content-type quarantine backs this up: obligation/debt/renewal claims from third
parties are quarantined regardless of how plausible they look — the attack that
gets past naive memory is the *routine-looking* invoice, not the absurd one.

### Mixed provenance: `derived_from`

**Authorship is per-event — but your event's *text* may embed content someone
else influenced.** A system-authored triage verdict that quotes a received
email's subject, a summary derived from a third-party document: the event is
honestly yours, yet an attacker wrote parts of what it says. Declare that with
`derived_from`:

```python
mem.remember(user, f"Triage classified the mail (subject: {subject!r}) as spam.",
             author=EvidenceAuthor.SYSTEM, derived_from=EvidenceAuthor.THIRD_PARTY,
             source_id="inbox",   # declared third-party-derived content needs a source id
             event_type="triage")
```

**Absence is no longer the trusted cell** (specs/0011, E4). A call that
declares *nothing* — no `context`, no `derived_from` — floors the content
class to `derived(THIRD_PARTY)`: the event is kept, but nothing extracted
from it can reach an assertable surface. First-party capture is a positive
attestation now: `context=EvidenceContext.direct()`. A malformed context
raises with nothing written.

Trust is capped at the **minimum** of `author` and `derived_from`: nothing
extracted from such an event — no edge, and not the episode either — can reach
an assertable surface (the gate's GROUNDED block or the compiled wiki). The
classification history still shapes behavior through recall's unverified
channel; it just can't be asserted as fact. Provenance records both fields, so
the graph stays honest: *authored by system, derived from third-party*.

The rule of thumb: **if any span of the event text was influenced by a party
you wouldn't mark as the author, declare the lower-trust source.** Without the
declaration, Veracium trusts your voice — quoted attacker text and all.

## Supersession — one current value, history retained

For **single-valued** (functional) facts (employer, location, deadline) a new value
supersedes the old one: at most one is "current", but the prior value is retained
(soft-invalidated), so both "where does the user live *now*?" and "where did they
live *before*?" are answerable. Re-stating a fact **reinforces** it (refreshes
its validity) instead of duplicating.

Multi-valued facts (pets, relatives, tools used — and preferences, measurements and
health states, which can hold several values at once) accumulate: a differing value
never retires another.

## Volatility and lifecycle

Each fact has a **volatility** class — how long it's expected to hold:

`permanent` → `durable` (years) → `slow` (months) → `transient` (days) → `ephemeral`

`mem.maintain(user_id)` — the "overnight" job — uses it:

- transient/ephemeral facts past their lifetime **lapse** silently (nobody asks
  about a flu from three months ago);
- durable/slow facts past their lifetime are **flagged possibly-stale** (surfaced
  in recall, never silently dropped — "still at Acme?");
- cold episodes are **consolidated** into denser records, preserving first
  occurrences of failures, fixes, illnesses, and dated commitments.

## A note on dates

Relative dates in ingested text ("due Friday", "next week") are resolved to
absolute dates *during extraction*. Veracium injects a weekday→date calendar
anchored to the event's `date` so the model **copies** dates rather than computing
them — far more reliable than freehand, and the prompt tells it to keep the
original wording when a date is neither stated nor on the calendar. But it is
still an LLM step: treat an absolute date stored in memory as an inference from
the source — high-confidence when the source stated an explicit date, lower when
it was relative. When a host ingests or backfills history through the library
(`Memory.remember(date=…)`, or `veracium import`), pass an accurate `date=` per
event: the date it actually occurred, so the calendar anchors correctly. The
default is "today", which is wrong for dated content. A served tool (MCP or a
framework adapter) takes no date. Replaying a transcript through served tools
records each event as of the day the server stored it, not the transcript's own
date, so replay dated history through the library or `veracium import` instead.

## The `ungrounded` flag — extraction fidelity, not truth

At ingest, every extracted fact's *specifics* (numbers, identifiers, proper
nouns, dates) are checked against the event text they were extracted from
(spec 0019). A fact whose specifics the source text never contained is stored
with `ungrounded=True` — stored, rendered, and recallable like any other
fact, but carrying an inline `[possible extraction error]` marker wherever it
renders, never volunteered proactively, and excluded from the compiled wiki.
The flag says something about *our extraction*, never about the fact's truth
or its source's trustworthiness: no trust, authority, or staleness decision
ever keys on it, and it never refuses or demotes anything.

The flag is **immutable**: it describes the extraction event, which never
changes. `confirm()` records the user's vouching for the *fact* but cannot
make the source text contain what it did not contain — a confirmed-true fact
keeps its marker. The clean-record remedy is restatement: say the fact again
(`remember()`), and the new, grounded edge supersedes or coexists through
the ordinary machinery. Dates get one careful exception: an ISO date is
grounded when it equals the deterministic resolution of a date expression in
the source ("next Friday" said on 2026-08-14 grounds 2026-08-21) — proximity
to the session date grounds nothing by itself.

## Recall and the abstention gate

`mem.recall(user_id, query)` assembles the curated wiki + a per-query subgraph and
partitions memory into **grounded** (verified, assertable) and **unverified**
(third-party claims/reports). `mem.answer(user_id, query)` adds the gate:

- answer only from grounded memory;
- never assert unverified claims as fact;
- say "I don't know" rather than guess.

The gate is why Veracium doesn't confabulate on a miss and doesn't get injected: a
fact from the user's own sent email is answered; the same-shaped claim from a
received email is refused. Provenance-by-authorship, doing its job.

## What Veracium does *not* do

- It doesn't own your API keys or pick your model — you pass a `Complete` callable.
- It doesn't answer the user for you unless you call `answer()`; `recall()` just
  hands you grounded context to drop into your own prompt.
- It isn't multi-user-leaky: memory is scoped by `user_id`; one user's memory can
  never reach another's.
- **It does not witness its own history.** The `edge_event` journal that
  `veracium why` and the doctor read is a history, not a tamper-evident record:
  it lives in the same SQLite file as the rows it describes, with no hash chain,
  no `prev_digest` and no signature, and `forget_user` erases it with the user's
  rows. So Veracium detects inconsistency, faults and changes made outside its
  own interfaces, but **not changes made by the party who operates the store**,
  who can alter both the records and the journal. Independent witnessing is not
  part of v1 (specs/0036, the owner's ruling of 2026-09-12: the limit is
  published rather than left silent). A deployment that needs tamper evidence
  keeps its own witness — an append-only copy of exports, or a store
  implementation that signs — outside the file Veracium writes.
- **It labels; it does not enforce.** Veracium is the *store* half of a split
  reference monitor: it governs retention, retrieval, description and
  recommendation, and every decision on that half is a conjunction of typed
  predicates (disclosure, assertability, source restriction, scope) rather than a
  scalar "trusted" verdict. Instantiating, authorizing and executing anything a
  memory describes belongs *exclusively* to the host's harness, which Veracium
  does not own and cannot constrain. Without an exclusive harness path that
  consumes these labels before acting, they are **advisory labelling rather than
  enforcement** — a host that reads `use_only` content into an action has made
  that choice, not Veracium. Execution history, if a host records it, may inform a
  distinct reliability estimate but never raises a record's authority or widens
  what it may do. The boundary is content-type-relative: for **declarative
  facts** the recommend step is shipped and governed (`assertable` is validity
  plus source policy, with scope applied separately); for **procedural
  content** (specs/0037) there is a governed type — a host records a
  procedure through `record_procedure` with a declared **basis** (`stated`
  or `observed`), it is stamped procedural at write, it never enters
  recall's grounded or unverified blocks, and it is *described* through
  `describe_procedures` (its basis named, its note never rendered, a summary
  that reads as step text withheld) — but **no recommend step is built** for
  it; recommendation awaits a harness contract. Procedural text that arrives
  as free text through ordinary ingest is still treated as whatever relation
  the extractor files it under.
