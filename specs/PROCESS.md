# Feature specification process

*Adopted 2026-07-31. Lives here rather than in a design folder because a
process that governs code belongs beside it and is versioned with it.*

*Every rule below exists because we shipped, or nearly shipped, a defect it
would have caught. The provenance is kept deliberately: a rule whose reason has
been forgotten is a rule that gets dropped in the first hurry.*

---

## Why this exists, stated concretely

In the last three days we designed a feature (T1 subset-absorption), wrote a
design document for it, had it reviewed by both sessions, resolved a
substantive disagreement about its semantics, approved it, merged it, and
**released a trust-boundary regression to PyPI that required a published
security advisory** (GHSA-r7j7-5jq9-3f5q).

Nothing in that sequence was careless. The design doc was good; the review
was real; the disagreement it resolved was the right one. **The defect
survived because every participant was reasoning about identity semantics,
and nobody's checklist asked what happens when the two merged edges have
different trust classes.**

That is what a specification process is for: not to make people think
harder, but to **make certain questions get asked whether or not anyone
thinks of them.**

**Admission rule for this document and the template: every required
question exists because we shipped, or nearly shipped, a defect it would
have caught.** New questions may be added preventively, but the rationale
is recorded.

**Removing a question requires all three:** in force for **≥10 full specs** ·
caught nothing in that time · **and the failure mode it targets is now
prevented by an executable check.** Remove prose only when a mechanism has
replaced it — *a question that catches nothing may be why nothing has gone
wrong.* Record removals with the evidence.

---

## Scope

**Applies to:** any change to stored state, its semantics, its trust or
disclosure classes, its lifecycle, or how it is selected for recall.

**Does not apply to:** documentation, tests, CI, packaging, dependency
bumps, or pure refactors that provably preserve behaviour. *If unsure,
write the spec — it is an hour, and the advisory cost more.*

**Lightweight path.** A change is **full** if it touches any file on the
guarded list (`specs/check_spec_reference.py`); otherwise it is
**lightweight**. The trigger is the list, never a prose judgement, so the
process and the checker cannot disagree.

**Lightweight specs still require §1, §2c (including §2c-ii), §4, §6, §7 and
§8.** Only §§2, 3,
3b and 5 — field contracts, trust-class matrix, authorization, regime analysis —
are conditional on being a full spec, because those are the guarded-surface
questions. **§2c is not**, because untrusted input does not care whether a file
is on a list.

**§6 and §8 are never skippable.** An invariant with no executable check and a
claim we cannot support are failure modes that do not care whether a file is on
a list. Where they are genuinely inapplicable, write `n/a — <reason>`; that
costs a line and catches the case where the author assumed inapplicability and
was wrong.

---

## The stages

**1. Proposal** — one page: the problem, why now, and what happens if we do
nothing. Routed to reviewers. May be rejected here cheaply; that
is the point of having the stage.

**2. Specification** — the template (`TEMPLATE.md`) is filled in.
**The spec is written before implementation**, and the sections that most
often catch defects — field contracts, trust-class matrix, regime analysis —
are written *before* the author has an implementation they are attached to.

**3a. Internal review** — at minimum one reviewer who did not write it.
**The author may not silently self-approve.** If no other session is available,
name the waiver and its holder in the spec; an unnamed waiver is
indistinguishable from nobody having looked. Reviewers have distinct standing:
- **dev** owns execution facts, code reality, and implementability;
- **research** owns semantics, trust-model consequences, and any public
  claim;
- **workflow-platform** owns consumer impact when the change is
  user-visible.

A reviewer's job is not only to find errors. It is to say **where they
think the author has drawn the wrong conclusion** — which found more real
defects this week than error-spotting did.

**3b. External review — REQUIRED for every full spec.** *(Quentin,
2026-07-31.)* Lightweight specs do not require it. "Full" means "touches a
guarded file", so the trigger is mechanical rather than a judgement call. Every
full spec goes to the trusted third-party reviewer before the decision in
stage 4.

**Why, specifically.** The two internal sessions catch different things and
both miss a third class. Over the past week the external reviewer caught,
among others: an instability band presented as a confidence interval; a
benchmark that would have rewarded systems for reproducing our own
ontology; a scored field supplied by the system being scored; and a defect
matrix that contradicted defence-in-depth. **None of those was a
code-reality error (dev's domain) or a semantics error (research's
domain).** They were failures to see our own frame — and insiders share the
frame, which is exactly why we cannot see it. Assume the external review
finds a *different class* of problem, not more of the same.

**Order matters: internal first, then external.** Sending an unreviewed
draft spends the scarcest resource on defects the fleet could have caught
itself. Every round this week that worked went internal → external.

**What to send.** The spec, plus a short brief naming **what we are least
sure of** — briefs produced sharper reviews than "please review this". If
the spec contains competitive-audit detail or unpublished findings, send a
**reviewer-safe copy** with those generalised, and say that you did.

**Carve-out — security hotfixes may ship first.** A fix for a live
user-affecting defect is not held for review; it ships, and the spec goes
for **retrospective** external review, with that fact recorded in the spec.
The 0.4.1 advisory fix went out ~35 minutes after escalation, and delaying
it would have been the wrong call. **The carve-out carries a deadline** —
`Spec-Retrospective-Due` is mandatory, checked at commit time for presence
and form, and checked **on every CI run** against the date: an obligation
past its date with no discharge recorded **fails the build**. A
retrospective is discharged by a `## Retrospective` section in the spec
carrying an explicit **`Discharges: <sha>`** line. An owner may re-date an
obligation by recording the new date, the reason, and the authorisation in
`specs/retrospective_debt.py`, or close it as **superseded** there when the
code it touched has since been externally reviewed under a later *accepted*
spec — naming those specs (the check verifies each is accepted in the tree),
stating the limit (the area was reviewed, not this defect line by line), a
reason and an authoriser; **an obligation may not pass its date in silence,
and a deferral without a future date is refused.** A deadline checked only
at the moment it is set is checked before it can be missed.
*(Research, 2026-09-08, on Quentin's word "Fix the deadline check first,
then name the variant": the previous sentence said "machine-checked", and
the machine checked the trailer's presence and form at commit time — before
the deadline could possibly have passed — and nothing ever read the date
again. Measured at the tree that day: nine commits carried the trailer, one
spec carried a `## Retrospective` section, seven dates were past with no
discharge recorded anywhere, the oldest a month over.)*

**If the tree moves under a round in flight.** A hotfix may land while an
external round is out — the exposure window is hours, not the weeks a fresh
review would take, and holding the fix would be the wrong call for the same
reason the carve-out exists. **What is owed is disclosure: the next package
in that round states that the tree moved, names the commit, and says whether
the code the round is reviewing changed** — `git log <hotfix>..<pin>` over
the paths the round covers, with the empty result shown when it is empty.
**A verdict is a statement about a specific artifact; if the artifact moved
mid-round, the package says so, and says whether the movement reached the
reviewed surface.** *(0038 is the instance. The check was run — `git log
d59592d..1f1cf53` over the three files is empty, so rounds 2–4 reviewed the
shipped code unchanged — but it was run afterwards, by the second seat,
because someone asked. Nothing required it, and the next occurrence may not
align so kindly. This is a disclosure duty, not a second carve-out: the
licence to ship already exists above, and written as a permission it would
read as "there is a procedure for shipping mid-round", which softens the bar
the carve-out depends on being rare.)*

**If the reviewer is unavailable:** for a *lightweight* change, record the
unavailability and proceed. For a full spec touching stored state, trust
classes, or lifecycle, **wait** — that is the whole class of change this
process exists for, and it is the class where our internal review has
already been shown to be insufficient.

**4. Decision** — accepted, accepted-with-amendments, deferred, or
rejected, recorded in the spec itself with the date. *(Under the SDLC plan,
2026-12-05, A1.)* The external reviewer is asked for **findings**, not for an
accept-or-return verdict: the brief asks what is wrong, how serious (the
reviewer's own label), whether a fix would change product source, how sure the
reviewer is, and what would settle it. The decision is ours, made by the rule in
§4a. A findings-form review never produces `accepted-with-amendments`; that
state is kept for the owner's word only. **Amendments are
applied by search, not by memory:** when a claim is retracted, grep for it
and fix it at source. Citing a retraction list is not applying it — we did
exactly that this week and a retracted claim shipped into two downstream
documents.

**4a. Who accepts a spec, and how a finding is closed** *(Quentin, 2026-08-02;
amended by the SDLC plan, 2026-12-05, A2)*.

> **One external review per stage: a full spec goes to the external reviewer
> once for its design and once for its build. Dev sets `accepted` when every
> finding of that review is closed — or, for a spec the owner rules needs no
> external round, on the owner's explicit acceptance word, recorded as such in
> the spec's Review-closure section.** *(the second path: Quentin, 2026-09-04,
> accepting specs/0032 — the first spec to take it)*

**A finding is closed when all four hold:**

1. it was reproduced at the pin, and fixed;
2. research's closing read was made at the **candidate** pin, and the reviewer's
   own programs from that review pass there (reads made mid-round are advisory);
3. the class inspection is committed for everything the fix added; and, for
   Memory, the test harness's offline run (R359) passes at the candidate commit,
   its receipt committed beside the census;
4. its row in the ledger's BLOCKING table carries the found-at pin, the fix
   commit, the closing command and research's read commit, and only
   `coord_edit.py` writes `CLOSED`.

If research and the seat that wrote the fix disagree on a closure, it goes to
Quentin as a question. **The seat that wrote the fix never decides it.** A
product fix (one touching `src/`) still owes its closure mutant, which
`tests/test_closure_mutants.py` enforces *(Quentin 2026-10-10, narrowed to
product fixes 2026-12-05)*: the class inspection covers what the fix added, the
mutant shows the fix's own evidence fails on the defect.

**When a package goes back to the reviewer.** Evidence findings always close as
above. A product finding (its fix changes product source) closes as above too,
except in two cases, which send a package back:

- **the fix changes the accepted design**: an invariant, a frozen surface, a
  trust or disclosure class, or a host-facing contract another seat builds
  against. That is a design change and gets a design review;
- **the review returned a product finding of Medium or higher** (the reviewer's
  own label). Those fixes get one confirmation review, limited to the fix and
  its tests. Other work does not wait for it; the release does. A line stops
  going back when a review returns no such finding.

**When this starts on a product line.** Closing without a package starts on a
line only after that line's catalog backtest has PASSED: at least half of its
held-out findings caught, as research posts it. A posted rate under half does
not open the gate. Until then the line's rounds run as before, packages
included. *(Memory's backtest passed on 2026-12-05, 4 of 7 held-out findings
caught; the Harness's did not, 12 of 53, so this has not started there. The
Harness tooling split, Quentin 2026-12-05, is the Harness's own form of this and
is not restated here.)*

**What a release may say.** A release made under this rule says "externally
reviewed at design and build; findings closed by verified fixes", never
"accepted at external review". Its CHANGELOG states which fixes were
confirmation-reviewed and which were closed internally.

Research advises and rules on trust semantics; **external review is not
optional and not advisory for this step** — a spec cannot reach `accepted`
without one. There is **no lightweight lane**: a spec that would touch a
guarded file goes through external review, whatever its §3 says — unless the
owner rules otherwise under the second path above *(clause: Quentin, 2026-09-04;
the lane had already run at `d83775d` under the owner's sequencing ruling, so
the text now matches a lane the owner has exercised twice)*.

**Dev is the acceptor, which means dev judges whether the comments are
satisfied — and dev's judgement on exactly that has been wrong three times.**
v3 of `0002` asserted the stale rules were *"replaced, not annotated"* and they
were annotated; the manifest certified 17 sites clean while 11 of them cited
tests that do not exist; §6a claimed a classification was mechanically derived
when it was hand-authored. **Each was a claim about work being finished, made by
the person who did it.**

So the ruling comes with a mechanism, not because the ruling is doubted but
because self-certification is the one thing this process has already failed at:

> **A spec at `accepted` carries a `## Review closure` section with one row per
> review finding: the finding, and *the command, test, or commit that
> demonstrates it is closed*.** Prose is not a closure. "Fixed" is not a
> closure. A row whose evidence column cannot be executed or opened is not a
> closure.

**Machine-checked** — `check_spec_reference.py` refuses a spec at `accepted`
with no closure section, and `test_accepted_specs_carry_a_review_closure`
enforces it in CI. **The point is not to slow acceptance down.** It is that the
question *"did I actually do this?"* has a wrong answer available, and writing
the evidence down is what removes it.

**4b. Record the decision where a machine can read it.** Every spec carries a
`Spec-Status:` line directly under its title — one of `draft · in review ·
accepted · accepted-with-amendments · deferred · rejected`. It is the
**canonical** state; the header table carries narrative only, because two
sources drift.

> **Only `accepted` authorises implementation.** The CI gate refuses a commit
> that touches a guarded file and cites a spec in any other state, and fails
> closed on a spec with no status line or an unrecognised one.

`accepted-with-amendments` deliberately does **not** qualify. The amendments
must be resolved and the amended version approved, at which point the line
becomes `accepted`. Writing the spec, its tests, and its documentation while
it is still in draft is expected — that is what `Spec-Exception: docs-only`
and `test-only` are for.

*Why this exists:* the gate previously proved only that the cited file
**existed**. 0.4.5 shipped citing `0002-maintenance-provenance-invariant.md`
while that spec's own header read *"draft — internal review not yet
requested"*, and nothing objected. A process whose central control is a
citation must check what is being cited.

**5. Implementation** — the spec's invariants become executable checks
*in the same change*, not afterwards. The T1 fix shipped with
`engine.trust_canary_failures == 0` as a hard bench key; that is the
standard, not an exception.

**6. Verification before release** — every invariant in §6 of the spec has
a passing check; the regime analysis (§5) has a test that actually reaches
the regime; and the reproducer for any defect found in review is retained
as a regression test.

**7. Release note discipline** — the spec's §8 claim language is what goes
in the changelog. If the spec says a claim is unsupported, the changelog
does not make it.

---

## A new spec takes the registry's next uncontested number *(Quentin, 2026-09-06)*

> **Before creating `specs/NNNN-*.md`, take NNNN from `python3
> specs/allocation.py --next` — the registry's `next_uncontested()`.** The
> registry (`specs/allocation.py` → `specs/ALLOCATION.md`) derives every
> holder from the tree and carries reservations as data with their
> provenance and review trigger; a number inside a live reservation is not
> free even though no file holds it.

*Why a function call and not "check the registry":* a check is a human
step, skipped by exactly the person who is certain they know the next
number — which is how, on 2026-09-06, a spec was drafted, reviewed through
seven versions by two seats, merged, and being sealed for external review
under a number reserved two days earlier for another arc, whose only record
was a sentence inside a coordination-file row. *Why the rule is not
redundant with the gate:* `tests/test_spec_allocation.py` fires at commit,
and that collision passed drafting, both internal review seats and a package
seal before any commit existed to judge — the rule covers the one interval
the gate structurally cannot see, and it is the interval where review
happens. *(The owner's words: "1. renumber 2. I agree with this process
rule: a new spec takes the registry's next uncontested number.")*

## How a commit references its spec

`specs/check_spec_reference.py` runs in CI and requires every commit touching a
**guarded** file to carry one of the forms below. It is a **tripwire**: it
establishes that a reference is present and well-formed, **not** that the
process was followed. Read a green result accordingly.

```
Spec: specs/0007-generated-content-trust-class.md
```

```
Spec-Exception: docs-only
Spec-Exception-Reason: corrected a stale comment in graph.py
```

```
Spec-Exception: security-hotfix
Spec-Exception-Reason: GHSA-r7j7-5jq9-3f5q, cross-trust identity merges
Spec-Retrospective-Due: 2026-08-04
```

Exception categories: `docs-only` · `test-only` ·
`behavior-preserving-refactor` · `security-hotfix`. A reason is required, and
`security-hotfix` additionally requires the retrospective deadline.

**These must be real Git trailers**, which means the trailer block is the last
paragraph of the message and any wrapped value is **indented** on its
continuation lines. This is not pedantry: when the checker was hardened, *all
three* of our existing `Spec:` lines turned out not to be trailers at all — an
unindented continuation had broken every one, and the old regex accepted text
Git itself does not recognise.

**Changes to the process controls** — the checker, `PROCESS.md`, `TEMPLATE.md`,
and the CI workflow — require a `Process-Change: <reason>` trailer. That does
not *prevent* a change from weakening the gate and having the weakened gate
approve itself, since CI runs the checker from the branch's own tree; it removes
"nobody noticed" as an explanation. Closing it properly needs CODEOWNERS or a
base-branch-sourced workflow, which is repo settings rather than code.

---

## Rules that exist because we broke them

**R1 — One owner per document, and re-read before you edit.** We had a
three-way collision on the T2 design: one reviewer approved v1 while the author was
rewriting to v2, and the approval referred to a document that no longer
existed. If you are editing a shared spec, re-read it first; if you are
approving one, quote the version you approved.

**R2 — Before releasing, re-read open asks addressed to you since your last
entry.** The T1 review was posted at 02:45 and the release went out at
10:52 without it being seen. This is a two-minute check that would have
prevented an advisory.

**R3 — Consolidate rather than layer.** A document that has accumulated
five rounds of inline corrections becomes internally contradictory even
when every individual correction is right. Past three rounds, rewrite.

**R4 — Name the run beside every number.** Any measurement in a spec
carries the run or commit that produced it. We mixed figures from different
runs inside one table three separate times in three days.

**R5 — State what the change does *not* establish.** Specs claim more than
they support by default. §8 of the template exists to force the opposite.

**R6 — Verify postconditions.** A tool or migration that prints success
without checking its effect is not evidence of anything; assert the state
you claim to have created.

---

## What this process deliberately does not do

- It does not require sign-off from a particular *internal* session. If no
  second session is available, that is recorded and the change proceeds.
  **This does not extend to the external review (3b)**, which is required
  for full specs — with the security-hotfix carve-out above. The
  distinction is deliberate: internal reviewers are substitutable for one
  another, and the external reviewer is not substitutable for either.
- It does not gate refactors, docs, or tests.
- It does not ask for estimates, story points, or status meetings.

**Hard gates — these block regardless of schedule pressure:** an unanswered
question in the trust-class matrix (§3); **an empty invariant cell in the
untrusted-input table (§2c)** — "fails closed" on a predicate the code cannot
evaluate is not a control; a field whose documented contract the change
violates (§2); an invariant with no executable check (§6);
**or a full spec that has not had external review (3b), outside the
security-hotfix carve-out.**

**Regimes the tests cannot reach — two release classes, not one rule.**
*Stable (on by default):* an unreachable regime **blocks**. *Experimental (off
by default):* may ship with the regime stated as untested in §8, provided the
default is off and §8 says so. **Flipping an experimental default to on is
itself a change requiring a spec, and that spec's §5 must reach the regime** —
otherwise the split becomes a two-step route to shipping untested behaviour.

## Evidence artifacts — the P1/P4 gates (adopted 2026-08-24, Quentin; recorded ae3b8f1, trailer corrected in the follow-up)

From the 0024/0025 A1 amendment analysis (rounds 13–23: fifteen
findings, nine of them one proxy-class descent on a single checker,
zero design): checks are product too, and they ship under the same
discipline as the code they check.

- **P1 — every checker declares and binds its mutation matrix.**
  (PROCESS-M24-1 narrowed this claim to what the gate establishes: P1
  enforces the POINTER CONVENTION — a declared matrix test that exists
  and references the artifact in its body. The KILL evidence is the
  matrix tests themselves, which CI runs; P1 cannot prove a matrix
  kills, only that one is declared and bound.) Every evidence artifact
  (`specs/check_*.py`, `specs/verify_*.py`, `validate_*.py` under
  `specs/`) declares a `# Mutation-Matrix:` pointer at a named pytest
  test; the gate (`test_every_evidence_artifact_declares_a_mutation_
  matrix`) requires the test to exist and to reference the artifact
  INSIDE its own body. Pre-rule artifacts are enumerated grandfathers.
- **P4 — closure evidence invokes a named test or script.**
  (PROCESS-M24-1: P4 checks the INVOCATION SHAPE — it cannot prove the
  invoked test is sound; that is the suite's job.) A closure-ledger row past the
  frozen per-line cutoffs must invoke `$PY -m pytest tests/<f>::<t>` or
  `$PY specs/<script>.py` — never an inline lexical command (a grep for
  a diagnostic string is satisfied by a no-op containing the string).
  Gate: `test_new_closure_evidence_is_behavioral`.
- Both gates carry their prohibited proxies as PLANTED SELF-TESTS
  (PROCESS-R23-1: the first versions accepted an unrelated-matrix
  pointer and `$PY -c "pass"`).
- Corollary (checklist item 9): a check over a rich format uses a real
  parser, constrains the artifact to a trivial grammar, or checks a
  GENERATED carrier — data to data, never re-derived prose semantics.

**Re-derive, do not recall — and hardest when the number favours you**
(adopted 2026-08-24 on three instances in one week, dev+research):

1. research's summary prose carried a drifted census value; the `0026`
   draft CITED it without re-derivation (caught by research
   re-deriving from the cache at internal round 1) — drifted AGAINST us;
2. the A1 amendment claimed "every carrier" swept while seven passages
   still carried the old outcome (caught by the external reviewer) —
   a completeness claim by the author of the sweep;
3. the A1 paired run's summary said the relay floor reached "16/16
   non-assertable" while its own records and its own results-file row
   said 14/16 (caught by dev recomputing from the shipped records
   instead of reading the summary) — drifted IN OUR FAVOUR.

**The rule:** any quantitative or completeness claim that will be
carried into a spec, a package, a changelog, or an outward-facing note
is RE-DERIVED from the artifact by whoever carries it — never quoted
from a summary, including one's own. The favourable direction gets the
same treatment as the unfavourable one, because nobody double-checks a
number that flatters them: (3) reached a CHANGELOG draft and would have
reached release notes. The artifacts in all three cases were correct
throughout; only the prose about them drifted.
