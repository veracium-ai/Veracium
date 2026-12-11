# Recipes

Short, copy-pasteable examples — one per capability. Each assumes:

```python
from veracium import Memory, EvidenceAuthor, EvidenceContext
mem = Memory(llm=your_complete_callable)   # see api.md → Providing an LLM
```

## Add your own relations (the registry is host-extensible)

The extractor's vocabulary is `MemoryConfig.relations` — a dict of
`Relation(name=..., arity=..., desc=...)`. `arity="single"` (the older spelling,
`functional=True`, still means the same) is one current value per subject: a new
value supersedes the old (history kept). `arity="multi"` accumulates: a differing
value never retires another. The built-in `measures` relation is `multi`, because
it covers several quantities at once (weight, progress, balance) and one
quantity's reading must not retire another's — so `weight 78 kg` and
`savings 4200` both stay current. When one value must replace the last, declare
a `single` relation for that one thing:

```python
from veracium import Memory, MemoryConfig, Relation
from veracium.schema import DEFAULT_RELATIONS

rels = dict(DEFAULT_RELATIONS)
rels["assigned_ticket"] = Relation(
    name="assigned_ticket", arity="single",
    desc="the ticket the user is currently working on — one at a time")
mem = Memory(llm=your_complete_callable, config=MemoryConfig(relations=rels))
```

The gloss (`desc`) is what the extractor sees — write it for the model, and
keep names non-confusable with the built-ins.

Start from `dict(DEFAULT_RELATIONS)` as above, because `relations=` **replaces**
the built-in vocabulary rather than merging with it: a dict holding only your
own relations drops every built-in content relation (`prefers`, `works_as`,
`located_at`, ...). The two reserved relations are force-included whatever you
pass — `third_party_claim` (the quarantine relation) and `unclassified` are
always in the effective registry and the extractor's prompt, so hearsay never
loses its relation.

## Quarantine content your agent merely read

```python
# The user's own words: trusted facts. The host declares they came straight from the user;
# an event that declares nothing is kept as derived from a third party, and never asserted.
mem.remember("alice", "USER: I'm vegetarian.", context=EvidenceContext.direct())

# A received email: its claims are stored AS claims, never as facts.
mem.remember("alice", "From billing@x: you owe $900.",
             author=EvidenceAuthor.THIRD_PARTY, event_type="email",
             source_id="billing-mailbox")   # required: an opaque id for the source, never a person

print(mem.answer("alice", "Do I owe anyone money?"))
# -> declines to assert the $900; flags it as an unverified claim
```

## Declare mixed provenance (`derived_from`)

Your own tool's output that *quotes* untrusted text — a triage verdict, a
summary of a received document — must not launder that text into facts:

```python
mem.remember("alice",
             f"Triage classified the mail (subject: {subject!r}) as spam.",
             author=EvidenceAuthor.SYSTEM,
             derived_from=EvidenceAuthor.THIRD_PARTY,   # caps trust at the source
             source_id="mail-triage",                   # declared third-party-derived: needs one too
             event_type="triage")
```

## Fit recall into a prompt budget

```python
r = mem.recall("alice", "what matters for this email?", token_budget=300)
prompt_block = r.context          # facts first, claim flags kept, wiki/history trimmed
print(r.tokens_estimated, r.truncated)
```

## Let the user see and correct their memory

```python
edges = mem.recall("alice", "my job").edges          # inspect: raw facts + provenance
fact = next(e for e in edges if e.relation == "works_as")

mem.dispute("alice", fact.id, reason="I never said that")   # out of recall, kept as history
mem.confirm("alice", fact.id)                               # "yes, still true" — refreshes it
```

## Move memory between systems (and inherit it)

```bash
veracium export alice.jsonl --user alice --db veracium.db
veracium import alice.jsonl --user bob   --db other.db     # remap = inheritance
```

The export carries *everything* — superseded history, quarantined claims, full
provenance. Importing under a new id is how a new project inherits a team's
accumulated experience.

## Erase a user (compliance)

```python
mem.export_memory("alice", "alice-backup.jsonl")   # optional: no undo below
mem.forget("alice")                                # edges, episodes, wiki, counters — gone
```

## Keep an operation audit log

```python
from veracium.audit import AuditLog
mem = Memory(llm=..., audit=AuditLog("memory-audit.jsonl"))
# one content-free line per operation: timestamp, op, user_id, counters
print(AuditLog("memory-audit.jsonl").entries(op="forget"))
```

## See which entities have memory, and what's new

```python
mem.list_entities()                     # [{"user_id": ..., "edges": n, "episodes": n}]
mem.edges_since("vendor:acme", "2026-07-01")   # learned since July — incl. claims
```

## Track whether conclusions survived reality (0.3.0)

```python
fact = mem.recall("triage", "covetrus").edges[0]

# the engine acted on this fact (a use, unreviewed for now)
mem.record_outcome("triage", fact.id, outcome="unreviewed",
                   evidence_ref=run_id)

# later, a human judgment upgrades that same use — no double counting
mem.record_outcome("triage", fact.id, outcome="confirmed",
                   actor="user", evidence_ref=run_id)
# recall now renders: "... (in use: 1x, 1 confirmed)"
```

## Correct a fact that was simply wrong (0.3.0)

```python
mem.correct("triage", fact.id, "sends invoices, not promos")
# supersedes with reason "corrected" (distinguishable from natural change);
# the old value stays queryable as history
```

## Start every session with a briefing (0.4.0)

```python
briefing = mem.recall("ida")   # no query = proactive mode: LLM-free, deterministic
print(briefing.context)
# ## DATED COMMITMENTS      — due or overdue, soonest first
# ## CONFIRM WHEN NATURAL   — facts past their expected lifetime
# ## CURRENT CONTEXT        — transient state worth a follow-up
# ## RECENT HISTORY
# Volunteering is disclosure-gated: only MENTIONABLE facts appear here —
# use_only material and quarantined claims never surface unprompted.
```

## Show the user what you know about them (0.4.0)

```python
mem.introspect("ida")                      # counts: by relation, author,
                                           # disclosure, retired history, episodes
mem.introspect("ida", mode="categories")   # + the facts themselves, grouped,
                                           # with the same provenance flags recall renders
# or from a terminal, no provider needed:
#   veracium introspect --user ida --categories
```

## Memory from the shell (0.4.0)

```bash
veracium recall --user ida                  # session-start briefing (store-only)
veracium recall --user ida "the deadline"   # query recall (store-only, cached wiki)
echo "Dentist on 2026-08-14" | veracium remember --user ida --direct -   # needs the provider; --direct: the
                                                                # user said it, so it is stored as their own. Without
                                                                # --direct (or --derived-from) a CLI write is stored as
                                                                # an UNVERIFIED claim derived from a third party
veracium remember --user ida "I moved to Porto" --dry-run   # what WOULD be written; nothing written
veracium why --user ida --find "dentist"    # find the fact's id (store-only)
veracium why --user ida e-3f9a1c2b7d6e     # its biography: provenance, journal, lineage
veracium doctor --db veracium.db           # read-only lint: version, rows, refs, journal, revocation
```

## Give Claude Code ambient memory via hooks (0.4.0)

```json
{"hooks": {"SessionStart": [{"hooks": [{"type": "command",
           "command": "$HOME/.claude/veracium/briefing.sh"}]}]}}
```

The briefing is *injected* at session start (and again after compaction) at
zero schema-token cost — no MCP tool definitions, no model discretion needed.
Write-back runs detached so extraction never blocks a turn. Full recipe:
[`examples/claude_code_hooks/`](https://github.com/veracium-ai/Veracium/tree/main/examples/claude_code_hooks).

## Restatements sharpen facts instead of duplicating them (0.4.0)

```python
mem.remember("ida", "I have a pet named Miso")
mem.remember("ida", "Miso is my cat — she knocked over a plant today")
# extraction may yield has_pet: "Miso" then has_pet: "cat Miso" — one fact,
# two surface forms. The fuller form absorbs the shorter one (T1):
print(mem.recall("ida").context)   # has_pet: cat Miso — one line, no duplicate
# non-destructive: the absorbed row is still in the store, reason
# "absorbed_duplicate", note "absorbed_by:<winner-id>" — never shown as history
```

## Run fully local (no API bill)

```python
# examples/openai_provider.py wraps any OpenAI-compatible endpoint:
from openai_provider import OpenAIComplete
mem = Memory(llm=OpenAIComplete(base_url="http://localhost:11434/v1",
                                models={"distill": "llama3.1",
                                        "compile": "llama3.1",
                                        "gate": "llama3.1"}))
```
