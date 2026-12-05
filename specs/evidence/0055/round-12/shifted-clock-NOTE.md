# The shifted-clock lane at round 12's pin

The lane runs the whole suite with the wall clock shifted forward 30 days, so a date-dependent fixture fails here before
it fails anywhere else. Round 10's package describes the lane, its two controls and its first runs; round 11's, the
process record and the token-matched cause. These are the pin's files:

- `shifted-clock.yml`: the workflow, unchanged since round 10's pin.
- `shifted_clock.py`: the lane's controller. Round 12 carries round 11's verdict's standing request, "phase XML hashes
  with their swap control", due "when the controller next changes" (round 12's fix changed it); the owner ruled "Carry it".
  - each phase's record holds `junit_sha256`, the sha256 of the JUnit bytes its judgment read (null when the phase
    wrote none). The file is read once: those bytes are hashed and parsed;
  - `verify_run` (CLI: `--verify <run dir>`) re-reads a run directory against its `verdict.json` and refuses: a verdict
    with no phase records; a phase set other than exactly the ints 1 and 2; a record whose values are not a process's
    (the same rules `process_problems` applies); a phase file no record names; a missing file; and a file whose sha256
    is not its record's;
  - `main` verifies its own run directory after writing the verdict and, on any problem, rewrites the verdict as not
    green with the problems in `file_problems`.
  Round 11's R11-01 class also reached the lane: `read_junit` returns every repeated node id and the verdict refuses any
  repeat.
- `test_shifted_clock_lane.py`: the lane's own tests, in the product suite. The swap controls run REAL pytest children,
  then damage the run directory or its verdict in fourteen ways, each refused for its own reason by the function and the
  CLI.

## The run: workflow_dispatch 47496311497 at the pin (`run-47496311497/`, the run's `shifted-clock` artifact, byte for byte)

- **The controls:** both passed (the shift applied; the planted window fixture passes at +0 and fails at +30d).
- **The deadline gate under the shift:** one problem, the obligation `ea2e1ab` past its date. That gives 2 expected
  failures, and no other problem.
- **Collection at the shift:** phase 1 collected 11286 and phase 2 collected 286, each with 0 errors and exit 0.
- **The phases:** phase 1 exited 1 with 11286 cases and 2 failed, both expected, each naming `ea2e1ab`; its JUnit is
  sha256 `23981e7d7308ddc6015725fd41244c4983ff29ebf70080a4cda938e52135c2f3`. Phase 2 exited 0 with 286 cases and 0
  failed; its JUnit is sha256 `79a9accb2597c70fcef7b356fb14cf9fc96af733fff5fceaff41a07a4f3917c6`. No phase repeats a
  test case.
- **The verdict:** green, 0 unexpected, `file_problems: []`.
- **Phase 1's window:** its JUnit timestamp is 2027-01-04T07:54:23 on the shifted clock (the control's `today` is
  2027-01-04), and pytest's own line reads `4057.08s (1:07:37)`, so phase 1 ends near 09:02 shifted and does not
  cross midnight.

`python3 shifted_clock.py --verify run-47496311497` prints `SHIFTED-CLOCK VERIFY: OK: ` and the run directory (the stage runs it on these bytes).

`RUNS.sha256` binds the run's 6 files by sha256, so the package's copy is checked against GitHub's artifact as well as
against the verdict's own record.

## Runs this package does not ship, and why `--verify` refuses them

- Round 11's two runs (47305273180 GREEN at round 11's pin, 47226298250 RED at its first pin) are in round 11's
  package. Their records predate `junit_sha256` and `duplicates`, so this pin's `--verify` refuses them ("are not a
  process's values"); they stay judged by their own pin's controller.
- Round 12's first pin `d42eed36` (left when the phase hashes were carried) has a GREEN run, 47451345399, dispatched
  after UTC midnight. A first dispatch at that pin, 47444288799, was cancelled before its phase 1 because it would have
  straddled UTC midnight (round 11's 0053 oracle defect, still queued). `d42eed36`'s controller writes no
  `junit_sha256`, so its run is refused by this pin's `--verify` for the same reason.
