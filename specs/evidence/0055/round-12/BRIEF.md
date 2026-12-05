# specs/0055, round 12: build-review brief (implementation correction)

*2026-12-05 (research). Every value from dev's stage at the pin is filled in, as round 11's were.*

**Round 11 returned the build for implementation correction** (`prior-rounds/`, the round-11 verdict verbatim). It
had two findings, both in the CI I9 evidence checker:
- R11-01 (MEDIUM): `lane_problems` kept each I9 testcase's outcome in a dictionary keyed by name, so a later passing
  duplicate erased an earlier failure. The checker read such a lane as OK.
- R11-02 (LOW): the manifest's exit was compared with `!= 0`, so JSON `false` and `0.0` read as a successful process.

No product-output defect was asserted, no owner decision was needed, and the accepted design was not reopened.

**The ask for this round:**
- **R11-01:** does a repeated testcase identity now refuse in every reader of the rule? There are three: the CI I9
  checker, the shifted-clock lane's JUnit reader and the stored reviewer gate. Does a nonpassing occurrence refuse in
  either order?
- **R11-02:** is the exit the integer 0, and is every other value of the record typed as the pin writes it?
- **Round 11's standing requests:**
  - the phase XML hashes with their swap control, "when the controller next changes" (it changed, so they are
    carried);
  - the round-10 reproduction command naming its own fixture;
  - the `definitions/` fallback described as authenticated by its digest, not by its filename.
- **Round 11's promises:** are they kept, or carried with a reason?
- Do rounds 4 to 11's closures hold?

**Under review:** the implementation at veracium `8ac7f144` (`PIN.txt`; `source/pinned-source.tar.gz` is the whole tree
at the pin). The spec is at v0.5.17 (`0055-credential-shaped-text-never-stored-SPEC-v0.5.17.md`,
`Spec-Status: accepted`, sha256 `477be6ce…`). It was adopted at `7013fc56` and is research `f6d0de5a`'s file byte for
byte.
- **The prior pin is `ab52a014`** (spec v0.5.16). `collected/spec-diff-v0.5.16-to-v0.5.17.diff` shows the change: one
  line, the Version cell, text only.
  - The cell records round 11's verdict: an I9 testcase identified by its class and name, a repeat refused, a
    nonpassing occurrence refusing in either order, the same rule in the lane's JUnit reader and the stored gate; the
    exit the integer 0, with the record's constants, each row's sizes and limit and each case name typed.
  - Both are closed in evidence tooling and its tests, with no spec text. I9's limits are unchanged. v0.5.16's body
    is kept under **Prior**. The design is not reopened.
- **`src/` does not change in this round.** `git diff ab52a014 8ac7f144 -- src` is empty across the 11 commits between
  the two pins. Every change is to tests, evidence, CI tooling, the spec's text and its status.
- **The commits:** 97 carry 0055's `Spec:` trailer: round 11's 92, plus `8430c8b3`, `7013fc56`, `632ade0b`,
  `1d3636c4` and `efac5289`. They fall in a span of 152 commits since round 3's design pin, `2040a789`
  (`companion_commits.py`: `span 152: implementation 97; companion (a) 18, (b) 12; other 25`, dev's).
- **Two earlier round-12 pins were pushed and superseded, disclosed in the README with all their runs:**
  - `09cd3221` held R11-01's first fix. Research's stage 2 found the stored gate still let a later nonpassing record
    stand for an earlier one (below).
  - `d42eed36` closed that. But round 11's verdict asks for the phase hashes when the controller changes, and
    `8430c8b3` had changed it. On the owner's ruling the round carried them (`efac5289`), and the pin moved again.

  Neither is the pin.

**Already decided, not under review:**
- everything rounds 1–11 accepted, and the owner's rulings they carried;
- round 6's host-return property;
- the bounded exclusion for embedding vectors;
- the declared digest exceptions;
- the residual for an already-redacted journal, and its `forget_user` remedy;
- §10 Q2, Q4, Q5 and Q7, which stay deferred;
- I9's limits (the owner's ruling of 2026-11-30, option A);
- round 11 carrying I12's change (the owner's ruling of 2026-12-04, coordination `b8f742e`);
- round 12 carrying the lane's per-phase JUnit hashes with their swapped-file control, on the owner's ruling of
  2026-12-05, "Carry it (Recommended)" (coordination `993d672`).

## Round 11's findings, and where each is closed

Each correction has committed fixture mutants in the implementation table. Each mutant goes RED by assertion in its
named cells.
- **The table** (`specs/evidence/0055/implementation/mutation-table.json`, taken at `efac5289`, whose code is the
  pin's): **191 rows, 132 product and 59 fixture.** All are KILLED and good, and **26 of 26 controls are good**
  (1,214 s).
- **Round 11's 171 rows are kept in order.** The 20 new rows: R11-01 1, R11-02 1, the class 8 (`R11-class-*`), the
  stage-2 gate row 1 (`R11s2-*`), the phase hashes 3 (`R12-lane-*`) and their stage-1 rows 6 (`R12s1-*`).
- **Two older rows were re-anchored** on lines the fixes moved, with the same replacement:
  `R10-01-ci-sizes-unchecked` (onto `_same`), and `R10s2-lane-exit-bool-accepted` and `R10s2-lane-counts-unchecked`
  (onto `record_problem`).
- Rows are named by id below, not by position.

| finding | the fix | the domain the check enumerates | checks | mutants |
|---|---|---|---|---|
| R11-01 a later passing duplicate hid a failure | **Every occurrence counts, in all three readers.** The I9 checker (`i9_from_ci.py`) identifies a testcase by `(classname, name)`. A repeated identity is refused (`test-duplicate`), and a nonpassing occurrence is reported in either order (`test-not-passed`). **The lane's `read_junit`** had the same shape: a node's second failure text replaced its first. It now returns every repeated node, each phase record carries `duplicates` (a typed list of node ids), and `judge` refuses any repeat. **The stored gate** (`tests/test_0055_reviewer_obligations.py`) refuses every `(node, phase)` its recorder saw more than once, whatever the outcomes (`repeated_phases`, `1d3636c4`). Its `outcomes()` also no longer lets a later pass erase a failed call. **Reruns are not supported:** a repeat is refused, not ranked | both orders for failure, error and skip; passing twice; the identity's classname; the lane's five repeat shapes; the gate's five call orders; `repeated_phases`' six cases and its one-record-per-phase negative. **Four forged reruns made real:** a `conftest.py` runs each item's protocol twice, as a rerun plugin would, giving a crash then the expected assertion, the reverse, failed then skipped, and skipped then failed. Each is refused, "phase was recorded 2 times" | `tests/test_0055_r11_closure.py` (72 cases); the stored gate's forged-rerun cases; your round-11 file in the stored gate | `R11-01-ci-last-occurrence-wins`; `R11-class-lane-repeats-folded`, `-lane-last-failure-text`, `-lane-repeats-not-judged`, `-gate-outcomes-pass-erases-failure`; `R11s2-gate-repeated-phase-accepted` |
| R11-02 the exit compared loosely | **The exit must be the integer 0, not a bool,** else `job-exit`, the reason your file accepts. **The class:** every value is the pin's as the pin writes it, by `_same` (equal and of one type, recursively). That covers the record's constants (`ratio_limit` 6.0, `ceiling_s` 2.0, `label_ratio_limit` 10.0), each row's sizes (non-bool ints) and each row's limit (a float). A row's case must be a string, else `record-invalid`; a list had crashed the checker with a `TypeError`. A record or manifest that is not a strict-JSON object is `record-invalid` rather than an exception | the exit as `false`, `true`, `0.0`, `"0"`, `null`, missing, 1, −1, 2, a list and an object; ten typed values, each damaged in the direction the pin does not write (an int where it writes a float, a float where it writes an int); five non-string cases; six non-object records; three non-strict manifests | `tests/test_0055_r11_closure.py`; your round-11 file's `[exit_false]` and `[exit_float]` | `R11-02-ci-exit-compared-loosely`; `R11-class-ci-sizes-loose`, `-ci-row-limit-loose`, `-ci-constants-loose`, `-ci-case-type-unchecked` |
| your standing request: the phase XML hashes | **Each phase's record carries `junit_sha256`,** the sha256 of the JUnit bytes as read, or null when the phase wrote none. `run_suite` reads each file once and parses the same bytes it hashed. **`verify_run(out)`**, with its CLI `--verify DIR`, re-reads `verdict.json` strictly (no duplicate keys) and refuses: no phase records; a phase set other than exactly the ints 1 then 2 (by type, since `[True, 2] == [1, 2]`); a mistyped record; a `p*.xml` that no record names; and a file that is missing or does not hash to its record. **`main` verifies its own verdict.** On any problem it rewrites the verdict as green false with the problems, and the exit reads the verdict. `process_problems` and `verify_run` share one set of typing rules (`phase_set_problem`, `record_problem`) | from real pytest runs: a clean run binds and verifies, by the function and the CLI; 14 swap cells, each refused for its own reason by both (p1 edited, p2 removed, the phases' files swapped, the other phase's digest, an uppercase digest, an unread file, no phases, a duplicate key, phase 2's record dropped, phase 1 twice, an unnamed `p3.xml`, and the phase id as `"1"`, `true` and `1.0`); 10 digest-typing cells; 4 phase-id cells; a spy proving `run_suite` parses exactly the bytes it hashed; `main` rewriting a green run whose files do not match | `tests/test_shifted_clock_lane.py` (103 cases) | `R12-lane-digest-not-recorded`, `-digest-untyped`, `-verify-hash-unchecked`; `R12s1-main-verdict-stays-green`, `-phase-set-untyped`, `-verify-phase-set-unchecked`, `-verify-records-untyped`, `-verify-unnamed-file-accepted`, `-run-suite-reads-twice` |

- **One phase-hash row was dropped as equivalent.** `R12-lane-main-ignores-verify` survived: once the verdict carries
  `verify_run`'s result, `main`'s separate `and not bound` is redundant. The redundant clause and the row were both
  removed.
- **The lane's `--verify` on real runs** (the pin's own CLI, research's):
  - this pin's lane run `47496311497`, downloaded from GitHub: **`SHIFTED-CLOCK VERIFY: OK: <run dir>`**. `p1.xml` is
    `23981e7d…` and `p2.xml` `79a9accb…`, each its record's `junit_sha256`;
  - round 11's two shipped runs, `47226298250` and `47305273180`: **REFUSED**, because they predate both new fields
    (each phase's `duplicates` and `junit_sha256` read as "not a process's values");
  - `d42eed36`'s run `47451345399` would be refused for `junit_sha256` alone: `d42eed36`'s controller writes no such
    field. That is read from the source, not run.

  Runs made before this pin stay judged by their own pins' controllers, as their packages ship them.

**Your round-11 file in the stored gate** (`specs/evidence/0055/reviewer-obligations/round11/`, byte for byte from your
results archive; sha16 `ca2757235a13a470`).
- **It is stored with a package of its own:** the tree's checker beside the round-11 package's `floor-2` lane, as it
  reads that lane.
- **It reads 10 passed at the pin.** At `ab52a014`, against the dispatched round-11 package, it read 3 failed and 7
  passed: exactly `[failed_then_passed]`, `[exit_false]` and `[exit_float]` (dev's and research's runs).
- `0026`'s evidence-boundary gate pins its two plain `json.load` calls (it parses the I9 record and the manifest of
  the lane it damages), as round 10's file was pinned (`632ade0b`). The checker under test reads both strictly.

**Research's verification of the fixes** (each folder in `evidence/`; each run on a `git archive` export with a
`[dev,mcp,anthropic]` venv on CPython 3.14.7, pinned to two CPUs; independent of dev's tests):
- **`r11-stage1/`** (at `ab52a014`): your file reproduced, 3 failed and 7 passed. The class swept: the same
  last-write shape in the lane's reader and the gate's `outcomes()`; sizes, limits and constants untyped; a list case
  crashing the checker.
  - **A correction, disclosed in place:** that note's R11-02 row "one row's `ratio_limit` as a float | exit 0, no
    problems" was measured on no damage. The record already writes floats, so `float(6.0)` changed nothing. The damage that mattered is an
    int where the pin writes a float, found at stage 2. The note is annotated, not changed.
- **`r11-stage2/`** (at `09cd3221`): R11-02 closed, each damage, made in the right direction, refused. R11-01
  closed in the checker and the lane. **One BLOCKING item:** the gate's `outcomes()` still let a later nonpassing
  record stand for an earlier one (a `TypeError` call then an `AssertionError` call read as the assertion; failed
  and skipped read as skipped in either order).
- **`r12-delta-stage2/`** (at `d42eed36`): R11-01 closed whole. Your file 10 passed; the stored gate 27; closures
  r7–r11 261. `R11s2-gate-repeated-phase-accepted` applied by hand: its three kill nodes fail, its good node passes.
  0044's campaign binds to the export by its pin digest. One NEXT-ROUND note, on pytest's subtests (below).
- **`r12-phase-hash-stage1/`** (dev's working tree, then `efac5289`): **two BLOCKING items in the first draft,** both
  closed at `efac5289`: `verify_run` did not bind the verdict's phase set (a dropped or doubled record, or a phase id
  of `"1"`, `true` or `1.0`, verified with any `p2.xml`), and the digest and the judgment read the file twice. At
  `efac5289` the probe's seven forms are each refused for their own reason, and `R12s1-verify-phase-set-unchecked`
  and `R12s1-run-suite-reads-twice`, applied by hand, are each killed with their good node passing. That read was a
  message, so this folder holds its probe and outputs without a note.
- **`r12-pin-stage2/`** (at the pin): the delta's code is `efac5289`'s (`.github/shifted_clock.py` `11557f1c…` at
  both). The table's 42 file digests equal the pin's bytes. The `--verify` results above.

**Re-run at the pin, `8ac7f144`.** Research ran these on a `git archive` export of the pin, in a `[dev,mcp,anthropic]`
venv (CPython 3.14.7, SQLite 3.53.1, pytest 9.2.0), pinned to two CPUs (`evidence/r12-pin-stage2/`):
- **the stored gate:** 27 passed at `COLUMNS` 40 and 240, and inside the focused run at 80. Your round-10 and
  round-11 files run inside it;
- **the closure files (rounds 7–11):** 261 passed;
- **the lane's tests:** 103 passed;
- **every `--check` is current or exit 0:** `branch_witnesses.py` (693 rows, 81 with a discriminating mutant),
  `i9_label_evidence.py`, the A5 census and the carrier table (each current), `implementation_mutants.py` (exit 0),
  and 0044's `obligation_map.py` (exit 0);
- **the 0055 modules, focused:** 1,518 passed in 440 s.

## Round 11's promises, and its standing requests

Round 11's brief listed these under "Disclosed, next round", each with a queue row. Its verdict added standing
requests.

1. **The phase XML hashes: carried and closed** (above), on the owner's ruling (coordination `993d672`). The verdict
   asked for them "when the controller next changes". `8430c8b3` changed it.
2. **The round-10 reproduction names its fixture.** The README's Reproduce block now gives each reviewer file its own
   package:
   - round 10's file reads the tree's checker beside round 10's `floor-3` lane and `84cfebb2`'s recogniser as its
     definition;
   - round 11's file reads this pin's checker beside round 11's `floor-2` lane.

   The cells table below names each.
3. **A `definitions/` file is authenticated by its digest, not its name.** The checker prints the definition's
   digest. A git-less `definitions/` file is only as good as the external check of that digest against the pin. The
   README now says so beside round 8's red lane: the checker's first line prints the definition's sha256
   (`cccb1403…`), and that equals `git show 9db3ac4a:tests/test_0055_recogniser.py`'s, which the stage checks byte for
   byte. A filename naming a pin authenticates nothing.
4. **The compact generated receipt: not this round** (Dev queue, coordination `3fbf46a`, item 2). Your verdict calls
   it the most useful additional artifact, and asks that it cover the isolated-command sweep. It is queued, not
   triggered by a change in this round.
5. **The run-alone sweep: repeated at the pin, as your answer 2 asks when tests change.** This round changed test
   files and the stored gate, so the triggers fired. In a fresh clone at `8ac7f144`, each item in its own pytest
   process (dev's):
   - the index's 132 distinct published commands, each as written: **132 of 132 exit 0**;
   - every node of `tests/test_0055_*.py` and `tests/test_shifted_clock_lane.py` as collected at the pin: **1,621 of
     1,621 exit 0**. One skips, the `[round7]` reviewer-file case, which needs the `anthropic` extra.

   It ships as `build/run-alone/` (`commands.txt`, `nodes.txt`, `results.tsv`: kind, item, exit, pytest's last line).
   The stage re-derives both item lists at the pin and refuses a missing row, a non-zero exit or a reordered list.
   It is evidence, not yet a named CI or release check: that stays queued (the same row, item 4).
6. **The retrospective deadline gate:** not yet. 0002's `## Retrospective` is due to dev on 2026-12-10; its deferral
   (`ea2e1ab`) is dated 2026-12-15. Until then the lane's two expected failures stand, each naming `ea2e1ab` (both in
   run `47496311497`).
7. **0053's UTC-midnight straddle:** still queued (Dev queue, coordination `21b7bb0`). It is not 0055's. This round's
   lane was dispatched away from midnight, and one dispatch near midnight was cancelled (disclosed).
8. **The real host's longer session:** a standing experiment (Research queue, coordination `8a827ce`). Per your answer
   4, it is a condition of broader §4g liveness claims, not of unrelated §4g corrections. No §4g text changes here.

## Also in this round, outside the verdict

- **0023's adversarial fixture raced other workers** (`4f437559`). `test_the_inventory_gate_bites` wrote a rogue file
  into the live `src/veracium` and unlinked it. Under xdist, 0048's gate on another worker listed `src/` while the
  file existed and read it after it was gone. It went red once, in the gating suite at `9e5a9722`. The defect dates
  from 2026-08-21. The test now plants the file in a `tmp_path` copy, and asserts that the copy's sweep equals the
  live tree's, that the plant is caught, and that the live tree has no planted file afterwards. Research did not
  reproduce the race itself.
- **The stored round-11 file joined 0026's allowlist** (`632ade0b`), after the gating suite at `28fe5849` was red on
  that one gate.
- **Disclosed reds, each with its cause and its green re-run:**
  - the gating suite at `28fe5849` (0026's allowlist, above);
  - the gating suite at `09cd3221` (seed 489229839): 1 failed, 11,078 passed. `test_i9_the_recogniser_is_linear_on_the_named_inputs`
    read `composition_two_pass` over its 6× ratio while about 13 of 16 cores were busy. Alone on an idle CPU it reads
    4.23 against 6.0, and `src/` is unchanged since round 8's fix. Re-run on a quiet box: GREEN, 11,079 + 286, seed
    646726128;
  - the gating suite at `9e5a9722` (0023's race, above);
  - the git-less extract tier at `d42eed36`: `0028-R1-3` timed out at its 1,335 s limit under load. Run alone in the
    same extract it passed in 370.81 s;
  - the lane's dispatch `47444288799` at `d42eed36`, created 23:08:44 UTC on 2026-12-04, near UTC midnight (where
    0053's fixture straddles). It was cancelled at 23:08:56 UTC, in `setup-python`, before phase 1, and re-dispatched
    clear of midnight as `47451345399` at 00:02:01 UTC (GREEN).
- **A log with two host paths masked:** `reviewer11-at-ab52a014.log` (original sha `883a736b…`).
- **Generated artifacts re-derived** at each re-pin. At `8ac7f144`: the 0055 table (above); the 0044 campaign, 546 of
  546 killed, 119 groups, controls green, `obligation_map --check` exit 0; the branch-witness index, 693 rows, 81
  with a discriminating mutant.

## The questions (most valuable first)

0. **The lane's verdict now names its bytes.** Each phase's `junit_sha256` is written by the run that read the file,
   and `--verify` re-reads a copied run against it. A verdict that fails its own verification is rewritten as green
   false. Runs from earlier pins are refused by this controller rather than translated, and stay judged by their own.
   Is this the per-phase receipt you asked for? Should `RUNS.sha256` stay beside it, as it does this round?
1. **Repeats are refused, not ranked, in all three readers.** One consequence: pytest 9's built-in subtests report
   each subtest's call under the case's node id, so the stored gate refuses a reviewer file that uses them, even when
   every subtest passes. It fails closed, and no stored file uses them, but the refusal reads as a rerun (research's
   delta stage 2, `p_r12_gate.py`). Should the gate key records by the subtest's identity, or name subtests as a known
   refusal?
2. **`_same`: equal and of one type.** The checker now refuses 6 where the pin writes 6.0, and 6.0 where it writes 6.
   Is exact type the right width for a record the pin itself writes? Or should a numeric field accept any finite real
   number, with only bools and strings refused?

## Disclosed, next round (not conditions of this round, each with a queue row)

- **The retrospective deadline gate** (item 6 above): 0002's `## Retrospective`, due to dev 2026-12-10 (Research
  queue).
- **0053's UTC-midnight straddle** (Dev queue, coordination `21b7bb0`).
- **The real host's longer session** (Research queue, coordination `8a827ce`).
- **The compact generated receipt**, covering the isolated-command sweep (Dev queue, coordination `3fbf46a`, item 2).
- **The run-alone sweep as a named CI or release check** (the same row, item 4).
- **pytest's subtests under the stored gate** (the same row, item 5; question 1).
- **Carried, unchanged:**
  - the read-back's quadratic cost;
  - the tuple walk in R5-03's projection, unpinned;
  - N2, package-only;
  - the 0022, 0027 and 0041 host-only reports under locators (amendments of those specs).

## The verdict asked for

One of:
- **ACCEPT:** the build implements the accepted design;
- **ACCEPT WITH AMENDMENTS:** each amendment numbered, with the invariant or section it reaches;
- **RETURN:** each finding numbered, with a severity and the invariant or section it reaches.

Release follows on the owner's word, not on the verdict alone.

## Running the evidence

The runner tiers (**extraction-only**, **tracked tree**, **history**), the setup and the one-process rule for the whole
suite are round 6's, unchanged. **The `mcp` extra is required**, as in round 9. **`pytest-xdist` comes from `[dev]`.**

The status column:
- **supplied** is an artifact we produced;
- **re-run** is a command you run and compare;
- **equivalent** is a survivor classed by an argument or probe, named with its evidence.

| runner | status | needs | from | command | prints when it holds |
|---|---|---|---|---|---|
| the 0055 modules, focused | re-run | extraction-only | `pin/` | `.venv/bin/python -m pytest -q -p no:cacheprovider --basetemp=<a dir with 2 GB free> tests/test_0055_*.py` | 1,518 passed in 440 s, exit 0 (research, on two CPUs, with the `anthropic` extra; dev's count at the pin is the same). Without that extra, the `[round7]` reviewer-file case skips, "could not import 'anthropic'" |
| your round-11 cells (`build/reviewer-cells/test_round11_obligations.py`) | re-run | extraction-only | `build/reviewer-cells/` | `REVIEW_PIN=<the extracted pin> REVIEW_PACKAGE=<the extracted round-11 package, for its floor-2 lane> PYTHONPATH=<the extracted pin>/src python -m pytest -q -p no:randomly test_round11_obligations.py` | 10 passed; 3 failed and 7 passed at `ab52a014` (`[failed_then_passed]`, `[exit_false]`, `[exit_float]`) |
| your round-10 cells | re-run | extraction-only, `pytest-xdist` | `build/reviewer-cells/` | as above, with `REVIEW_PACKAGE` the round-10 package (its `floor-3` lane) and `84cfebb2`'s recogniser as the definition, as the README's Reproduce block assembles them | 8 passed, 1 skipped (`[NOTSET]`, "got empty parameter set"), as at round 11's pin |
| your rounds 4–9 cells | re-run | extraction-only | `build/reviewer-cells/` | as above, with each file (rounds 7–9 in your round-7 environment) | round 4: 22 passed; round 5: 23 passed; round 6: 34 passed; round 7: 24 passed and 1 failed by design (`test_r7_03_classified_equivalent_prefix_mutant_cannot_display_input`); round 8: 4 passed and 2 failed by design (`test_control_installation_inside_boundary_withholds[cli]` and `[mcp_server]`); round 9: 8 passed. Each is the same as at round 11's pin (dev's run at the pin) |
| the stored reviewer gate | re-run | extraction-only, the `anthropic` extra | `pin/` | `COLUMNS=80 .venv/bin/python -m pytest -q -p no:randomly tests/test_0055_reviewer_obligations.py` (and again at 40 and 240) | 27 passed at each width, none skipped (research's run at the pin) |
| the closure files | re-run | extraction-only | `pin/` | `.venv/bin/python -m pytest -q tests/test_0055_r7_closure.py tests/test_0055_r8_closure.py tests/test_0055_r9_closure.py tests/test_0055_r10_closure.py tests/test_0055_r11_closure.py` | 261 passed (research's run at the pin) |
| the shifted-clock lane's logic | re-run | extraction-only, `pytest-xdist` | `pin/` | `.venv/bin/python -m pytest -q tests/test_shifted_clock_lane.py` | 103 passed, none skipped (research's run at the pin) |
| the lane's verdict against its files | re-run | extraction-only, standard library | `build/shifted-clock/` | `python3 -I -B <pin>/.github/shifted_clock.py --verify <run dir>` | `SHIFTED-CLOCK VERIFY: OK: <run dir>` on `run-47496311497`; REFUSED on round 11's runs, which predate the fields (research's) |
| the branch-witness index | re-run | extraction-only | `pin/` | `.venv/bin/python specs/evidence/0055/branch_witnesses.py --check` | `branch-witnesses: current; rows: 693; with a discriminating mutant: 81; without: 612 (each listed with its scope limit)`, exit 0 (research's run at the pin) |
| the implementation mutation table | re-run | tracked tree | `pin-git/` | `TMPDIR=<a dir with 2 GB free> .venv/bin/python specs/evidence/0055/implementation_mutants.py --write` | 191 (132 product, 59 fixture) killed and good, 26 of 26 controls good; 1,214 s (dev's, at `efac5289`, whose code is the pin's; the table's 42 file digests equal the pin's bytes) |
| I9's label evidence | supplied (the record) and re-run | extraction-only | `pin/` | `.venv/bin/python specs/evidence/0055/i9_label_evidence.py --check` | `i9-label-evidence: current`, exit 0 (research's run at the pin); the record is unchanged from round 10 (sha256 `57868d2de378694d`) |
| I9 from CI | supplied (CI's record) and re-run | extraction-only, standard library | `build/i9-named-runner/` | `python3 -I -B <pin>/specs/evidence/0055/i9_from_ci.py <the pin> <lane dir>` | exit 0, `0 problem(s); OK` on both named lanes of CI run 47496296454 at the pin, each with 18 of the pin's 18 cases: `floor-1` (AMD EPYC 9V45), largest ratio 4.25 under the 6× limit and 7.40 under 10×, 1 MiB wall 0.362 s; `py3.14-4` (AMD EPYC 9V45), 4.28 under 6× and 6.07 under 10×, 0.697 s. The I9 test ran in these two shards at this pin; round 11's were `floor-2` and `py3.14-5`. Round 8's red lane still reads red, its output changed only in the `job-exit` wording (R11-02) (dev's) |
| the shifted-clock lane | supplied (CI's artifact) | — | `build/shifted-clock/` | — | run 47496311497 at the pin, GREEN at +30d, the first run carrying the phase hashes. Collection 11,286 + 286, 0 errors, both exit 0. Phase 1: exit 1, 11,286 cases, 2 failed, both expected and naming `ea2e1ab`. Phase 2: exit 0, 286 cases, 0 failed. No duplicates in either. `file_problems` []. `RUNS.sha256` (sha16 `87d42ab366526516`) binds its 6 files. Round 11's runs stay in round 11's package |
| the stdio test under contention | supplied | extraction-only, the `mcp` extra | `build/stdio-stall/` | `nudge_load.sh <the extracted pin> <out dir>` | round 10's records, unchanged (`src/` and the driver are unchanged) |
| the real host | supplied | Claude Code and an API key (spends) | `build/stdio-stall/real-host/` | as round 10 | as round 10: the shipped re-run, 40 of 40 for each client, $0.0759 |
| the package-side mutations (N2) | re-run | tracked tree | `pin-git/` | as round 7 | re-run at this pin from a fresh git checkout: 6 product rows, all KILLED and good, 5 of 5 controls good, 34 s; its own `--check` holds. Round 11's N2 table also passes its own check at this pin, since none of its digested cells moved; the two tables differ only in their commit line and timings (dev's) |
| A5 type census; carrier-to-boundary table | re-run | extraction-only | `pin/` | as round 7, `--check` | both current (research's run at the pin) |
| the invariant matrix | re-run | extraction-only | `pin/` | as round 6 | `invariants: 20; with a test: 20; with RED by mutation: 18 (I9, I11 without); with RED by a recorded run: 1 (I9: the label cases stride 64, the flat cases stride 1024); evidence rows: 29 (I9's 19; I12's 2; I17's 8); rows with no invariant: 29` (dev's run at the pin). I9's 19 are R9-02's 4, R10-01's 9 and R11's 6 checker rows; I17's 8 are R8-02's 3, R9-01's 2, R10's gate row and R11's 2 gate rows; the 29 with no invariant are R10-02's 5 index rows, R10's 12 lane rows and the 12 new lane rows (R11's 3, R12's 9). "RED by mutation" stays comparable with rounds 6–11 |
| the three remaining equivalents | equivalent (with evidence) / re-run | extraction-only | `evidence/r7-stage1/` | as round 9 | at the pin, in the reviewer's round-7 environment: `flagged: 2 of 36 mutant cells; cells that could not run: 0`; `closed codes: 113; rebuilt errors carrying a url: 0 []; passing the pin's final check: 113 of 113`. Byte-identical to the runs at `ab52a014`, `84cfebb2` and `04f0a561` (dev's) |
| the whole suite | supplied (the capture) and re-run | extraction-only, except the skips below | `pin/` | as round 6, in one process | a fresh clone of the public repository at the pin: exit 0, `11408 passed, 164 skipped, 20 warnings in 11477.61s (3:11:17)`, 07:54–11:06 UTC on 2026-12-05, on CPython 3.14.7, SQLite 3.45.1, pytest 9.2.0, `[dev,mcp]` (CPUs 0–3; the box averaged 5.26 busy cores). The JUnit count, 11,572, equals one `--collect-only` of the clone (dev's) |

**Skips by need, measured at the pin** (three files in `collected/`, each read from its run's JUnit file, as round 11):
- `skips-by-reason-clone.txt`: the capture's 164 skipped of 11,572, by 14 reasons. 153 are the adapter extras
  (langchain 47 + 28, pydantic_ai 47 + 31). The other 11 are a live model (2), CI's minimum-dependency job, two
  gitignored archives, the sealed package's `COLLECTED.txt`, four named future or live items (W6, W16, W17, W18), and
  the one 0055 case that needs the `anthropic` extra. They are round 11's 164 node ids, by the same reasons (dev's).
- `skips-by-reason-extract.txt`: the whole suite in a git-less extract of the pin: 11,083 + 286 passed, 203 skipped,
  seed 884771305. The 203 node ids are the same as round 11's.
- `skips-by-reason-gitinit.txt`: those 203 re-run in a `git init` copy. 23 run and pass, 167 still skip, and 13 run
  and **fail** because they need history (the same 13). Round 11's figures were 25, 165 and 13.
  - The two that moved from passed to skipped are `tests/test_omitted_date_defaults_to_utc.py`'s `[Etc/GMT-14]`
    cases. They skip only when that zone's date equals UTC's, so whether they skip depends on the hour the tier runs
    (dev's; the node-id diff is exactly those two lines).

**Reference programs** (`evidence/`, research's reference model, unchanged since v0.5.7): Python 3.12+, run as in
round 5's brief.
