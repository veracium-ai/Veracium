"""The spec-reference gate is itself a postcondition check, so it needs one.

PROCESS.md §6 says an invariant with no executable check does not count. That
applies to the checker: a guard that silently passes everything looks identical
to a clean repository — which is exactly what an external reviewer demonstrated
by running the previous version. `Spec: banana`, a nonexistent spec file, a
rename out of a guarded path, a new trust module, and an unresolvable commit
range all passed with exit 0.

Every bypass they found has a named test below. Tests are written against the
FAILURE, not the feature, so a regression reads as "the banana case passes
again" rather than "test_17 broke".
"""

import os
import shlex
import subprocess
import sys
from pathlib import Path

import pytest

CHECK = Path(__file__).resolve().parents[1] / "specs" / "check_spec_reference.py"

OK, POLICY_FAIL, CANNOT_RUN = 0, 1, 2


class Repo:
    """A scratch git repo. Commits take a real trailer block, because Git's
    trailer parser — unlike a regex — cares where the lines are."""

    def __init__(self, path: Path):
        self.path = path
        path.mkdir(parents=True, exist_ok=True)
        self._run("git", "init", "-q")
        self._run("git", "config", "user.email", "t@example.com")
        self._run("git", "config", "user.name", "t")
        for f in ("src/veracium/graph.py", "src/veracium/gate.py", "README.md"):
            p = path / f
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("original\n")
        # a spec must now declare a machine-readable state; only `accepted`
        # authorises implementation
        self.write_spec("specs/0007-thing.md", "accepted")
        self._run("git", "add", "-A")
        self._run("git", "commit", "-qm", "seed")
        self.base = self._out("git", "rev-parse", "HEAD").strip()

    def write_spec(self, path, status, closure=True):
        p = self.path / path
        p.parent.mkdir(parents=True, exist_ok=True)
        tail = ("\n## Review closure\n\n| finding | evidence |\n|---|---|\n"
                "| item 1 | `pytest tests/test_thing.py` |\n" if closure else "")
        p.write_text(f"# Spec: thing\n\nSpec-Status: {status}\n\nbody\n{tail}")
        return p

    # A scratch repo must not inherit the developer's git configuration.
    # `commit.gpgsign = true` globally makes every `git commit` here wait on a
    # GPG agent that a sandbox or CI container does not have, and the wait has
    # no timeout -- the run hangs rather than fails. An external reviewer hit
    # exactly that on 0007 v3 and could not finish the suite. Templates, hooks
    # and aliases are the same class of problem. `GIT_CONFIG_GLOBAL` and
    # `GIT_CONFIG_SYSTEM` pointing at /dev/null make the fixture hermetic, and
    # every git call below inherits it.
    _ENV = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_SYSTEM": os.devnull, "GIT_TERMINAL_PROMPT": "0",
            "GIT_OPTIONAL_LOCKS": "0"}

    def _run(self, *a):
        return subprocess.run(a, cwd=self.path, check=True, capture_output=True,
                              text=True, env=self._ENV, timeout=60)

    def _out(self, *a):
        return subprocess.run(a, cwd=self.path, capture_output=True,
                              text=True, env=self._ENV, timeout=60).stdout

    def commit(self, subject, trailers=(), touch=(), delete=(), rename=None):
        for f in touch:
            p = self.path / f
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("changed\n")
        for f in delete:
            self._run("git", "rm", "-q", f)
        if rename:
            self._run("git", "mv", rename[0], rename[1])
        self._run("git", "add", "-A")
        args = ["git", "commit", "-q", "-m", subject]
        if trailers:
            args += ["-m", "\n".join(trailers)]
        self._run(*args)
        return self

    def check(self, rng=None, *extra):
        # the checker shells out to git inside this scratch repo, so it needs
        # the same hermetic environment the fixture's own git calls use
        r = subprocess.run([sys.executable, str(CHECK), rng or f"{self.base}..HEAD",
                            *extra], cwd=self.path, capture_output=True, text=True,
                           env=self._ENV, timeout=120)
        return r.returncode, r.stdout + r.stderr


@pytest.fixture
def repo(tmp_path):
    return Repo(tmp_path / "r")


# --- the bypasses the external reviewer demonstrated ------------------------

def test_arbitrary_trailer_value_is_rejected(repo):
    """`Spec: banana` passed the old regex."""
    code, out = repo.commit("change", ["Spec: banana"],
                            touch=["src/veracium/graph.py"]).check()
    assert code == POLICY_FAIL
    assert "must be a path under `specs/`" in out


def test_bare_none_is_rejected(repo):
    """`Spec: none` carried no category and any invented reason passed."""
    code, out = repo.commit("change", ["Spec: none"],
                            touch=["src/veracium/graph.py"]).check()
    assert code == POLICY_FAIL
    assert "no longer accepted" in out


def test_nonexistent_spec_file_is_rejected(repo):
    code, out = repo.commit("change", ["Spec: specs/does-not-exist.md"],
                            touch=["src/veracium/graph.py"]).check()
    assert code == POLICY_FAIL
    assert "does not exist in this commit's tree" in out


def test_pointing_at_the_template_is_rejected(repo):
    """Found while reproducing: the gate could be satisfied by referencing the
    blank template."""
    code, out = repo.commit("change", ["Spec: specs/TEMPLATE.md"],
                            touch=["src/veracium/graph.py"]).check()
    assert code == POLICY_FAIL
    assert "template/process itself" in out


def test_prose_line_is_not_a_trailer(repo):
    """The old regex matched any line starting with `Spec:` anywhere in the
    message, so a sentence in a discussion paragraph satisfied the gate."""
    r = repo.commit("Discussion of the process", touch=["src/veracium/graph.py"])
    r._run("git", "commit", "-q", "--amend", "-m",
           "Discussion\n\nSpec: not decided yet\n\nMore prose follows.\n")
    code, out = r.check()
    assert code == POLICY_FAIL
    assert "no `Spec:` or `Spec-Exception:` trailer" in out


def test_rename_out_of_a_guarded_path_is_caught(repo):
    """`git show --name-only` reports only a rename's destination, so moving
    graph.py to an unguarded name escaped the gate entirely."""
    code, out = repo.commit("move it", rename=("src/veracium/graph.py",
                                               "src/veracium/graph_new.py")).check()
    assert code == POLICY_FAIL
    assert "src/veracium/graph.py" in out


def test_deleting_a_guarded_file_is_caught(repo):
    code, _ = repo.commit("remove", delete=["src/veracium/gate.py"]).check()
    assert code == POLICY_FAIL


def test_unresolvable_range_fails_closed(repo):
    """The worst defect: a shallow clone or missing origin printed 'skipping'
    and exited 0 — a green build that checked nothing."""
    code, out = repo.check("origin/main..HEAD")
    assert code == CANNOT_RUN
    assert "nothing was checked" in out
    assert "Refusing to report success" in out


def test_missing_base_can_be_waived_explicitly_and_only_explicitly(repo):
    code, _ = repo.check("origin/main..HEAD", "--allow-missing-base")
    assert code == OK


def test_the_checker_cannot_silently_modify_itself(repo):
    """A commit could weaken the checker and have the weakened checker approve
    its own change."""
    code, out = repo.commit("tweak the gate",
                            touch=["specs/check_spec_reference.py"]).check()
    assert code == POLICY_FAIL
    assert "Process-Change" in out


@pytest.mark.parametrize("control", [
    "specs/check_spec_reference.py", "specs/PROCESS.md", "specs/TEMPLATE.md",
    ".github/workflows/test.yml",
])
def test_every_process_control_is_protected(repo, control):
    code, _ = repo.commit("touch a control", touch=[control]).check()
    assert code == POLICY_FAIL


def test_process_change_trailer_permits_it_and_says_it_needs_approval(repo):
    code, out = repo.commit("tweak the gate", ["Process-Change: widen GUARDED"],
                            touch=["specs/check_spec_reference.py"]).check()
    assert code == OK
    assert "requires independent approval" in out


# --- the accepting paths, which must still work ----------------------------

def test_a_real_spec_reference_passes(repo):
    code, out = repo.commit("implement it", ["Spec: specs/0007-thing.md"],
                            touch=["src/veracium/graph.py"]).check()
    assert code == OK
    assert "0007-thing.md" in out


def test_multiple_spec_refs_all_validate(repo):
    """A commit may legitimately implement two accepted specs. The old code
    silently used the first match."""
    code, out = repo.commit(
        "two specs", ["Spec: specs/0007-thing.md", "Spec: specs/nope.md"],
        touch=["src/veracium/graph.py"]).check()
    assert code == POLICY_FAIL, "the second, invalid reference must not be ignored"
    assert "nope.md" in out


def test_structured_exception_passes(repo):
    code, out = repo.commit(
        "fix a comment",
        ["Spec-Exception: docs-only",
         "Spec-Exception-Reason: corrected a stale comment about absorption"],
        touch=["src/veracium/graph.py"]).check()
    assert code == OK
    assert "EXCEPTION docs-only" in out


def test_unrecognised_exception_category_is_rejected(repo):
    code, out = repo.commit(
        "whatever", ["Spec-Exception: because-i-said-so",
                     "Spec-Exception-Reason: it seemed fine at the time"],
        touch=["src/veracium/graph.py"]).check()
    assert code == POLICY_FAIL
    assert "unrecognised" in out


def test_exception_without_a_reason_is_rejected(repo):
    code, out = repo.commit("skip it", ["Spec-Exception: docs-only"],
                            touch=["src/veracium/graph.py"]).check()
    assert code == POLICY_FAIL
    assert "Spec-Exception-Reason" in out


def test_trivial_reason_is_rejected(repo):
    code, _ = repo.commit("skip it", ["Spec-Exception: docs-only",
                                      "Spec-Exception-Reason: fix"],
                          touch=["src/veracium/graph.py"]).check()
    assert code == POLICY_FAIL


def test_security_hotfix_requires_a_retrospective_deadline(repo):
    """The carve-out is correct — holding the 0.4.1 advisory fix would have been
    wrong. The deadline is what keeps it a carve-out rather than a door."""
    code, out = repo.commit(
        "contain it",
        ["Spec-Exception: security-hotfix",
         "Spec-Exception-Reason: GHSA-r7j7-5jq9-3f5q cross-trust identity merges"],
        touch=["src/veracium/graph.py"]).check()
    assert code == POLICY_FAIL
    assert "Spec-Retrospective-Due" in out


def test_security_hotfix_with_a_deadline_passes(repo):
    code, _ = repo.commit(
        "contain it",
        ["Spec-Exception: security-hotfix",
         "Spec-Exception-Reason: GHSA-r7j7-5jq9-3f5q cross-trust identity merges",
         "Spec-Retrospective-Due: 2026-08-04"],
        touch=["src/veracium/graph.py"]).check()
    assert code == OK


def test_malformed_deadline_is_rejected(repo):
    code, _ = repo.commit(
        "contain it",
        ["Spec-Exception: security-hotfix",
         "Spec-Exception-Reason: GHSA-r7j7-5jq9-3f5q cross-trust identity merges",
         "Spec-Retrospective-Due: next week"],
        touch=["src/veracium/graph.py"]).check()
    assert code == POLICY_FAIL


def test_both_a_spec_and_an_exception_is_rejected(repo):
    code, out = repo.commit(
        "hedging", ["Spec: specs/0007-thing.md", "Spec-Exception: docs-only",
                    "Spec-Exception-Reason: covering both bases just in case"],
        touch=["src/veracium/graph.py"]).check()
    assert code == POLICY_FAIL
    assert "pick one" in out


def test_unguarded_files_do_not_trip_the_gate(repo):
    """A noisy gate gets bypassed, so the exclusions must stay real.

    This used `compile.py` until M8 showed the wiki caches a trust decision and
    serves it after revocation — so it is guarded now, and the test moved to
    files that genuinely decide nothing about trust."""
    code, _ = repo.commit("docs", touch=["README.md",
                                         "src/veracium/selfcheck.py"]).check()
    assert code == OK


def test_every_guarded_surface_actually_trips_the_gate(tmp_path):
    for i, f in enumerate(("src/veracium/schema.py", "src/veracium/__init__.py",
                           "src/veracium/store/sqlite.py",
                           "src/veracium/proactive.py",
                           "src/veracium/introspect.py",
                           "src/veracium/portability.py")):
        r = Repo(tmp_path / f"guard{i}")
        code, _ = r.commit("change trust behaviour", touch=[f]).check()
        assert code == POLICY_FAIL, f"{f} is not guarded"


def test_a_merge_commit_does_not_fail_on_its_own(repo):
    """A merge introduces no changes of its own; its branch commits are in the
    same range and are checked individually."""
    repo._run("git", "checkout", "-q", "-b", "side")
    repo.commit("side change", ["Spec: specs/0007-thing.md"],
                touch=["src/veracium/graph.py"])
    repo._run("git", "checkout", "-q", "-")
    repo.commit("main change", touch=["README.md"])
    repo._run("git", "merge", "-q", "--no-ff", "side", "-m", "merge side")
    code, _ = repo.check()
    assert code == OK


def test_multiple_commits_in_one_range_are_all_checked(repo):
    repo.commit("good", ["Spec: specs/0007-thing.md"],
                touch=["src/veracium/graph.py"])
    repo.commit("bad", touch=["src/veracium/gate.py"])
    code, out = repo.check()
    assert code == POLICY_FAIL
    assert "gate.py" in out



# --- status gating: `Spec:` must name a spec that authorises implementation ---

@pytest.mark.parametrize("status", ["draft", "in review", "deferred", "rejected",
                                    "accepted-with-amendments"])
def test_a_non_accepted_spec_does_not_authorise_implementation(repo, status):
    """The gate could not previously tell an accepted spec from a blank draft:
    `Spec:` proved a file existed and nothing more. 0.4.5 shipped citing a spec
    whose status line read "draft"."""
    repo.write_spec("specs/0008-pending.md", status)
    code, out = repo.commit("implement it", ["Spec: specs/0008-pending.md"],
                            touch=["src/veracium/graph.py"]).check()
    assert code == POLICY_FAIL
    assert "does not authorise implementation" in out


def test_accepted_with_amendments_is_explicitly_not_enough(repo):
    """PROCESS.md says so in prose; this makes it true."""
    repo.write_spec("specs/0009-amend.md", "accepted-with-amendments")
    code, out = repo.commit("implement", ["Spec: specs/0009-amend.md"],
                            touch=["src/veracium/graph.py"]).check()
    assert code == POLICY_FAIL
    assert "amendments must be resolved" in out


def test_an_accepted_spec_authorises_implementation(repo):
    code, _ = repo.commit("implement it", ["Spec: specs/0007-thing.md"],
                          touch=["src/veracium/graph.py"]).check()
    assert code == OK


def test_a_spec_with_no_status_line_fails_closed(repo):
    """A spec that declares nothing must not be treated as permissive."""
    p = repo.path / "specs/0010-nostatus.md"
    p.write_text("# Spec\n\nbody with no status\n")
    code, out = repo.commit("implement", ["Spec: specs/0010-nostatus.md"],
                            touch=["src/veracium/graph.py"]).check()
    assert code == POLICY_FAIL
    assert "no `Spec-Status:` line" in out


def test_an_unrecognised_status_is_rejected(repo):
    repo.write_spec("specs/0011-weird.md", "probably fine")
    code, out = repo.commit("implement", ["Spec: specs/0011-weird.md"],
                            touch=["src/veracium/graph.py"]).check()
    assert code == POLICY_FAIL
    assert "not one of" in out


def test_docs_and_tests_on_a_draft_spec_still_pass_via_exception(repo):
    """The gate must not block writing the spec itself, or its tests."""
    repo.write_spec("specs/0012-draft.md", "draft")
    code, _ = repo.commit(
        "add tests while the spec is drafted",
        ["Spec-Exception: test-only",
         "Spec-Exception-Reason: coverage for a spec still in draft"],
        touch=["src/veracium/graph.py"]).check()
    assert code == OK


# --- the 0002 audit manifest must stay in sync with the code ----------------

def test_every_store_mutation_site_carries_a_verdict():
    """External review item 5: the spec claimed 28 enumerated sites were listed
    alongside the findings and presented an 11-row operation summary instead.

    The manifest is now generated from the mutator interface and this check
    fails when the code and the verdicts disagree — so the coverage claim is an
    artifact rather than an assertion. Two earlier enumerations (from memory,
    then from a grep keyed on assignment) were both incomplete, which is why
    prose is not an acceptable form for this."""
    import subprocess, sys, pathlib
    root = pathlib.Path(__file__).resolve().parent.parent
    r = subprocess.run([sys.executable, str(root / "specs" / "audit_manifest.py"), "--check"],
                       capture_output=True, text=True, cwd=root)
    assert r.returncode == 0, (
        f"the audit manifest and the code disagree:\n{r.stdout}\n{r.stderr}\n"
        f"Regenerate with `python3 specs/audit_manifest.py --write` and give "
        f"every new site a verdict in specs/audit_dispositions.py.")


def test_every_numbered_spec_file_is_actually_a_spec():
    """`specs/NNNN-*.md` is the citable namespace: the leading number IS the
    identity. A generated artifact was once named `0002-audit-manifest.md` and
    sat next to `0002-maintenance-provenance-invariant.md`, reading as a second
    spec 0002. It could never have been cited — the gate fails closed without a
    `Spec-Status:` line — but "unciteable" is not the same as "unconfusing".
    Generated artifacts live in `specs/generated/`."""
    import pathlib, re, collections
    specs = pathlib.Path(__file__).resolve().parent.parent / "specs"
    numbered = sorted(p for p in specs.glob("[0-9][0-9][0-9][0-9]-*.md"))
    assert numbered, "no numbered specs found — has the layout changed?"

    missing = [p.name for p in numbered if not re.search(r"^Spec-Status:", p.read_text(), re.M)]
    assert not missing, (
        f"{missing} sit in the numbered spec namespace without a `Spec-Status:` "
        f"line. Either it is a spec and needs one, or it is not and belongs in "
        f"specs/generated/.")

    by_number = collections.defaultdict(list)
    for p in numbered:
        by_number[p.name[:4]].append(p.name)
    dupes = {n: v for n, v in by_number.items() if len(v) > 1}
    assert not dupes, f"spec numbers must be unique: {dupes}"



def test_an_accepted_spec_must_carry_a_review_closure(repo):
    """PROCESS.md §4a: dev sets `accepted` once external-review comments are
    satisfied. Dev's judgement of "satisfied" was wrong three times this week —
    v3 asserted stale rules were replaced when they were annotated, the manifest
    certified 17 sites clean while 11 cited tests that do not exist, and §6a
    called a hand-authored column mechanically derived. The closure record turns
    "I fixed it" into something openable."""
    repo.write_spec("specs/0013-nocls.md", "accepted", closure=False)
    code, out = repo.commit("implement", ["Spec: specs/0013-nocls.md"],
                            touch=["src/veracium/graph.py"]).check()
    assert code == POLICY_FAIL
    assert "Review closure" in out


def test_an_accepted_spec_with_a_closure_passes(repo):
    repo.write_spec("specs/0014-cls.md", "accepted")
    code, _ = repo.commit("implement", ["Spec: specs/0014-cls.md"],
                          touch=["src/veracium/graph.py"]).check()
    assert code == OK


def test_no_withdrawn_rule_is_stated_as_live_spec_text():
    """Four external reviews (WITHDRAWN wording) in a row found withdrawn rules still normative,
    each time after the document claimed they were removed. Every pass searched
    for my own annotations rather than for the rule, and a search for one's own
    corrections cannot find text one never annotated.

    History may quote a withdrawn phrase; the block must be marked WITHDRAWN or
    OBSOLETE, which is explicit and cannot be applied by accident."""
    import subprocess, sys, pathlib
    root = pathlib.Path(__file__).resolve().parent.parent
    r = subprocess.run([sys.executable, str(root / "specs" / "lint_withdrawn.py")],
                       capture_output=True, text=True, cwd=root)
    assert r.returncode == 0, r.stdout + r.stderr


def test_status_prose_is_generated_from_the_structured_records():
    """Five external reviews were deferred for a status claim contradicting
    another status claim in the same document — most recently a header saying
    "M1–M5, all closed" (WITHDRAWN wording) beside a ledger showing five unimplemented. Every fix
    was a better hand-check; the phrase lint passed straight through that one.

    Summaries are now derived from specs/findings.py."""
    import subprocess, sys, pathlib
    root = pathlib.Path(__file__).resolve().parent.parent
    r = subprocess.run([sys.executable, str(root / "specs" / "render_status.py"), "--check"],
                       capture_output=True, text=True, cwd=root)
    assert r.returncode == 0, r.stdout + r.stderr


def test_the_authority_tables_are_generated_from_the_ladder():
    """specs/0003 v1 stated the ladder as arithmetic and wrote its consequences
    out in prose, inverting two of four ASSISTANT cases — including
    `assistant -> third_party`, the unsafe direction. The document it was
    transcribed from had all four right."""
    import subprocess, sys, pathlib
    root = pathlib.Path(__file__).resolve().parent.parent
    r = subprocess.run([sys.executable, str(root / "specs" / "render_ladder.py"), "--check"],
                       capture_output=True, text=True, cwd=root)
    assert r.returncode == 0, r.stdout + r.stderr


def test_the_generated_authority_heading_is_authority_sorted():
    """Round-6 contract B: render_ladder generated the ladder heading in
    `EvidenceAuthor` DECLARATION order — `USER 3 > THIRD_PARTY 0 > SYSTEM 2`, a false
    inequality — while `--check` stayed green because the generator never sorted by
    authority. The heading must be strictly descending; the matrix rows below it were
    always right, so a green generator check was not enough."""
    import re, sys, pathlib, importlib
    root = pathlib.Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(root / "specs"))
    import render_ladder
    importlib.reload(render_ladder)
    heading = re.search(r"`((?:[A-Z_]+ \d+ > )+[A-Z_]+ \d+)`",
                        render_ladder._regions()["matrix"])
    assert heading, "no authority heading in the generated matrix region"
    nums = [int(n) for n in re.findall(r"\d+", heading.group(1))]
    assert nums == sorted(nums, reverse=True) and len(set(nums)) == len(nums), \
        f"authority heading is not strictly descending: {heading.group(1)}"


def test_the_withdrawn_lint_is_punctuation_insensitive():
    """Round-6 contract A: §4a stated the WITHDRAWN `one guard in one loop` as
    `One guard, in one loop`, and the lint's normaliser folded emphasis but not the
    comma, so the exact spec it protects sailed through green. Clause punctuation must
    fold to a space. (This block quotes the WITHDRAWN phrase as test data, so it is
    marked WITHDRAWN to exempt itself from the very lint it exercises.)"""
    import re, sys, pathlib, importlib
    root = pathlib.Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(root / "specs"))
    import lint_withdrawn
    importlib.reload(lint_withdrawn)
    normed = lint_withdrawn._normalise("One guard, in one loop")
    assert re.search(r"one guard in one loop", normed, re.I), \
        f"clause punctuation not folded: {normed!r}"
    # hyphens/periods are intra-token and must be LEFT intact, or `0.4.5` and
    # `same-author-class` would manufacture spurious matches (0002 regressed on this)
    assert lint_withdrawn._normalise("0.4.5") == "0.4.5"
    assert lint_withdrawn._normalise("same-author-class") == "same-author-class"


def test_the_withdrawn_lint_keeps_identifier_underscores_and_strips_emphasis_ones():
    """An ocr review of the v0.21.0 range (2026-09-11) found the normaliser stripping
    EVERY underscore, so a register pattern naming an identifier (`bare_array`,
    `valid_from`, `system_authored`) could never match: five entries were dead and
    three specs carried withdrawn wording the lint reported clean. Underscores are
    emphasis only at a word's edge; inside a token they are the identifier."""
    import sys, pathlib, importlib, re
    root = pathlib.Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(root / "specs"))
    import lint_withdrawn, withdrawn_phrases
    importlib.reload(lint_withdrawn)
    n = lint_withdrawn._normalise
    assert n("`extraction_unusable`") == "extraction_unusable"
    assert n("valid_from = min") == "valid_from = min"
    assert n("_same author_ and __twice__") == "same author and twice"
    assert n("**bold** `code` ~~struck~~") == "bold code struck"
    # every register pattern that spells an identifier with its underscore can now
    # meet that identifier: the literal it names survives normalisation unchanged
    for rid, pat, _why, _where in withdrawn_phrases.WITHDRAWN:
        for ident in re.findall(r"[A-Za-z]+_[A-Za-z_]+", pat):
            assert n(ident) == ident, (rid, ident)
    # the negative control: a normaliser that strips every underscore fails this file
    assert re.sub(r"[*`_~]", "", "`bare_array`") != "bare_array"


def test_watch_rows_are_not_counted_as_open_questions():
    """Round-6 contract D: 0003 Q2a is a `watch` — a recorded trigger for a future
    condition, which the spec calls 'not an open question' — yet the status generator
    counted it as the sole open Q. A `watch` row is not open."""
    import sys, pathlib, importlib
    root = pathlib.Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(root / "specs"))
    import render_index
    importlib.reload(render_index)
    body = ("## 10. Open questions\n\n"
            "| # | question | class | who | by when |\n"
            "|---|---|---|---|---|\n"
            "| **Q9** | a genuinely open question | design | dev | soon |\n"
            "| **Q2a** | a recorded trigger | `watch` | dev | on some condition |\n")
    open_q, blocking = render_index._questions(body)
    assert open_q == 1, f"a watch row was counted as open: open_q={open_q}"


def test_a_skip_word_inside_a_longer_word_does_not_close_a_question():
    """The skip words are WHOLE words: 0048's Q3 asks whether DECAY should "be removed", and as a substring "moved"
    closed it, so STATUS under-counted a deferred, open question. "unresolved" would likewise have read as
    "resolved". The honest rows beside them still skip."""
    import sys, pathlib, importlib
    root = pathlib.Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(root / "specs"))
    import render_index
    importlib.reload(render_index)
    body = ("## 10. Open questions\n\n"
            "| # | question | who | by when | class |\n"
            "|---|---|---|---|---|\n"
            "| **Q1** | should it stay, or be removed? | owner | — | deferred |\n"
            "| **Q2** | still unresolved; blocking | owner | soon | blocking |\n"
            "| **Q3** | **RESOLVED**: yes | owner | — | resolved |\n"
            "| **Q4** | moved to 0047 | — | — | moved |\n")
    assert render_index._questions(body) == (2, 1)


def test_closed_counts_only_as_the_disposition_cells_first_word():
    """"closed" closes a question row only where the row's LAST cell begins with it (0021 Q4's `**CLOSED …`, 0023
    Q3's `` **`closed` …``, 0037 Q5's bare `closed`). Prose that says "fail-closed", a last cell that says "not closed
    yet", and "closed-form" in that cell do not close a row; the tree's two open rows that say "fail-closed" (0022
    Q8, 0037 Q4) stay open."""
    import sys, pathlib, importlib
    root = pathlib.Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(root / "specs"))
    import render_index
    importlib.reload(render_index)
    head = "## 10. Open questions\n\n| # | question | state |\n|---|---|---|\n"
    cells = [
        ("| Q1 | a question | **CLOSED 2026-11-02: in force since 0.13.0** |", 0),
        ("| Q1 | a question | **`closed` 2026-11-02: in force** |", 0),
        ("| Q1 | a question | closed |", 0),
        ("| Q1 | is the gate fail-closed? | deferred |", 1),
        ("| Q1 | a question | not closed yet |", 1),
        ("| Q1 | a question | closed-form answer pending |", 1),
        ("| Q1 | a question | `deferred` — the closed vocabulary grows later |", 1),
        ("| Q1 | closed: a word in the question cell | deferred |", 1),
    ]
    wrong = [(ln, want, render_index._questions(head + ln + "\n")[0]) for ln, want in cells
             if render_index._questions(head + ln + "\n")[0] != want]
    assert not wrong, wrong
    for num, qid in (("0022", "Q8"), ("0037", "Q4")):
        (f,) = sorted((root / "specs").glob(f"{num}-*.md"))
        (row,) = [r for r in render_index.question_rows(f.read_text()) if r.qid == qid]
        assert render_index.row_state(row)[0], (num, qid, "an open row that says fail-closed was closed")


def test_outside_ledger_note_states_only_the_round_the_acceptance_names():
    """STATUS.md's 'Rounds recorded outside the ledger' note, attacked by form. Its first rule took the first
    "round N" anywhere in the Decision cell, so 0051 (accepted on the owner's word; external review owed) read
    "accepted at external round 2" from "R-II round 2 carries it to the external reviewer"; and 0032, whose header
    says "owner-accepted, no external round", read "… or a gap". Each cell: a header form and the note it must give."""
    import sys, pathlib, importlib
    root = pathlib.Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(root / "specs"))
    import render_index
    importlib.reload(render_index)

    def hdr(**cells):
        return "".join(f"| **{k}** | {v} |\n" for k, v in cells.items())

    D, E, A = "Decision + date", "External review", "Acceptance"
    ROUND9 = "accepted at external round 9"
    OWED = "records its external review as owed"
    NOEXT = "owner-accepted with no external round"
    GAP = "or a gap"
    cells = [
        ("0027-form", {D: "ACCEPTED — externally, round 9, 2026-08-31 (\"ACCEPT\")"}, ROUND9),
        ("lowercase-external", {D: "accepted externally at round 9"}, ROUND9),
        ("0051-form", {D: "v0.4 ACCEPTED 2026-10-22 on the owner's word (\"accept\"); R-II round 2 carries it to the"
                          " external reviewer", E: "**owed** — a full spec"}, OWED),
        ("0051-form-no-review-cell", {D: "v0.4 ACCEPTED on the owner's word (x); R-II round 2 carries it to the "
                                         "external reviewer"}, GAP),
        ("internal-round", {D: "ACCEPTED at internal round 3"}, GAP),
        ("round-after-a-semicolon", {D: "ACCEPTED on the owner's word; external review round 4 pending"}, GAP),
        ("round-inside-parentheses", {D: "ACCEPTED (external round 4 is owed)"}, GAP),
        ("owed-inside-a-word", {E: "allowed to ride the R-II package"}, GAP),
        ("0032-form", {A: "owner-accepted, no external round — F6 does not demand one"}, NOEXT),
        ("no-header", {}, GAP),
    ]
    wrong = []
    for name, c, want in cells:
        note = render_index.outside_ledger_note("9999", hdr(**c))
        others = [w for w in (ROUND9, OWED, NOEXT, GAP) if w != want]
        if want not in note or any(o in note for o in others) or ("round 2" in note) or ("round 4" in note):
            wrong.append((name, note))
    assert not wrong, wrong

    # The tree's own three: the note each spec's header supports.
    for num, want in (("0027", ROUND9), ("0032", NOEXT), ("0051", OWED)):
        (f,) = sorted((root / "specs").glob(f"{num}-*.md"))
        note = render_index.outside_ledger_note(num, f.read_text())
        assert want in note, (num, note)


def test_render_index_question_rows_mutation_matrix():
    """render_index.py's question-row rule, attacked by form. Its first grammar needed a bold id and so saw no row of
    54 in 16 specs (0044's blocking Q8 among them); lint_rulings.py carried the same grammar. Each cell below is a
    form the rule must see, or must not, and the strike flag must come from the first cell alone."""
    import sys, pathlib, importlib, itertools
    root = pathlib.Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(root / "specs"))
    import render_index
    importlib.reload(render_index)
    QROW, rows, questions = render_index.QROW, render_index.question_rows, render_index._questions

    # (1) the first cell's domain: every wrapper nesting x every id shape x a trailing annotation, or none
    wrappers = [("", ""), ("**", "**"), ("`", "`"), ("~~", "~~"), ("~", "~")]
    ids = ["Q1", "Q12a", "S-Q3", "XY-Q4", "IQ2"]
    seen = 0
    for (o1, c1), (o2, c2), qid, trail in itertools.product(wrappers, wrappers, ids, ["", " `actor`"]):
        if (o1 and o1 == o2) or ("~" in o1 and "~" in o2):   # a wrapper inside itself; a strike inside a strike
            continue
        line = f"| {o1}{o2}{qid}{c2}{trail}{c1} | text | deferred |"
        m = QROW.match(line)
        assert m, f"a question row unseen: {line!r}"
        assert m.group(2) == qid, (line, m.group(2))
        assert bool(m.group(1)) == ("~" in o1 + o2), f"strike misread: {line!r}"
        seen += 1
    assert seen == 19 * 5 * 2, seen   # 25 nestings less 4 self-nested and 2 strike-in-strike

    # (2) first cells that merely MENTION an id, or are not ids, are not question rows
    for line in ["| **W8** the exclusion is PINNED (W-Q1) | x |", "| **V-OUT-OF-PATH** (F2 + Q1) | x |",
                 "| I6 Q1 | x |", "| QA1 | x |", "| q1 | x |", "| Q | x |", "| ABC-Q1 | x |", "| xQ1 | x |",
                 "Q1 | not a table row |", "| | Q1 |"]:
        assert not QROW.match(line), f"read as a question row: {line!r}"

    # (3) a strike in a LATER cell is not the row's strike: open unless a closure word says otherwise
    assert questions("| Q1 | ~~withdrawn wording~~ still open | deferred |\n") == (1, 0)
    assert questions("| Q1 | ~~old~~ **RULED**: no | resolved |\n") == (0, 0)

    # (4) the table rule: a header with no `question` column drops its rows; a headerless block keeps them
    q_table = "| # | question | class |\n|---|---|---|\n| Q1 | a | deferred |\n| **Q2** | b | blocking |\n"
    threat = "| # | vector | response |\n|---|---|---|\n| Q1 | a hostile vector | blocking |\n"
    loose = "\n| **Q4** | a future option, detached from its table | deferred |\n"
    other_q = "| # | open question | who |\n|:--|---|--:|\n| Q5 | c | owner |\n"
    mixed = q_table + "\n" + threat + loose + "\n" + other_q
    got = rows(mixed)
    assert [r.qid for r in got] == ["Q1", "Q2", "Q4", "Q5"]
    # each row carries its line index in the text and its OWN table's header (None when its block has none), so a
    # consumer reading a column by name reads the header that made the row a question
    lines = mixed.splitlines()
    assert all(lines[r.index] == r.line for r in got)
    assert [r.header for r in got] == [["#", "question", "class"]] * 2 + [None, ["#", "open question", "who"]]
    # the index is the TEXT's: rows below a long preamble keep their place
    pre = "# title\n\nprose\n\n"
    assert [r.index for r in rows(pre + q_table)] == [6, 7]
    assert questions(threat) == (0, 0)
    assert questions(q_table) == (2, 1)
    # the header must be a header: a Q-row table whose first row is followed by no separator is headerless
    assert [(r.qid, r.header) for r in rows("| Q7 | x |\n| Q8 | y |\n")] == [("Q7", None), ("Q8", None)]

    # (5) rows after a disposition section are history
    assert questions(q_table + "\n## 11. Review history\n\n" + q_table) == (2, 1)

    # (6) the closure words are whole words and phrases; "scoped elsewhere" closes, "scoped" alone does not
    assert questions("| Q1 | x | scoped elsewhere |\n") == (0, 0)
    assert questions("| Q1 | scoped to v1 | deferred |\n") == (1, 0)
    for word in ["resolved", "moved", "ruled", "ratified", "watch"]:
        assert questions(f"| Q1 | x | {word} |\n") == (0, 0), word

    # (7) row_state is the per-row decision _questions sums: open, open+blocking, struck, closed by a word
    state = {r.qid: render_index.row_state(r) for r in rows(
        "| # | question | class |\n|---|---|---|\n| Q1 | a | deferred |\n| Q2 | b | blocking |\n"
        "| ~~Q3~~ | c | blocking |\n| Q4 | d, blocking once | resolved |\n")}
    assert state == {"Q1": (True, False), "Q2": (True, True), "Q3": (False, False), "Q4": (False, False)}, state


def test_every_question_id_row_in_the_specs_is_seen_or_classified():
    """Over the real specs, by separate mechanics (split on pipes, strip the wrappers): every table row whose first
    cell begins with a question id is matched by render_index's grammar, and the only ones its table rule drops are
    this snapshot, each in a table with no `question` column. A new table of Q-ids that is not a question table fails
    here until it is classified."""
    import sys, pathlib, importlib, re, collections
    root = pathlib.Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(root / "specs"))
    import render_index
    importlib.reload(render_index)
    DROPPED = collections.Counter({("0031", f"Q{n}"): 1 for n in range(1, 7)})   # 0031's threat table: vectors
    DROPPED[("0048", "Q4")] = 1                                                  # 0048's closure table: a finding
    unseen, id_rows, kept = [], collections.Counter(), collections.Counter()
    for f in sorted((root / "specs").glob("[0-9][0-9][0-9][0-9]-*.md")):
        num, text = f.name[:4], f.read_text()
        for ln in render_index.DISPOSITIONS.split(text)[0].splitlines():
            if not ln.startswith("|") or ln.count("|") < 2:
                continue
            m = re.match(r"([A-Z]{0,2}-?Q\d+[a-z]?)(?![0-9])", ln.split("|")[1].strip().lstrip("~*` "))
            if not m:
                continue
            id_rows[(num, m.group(1))] += 1
            if not render_index.QROW.match(ln):
                unseen.append(f"{num} {ln[:80]}")
        for row in render_index.question_rows(text):
            kept[(num, row.qid)] += 1
    assert not unseen, "question-id rows the grammar does not see:\n" + "\n".join(unseen)
    assert id_rows - kept == DROPPED, f"dropped by the table rule: {dict(id_rows - kept)}"
    assert not kept - id_rows, f"kept rows the independent reading did not find: {dict(kept - id_rows)}"


def test_the_rule_gives_the_right_assistant_answers_when_assistant_exists():
    """The four cases v1 inverted, asserted against the RULE rather than the
    shipped enum — `ASSISTANT` arrives with specs/0001, which is deferred.

    Written against `_RUNGS` because the property must hold the day the enum
    gains the member, not only afterwards."""
    import sys, pathlib
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "specs"))
    from ladder import _RUNGS
    ok = lambda prior, inc: _RUNGS[inc] >= _RUNGS[prior]
    assert ok("assistant", "user"), "a user may retire assistant content"
    assert not ok("user", "assistant"), "assistant must not retire user"
    assert ok("third_party", "assistant")
    assert not ok("assistant", "third_party"), \
        "assistant content must not retire a third-party record"


def test_capping_changes_the_answer_on_a_real_subset():
    """The rule is min(author, derived_from); a matrix over authors alone cannot
    see the rows an attacker reaches by omitting derived_from."""
    import sys, pathlib
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "specs"))
    from ladder import CLASSES, divergent, effective_matrix
    from veracium.schema import EvidenceAuthor
    # The product follows the SHIPPED enum. v5 hard-coded 400, which described
    # four classes including one that does not exist — so the generated tables
    # modelled a rule the runtime cannot execute.
    assert set(CLASSES) == {e.value for e in EvidenceAuthor}
    n = len(CLASSES) * (len(CLASSES) + 1)          # (author, derived_from|None)
    assert len(effective_matrix()) == n * n
    assert divergent(), "capping must change the answer somewhere"


def test_rulings_and_spec_question_tables_agree():
    """A ruling lands in COORDINATION, the spec's question table is updated
    separately, and the two drift: 0001 Q5 read "blocking / research" for 16
    hours after it was answered, 0006 Q1 for 12. Anyone auditing what is blocked
    reads the stale copy, and for a spec in external review that reader is the
    reviewer.

    Skips when COORDINATION.md is absent — it is local-only coordination state,
    not repo content, so a clone must not fail on it."""
    import subprocess, sys, pathlib
    root = pathlib.Path(__file__).resolve().parent.parent
    if not (pathlib.Path.home() / "Documents" / "veracium" / "COORDINATION.md").exists():
        import pytest
        pytest.skip("COORDINATION.md not present (local-only coordination state)")
    r = subprocess.run([sys.executable, str(root / "specs" / "lint_rulings.py")],
                       capture_output=True, text=True, cwd=root)
    assert r.returncode == 0, r.stdout + r.stderr


def test_the_spec_status_index_is_current():
    """specs/STATUS.md is the at-a-glance view for the owner and the coordination
    session. It is generated: every column comes from the spec files, git,
    findings.py or reviews.py. A hand-maintained status table is what got 0002
    deferred seven times."""
    import subprocess, sys, pathlib
    root = pathlib.Path(__file__).resolve().parent.parent
    # The index derives `updated` from `git log`, so it cannot be reproduced
    # outside a checkout — an extracted review archive has no .git. Skip there
    # rather than fail, and say why.
    if subprocess.run(["git", "rev-parse", "--git-dir"], capture_output=True,
                      cwd=root).returncode != 0:
        import pytest
        pytest.skip("not a git checkout; STATUS.md derives `updated` from git log")
    r = subprocess.run([sys.executable, str(root / "specs" / "render_index.py"), "--check"],
                       capture_output=True, text=True, cwd=root)
    assert r.returncode == 0, r.stdout + r.stderr


def test_review_archives_are_named_and_indexed():
    """specs/archives/ holds the exact package sent for each external review
    round. Names must match `NNNN-v<version>-<YYYYMMDDTHHMMZ>.tar.gz`, and
    INDEX.md — which is committed while the tarballs are not — must carry a
    current sha256 for each."""
    import subprocess, sys, pathlib
    root = pathlib.Path(__file__).resolve().parent.parent
    if not list((root / "specs" / "archives").glob("*.tar.gz")):
        import pytest
        pytest.skip("no archives present (they are gitignored; a clone has none)")
    r = subprocess.run([sys.executable, str(root / "specs" / "render_archives.py"), "--check"],
                       capture_output=True, text=True, cwd=root)
    assert r.returncode == 0, r.stdout + r.stderr


def _cited_invariant_tokens(body):
    """The invariant-shaped tokens a spec body cites. A token followed by a hyphen and a digit is the round segment of
    a review FINDING id (`R3-1`, `RII-R3-01`, `0042-R1-1`), another vocabulary: R-II round 3's 0004 v3.5 row could
    not name RII-R3-01, since `R3` read as an undefined invariant, and `RII-R2-01` passed only because 0004 happens
    to define an `R2`. Measured 2026-10-24 over every spec, counting only the tokens this gate compares (a prefix the
    spec defines): 21 are so followed, 0004's six `RII-R2-01` and 0022's fifteen `R<round>-<n>`, all finding ids."""
    import re
    return re.findall(r"\b([A-Z]\d+[a-z]?)\b(?!-\d)", body)


def test_the_invariant_gate_skips_finding_ids_and_reads_everything_else():
    """The exemption is by the finding-id SHAPE (a hyphen and a digit follow), never by name; every other position of
    an invariant token is still read: bare, a range's two ends, a prose compound, the INV- form, a trailing hyphen."""
    cited = _cited_invariant_tokens
    for finding in ("RII-R3-01", "R3-1", "0042-R1-1", "(R4-3)"):
        assert cited(finding) == [], finding
    assert cited("R3") == ["R3"]
    assert cited("I3-I5") == ["I3", "I5"]
    assert cited("I3–I5") == ["I3", "I5"]
    assert cited("N4-decay and M6-import") == ["N4", "M6"]
    assert cited("INV-R18") == ["R18"]
    assert cited("see R3-") == ["R3"]
    assert cited("RII-R3-01 cites R3") == ["R3"]


def test_no_spec_cites_an_invariant_it_does_not_define():
    """Four review rounds of 0003 found prose referring to invariants the table
    no longer contained — I9 after it was replaced, I5 with its old meaning,
    I11/I12/I13 after they moved to 0011. A contributor implementing from that
    prose builds a different feature from the one named in the table."""
    import re, pathlib
    specs = pathlib.Path(__file__).resolve().parent.parent / "specs"
    problems = []
    for f in sorted(specs.glob("[0-9][0-9][0-9][0-9]-*.md")):
        # Stop at a review disposition, the same boundary `lint_withdrawn` and
        # `render_index` use. A disposition is history: it legitimately names
        # invariants that existed when that round ran. 0007 v10 cut the
        # migration scope and retired 16 ids that its round 1-7 dispositions
        # still cite -- correctly, because those rounds did address them.
        raw = f.read_text()
        # EXTERNAL ROUND 5: the generated per-finding closure ledger (R5-3)
        # names FINDINGS — F1, R3-3, R4-2 — in the same `| **X** |` shape as an
        # invariant row. They are not invariants and are not defined in the
        # invariant table, so this gate read them as dangling citations. Strip
        # the generated block for the same reason review dispositions are
        # stripped: it legitimately names ids from another vocabulary.
        raw = re.sub(r"<!-- GENERATED:review-closure -->.*?"
                     r"<!-- /GENERATED:review-closure -->", "", raw, flags=re.S)
        body = re.split(
            r"^##+ \d+\w*\.\s*(?:Review history\b|[^\n]*review[^\n]*disposition\b)",
            raw, flags=re.M | re.I)[0]
        # struck rows still DEFINE an id — `~~**Q5**~~` is a resolved question,
        # not an undefined one.
        defined = set(re.findall(r"^\| ~{0,2}\*\*([A-Z]\d+[a-z]?)\*\*", body, re.M))
        if not defined:
            continue          # spec has no table yet
        # Compare within each prefix letter separately. The first version picked
        # one prefix with `next(iter(defined))`, whose order depends on hash
        # randomisation — so it passed or failed run to run.
        by_prefix = {}
        for d in defined:
            by_prefix.setdefault(d[0], set()).add(d)
        for prefix, ids in sorted(by_prefix.items()):
            cited = {c for c in _cited_invariant_tokens(body) if c[0] == prefix}
            missing = cited - ids
            if missing:
                problems.append(f"{f.name}: cites {sorted(missing)}, "
                                f"defines {sorted(ids)}")
    assert not problems, "\n".join(problems)


def test_no_spec_has_a_duplicated_section_heading():
    """The v5 package shipped 0003 with two §2, two §2c, two §2c-ii, two §3 and
    two §1b — the second copies stale and contradicting the first.

    Every check passed on that file. lint_withdrawn scans for withdrawn phrases,
    and both copies contained the same ones. render_ladder writes into every
    matching region, so it kept BOTH generated tables in sync and --check was
    green. A structural duplicate is invisible to a phrase lint by construction.
    """
    import re, pathlib, collections
    specs = pathlib.Path(__file__).resolve().parent.parent / "specs"
    problems = []
    for f in sorted(specs.glob("[0-9][0-9][0-9][0-9]-*.md")):
        # capture the whole number token: `### 3.1` and `### 3.2` are
        # distinct, and truncating at the first dot made them collide.
        heads = re.findall(r"^(##+ [0-9][0-9a-z.\-]*)", f.read_text(), re.M)
        dupes = [h for h, n in collections.Counter(heads).items() if n > 1]
        if dupes:
            problems.append(f"{f.name}: duplicated {sorted(dupes)}")
    assert not problems, "\n".join(problems)


def test_a_spec_cannot_be_accepted_while_its_prerequisite_is_unresolved(repo):
    """0008 adds a `confirmations` table. An older build opens the newer store,
    ignores the table, and clears the flag unaudited through the old path — so
    accepting 0008 without 0007 authorises an unsafe partial cut.

    Four specs now declare `Spec-Requires: 0007`, and 0007 has never been
    reviewed."""
    p = repo.path / "specs/0020-dep.md"
    p.write_text("# Spec\n\nSpec-Status: draft\n\nbody\n")
    q = repo.path / "specs/0021-needs.md"
    q.write_text("# Spec\n\nSpec-Status: accepted\nSpec-Requires: 0020\n\nbody\n"
                 "\n## Review closure\n\n| f | evidence |\n|---|---|\n| 1 | `x` |\n")
    code, out = repo.commit("implement", ["Spec: specs/0021-needs.md"],
                            touch=["src/veracium/graph.py"]).check()
    assert code == POLICY_FAIL
    assert "requires `0020`" in out


def _req_specs(repo, dep_extra, requires):
    (repo.path / "specs").mkdir(exist_ok=True)
    (repo.path / "specs/0020-dep.md").write_text(
        f"# Spec\n\nSpec-Status: accepted\n{dep_extra}\n| | |\n|---|---|\n| **Version** | 16 |\n\nbody\n"
        "\n## Review closure\n\n| f | evidence |\n|---|---|\n| 1 | `x` |\n")
    (repo.path / "specs/0021-needs.md").write_text(
        f"# Spec\n\nSpec-Status: accepted\nSpec-Requires: {requires}\n\nbody\n"
        "\n## Review closure\n\n| f | evidence |\n|---|---|\n| 1 | `x` |\n")
    return repo.commit("implement", ["Spec: specs/0021-needs.md"], touch=["src/veracium/graph.py"]).check()


def test_a_required_amendment_must_be_folded_into_its_prerequisite__with_its_controls(tmp_path):
    """R1-10 (0044 r1 and 0045-0047 r1), CONTENT binding: `Spec-Requires: 0020[0047/0020-replies]` refuses until
    0020's `Folds:` line records exactly that id. A LATER unrelated fold does not satisfy it (the version-floor form's
    flaw: an order is not a content); a later fold beside it does not break it; the bare number is the control; the
    prerequisite's Version cell is never read (0020 here carries a bare, unbolded `16`, the shape 12 accepted specs
    use)."""
    cases = [("", "0020[0047/0020-replies]", False),                                  # nothing folded
             ("Folds: 0099/0020-unrelated\n", "0020[0047/0020-replies]", False),     # a later, unrelated fold
             ("Folds: 0047/0020-replies\n", "0020[0047/0020-replies]", True),
             ("Folds: 0047/0020-replies, 0099/0020-later\n", "0020[0047/0020-replies]", True),
             ("", "0020", True)]                                                      # the bare number, unchanged
    for i, (extra, req, ok) in enumerate(cases):
        code, out = _req_specs(Repo(tmp_path / f"f{i}"), extra, req)
        if ok:
            assert code == 0, (extra, req, out)
        else:
            assert code == POLICY_FAIL and "has not landed" in out, (extra, req, out)


def test_an_unparsed_requirement_is_refused_not_ignored(tmp_path):
    """A `Spec-Requires:` line the old pattern could not match was IGNORED, so a typo silently dropped the
    requirement. Each malformed form now refuses, naming the item; a well-formed line is the control."""
    for i, bad in enumerate(("0020>=v7", "0020@v7", "20", "0020[]", "0020[a b]", "0020[x]extra", "0020, banana")):
        code, out = _req_specs(Repo(tmp_path / f"b{i}"), "Folds: x\n", bad)
        assert code == POLICY_FAIL and "does not parse" in out, (bad, out)
    code, out = _req_specs(Repo(tmp_path / "good"), "Folds: x\n", "0020[x]")
    assert code == 0, out


def test_a_spec_claiming_a_test_is_measured_today_must_have_it():
    """A row that says "measured today" must cite a test that exists.

    0007's invariant table mixes checks that run now with a contract for checks
    still to be written. That is fine -- but an earlier manifest in this project
    listed 17 rows of which 11 cited tests that did not exist, and after the
    round-5 module split several 0007 rows still cited pre-split names. A claim
    of present-tense evidence is exactly the claim worth gating."""
    import re
    root = Path(__file__).resolve().parent.parent
    have = set()
    for f in (root / "tests").rglob("test_*.py"):
        have |= set(re.findall(r"def (test_\w+)", f.read_text()))
    bad = []
    for spec in (root / "specs").glob("[0-9][0-9][0-9][0-9]-*.md"):
        for line in spec.read_text().splitlines():
            if "measured today" not in line.lower():
                continue
            for name in re.findall(r"`(test_\w+)`", line):
                if name not in have:
                    bad.append(f"{spec.name}: claims `{name}` is measured today, "
                               f"but no such test exists")
    assert not bad, "\n".join(bad)


def test_the_sdist_excludes_every_locally_excluded_file():
    """A file kept out of the REPO must also be kept out of the RELEASE.

    hatchling builds the sdist from the working tree and honours
    `.gitignore`, but NOT `.git/info/exclude`. So a file that is
    deliberately untracked via the local exclude list is invisible to
    `git status`, absent from GitHub, and STILL SHIPPED to PyPI — where a
    version cannot be withdrawn and re-cut.

    Caught during the 0.16.0 release: `CLAUDE.md` (internal multi-session
    workflow, explicitly local-only) was in a built, twine-checked sdist,
    one command short of being published.

    The two lists are therefore bound: anything `.git/info/exclude` keeps
    out of the repo must appear in the sdist's exclude list.
    """
    import re
    root = Path(__file__).resolve().parent.parent
    exclude_file = root / ".git" / "info" / "exclude"
    if not exclude_file.exists():          # a plain export, not a checkout
        pytest.skip("no .git/info/exclude — not a git checkout")
    local = [l.strip() for l in exclude_file.read_text().splitlines()
             if l.strip() and not l.strip().startswith("#")]
    if not local:
        return
    pyproject = (root / "pyproject.toml").read_text()
    m = re.search(r"\[tool\.hatch\.build\.targets\.sdist\](.*?)(?=\n\[|\Z)",
                  pyproject, re.S)
    assert m, ("pyproject declares no [tool.hatch.build.targets.sdist] "
               "section, so nothing constrains what the release tarball "
               "carries — and `.git/info/exclude` lists " + str(local))
    declared = set(re.findall(r'"([^"]+)"', m.group(1)))
    missing = [pat for pat in local if not _sdist_covers(pat, declared)]
    assert not missing, (
        f"these are excluded from the REPO but not from the SDIST, so they "
        f"would be published to PyPI: {missing}. Add them to "
        f"[tool.hatch.build.targets.sdist] exclude in pyproject.toml.")


def _sdist_covers(pattern: str, declared: set) -> bool:
    """Whether the sdist's exclude list keeps out what local `pattern` keeps out of the repo: the pattern itself, or a
    declared bare directory `D/` (no slash before its end, no wildcard: by gitignore's rules it matches a directory
    named D at ANY depth) that the pattern lies inside — `**/.claude/x` and `.claude/x` are inside `.claude/`. The
    Claude Code runtime appends `**/.claude/...` lines to `.git/info/exclude` itself (2026-10-23)."""
    if pattern in declared:
        return True
    inner = pattern[3:] if pattern.startswith("**/") else pattern
    return any(d.endswith("/") and "/" not in d[:-1] and not any(c in d for c in "*?[") and inner.startswith(d)
               for d in declared)


@pytest.mark.parametrize("pattern, covered", [
    ("CLAUDE.md", True), (".claude/", True), ("**/.claude/scheduled_tasks.lock", True), (".claude/worktrees/", True),
    ("**/.claudex/a", False), ("notes.md", False), ("**/claude/x", False),
])
def test_the_sdist_cover_rule(pattern, covered):
    assert _sdist_covers(pattern, {".claude/", "CLAUDE.md"}) is covered


def test_no_spec_names_a_module_or_script_that_does_not_exist():
    """A spec that cites `specs/<name>.py` must cite one that is there.

    Round 6: after the module split, normative text in 0007 still pointed at
    `specs/schema_manifest.py` -- a file the same document said was gone -- in
    three places, including an invariant's executable check. The "measured
    today" gate catches a stale *test* name and could not catch a stale
    *module* name. Same class of drift, so the same kind of gate."""
    import re
    root = Path(__file__).resolve().parent.parent
    bad = []
    for spec in (root / "specs").glob("[0-9][0-9][0-9][0-9]-*.md"):
        body = spec.read_text()
        # historical dispositions legitimately name retired modules
        body = re.split(r"^##+ \d+\w*\.\s*(?:Review history\b|[^\n]*review[^\n]*disposition\b)",
                        body, flags=re.M | re.I)[0]
        for ref in set(re.findall(r"`(specs/[\w./-]+\.py)`", body)):
            if not (root / ref).exists():
                bad.append(f"{spec.name}: names `{ref}`, which does not exist")
        # Round 8, finding 4: the gate matched only `specs/<name>.py` and missed
        # a bare `schema_migrations.py` in the normative instrument row, so the
        # scope cut left a live reference to a deleted module.
        # A bare module name may live anywhere in the tree -- `base.py` is
        # `src/veracium/store/base.py`. Match on basename, not on a guessed
        # directory, or the gate invents violations.
        for ref in set(re.findall(r"`(\w+\.py)`", body)):
            if not any(p.name == ref for p in _tracked_py(root)):
                bad.append(f"{spec.name}: names `{ref}`, which does not exist "
                           f"anywhere in the tree")
    assert not bad, "\n".join(bad)


def _tracked_py(root):
    """The `.py` files the TREE carries — `git ls-files`, never a walk of the
    working directory. 2026-09-16: the walk crossed into `.venv/`, where
    `cryptography/x509/name.py` satisfied a spec's backticked `name.py`, so the
    gate passed locally and failed in CI's clean checkout (one red push, 0041 v9).
    A gate about the tree reads the tree; a working-tree artefact is not the tree.
    Falls back to the walk (minus `.venv`) where git is unavailable."""
    import subprocess
    try:
        out = subprocess.run(["git", "-C", str(root), "ls-files", "-z", "--", "*.py"],
                             capture_output=True, text=True, timeout=60)
        if out.returncode == 0:
            return [root / f for f in out.stdout.split("\0") if f]
    except (OSError, subprocess.SubprocessError):
        pass
    return [p for p in root.rglob("*.py") if ".git" not in p.parts and ".venv" not in p.parts]


# R11-4/R12-4 (0014 rounds 11-12): the guide's hardcoded counts drifted three
# releases behind the suite; the FIRST gate written against that regression was
# itself vacuous — its regex matched neither the original stale form nor the
# natural comma form (class E: a check proving the adjacent property). So the
# pattern is now proven against the motivating forms, the same mechanism as
# tests/test_withdrawn_gate_bites.py.
_FROZEN_COUNT_PATTERNS = [
    # "975 passed / 5 skipped / 4 xfailed" and "1121 passed, 13 skipped, 2 xfailed"
    r"\d+\s*passed\s*[,/]\s*\d+\s*skipped",
    # bare triples: "975/5/4" (with or without an xfail suffix)
    r"\b\d{2,4}/\d{1,3}/\d{1,3}",
    # frozen deltas: "+3 skips", "+3 git-only skips" — the count is mutable too
    r"\+\d+\s*(?:git[- ]only\s*)?skips",
]

# The verbatim forms this gate exists to catch — each must be caught by a pattern,
# or the gate is dead coverage (the R12-4 failure mode, mechanically prevented).
_FROZEN_COUNT_MOTIVATING_FORMS = [
    "975 passed / 5 skipped / 4 xfailed",
    "1121 passed, 13 skipped, 2 xfailed",
    "expect 975/5/4xfail",
    "the reconciliation RULE (+3 git-only skips in an extracted tree)",
]


def test_frozen_count_patterns_catch_their_motivating_forms():
    """The gate proves itself against the original stale form and representative
    variants — a pattern set that misses its own motivating text fails loudly."""
    import re

    missed = [f for f in _FROZEN_COUNT_MOTIVATING_FORMS
              if not any(re.search(p, f) for p in _FROZEN_COUNT_PATTERNS)]
    assert not missed, f"vacuous gate — forms not caught: {missed}"


def test_reviewer_guide_carries_no_frozen_suite_counts():
    """Counts and deltas live in COLLECTED.txt where they are measured (both the
    checkout and extracted-shape lines, plus the environment-conditional skip
    inventory); the guide must carry the rule, never a number."""
    import pathlib
    import re

    guide = (pathlib.Path(__file__).resolve().parent.parent
             / "specs" / "REVIEWER_GUIDE.md").read_text()
    hits = [m.group(0) for p in _FROZEN_COUNT_PATTERNS
            for m in re.finditer(p, guide)]
    assert not hits, (
        "REVIEWER_GUIDE.md carries frozen suite counts/deltas (they belong in "
        f"COLLECTED.txt): {hits}")


def test_conditional_skip_inventory_is_complete():
    """R13-3 (0014 round 13): the hand-listed COLLECTED inventory missed the
    optional-MCP importorskip, so the reviewer's delta could not fully reconcile
    against names. Both directions are now mechanical: every conditional-skip
    site in tests/ must match an inventory entry (file + condition token within
    the site's five-line window), and every entry must match a live site."""
    import pathlib
    import re
    import sys

    root = pathlib.Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(root / "specs"))
    from skip_inventory import INVENTORY

    # EXTERNAL ROUND 3, R3-5 — THE ROOT CAUSE OF THE MISSING FOUR. This regex
    # matched `pytest.mark.skipif` and NOT `pytest.mark.skip(`, so four
    # UNCONDITIONAL skips in test_0021_maintain_scope.py were structurally
    # invisible to a gate named "..._is_complete". It reported completeness
    # over a domain it could not see, COLLECTED decomposed a measured line it
    # could not account for, and verify_collected passed because it compares
    # the block to the same incomplete generator.
    # The bug is the checker's DEFINITION of the thing it checks — the third
    # instance of that shape in one review round (0023's N15 swept for the old
    # condition; the withdrawn-phrase pattern matched one phrasing).
    TQ = chr(34) * 3
    SQ = chr(39) * 3
    site_re = re.compile(
        r"pytest\.importorskip\(|pytest\.skip\(|pytest\.mark\.skipif"
        r"|pytest\.mark\.skip\(")
    sites = []  # (relpath, line_no, five-line window text)
    for f in sorted((root / "tests").rglob("*.py")):
        lines = f.read_text().splitlines()
        rel = str(f.relative_to(root))
        in_doc = False
        for i, line in enumerate(lines):
            # A triple-quoted block is PROSE. `pytest.skip(...)` inside one
            # documents the vocabulary; it is not a use of it. This gate fired
            # on its own new test's docstring (external round 5) — a checker
            # counting a MENTION as a SITE, which is the same shape as every
            # finding this round.
            ticks = line.count(TQ) + line.count(SQ)
            was_in_doc = in_doc
            if ticks % 2 == 1:
                in_doc = not in_doc
            if was_in_doc:
                continue
            if line.lstrip().startswith("#"):
                continue
            # A MENTION IS NOT A SITE (external round 5, found by this gate
            # firing on its own new test's docstring). `pytest.skip(...)` inside
            # a docstring explaining the skip vocabulary is prose; only a call
            # in code is a site. Detected by the quote that opens the line's
            # enclosing string — cheap and sufficient here, since every real
            # site is a bare statement or a decorator.
            stripped = line.lstrip()
            if stripped.startswith(('"', "'", "*", ">")):
                continue
            if in_doc:
                continue
            if site_re.search(line):
                window = "\n".join(lines[i:i + 5])
                sites.append((rel, i + 1, window))

    uninventoried = []
    for rel, ln, window in sites:
        if not any(f == rel and token in window
                   for f, _, token, *_ in INVENTORY):
            uninventoried.append(f"{rel}:{ln}")
    assert not uninventoried, (
        "conditional-skip sites missing from specs/skip_inventory.py "
        f"(the R13-3 gap, mechanically): {uninventoried}")

    dead = []
    for f, kind, token, *_ in INVENTORY:
        if not any(rel == f and token in window for rel, _, window in sites):
            dead.append(f"{f} [{kind}: {token!r}]")
    assert not dead, (
        f"inventory entries matching no live skip site (stale — remove): {dead}")


def test_collected_inventory_matches_the_generator():
    """R14-1/R15-1 (0014 rounds 14-15): binds the reviewer-facing carrier. In an
    extracted review package (COLLECTED.txt at the tree root) the marked
    inventory section must satisfy skip_inventory.verify_collected — the STRICT
    verifier (standalone-line markers, exactly one pair, byte-exact block, no
    normalization) shared with the packaging step. The first verifier split on
    the first marker pair and stripped boundary newlines; the reviewer
    reproduced a duplicated block and a padded boundary passing — hence the
    shared callable and the adversarial test below."""
    import pathlib
    import sys

    root = pathlib.Path(__file__).resolve().parent.parent
    collected = root / "COLLECTED.txt"
    if not collected.exists():
        import pytest
        pytest.skip("COLLECTED.txt not present (exists only in a sealed review package)")

    sys.path.insert(0, str(root / "specs"))
    from skip_inventory import verify_collected

    # R4-4: the block is now COMPUTED from the sealed -rs output, so the
    # verifier must be handed the same input the block was built with. The
    # sealed run ships beside COLLECTED for exactly this reason; without it
    # we would be comparing two different renderings and calling the
    # difference a defect.
    rs = root / "COLLECTED_pytest_rs.txt"
    verify_collected(collected.read_text(), rs.read_text() if rs.exists() else "")

    # and the sealed run must RECONCILE against the inventory, not merely
    # match the generator — the check whose absence was R3-5
    if rs.exists():
        from skip_inventory import reconcile
        problems = reconcile(rs.read_text())
        assert not problems, problems


def test_collected_verifier_rejects_the_adversarial_cases():
    """R15-1: the verifier is proven against the reviewer's reproduced bypasses
    and the required case list — valid, missing marker, stale content,
    duplicated complete block, extra boundary newline, edited content, and a
    mid-line (non-standalone) marker. Runs everywhere (pure function, no
    COLLECTED.txt needed), so the carrier gate itself can never regress to a
    happy-path check unnoticed."""
    import pathlib
    import sys

    import pytest

    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "specs"))
    from skip_inventory import BEGIN_MARKER, END_MARKER, render, verify_collected

    body = render()
    valid = f"head\n{BEGIN_MARKER}\n{body}\n{END_MARKER}\ntail"
    verify_collected(valid)  # must not raise

    bad = {
        "missing end marker": f"head\n{BEGIN_MARKER}\n{body}\ntail",
        "stale content": f"head\n{BEGIN_MARKER}\nwrong\n{END_MARKER}\ntail",
        "duplicated complete block":
            valid + f"\n{BEGIN_MARKER}\n{body}\n{END_MARKER}",
        "extra boundary newline":
            f"head\n{BEGIN_MARKER}\n\n{body}\n{END_MARKER}\ntail",
        "edited content":
            f"head\n{BEGIN_MARKER}\n{body.replace('mcp', 'mpc', 1)}\n{END_MARKER}\ntail",
        "mid-line marker": f"head\nx {BEGIN_MARKER}\n{body}\n{END_MARKER}\ntail",
    }
    for name, text in bad.items():
        with pytest.raises(ValueError):
            verify_collected(text)


def test_reconcile_bites_on_an_unlisted_skip():
    """External round 4, R4-4: COLLECTED claimed reconcile()'s adversarial
    cases were "proven to bite" and NO SHIPPED TEST exercised them. A claim
    about a check, with no check on the claim, is the shape this whole review
    has been about — so the two cases are here, in the suite, where the seal
    runs them."""
    import sys, pathlib
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "specs"))
    from skip_inventory import reconcile

    unlisted = ("SKIPPED [1] tests/test_invented.py:1: a reason no entry carries\n"
                "1 passed, 1 skipped in 0.1s")
    problems = reconcile(unlisted)
    assert problems, "an unlisted skip must be reported"
    assert any("NOT IN THE INVENTORY" in p for p in problems), problems


def test_reconcile_bites_on_a_truncated_report():
    """The other half: a `-rs` section that lists fewer skips than the summary
    counts. Without this, a truncated report reconciles by omission — which is
    how an incomplete inventory looks identical to a complete one."""
    import sys, pathlib
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "specs"))
    from skip_inventory import reconcile

    truncated = ("SKIPPED [1] tests/test_spec_gate.py:900: COLLECTED.txt not present\n"
                 "1 passed, 5 skipped in 0.1s")
    problems = reconcile(truncated)
    assert problems, "a truncated -rs section must be reported"
    assert any("truncated" in p for p in problems), problems


def test_the_renderer_cannot_silently_drop_a_category():
    """R4-4's root cause: `render()`'s category list was HARD-CODED and omitted
    "future-obligation", so four inventory entries never reached the generated
    block — and `verify_collected` passed because it compares the block to the
    same blind renderer. The renderer now raises on any category it would drop;
    this proves the guard fires."""
    import sys, pathlib, pytest
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "specs"))
    import skip_inventory as S

    original = list(S.INVENTORY)
    try:
        S.INVENTORY.append(("tests/test_invented.py", "skip", "a token",
                            "a-category-the-renderer-does-not-know", "reason"))
        with pytest.raises(ValueError, match="silently drop"):
            S.render()
    finally:
        S.INVENTORY[:] = original


def test_review_closure_blocks_are_generated_and_current():
    """External round 4, R4-3. The closure ledgers were hand-maintained beside
    reviews.py and drifted three rounds running — a round count disagreeing
    with its own rows, a placeholder claiming it had been removed sitting under
    the rows it denied, two tables with different column counts in one file.

    This is the defect findings.py's own docstring opens with: "every summary
    was maintained independently of the thing it summarised". The fix is the
    one this repo already made for STATUS.md — derive it — and this test is the
    `--check` half, so drift fails the build instead of a reviewer."""
    import subprocess, sys, pathlib
    root = pathlib.Path(__file__).resolve().parent.parent
    r = subprocess.run([sys.executable, str(root / "specs" / "render_closure.py"),
                        "--check"], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr or r.stdout


def test_reconcile_handles_an_emitted_reason_that_differs_from_its_source_token():
    """External round 5, R5-4 — the ROOT-HOST regression.

    An inventory `token` is a SOURCE-SITE token: it must appear near the
    `pytest.skip(...)` call so the completeness gate can locate the site.
    pytest emits the RESOLVED reason, which is frequently different text. The
    euid entry's token is `geteuid`; on a root host pytest prints "root
    traverses any directory...". reconcile() matched emitted reasons against
    source tokens and therefore called a LISTED skip unlisted — but only when
    running as root, which is why no run of ours ever saw it and a reviewer's
    did.

    This pins both vocabularies, and it is the regression that would have
    failed on their host and passed on ours."""
    import sys, pathlib
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "specs"))
    from skip_inventory import reconcile

    root_host = ("SKIPPED [1] tests/test_migrations_0013.py:1: root traverses any "
                 "directory, so the read-only-store fixture cannot bite\n"
                 "1 passed, 1 skipped in 0.1s")
    assert not reconcile(root_host), reconcile(root_host)

    non_root = ("SKIPPED [1] tests/test_migrations_0013.py:1: geteuid() == 0 defeats "
                "the read-only-store fixture\n"
                "1 passed, 1 skipped in 0.1s")
    assert not reconcile(non_root), reconcile(non_root)


def test_every_skip_site_reconciles_as_pytest_emits_it():
    """0007 SQLite round 1, C2. R5-4 aliased one geteuid entry's emitted reason
    and not the second; the three checkout-only campaign rows had none. The
    reviewer's git-less, root-host run reported four LISTED skips as unlisted
    (a fifth, the 3.10 oracle skip, cannot fire at the floor). Every site's
    reason is now rendered as pytest prints it and handed to reconcile()."""
    import sys, pathlib
    root = pathlib.Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(root / "specs"))
    from skip_inventory import emitted_reason_problems

    problems = emitted_reason_problems(root)
    assert not problems, problems


def test_the_emitted_reason_gate_bites_on_each_missing_alias():
    """Leave-one-out: every EMITTED alias is load-bearing, and removing it
    reports exactly its own file — so the gate above is not passing by a
    vocabulary broad enough to match anything."""
    import sys, pathlib
    root = pathlib.Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(root / "specs"))
    import skip_inventory as S

    full = dict(S.EMITTED)
    try:
        for key in full:
            S.EMITTED.clear()
            S.EMITTED.update({k: v for k, v in full.items() if k != key})
            problems = S.emitted_reason_problems(root)
            assert len(problems) == 1 and f"NOT IN THE INVENTORY: {key[0]}:" in problems[0], (key, problems)
    finally:
        S.EMITTED.clear()
        S.EMITTED.update(full)


def test_reconcile_accepts_the_reviewers_git_less_and_root_logs():
    """The reviewer's four emitted lines, verbatim (0007 round 1 C2), from a
    checkout-free tree and a root host, reconcile; a near-miss reason in the
    same files is still refused."""
    import sys, pathlib
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "specs"))
    from skip_inventory import reconcile

    git_less = (
        "SKIPPED [1] tests/test_0013_pa1_campaign.py:129: the campaign snapshots the tree through git ls-files; "
        "a git-less copy has none\n"
        "SKIPPED [1] tests/test_0041_mutation_campaign.py:117: the campaign snapshots the TRACKED tree "
        "(git ls-files); a git-less copy has none\n"
        "SKIPPED [1] tests/test_0043_mutation_campaign.py:102: the campaign snapshots the TRACKED tree "
        "(git ls-files); a git-less copy has none\n"
        "1 passed, 3 skipped in 0.1s")
    assert not reconcile(git_less), reconcile(git_less)
    root_host = ("SKIPPED [1] tests/test_0044_v1_readonly_db.py:101: root writes a read-only file\n"
                 "1 passed, 1 skipped in 0.1s")
    assert not reconcile(root_host), reconcile(root_host)

    for near in ("SKIPPED [1] tests/test_0044_v1_readonly_db.py:101: root may write anything",
                 "SKIPPED [1] tests/test_0013_pa1_campaign.py:129: the campaign has no snapshot"):
        problems = reconcile(near + "\n1 passed, 1 skipped in 0.1s")
        assert any("NOT IN THE INVENTORY" in p for p in problems), (near, problems)


def test_the_emitted_reason_gate_refuses_a_reason_it_cannot_render(tmp_path):
    """A site whose reason is computed cannot be checked statically, so it is
    reported, never skipped over; an f-string's fields render as `X`, which
    cannot complete a token."""
    import sys, pathlib
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "specs"))
    import skip_inventory as S

    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_x.py").write_text(
        "import pytest\nMSG = 'm'\n\ndef test_a():\n    pytest.skip(MSG)\n")
    problems = S.emitted_reason_problems(tmp_path)
    assert any("cannot be rendered statically" in p for p in problems), problems

    original = list(S.INVENTORY)
    try:
        S.INVENTORY[:] = [("tests/test_x.py", "skip", "is not retrievable here", "c", "n")]
        (tmp_path / "tests" / "test_x.py").write_text(
            "import pytest\n\ndef test_a():\n    pytest.skip(f'the {1} is not retrievable here')\n")
        assert not S.emitted_reason_problems(tmp_path)
        S.INVENTORY[:] = [("tests/test_x.py", "skip", "is not retrievable", "c", "n")]
        (tmp_path / "tests" / "test_x.py").write_text(
            "import pytest\n\ndef test_a():\n    pytest.skip(f'is not {1}retrievable')\n")
        assert S.emitted_reason_problems(tmp_path), "a field must not complete a token"
    finally:
        S.INVENTORY[:] = original


def test_r19_binds_the_product_store_the_moment_a_revocation_writer_appears():
    """0022 R19's PRODUCT-STORE binding test.

    THE HONEST STATUS FIRST: `source_revocations` DOES NOT EXIST in
    `src/veracium/` today. 0022 and 0023 were ACCEPTED at external round 21
    (2026-08-20) and are not yet implemented — the state this repo's process
    deliberately passes through, since only an accepted spec AUTHORISES
    implementation (0006 sat in it for days). A test binding the shipped
    construction to shipped store code cannot test behaviour that has not been
    written.

    What it CAN do, and this is not a stub, is PRE-EXIST the code and bite the
    moment it lands. Every structural invariant in this pair works that way —
    0004 W7's sole-writer sweep, 0023 N2's single-disclosure-writer sweep,
    0025 X7. Writing the check after the implementation is how
    `_invalidate_edge_row` acquired two call sites that each had to remember
    the wiki drop.

    SCOPED TO THE ENCLOSING FUNCTION, not the module. A module-level substring
    check passes any non-conforming writer that happens to live beside an
    unrelated BEGIN IMMEDIATE, and `sqlite.py` already contains two. That
    weakness was found by exercising the NEGATIVE case on a scratch copy: the
    module-level form accepted a writer with the BEGIN removed."""
    import ast, re, pathlib
    root = pathlib.Path(__file__).resolve().parent.parent
    store = root / "src" / "veracium" / "store"
    pattern = re.compile(r"(INSERT|UPDATE|DELETE)[^\n]*source_revocations", re.I)

    writers = []
    for f in sorted(store.rglob("*.py")):
        text = f.read_text()
        if "source_revocations" not in text:
            continue
        for node in ast.walk(ast.parse(text)):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            body = ast.get_source_segment(text, node) or ""
            if pattern.search(body):
                writers.append((f.relative_to(root), node.name, node.lineno, body))

    if not writers:
        # This branch used to assert the specs were NOT accepted, on the
        # premise that acceptance and implementation arrive together. The
        # premise was wrong the day it was tested: acceptance AUTHORISES
        # implementation here, it does not imply it — 0006 sat
        # accepted-unimplemented, and 0022/0023 entered the same state at
        # round 21. The dormancy that assertion guarded against cannot occur:
        # any implementation must write `source_revocations` inside
        # `src/veracium/store/`, which is exactly where this sweep reads, so
        # the moment a writer lands the real assertions below run on it.
        # Accepted-with-no-writer is the authorised-pending state, not a
        # defect.
        return

    # 0022 §4a AS AMENDED by 0041 §11.4 (round 10): the ONE admitted updater — the redaction treatment — is not an
    # APPEND, allocates no ordinal and runs inside its caller's transaction, so R19's two literals do not apply to it.
    # It is exempt by NAME and by PROPERTY, decided by the SAME definition the append-only gate reads
    # (tests/support_0022_updater.py): a function that fails the property is NOT exempt and is held to R19 below.
    import importlib.util as _ilu
    _spec = _ilu.spec_from_file_location("support_0022_updater", root / "tests" / "support_0022_updater.py")
    _sup = _ilu.module_from_spec(_spec); _spec.loader.exec_module(_sup)
    _w, _updater_ok, _violations = _sup.classify(
        {str(f.relative_to(root)): f.read_text() for f in sorted(store.rglob("*.py"))})
    assert not _violations, _violations
    writers = [w for w in writers if (str(w[0]), w[1]) not in _updater_ok]
    for path, fname, line, body in writers:
        assert "BEGIN IMMEDIATE" in body, (
            f"{path}:{line} `{fname}` writes source_revocations without "
            f"BEGIN IMMEDIATE in the SAME function. R19: allocate, re-read, "
            f"plan, append and apply must be ONE serialised write — and "
            f"`with conn:` begins nothing (external round 2, R3-1)")
        # `.upper()` on both sides: comparing an uppercased haystack against a
        # mixed-case needle could ONLY fail, which is a check that cannot pass.
        assert "MAX(SEQ)" in body.upper(), (
            f"{path}:{line} `{fname}` writes source_revocations without "
            f"allocating the ordinal from MAX(seq) in the same function — "
            f"R19 requires the allocation INSIDE the transaction")


def test_the_r19_operation_block_matches_its_executable():
    """External round 5, R5-2 said the spec's construction was "quoted
    verbatim" when it differed from the executable. I withdrew the claim; this
    makes it TRUE instead. specs/render_operation.py emits §4e-i's block from
    `revocation_operation`'s own source, byte for byte, and this is the
    --check half."""
    import subprocess, sys, pathlib
    root = pathlib.Path(__file__).resolve().parent.parent
    r = subprocess.run([sys.executable, str(root / "specs" / "render_operation.py")],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr or r.stdout


def test_the_closure_ledger_is_complete_against_the_reviews():
    """External round 6, R6-3. `render_closure --check` proved the rendered
    block matched `closure_findings.py` — it could not prove that file matched
    REALITY, so the ledger sat 12-of-15 and 3-of-5 complete while the gate
    stayed green.

    That is the third time in this review that a check compared an artifact to
    the same incomplete source it was generated from: `verify_collected`
    against a blind renderer (R4-4), one hand-maintained twin replaced by
    another (R5-3), and this. The finding ids are now EXTRACTED from
    `reviews.py`'s verdict text — written first, independently — and every one
    must have a ledger row."""
    import subprocess, sys, pathlib
    root = pathlib.Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(root / "specs"))
    from render_closure import completeness_problems
    problems = completeness_problems()
    assert not problems, "\n".join(problems)


def test_the_round5_verbatim_withdrawal_is_absent_from_0022():
    """External round 7, R7-1's tail. R6-2's closure evidence was a
    `grep -q` for the withdrawn assertion's ABSENCE — and that command is
    rendered into the generated ledger inside 0022 itself, so the file
    contained its own needle and the evidence failed on a clean tree.

    A grep-for-absence cannot live in the document it searches. The assertion
    lives here instead, where the ledger can point at it without becoming it."""
    import pathlib
    spec = (pathlib.Path(__file__).resolve().parent.parent / "specs"
            / "0022-source-revocation.md").read_text()
    # split off the GENERATED ledger, which legitimately DESCRIBES the finding
    body = spec.split("<!-- GENERATED:review-closure -->")[0]
    assert '"QUOTED VERBATIM" IS WITHDRAWN' not in body, (
        "0022 §4e-i has regained round 5's withdrawal assertion, which "
        "contradicts the block generated from the executable on the same page "
        "(external round 6, R6-2)")


def test_the_count_of_closure_evidence_unrunnable_in_a_package_is_pinned():
    """How many of the closure ledger's rows CANNOT run in the artifact a reviewer gets.

    A sealed review package is a `git archive` — no `.git` — so every row whose
    evidence is `git show …` is skipped there with its cause named, by the branch
    in `test_every_closure_evidence_command_actually_runs` below. That is correct
    behaviour and it has a cost nobody had counted: the external reviewer runs the
    package, so those rows' evidence is unrunnable in the ONLY context they have.
    2026-09-16, found while sealing 0041 round 5.

    Pinned rather than written down, for the reason the UNCLASSIFIED_CEILING pin
    gives: a number in a docstring or a README goes stale silently and is read only
    by whoever opens that file. This recomputes every run, so it cannot drift
    unnoticed.

    The pin is the COUNT, and it is an EQUALITY, not a ceiling on the share. A share
    moves when rows that have nothing to do with this are added — twenty-five new
    grep-evidence rows would lower it while the unrunnable set grew — so the share is
    a derived figure for the message, never the thing under test. A ceiling sized
    with a few rows of headroom gets raised on ordinary growth and stops being read;
    an equality fires on the very next history-citing row and says why, which is the
    intent: each such row is a deliberate act. Lowering it is free and equally
    deliberate. (The form is research's, argued before this landed; the ceiling it
    replaced had three rows of headroom.)
    """
    import importlib.util
    import pathlib
    root = pathlib.Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location("cf", root / "specs" / "closure_findings.py")
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    rows = mod.CLOSURES
    history = [r for r in rows if r[6].lstrip().startswith("git show ")]
    share = len(history) / len(rows)
    # measured 2026-09-16: 99 history-citing rows, out of 485 rows in the ledger
    # MOVED 2026-09-17 at 0041's acceptance fold: 99 -> 118, out of 519. The 19 are
    # 0041's text-only closures, and the rise is the deliberate act this pin exists to
    # make visible rather than a drift. 0041 is a SPEC WITH NO IMPLEMENTATION: for
    # nineteen of its findings the fold WAS the spec text, so the fold commit is the
    # only thing a closure can honestly point at — P4 says so in the same words, and
    # the alternative, a grep for the new wording, is satisfied by any file containing
    # it. The other 15 rows cite pytest nodes or the mutant campaign and DO run in a
    # package. The cost stands as the docstring states it: a reviewer holding only the
    # archive cannot run these 19, and they are named in the ledger so that limit is
    # readable rather than discovered.
    # MOVED 2026-09-18 at the 0042/0043 design-level acceptance fold: 118 -> 130, RECOMPUTED
    # from the inserted rows at the fold (never carried from a message: the figure had been
    # announced as 130 while the set held eleven rows, and became true only when 0043-R2-4
    # moved to a git show). The 12 are: eleven closures where the fold WAS the spec text
    # (round 1's four amendments that travelled to 0043 at the split; the superseded A-0-ter
    # and arm-contract definitions; the round-4 consolidation advisories; the two
    # superseded-wording rows; the A6 residue, OWED), plus 0043-R2-4, whose evidence opens
    # the limit the acceptance carries. The other rows cite pytest nodes and DO run in a
    # package.
    # MOVED 2026-09-19 at 0043 tranche 1: 130 -> 129, RECOMPUTED. The A6 residue (0043-R3-6),
    # the one row the acceptance carried OWED, now cites the three pytest nodes that capture
    # the baseline at its own invocation — evidence that RUNS in a package, which is the
    # direction this pin prefers.
    # MOVED 2026-11-08 at the 0018 adjacent rungs' implementation-acceptance fold: 129 -> 131, RECOMPUTED. The two are
    # TEXT_ONLY's 0018-AR-R1-07 (closed by narrowing the spec's claim, so the fold is the only thing to point at) and
    # 0018-AR-C5-02 (closed in the round-6 package's stage, outside the tree; its evidence opens the terminal copy). The
    # other 47 new 0018 rows open the spec's own Review closure rows or run pytest nodes, and DO run in a package.
    UNRUNNABLE_IN_A_PACKAGE = 131
    assert len(history) == UNRUNNABLE_IN_A_PACKAGE, (
        f"{len(history)} of {len(rows)} closure rows ({share:.1%}) cite `git show` and cannot "
        f"run in a packaged tree; the pin says {UNRUNNABLE_IN_A_PACKAGE}. A reviewer runs the "
        f"package, so each of these rows' evidence is unrunnable in the only context they have. "
        f"If the count rose, prefer closing the new finding with evidence that runs without a "
        f"`.git` directory; if it fell, or the rise is deliberate, move the pin in the same "
        f"commit and say why")
    # the pin is about the PACKAGED context, so it is only meaningful while the skip
    # branch it measures still exists — assert the branch, not just the number
    gate = pathlib.Path(__file__).read_text()
    assert 'evidence.lstrip().startswith("git show ") and not in_git_checkout' in gate, (
        "the history-citing skip branch was renamed or removed; this pin measures a "
        "behaviour that no longer exists and must be rewritten, not deleted")


def _evidence_child_env(py, environ=None) -> dict:
    """The environment every closure-evidence child runs in. A child pytest is its own single-process session, never an
    xdist worker: under a parallel parent (the two-phase local suite, adopted 2026-10-12) the worker's PYTEST_XDIST_*
    variables leaked into the child and the 0029/0030 seam gate refused its topology — row 0030-R17-1, the only row
    that runs the gate. The reviewer runs each row by hand in a plain shell, where none of these variables exist, so
    stripping them restores the reviewer's conditions. Regression, both directions:
    test_an_evidence_child_is_never_an_xdist_worker_and_the_seam_gate_still_refuses_one."""
    environ = os.environ if environ is None else environ
    return dict({k: v for k, v in environ.items() if not k.startswith("PYTEST_XDIST_")}, PY=str(py),
                VERACIUM_EVIDENCE_CHILD="1", PYTEST_ADDOPTS="-p no:cacheprovider")


# THE PER-ROW LIMIT (2026-11-30, the owner: "fix the timeout with a measured per-row limit"). Every row used to run
# under one 600 s limit. The two 0028 as-of rows each take minutes ALONE, and they run beside each other in the
# 4-worker pool, so the margin was thin: the 2026-11-29 local suite (mean 8.9 busy cores) and CI run 46404934164's
# first attempt (py3.14 shard 4/5, 69 min against 53 for the previous green run) both failed on that row alone, with
# every other row clean. So a row whose measured cost is large DECLARES it here, and its limit is
# `_EVIDENCE_TIMEOUT_MARGIN` times that cost, never below the default. The cost is what the row took ALONE (the
# reviewer runs rows one at a time), with where and how it was measured. Rows that share a pytest node share its
# cost, so a row naming a declared row's node must itself be declared:
# test_a_closure_row_that_shares_a_declared_rows_node_declares_its_cost.
_EVIDENCE_DEFAULT_TIMEOUT_S = 600
_EVIDENCE_TIMEOUT_MARGIN = 3
_EVIDENCE_MEASURED_COST_S = {
    # finding id: (seconds alone, where it was measured)
    # Both run the behavioural as-of node, each with a different second node. The box's load rose during the second
    # run, so the gap between the figures is not shown to be the rows' own. Measured one after the other at 4863af9f on 2026-11-30 (16 cores, other seats' runs holding the load at 11 to 14), as
    # the runner launches them: `bash -c "<row>"` with PY, VERACIUM_EVIDENCE_CHILD=1 and its PYTEST_ADDOPTS.
    "0028-R1-3": (445, "alone at 4863af9f, 2026-11-30, load 11.3 at start; '2 passed in 444.38s'"),
    "0028-R3-1": (602, "alone at 4863af9f, 2026-11-30, load 10.8 at start, 14.4 at end; '2 passed in 602.47s'"),
}


def _evidence_timeout(fid: str) -> int:
    """The limit, in seconds, for closure row `fid`: the default, or the margin times the row's declared cost when
    that is larger."""
    declared = _EVIDENCE_MEASURED_COST_S.get(fid)
    if declared is None:
        return _EVIDENCE_DEFAULT_TIMEOUT_S
    return max(_EVIDENCE_DEFAULT_TIMEOUT_S, _EVIDENCE_TIMEOUT_MARGIN * declared[0])


def _evidence_nodes(evidence: str) -> set:
    """The test files and node ids a closure row's command names (`tests/x.py` or `tests/x.py::name[...]`)."""
    try:
        toks = shlex.split(evidence, comments=True)
    except ValueError:
        toks = evidence.split()
    return {t for t in toks if t.startswith("tests/") and ".py" in t}


def _undeclared_sharers(closures, declared) -> list:
    """Rows not in `declared` whose command names a node a declared row runs, or the whole file that node is in."""
    nodes = set().union(*(_evidence_nodes(r[6]) for r in closures if r[3] in declared)) if declared else set()
    files = {n.split("::")[0] for n in nodes}
    return [r[3] for r in closures if r[3] not in declared
            and any(t in nodes or t in files for t in _evidence_nodes(r[6]))]


_SHELL_META = ("|", "&", ";", "<", ">", "`", "$(")


def _collectable(evidence: str) -> bool:
    """Whether an evidence command is ONE simple `$PY -m pytest …` invocation — the only shape the local collect-only
    opt-in may collect instead of run. Parsed as shell (a trailing `# comment` is dropped by shlex), never grepped: a
    `;` inside a comment is not a sequence. Any pipe, list, redirect or substitution in a token runs the row in full."""
    try:
        toks = shlex.split(evidence, comments=True)
    except ValueError:
        return False
    return (toks[:3] == ["$PY", "-m", "pytest"]
            and not any(m in t for t in toks[3:] for m in _SHELL_META))


def test_the_collect_opt_in_collects_only_a_single_simple_pytest_invocation():
    assert _collectable("$PY -m pytest tests/x.py::test_a -q -p no:randomly  # closed against R1; see R2")
    assert _collectable("$PY -m pytest tests/x.py -k 'a and not b'")
    for full in ("$PY -m pytest tests/x.py | grep passed", "$PY -m pytest tests/x.py && echo ok",
                 "$PY -m pytest tests/x.py; true", "$PY -m pytest tests/x.py > out.txt",
                 "$PY specs/evidence/0011/mutant_registry.py", "git show abc -- specs/x.md", "$PY -m pytest 'unterminated"):
        assert not _collectable(full), full


def test_a_collect_only_transcript_is_refused_unless_explicitly_allowed():
    """Both halves of research's condition: the default validate() — the seal's, the archive verifier's, the CLI's —
    refuses a collect-only transcript; only an explicit allow_collect (the local opt-in's own check) passes it; and an
    unknown mode is refused by the schema."""
    import json, pathlib, shutil, tempfile
    root = pathlib.Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(root / "specs"))
    from evidence_transcript import validate
    from closure_findings import CLOSURES
    with tempfile.TemporaryDirectory() as td:
        d = pathlib.Path(td); (d / "specs").mkdir()
        shutil.copy2(root / "specs" / "closure_findings.py", d / "specs")
        rows = [{"spec": c[0], "finding": c[3], "argv": c[6], "cwd": "/x", "exit": 0, "output_sha256": "a" * 64,
                 "duration_ms": 1} for c in CLOSURES if "run_offline.sh" not in c[6]]
        skipped = [f"{c[0]} {c[3]} (launcher — run separately at seal)" for c in CLOSURES if "run_offline.sh" in c[6]]
        base = {"ran": len(rows), "wall_ms": 1, "workers": 1, "skipped": skipped, "commands": rows}
        t = d / "evidence_run.json"
        t.write_text(json.dumps({**base, "mode": "full"}))
        assert validate(t, d / "specs") == []                              # the control: a full transcript validates
        t.write_text(json.dumps({**base, "mode": "collect"}))
        refused = validate(t, d / "specs")
        assert refused and "not evidence of execution" in refused[0], refused
        assert validate(t, d / "specs", allow_collect=True) == []
        for bad in ("partial", "", None, 1):
            t.write_text(json.dumps({**base, "mode": bad}))
            assert any("`mode`" in p for p in validate(t, d / "specs", allow_collect=True)), bad
        t.write_text(json.dumps(base))                                    # absence is not a mode
        assert any("`mode`" in p for p in validate(t, d / "specs", allow_collect=True))


def test_an_evidence_child_is_never_an_xdist_worker_and_the_seam_gate_still_refuses_one():
    """Research's condition on adopting the two-phase parallel suite (2026-10-12): the strip is proved both ways, on
    the one row it exists for. (a) Under an xdist worker's variables the child env carries none of them, and row
    0030-R17-1 runs GREEN. (b) The same row run with the variables the superseded env (`dict(os.environ, ...)`) would
    have passed on is REFUSED by the seam gate with its own message: the strip moves the child out of the condition, it
    does not weaken the gate. The variables are set by hand so this runs in CI, which has no xdist; the real `-n 2`
    refusal is probed by the two-phase runner before every parallel suite."""
    root = Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(root / "specs"))
    from closure_findings import CLOSURES
    rows = [c for c in CLOSURES if c[3] == "0030-R17-1"]
    assert len(rows) == 1, rows
    evidence = rows[0][6]
    assert "test_seam_model_0029_0030_store.py::" in evidence, evidence   # the row still runs the gate's own file
    py = Path(sys.executable)
    worker = dict(os.environ, PYTEST_XDIST_WORKER="gw1", PYTEST_XDIST_WORKER_COUNT="2",
                  PYTEST_XDIST_TESTRUNUID="0" * 32)
    stripped = _evidence_child_env(py, worker)
    kept = [k for k in stripped if k.startswith("PYTEST_XDIST_")]
    assert not kept, kept
    assert (stripped["PY"], stripped["VERACIUM_EVIDENCE_CHILD"]) == (str(py), "1")

    def run(env):
        r = subprocess.run(evidence, shell=True, capture_output=True, text=True, cwd=root, env=env,
                           timeout=_evidence_timeout("0030-R17-1"))
        return r.returncode, r.stdout + r.stderr

    rc, out = run(stripped)
    assert rc == 0, f"(a) the stripped child is not green:\n{out[-3000:]}"
    leaked = dict(worker, PY=str(py), VERACIUM_EVIDENCE_CHILD="1", PYTEST_ADDOPTS="-p no:cacheprovider")
    rc, out = run(leaked)
    assert rc != 0 and "UNSUPPORTED TOPOLOGY" in out, f"(b) the seam gate did not refuse a worker:\n{out[-3000:]}"


def test_every_closure_evidence_command_actually_runs():
    """External round 7, R7-1. Four of the ledger's evidence commands could not
    run as written — three said `python3 -m pytest` and a bare python3 has no
    pytest; one was a grep-for-absence rendered INTO the document it searched,
    so the file supplied its own needle.

    PROCESS §4a asks for openable evidence. A command that does not execute is
    a description of evidence, which is the exact substitution this field
    exists to refuse — so the commands are RUN here rather than eyeballed.

    `$PY` is the reviewer's interpreter (the offline launcher's venv). Commands
    that need the whole suite are skipped when it is absent, and named, so a
    thin environment cannot silently reduce coverage."""
    import os, subprocess, sys, pathlib, pytest
    # RECURSION BOUND. Several evidence commands legitimately invoke
    # `pytest tests/test_spec_gate.py`, which runs THIS test, which runs them
    # again — nesting until the timeout. Measured: the suite went from 27s to
    # 10m44s and this test failed inside itself. The runner marks its children,
    # and a marked child does not re-enter. Depth 1, and the check is still the
    # one that matters: every command runs, once, from the top.
    if os.environ.get("VERACIUM_EVIDENCE_CHILD"):
        pytest.skip("nested evidence run — the parent already executes every "
                    "command exactly once")
    root = pathlib.Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(root / "specs"))
    from closure_findings import CLOSURES

    py = root / ".venv-offline" / "bin" / "python"
    if not py.exists():
        py = pathlib.Path(sys.executable)
    # `-p no:cacheprovider` because concurrency introduces one hazard the
    # reviewer never has: they run these commands ONE AT A TIME, so their
    # children never contend for `.pytest_cache`. Ours now do. Disabling the
    # cache in our runner restores the reviewer's conditions rather than
    # departing from them, and it changes nothing a command asserts.
    #
    # Recorded because it is unresolved: one run failed here with a child
    # reporting a test failure that five subsequent runs — three normal, two
    # under deliberate extra load — did not reproduce, and I no longer have its
    # output. This is the most plausible mechanism I can name, not a diagnosis.
    # CI runs the suite on every push and the transcript now records per-command
    # durations, so a load-induced failure has somewhere to show up.
    env = _evidence_child_env(py)

    # THE LOCAL OPT-IN (2026-10-07; the owner kept the per-commit local full suite and agreed this speed-up, research's
    # conditions). FULL is the default and is what CI, the seal and the reviewer run. A local run may set
    # VERACIUM_EVIDENCE_MODE=collect: a row that is ONE simple `$PY -m pytest …` invocation is COLLECTED (a dead node
    # id or a -k that selects nothing still fails, exit 5); every other row runs in full. The transcript records the
    # mode, and evidence_transcript.validate() refuses a collect-only transcript unless told otherwise, so it can never
    # be sealed. Never inferred from the absence of CI: only this variable, and an unknown value refuses.
    # THE COST THE OPT-IN BUYS ITS SPEED WITH: in collect mode a node that collects but FAILS when run alone is caught
    # by CI or the seal (both FULL), not before the commit.
    mode = os.environ.get("VERACIUM_EVIDENCE_MODE", "full")
    assert mode in ("full", "collect"), f"VERACIUM_EVIDENCE_MODE must be full or collect, not {mode!r}"

    import hashlib, json, signal, time
    from concurrent.futures import ThreadPoolExecutor

    # WHY THIS RUNS CONCURRENTLY, measured rather than assumed.
    #
    # The ledger held 59 runnable commands when this was written and each paid
    # ~6.5s that is almost entirely interpreter start plus importing the project
    # — 1.1s of it `import pytest` alone; serially that was ~6.4 minutes, the
    # bulk of an 8-minute suite. That count is a hand-carried figure and it went
    # stale by a factor of nine before anyone read it against the run (518 ran
    # on 2026-09-18). The CURRENT count, the per-command durations and the wall
    # clock are in specs/generated/evidence_run.json, written by this test —
    # read that, never this comment.
    #
    # The obvious fix was the wrong one. Selecting by NODE ID instead of `-k`
    # saves nothing, because `-k` is not what costs: measured on this tree, the
    # node-id form ran 7.58s against 6.48s for `-k`. The cost is the import,
    # and the only way to stop paying it once per command, in a row, is to stop
    # being in a row.
    #
    # Each command keeps running EXACTLY as written, in its own process, with
    # its own exit code and output digest — the reviewer runs these one at a
    # time and must get what we got. Only the scheduling changes. Results are
    # reassembled in LEDGER ORDER, so the transcript is byte-identical to what
    # a serial run would have produced apart from the durations.
    # THE CAP IS 4, AND 6 WAS MEASURED BEFORE BEING REJECTED (2026-09-18, on the
    # owner's word both ways). When the dev box moved from 4 burstable vCPUs to 8
    # fixed ones the argument for 6 was "the fan-out leaves half the box idle".
    # Measured against a prediction filed first (phase 149.2 s at 4; predicted
    # 85–100 s at 6): the phase went to 132.3 s — parallelism 3.89 -> 5.78, so the
    # workers were used, but serial-equivalent 580 -> 764 s (+32% CPU-seconds),
    # median command 1.33x slower, 218 of 476 slower and none faster, the two
    # 0011 mutant-tree reproductions 67 -> 91 s each. Suite total 677 s against
    # 679–685 s at 4: inside run-to-run noise. The box was never the limiter;
    # contention among the commands is (CPU on the mutant trees, the import
    # cache and SQLite on the rest), so more workers each run slower and the
    # wall becomes the longest command plus drain. A change whose stated reason
    # was falsified and whose gain is inside the noise does not land on the
    # reason. Figures: specs/generated/evidence_run.json for the live run; the
    # cap-4/cap-6 pair and the prediction are in the commit that landed this.
    # The quiet lane is unaffected either way: NEEDS_QUIET runs after the drain.
    workers = min(4, (os.cpu_count() or 2))

    # SOME EVIDENCE MEASURES CONTENTION, so it cannot be measured under
    # contention. The store-concurrency harness times SQLite BUSY behaviour and
    # a deadline; run beside three other interpreters on a four-core box it
    # reported 17/18 and failed the seal. That is not flakiness to be retried
    # away — the command's SUBJECT is timing, so unrelated load changes what it
    # observes, and a green result obtained that way would be worth less than
    # the slow one.
    #
    # These run alone, after the concurrent batch has drained. The property is
    # a fact about what the command measures, not a workaround, so it is named
    # by what it runs rather than by which finding cites it — five closure rows
    # cite this harness today and a sixth must not silently miss the lane.
    NEEDS_QUIET = ("store_concurrency_harness",)

    runnable, quiet, skipped = [], [], []
    # A text-only closure cites its fold with `git show <sha> -- <spec>` (the
    # 0031 and 0030 ledgers, 2026-09-04). That is openable evidence in a git
    # checkout and NOTHING in an sdist export — the offline launcher runs the
    # suite from exactly such a tree, and the 0.19.0 release battery found it
    # red for that reason alone. Outside a checkout those rows are SKIPPED
    # WITH THEIR CAUSE NAMED in the transcript, the same class as the suite's
    # other "not a git checkout" skips; inside one, none may be skipped, so
    # the guard cannot hide a row from CI.
    in_git_checkout = (root / ".git").exists()
    for row in CLOSURES:
        spec, _kind, _rno, fid, _summary, _closed, evidence = row
        # the launcher builds a venv and runs the entire suite: running it from
        # inside the suite would recurse
        if "run_offline.sh" in evidence:
            skipped.append(f"{spec} {fid} (launcher — run separately at seal)")
        elif evidence.lstrip().startswith("git show ") and not in_git_checkout:
            skipped.append(f"{spec} {fid} (history-citing evidence — not a git checkout)")
        elif any(n in evidence for n in NEEDS_QUIET):
            quiet.append((spec, fid, evidence))
        else:
            runnable.append((spec, fid, evidence))
    if in_git_checkout:
        assert not [s for s in skipped if "history-citing" in s], (
            "history-citing rows were skipped inside a git checkout — the guard "
            "must only fire where `git show` cannot run")
    assert quiet, ("no command claims the quiet lane — the harness that "
                   "measures contention was renamed, and it is now being "
                   "measured under load")

    def _execute(item):
        spec, fid, evidence = item
        run_env = env
        if mode == "collect" and _collectable(evidence):
            run_env = dict(env, PYTEST_ADDOPTS=env["PYTEST_ADDOPTS"] + " --collect-only -q")
        limit = _evidence_timeout(fid)
        t0 = time.monotonic()
        # A row past its limit is that row's failure, named with its limit, and the other rows still run and are
        # recorded (exit 124, timeout(1)'s status). It used to raise out of the pool and end the test on the first.
        # Each row is its own session, and a timeout kills the whole group: killing only the shell left the 0028
        # row's grandchildren (its checker and the pytest under it) running, measured 2026-11-30 with every row
        # forced to a 1 s limit, and those orphans would now take cores from the rows still to run.
        p = subprocess.Popen(evidence, shell=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             cwd=root, env=run_env, start_new_session=True)
        try:
            so, se = p.communicate(timeout=limit)
            code, out, note = p.returncode, (so or b"") + (se or b""), ""
        except subprocess.TimeoutExpired:
            os.killpg(p.pid, signal.SIGKILL)
            so, se = p.communicate()
            code, out = 124, (so or b"") + (se or b"")
            declared = _EVIDENCE_MEASURED_COST_S.get(fid)
            note = (f" (timed out after its {limit} s limit: "
                    + (f"{_EVIDENCE_TIMEOUT_MARGIN} x the {declared[0]} s measured {declared[1]})" if declared else
                       "the default; no cost is declared in _EVIDENCE_MEASURED_COST_S)"))
        ms = int((time.monotonic() - t0) * 1000)
        return {
            "spec": spec, "finding": fid, "argv": evidence, "cwd": str(root),
            "exit": code, "duration_ms": ms,
            "output_sha256": hashlib.sha256(out).hexdigest(),
        }, (None if code == 0 else
            f"{spec} {fid}: exit {code}{note}\n    {evidence}\n"
            f"    {out.decode(errors='replace')[-2000:]}")   # 2000, not 200: a 200-char tail named the failing test
                                                               # but not its assertion (0028-R3-1, 2026-11-15)

    wall0 = time.monotonic()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(_execute, runnable))
    results += [_execute(item) for item in quiet]      # alone, machine idle
    wall_ms = int((time.monotonic() - wall0) * 1000)

    # LEDGER ORDER, whatever order they finished in: the transcript must be
    # what a serial run would have produced.
    order = {(spec, fid): i for i, (spec, _k, _r, fid, _s, _c, _e)
             in enumerate(CLOSURES)}
    results.sort(key=lambda r: order[(r[0]["spec"], r[0]["finding"])])
    transcript = [rec for rec, _ in results]
    failures = [f for _, f in results if f]

    # THE TRANSCRIPT IS THE ARTIFACT (external round 11): argv, cwd, exit and an
    # output digest per command. The sealer READS this instead of spawning
    # another pytest to watch this test print a number — that duplication took
    # the suite from 39s to 23 MINUTES and is the reason this file exists.
    # It also answers the reviewer's standing request for an execution record.
    gen = root / "specs" / "generated"
    gen.mkdir(exist_ok=True)
    # `wall_ms` and the per-command `duration_ms` exist so the NEXT round can
    # see what the checks cost without rediscovering it. Every round added a
    # check and no round measured one; a number nobody records is a number
    # nobody defends.
    (gen / "evidence_run.json").write_text(json.dumps(
        {"ran": len(transcript), "wall_ms": wall_ms, "workers": workers, "mode": mode,
         "skipped": skipped, "commands": transcript},
        indent=1) + "\n")

    assert not failures, "closure evidence that does not run:\n  " + "\n  ".join(failures)

    # R12-2's validation happens HERE, against the transcript this test just
    # wrote, and not in a test of its own.
    #
    # It USED to be a separate test that read the live file — and `pytest-
    # randomly` (a dev dependency, shuffling order every run) put the reader
    # before the writer on some seeds, so CI went red intermittently from the
    # round-12 seal onward while every local run happened to order them the
    # other way. Five red runs before I looked, which is the actual lesson: the
    # ledger already recorded that this artifact must not be read by anything
    # taking part in its production, and that rule was applied to the EVIDENCE
    # COMMANDS while a test was left depending on another test to run first.
    #
    # A test that needs a different test to have run is the same defect as an
    # evidence command that reads what the runner writes. The dependency is
    # removed rather than ordered: one test writes the transcript and validates
    # it in the same breath. Presence is still MANDATORY where it matters — the
    # sealer calls validate() directly and the extraction runs
    # specs/evidence_transcript.py inside the archive — so nothing is weakened
    # by this test not existing separately.
    sys.path.insert(0, str(root / "specs"))
    from evidence_transcript import validate as _validate
    problems = _validate(gen / "evidence_run.json", root / "specs", allow_collect=(mode == "collect"))
    assert not problems, ("the transcript this run just produced does not "
                          "validate:\n  " + "\n  ".join(problems))

    slowest = sorted(transcript, key=lambda c: -c["duration_ms"])[:3]
    print(f"\n{len(transcript)} evidence commands ran clean in "
          f"{wall_ms / 1000:.1f}s across {workers} workers "
          f"(serial cost would be {sum(c['duration_ms'] for c in transcript) / 1000:.1f}s); "
          f"slowest: " + ", ".join(f"{c['finding']} {c['duration_ms']}ms"
                                   for c in slowest)
          + f"; skipped: {skipped}")


def _closures():
    root = Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(root / "specs"))
    from closure_findings import CLOSURES
    return CLOSURES


def test_every_declared_evidence_cost_names_one_closure_row_and_raises_its_limit():
    """A declared cost is for one live closure row, says where it was measured, and is large enough to matter: the
    margin times it is above the default, so the row's limit is the measured one. A key left behind by a renamed row,
    or a cost too small to move the limit, would read as a measured limit while the row ran under the default."""
    ids = [r[3] for r in _closures()]
    for fid, (cost, where) in _EVIDENCE_MEASURED_COST_S.items():
        assert ids.count(fid) == 1, f"{fid}: declared a cost but names {ids.count(fid)} closure rows"
        assert type(cost) is int and cost > 0 and where.strip(), (fid, cost, where)
        assert _EVIDENCE_TIMEOUT_MARGIN * cost > _EVIDENCE_DEFAULT_TIMEOUT_S, (fid, cost)
        assert _evidence_timeout(fid) == _EVIDENCE_TIMEOUT_MARGIN * cost, fid
    undeclared = next(f for f in ids if f not in _EVIDENCE_MEASURED_COST_S)
    assert _evidence_timeout(undeclared) == _EVIDENCE_DEFAULT_TIMEOUT_S
    # the limit never falls below the default, whatever is declared
    saved = dict(_EVIDENCE_MEASURED_COST_S)
    try:
        _EVIDENCE_MEASURED_COST_S[undeclared] = (1, "a forged small cost")
        assert _evidence_timeout(undeclared) == _EVIDENCE_DEFAULT_TIMEOUT_S
    finally:
        _EVIDENCE_MEASURED_COST_S.clear()
        _EVIDENCE_MEASURED_COST_S.update(saved)


def test_a_closure_row_that_shares_a_declared_rows_node_declares_its_cost():
    """Rows that run the same pytest node pay the same cost, so declaring one and not the other leaves the second
    under the default: 0028-R1-3 and 0028-R3-1 both run the behavioural as-of node, and both timed out. Matrix: the
    live ledger has no undeclared sharer; dropping either 0028 row from the declarations makes it one; a row naming
    the node's whole file is a sharer; a row naming another node of that file is not."""
    rows = _closures()
    assert _undeclared_sharers(rows, _EVIDENCE_MEASURED_COST_S) == []
    for fid in ("0028-R1-3", "0028-R3-1"):
        assert _undeclared_sharers(rows, {k: v for k, v in _EVIDENCE_MEASURED_COST_S.items() if k != fid}) == [fid]
    behavioural = "tests/test_0028_asof_absence.py::test_the_behavioural_form_runs_the_shipped_asof_tests_under_the_clock"
    declared = {"D": (300, "forged")}
    forged = [("s", "k", 1, "D", "", "", f"$PY -m pytest {behavioural} -q"),
              ("s", "k", 1, "WHOLE-FILE", "", "", "$PY -m pytest tests/test_0028_asof_absence.py -q"),
              ("s", "k", 1, "OTHER-NODE", "", "", "$PY -m pytest tests/test_0028_asof_absence.py::test_x -q"),
              ("s", "k", 1, "SAME-NODE", "", "", f"$PY -m pytest {behavioural} -q -p no:randomly")]
    assert _undeclared_sharers(forged, declared) == ["WHOLE-FILE", "SAME-NODE"]


def test_every_closure_row_runs_under_its_own_limit():
    """The runner and the 0030 seam-row test pass each row's limit from `_evidence_timeout`, never a literal: a
    literal 600 at either call is the defect this table exists to remove, with the table still reading as in force.
    The runner waits in `communicate`, and a timeout there kills the row's whole process group."""
    import ast, inspect, textwrap
    for fn, want in ((test_every_closure_evidence_command_actually_runs, "limit"),
                     (test_an_evidence_child_is_never_an_xdist_worker_and_the_seam_gate_still_refuses_one, None)):
        tree = ast.parse(textwrap.dedent(inspect.getsource(fn)))
        runs = [c for c in ast.walk(tree) if isinstance(c, ast.Call) and any(k.arg == "timeout" for k in c.keywords)]
        assert runs, fn.__name__
        for c in runs:
            t = next(k.value for k in c.keywords if k.arg == "timeout")
            if want:
                assert ast.unparse(t) == want, (fn.__name__, ast.unparse(t))
                assigns = [a for a in ast.walk(tree) if isinstance(a, ast.Assign)
                           and [ast.unparse(x) for x in a.targets] == [want]]
                assert [ast.unparse(a.value) for a in assigns] == ["_evidence_timeout(fid)"], fn.__name__
                assert [ast.unparse(c.func) for c in runs] == ["p.communicate"], fn.__name__
                popen = [c for c in ast.walk(tree) if isinstance(c, ast.Call) and ast.unparse(c.func) == "subprocess.Popen"]
                assert [ast.unparse(k.value) for c in popen for k in c.keywords if k.arg == "start_new_session"] == ["True"]
                assert "os.killpg(p.pid, signal.SIGKILL)" in {ast.unparse(c) for c in ast.walk(tree) if isinstance(c, ast.Call)}
            else:
                assert ast.unparse(t) == "_evidence_timeout('0030-R17-1')", (fn.__name__, ast.unparse(t))


def test_a_returned_verdict_must_declare_what_it_raised():
    """External round 8, R8-1. `raised` was read with `.get(..., [])`, so
    FORGETTING the field was indistinguishable from declaring no findings —
    the reviewer injected a verdict naming R99-1 with no `raised` and the gate
    reported zero problems. Omission is not a declaration."""
    import sys, pathlib, pytest
    root = pathlib.Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(root / "specs"))
    import render_closure

    real = render_closure.review_findings()          # the clean tree must pass
    assert real

    import reviews
    victim = next(r for r in reviews.REVIEWS
                  if r["spec"] in render_closure.TRACKED
                  and not render_closure._is_sent(r))
    saved = victim.pop("raised")
    try:
        with pytest.raises(ValueError, match="NO `raised` field"):
            render_closure.review_findings()
    finally:
        victim["raised"] = saved


def test_a_returned_verdict_without_raised_is_tracked_deferred_or_before_the_rule():
    """A returned external verdict recorded with no `raised` names its findings only in prose, where no gate reads them.
    From the closure-mutant rule's date on, that is allowed only for a spec in render_closure.DEFERRED_RAISED, whose
    declaration is owed at its implementation fold (and a TRACKED spec must declare, R8-1). Matrix: a planted untracked
    row after the date refuses; the same row before the date, or for a deferred spec, passes."""
    import sys, pathlib, importlib
    root = pathlib.Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(root / "specs"))
    import render_closure, reviews
    importlib.reload(render_closure)
    import importlib.util
    cm = importlib.util.spec_from_file_location("cm_rule_date", root / "tests" / "test_closure_mutants.py")
    cm_mod = importlib.util.module_from_spec(cm)
    cm.loader.exec_module(cm_mod)
    rule_date = cm_mod.RULE_DATE   # one definition: the closure-mutant rule's own

    def offenders(rows, deferred):
        return [(r["spec"], r["round"], r["date"]) for r in rows
                if r["kind"] == "external" and not render_closure._is_sent(r) and "raised" not in r
                and r["date"] >= rule_date and r["spec"] not in render_closure.TRACKED and r["spec"] not in deferred]

    assert not offenders(reviews.REVIEWS, render_closure.DEFERRED_RAISED), offenders(
        reviews.REVIEWS, render_closure.DEFERRED_RAISED)
    planted = dict(spec="0099", round=1, kind="external", date=rule_date, verdict="RETURNED: R1-01")
    assert offenders([planted], {}) == [("0099", 1, rule_date)]
    assert not offenders([{**planted, "date": "2026-10-09"}], {})
    assert not offenders([planted], {"0099": "a reason"})
    assert not offenders([{**planted, "raised": []}], {})
    assert not offenders([{**planted, "verdict": "SENT (a package)"}], {})
    for spec, why in render_closure.DEFERRED_RAISED.items():
        assert spec not in render_closure.TRACKED, f"{spec} is both TRACKED and DEFERRED_RAISED"
        assert why.strip(), f"{spec}: a deferral states its reason"


def test_a_deferred_spec_cannot_reach_implementation_acceptance():
    """The DEFERRED_RAISED promise, made a refusal: a spec whose implementation has been accepted has had its
    implementation fold, and that fold declares its raised ids and moves it to TRACKED. One still deferred has skipped
    that step. Acceptance is read from BOTH carriers, because a status cell has lagged its verdict before: the Decision
    cell and every returned external verdict row of the spec in specs/reviews.py, in either word order and any case
    ("IMPLEMENTATION ACCEPTED", 0041's and 0043's Decision cells; "ACCEPTED — THE IMPLEMENTATION", 0043's verdict row).
    Matrix (research's RR-02 mutants, and the design-only controls): each form refuses in each carrier; "ACCEPTED —
    DESIGN" does not."""
    import sys, pathlib, importlib, re
    root = pathlib.Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(root / "specs"))
    import render_closure, reviews
    importlib.reload(render_closure)
    DECISION = re.compile(r"^\| \*\*Decision \+ date\*\* \|(.*)$", re.M)
    IMPL = re.compile(r"IMPLEMENTATION\W+ACCEPTED|ACCEPTED\W+(?:THE\s+)?IMPLEMENTATION", re.I)
    # FAILS CLOSED ON PROSE: design-acceptance text must not put "implementation" directly after ACCEPTED ("ACCEPTED; implementation
    # checks remain owed" reads as implementation acceptance and refuses). Write "ACCEPTED on <scope> (… checks remain owed".

    def implementation_accepted(spec, text, rows):
        m = DECISION.search(text)
        assert m, f"{spec}: no Decision cell"
        return bool(IMPL.search(m.group(1))) or any(
            IMPL.search(r["verdict"]) for r in rows
            if r["spec"] == spec and r["kind"] == "external" and not render_closure._is_sent(r))

    for spec in render_closure.DEFERRED_RAISED:
        (path,) = (root / "specs").glob(f"{spec}-*.md")
        assert not implementation_accepted(spec, path.read_text(), reviews.REVIEWS), (
            f"{spec} records its implementation accepted but is still in DEFERRED_RAISED: declare its raised ids in "
            f"specs/reviews.py, write their closure rows, and move it to TRACKED")
    design = "| **Decision + date** | **ACCEPTED — DESIGN 2026-10-12** (external round 2) |\n"
    verdict = dict(spec="0099", round=2, kind="external", date="2026-10-12", verdict="🏁 ACCEPTED — DESIGN (v3.3)")
    assert not implementation_accepted("0099", design, [verdict])
    for form in ("**IMPLEMENTATION ACCEPTED 2026-11-01**", "ACCEPTED — IMPLEMENTATION", "implementation accepted",
                 "🏁 ACCEPTED — THE IMPLEMENTATION"):
        assert implementation_accepted("0099", design.replace(" |\n", f". {form} |\n"), [verdict]), form
        late = dict(verdict, round=3, verdict=form)
        assert implementation_accepted("0099", design, [verdict, late]), f"verdict row: {form}"
    # a SENT row naming the words is a dispatch, not an acceptance
    sent = dict(verdict, round=3, verdict="SENT (the implementation round; ACCEPTED — IMPLEMENTATION is what it asks)")
    assert not implementation_accepted("0099", design, [verdict, sent])

def test_the_rendered_finding_count_comes_from_raised_not_the_legacy_field():
    """R8-1's other half: the column is labelled "findings raised" and was fed
    by the legacy `findings=`, which disagrees with `raised` in four rows. The
    displayed number now comes from the structure it claims to show."""
    import sys, pathlib, re
    root = pathlib.Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(root / "specs"))
    import reviews, render_closure

    disagree = [r for r in reviews.REVIEWS
                if "raised" in r and r.get("findings") != len(r["raised"])]
    assert disagree, ("this regression is pointless if no row disagrees — if "
                      "the legacy field has been reconciled, delete this test")
    block = render_closure.render(disagree[0]["spec"])
    row = [l for l in block.splitlines()
           if l.startswith(f"| {disagree[0]['kind']} {disagree[0]['round']} (verdict)")]
    assert row, f"no rendered row for {disagree[0]['spec']} {disagree[0]['round']}"
    shown = row[0].split("|")[3].strip()
    assert shown == str(len(disagree[0]["raised"])), (
        f"the rendered count is {shown}, the legacy field is "
        f"{disagree[0]['findings']}, and `raised` has "
        f"{len(disagree[0]['raised'])} — the column must show the structure")


def test_the_extraction_check_list_matches_the_sealer_registry():
    """External round 9, R9-1. Both package carriers claimed the sealer reran
    "both harnesses and both verifiers from the EXTRACTED archive". It ran the
    two harnesses; the verifiers ran before the archive existed, against the
    build tree — the reviewer traced the subprocesses.

    The claim was the better one, so the code moved to meet it. This binds the
    carrier's list to the sealer's registry: the header carries a token the
    sealer fills FROM `EXTRACTION_CHECKS`, and the sealer aborts if it runs
    anything else. A description of what a tool does, maintained separately
    from the tool, is the defect this whole review has been about."""
    import sys, pathlib
    root = pathlib.Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(root / "specs"))
    import seal_package

    # R11-1: the FULL normalised argv, pinned. The previous version accepted
    # any command whose text contained the right words, and
    # `python -c "pass # verify_collected COLLECTED"` passed it. Every entry
    # now ends in a FILE whose behaviour is fixed by its own source.
    def norm(cmd):
        # the interpreter is part of what the label promises: an entry run
        # by the shell is a different thing from one run by python, and
        # collapsing both to "python" would let a registry entry advertise
        # a command it does not run. (PACKAGE-M18-1 added the first
        # non-python entry — the launcher, which is a bash script.)
        head = "python" if cmd[0] == sys.executable else cmd[0]
        return (head,) + tuple(cmd[1:])

    names = [n for n, _ in seal_package.EXTRACTION_CHECKS]
    assert len(names) == len(set(names)), f"duplicate check names: {names}"

    required = {
        "vector_harness.py":
            ("python", "specs/evidence/0022/vector_harness.py"),
        "store_concurrency_harness.py":
            ("python", "specs/evidence/0022/store_concurrency_harness.py"),
        "verify_extracted.py collected":
            ("python", "specs/verify_extracted.py", "collected"),
        "verify_extracted.py reconcile":
            ("python", "specs/verify_extracted.py", "reconcile"),
        "evidence_transcript.py (validate the shipped transcript)":
            ("python", "specs/evidence_transcript.py"),
        # Round-14 standing feedback (A1): the candidate patch verified by
        # applying to a temp copy and running the patched file's OWN
        # runner — the wrapper-vs-runner mismatch, mechanically closed.
        "verify_a1_patch.py (apply + own-runner the A1 candidate)":
            ("python", "specs/verify_a1_patch.py"),
        "validate_baseline.py (recompute the 4:1 result offline)":
            ("python",
             "specs/evidence/0024/baseline/validate_baseline.py"),
        "render_closure.py --check":
            ("python", "specs/render_closure.py", "--check"),
        "render_operation.py --check":
            ("python", "specs/render_operation.py", "--check"),
        # R16-2: the lessons carrier was verified in the build tree and NOWHERE
        # in the archive, so a block appended after the build was invisible to
        # the only verification the reviewer receives.
        "review_lessons.py --check":
            ("python", "specs/review_lessons.py", "--check"),
        # R17-1: identity is structured data now, and the record is verified
        # from the extraction like every other generated carrier.
        "package_identity.py (the record agrees with reviews.py)":
            ("python", "specs/package_identity.py"),
        # C-plus (COLLECTED_HEADER_DESIGN §5): the header record, the
        # whole-file equation, and the witnesses — from the extraction.
        "verify_extracted.py header":
            ("python", "specs/verify_extracted.py", "header"),
        # PACKAGE-M18-1: the qualified suite runs where the REVIEWER runs
        # it — inside the extracted archive — and a red run refuses the
        # seal. This is 0022 R9-1 (the finding this very test was written
        # for) recurring in the one carrier that fix did not reach: the
        # launcher ran at cwd=ROOT, measuring the build tree, while the
        # header presented the number as the package's.
        "the qualified suite, from the EXTRACTED archive (PACKAGE-M18-1)":
            ("bash", "specs/evidence/offline/run_offline.sh"),
    }
    got = {n: norm(c) for n, c in seal_package.EXTRACTION_CHECKS}
    assert set(got) == set(required), (
        f"the extraction registry is {sorted(got)}, expected {sorted(required)}")
    for label, argv in required.items():
        assert got[label] == argv, (
            f"{label} runs {got[label]}, not {argv} — the carrier advertises "
            f"the LABEL, so the label must name the command that runs")
    for label, argv in got.items():
        assert "-c" not in argv, (
            f"{label} uses an inline -c program; R11-1 showed those can only "
            f"be checked by inspecting their source text, which a comment "
            f"defeats. Use a named script.")

    header = (root / "specs" / "package" / "collected_header.txt").read_text()
    assert "__EXTRACTED__" in header, (
        "the header must carry the token the sealer fills from the registry — "
        "a hand-written list is what R9-1 found overstating the checks")


def test_corrupting_the_packaged_collected_makes_the_extraction_refuse():
    """External round 11, R11-1's behavioural mutation, run rather than
    described.

    The previous version of this test substituted a no-op COMMAND and checked
    that a SOURCE-INSPECTING assertion caught it — which the reviewer defeated
    with `python -c "pass # verify_collected COLLECTED"`. Inspecting a string
    proves nothing about what runs.

    So this corrupts the packaged carrier and requires the extraction verifier
    to REFUSE. It exercises the real script, on real files, exactly as the
    sealer runs it from an extracted archive."""
    import subprocess, sys, pathlib, shutil, tempfile
    root = pathlib.Path(__file__).resolve().parent.parent
    live_rs = root / "COLLECTED_pytest_rs.txt"
    live_col = root / "COLLECTED.txt"

    with tempfile.TemporaryDirectory() as td:
        d = pathlib.Path(td)
        shutil.copytree(root / "specs", d / "specs",
                        ignore=shutil.ignore_patterns("archives", "__pycache__"))
        # a MINIMAL sealed pair: whatever the tree currently has, or a stub
        if live_col.exists() and live_rs.exists():
            shutil.copy2(live_col, d / "COLLECTED.txt")
            shutil.copy2(live_rs, d / "COLLECTED_pytest_rs.txt")
        else:
            sys.path.insert(0, str(root / "specs"))
            import skip_inventory as S
            rs = "1 passed, 0 skipped in 0.1s\n"
            (d / "COLLECTED_pytest_rs.txt").write_text(rs)
            (d / "COLLECTED.txt").write_text(
                "head\n" + S.BEGIN_MARKER + "\n" + S.render(rs) + "\n"
                + S.END_MARKER + "\n")

        script = d / "specs" / "verify_extracted.py"
        clean = subprocess.run([sys.executable, str(script), "collected"],
                               cwd=d, capture_output=True, text=True)
        assert clean.returncode == 0, (
            f"the verifier must PASS on the intact carriers first, else the "
            f"mutation proves nothing: {clean.stderr}")

        # CORRUPT the packaged carrier — one byte inside the generated block
        col = d / "COLLECTED.txt"
        text = col.read_text()
        marker = text.index("<!-- GENERATED:skip-inventory -->")
        col.write_text(text[:marker + 40] + "CORRUPTED" + text[marker + 40:])

        dirty = subprocess.run([sys.executable, str(script), "collected"],
                               cwd=d, capture_output=True, text=True)
        assert dirty.returncode != 0, (
            "the extraction verifier ACCEPTED a corrupted COLLECTED.txt — "
            "R11-1's point: the check must bind behaviour, not spelling")
        assert "verify_collected FAILED" in dirty.stderr, dirty.stderr


def test_the_sealed_environment_drops_the_recursion_marker():
    """External round 11, R11-2. `measure()` copied all of os.environ and
    overrode two keys. With VERACIUM_EVIDENCE_CHILD=1 in the shell, the
    evidence runner SKIPS — and the sealer still generated "all N evidence
    commands ran", because that number came from the closure ledger's length
    rather than from execution. The skip is inventoried, so reconciliation
    would not have rejected it either: a sealed package could assert an
    execution that had been silently switched off.

    The sealing environment is an allowlist now. This pins the two properties
    that matter: the recursion marker cannot survive it, and no VERACIUM_*
    flag can."""
    import os, sys, pathlib
    root = pathlib.Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(root / "specs"))
    import seal_package

    saved = dict(os.environ)
    try:
        os.environ["VERACIUM_EVIDENCE_CHILD"] = "1"
        os.environ["VERACIUM_ROBUSTNESS"] = "1"
        os.environ["VERACIUM_SOMETHING_NEW"] = "1"
        env = seal_package.sealed_env(PYTHONPATH="src")
        assert "VERACIUM_EVIDENCE_CHILD" not in env, (
            "the recursion marker survived the sealing environment — it turns "
            "the evidence runner into a skip while the claim stands")
        leaked = [k for k in env if k.startswith("VERACIUM_")
                  and k != "VERACIUM_FORBID_NETWORK"]
        assert not leaked, f"VERACIUM_* flags leaked into sealing: {leaked}"
        assert "PATH" in env and env["PYTHONPATH"] == "src"
    finally:
        os.environ.clear()
        os.environ.update(saved)


def test_a_counterfeit_or_missing_transcript_is_rejected():
    """R12-1 and R12-2's adversarial cases, run rather than described: the
    reviewer DELETED the transcript from an archive and it still passed, and
    fabricated a zero-record one that satisfied every count check."""
    import json, pathlib, shutil, sys, tempfile
    root = pathlib.Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(root / "specs"))
    from evidence_transcript import (validate, REL_PATH, TOP_SCHEMA,
                                     COMMAND_SCHEMA)

    with tempfile.TemporaryDirectory() as td:
        d = pathlib.Path(td)
        (d / "specs").mkdir()
        shutil.copy2(root / "specs" / "closure_findings.py", d / "specs")

        # (a) DELETED — the R12-1 archive mutation
        assert validate(d / REL_PATH, d / "specs"), (
            "a missing transcript must be rejected")

        # (b) COUNTERFEIT — the R12-2 fabrication
        t = d / "evidence_run.json"
        t.write_text(json.dumps({"ran": 40, "skipped": [], "commands": []}))
        assert validate(t, d / "specs"), (
            "the reviewer's literal counterfeit must be rejected")
        # ...and the PROPERTY it was written to prove, kept alive as the schema
        # grows: a schema-complete transcript with zero records still cannot
        # claim a count. Without this, extending the schema would silently
        # retire R12-2's finding — the counterfeit would be refused for a
        # missing field and the "a number is not evidence" check would never
        # run again.
        t.write_text(json.dumps({"ran": 40, "wall_ms": 1, "workers": 1, "mode": "full",
                                 "skipped": [], "commands": []}))
        problems = validate(t, d / "specs")
        assert problems, "the counterfeit transcript must be rejected"
        assert any("command records" in p for p in problems), problems

        # (c) R13-1: FIELD VALUES, not just presence. `exit: false` passed
        # because in Python False == 0; a 64-character non-hex string passed a
        # length check; and `cwd: null` passed a presence check. A full-length
        # transcript of every ledger row, entirely fabricated, was accepted.
        from closure_findings import CLOSURES
        rows = [{"spec": c[0], "finding": c[3], "argv": c[6],
                 "cwd": None, "exit": False, "output_sha256": "x" * 64,
                 "duration_ms": 1}
                for c in CLOSURES if "run_offline.sh" not in c[6]]
        skipped = [f"{c[0]} {c[3]} (launcher — run separately at seal)"
                   for c in CLOSURES if "run_offline.sh" in c[6]]
        t.write_text(json.dumps({"ran": len(rows), "wall_ms": 1, "mode": "full",
                                 "workers": 1, "skipped": skipped,
                                 "commands": rows}))
        problems = validate(t, d / "specs")
        assert problems, ("a transcript with null cwds, boolean exits and "
                          "non-hex digests must be rejected")
        # assert on the FIELD reported, not on prose: the round-14 schema
        # rewrite changed every message, and a regression pinned to wording
        # fails for the right fix as loudly as for a regression
        assert any("`exit`" in p for p in problems), problems
        assert any("`output_sha256`" in p for p in problems), problems
        assert any("`cwd`" in p for p in problems), problems

        # (d) R14-1: THE COERCIONS THE LANGUAGE PERFORMS SILENTLY. Round 13
        # typed three fields; three MORE cells were still coercible —
        # `ran: 45.0` (45.0 == 45), a 64-digit JSON INTEGER digest surviving
        # `str()` before the hex regex, and a duplicated `skipped` entry
        # vanishing into a set. The reviewer applied all three at once and
        # repacked an archive the verifier accepted.
        clean_rows = [{"spec": c[0], "finding": c[3], "argv": c[6],
                       "cwd": "/x", "exit": 0, "output_sha256": "a" * 64,
                       "duration_ms": 1}
                      for c in CLOSURES if "run_offline.sh" not in c[6]]
        combined = {"ran": float(len(clean_rows)), "wall_ms": 1, "mode": "full",
                    "workers": 1, "skipped": skipped * 2,
                    "commands": [dict(r, output_sha256=int("1" * 64))
                                 for r in clean_rows]}
        t.write_text(json.dumps(combined))
        problems = validate(t, d / "specs")
        assert problems, "the combined R14-1 mutation must be rejected"
        assert any("`ran`" in p for p in problems), problems

        # each coercion alone, so a partial fix cannot hide behind the others.
        #
        # EXTERNAL ROUND 15 (R15-1) CHANGED THE SHAPE OF THIS TEST. The list
        # below was hand-enumerated, so it covered exactly the attacks that had
        # already been made: every entry mutated a COMMAND field, and none
        # added an undeclared key to the object HOLDING the commands. The
        # closedness the schema advertised was therefore untested one level up,
        # and `{"undeclared_top_level": "accepted"}` rode through validate(),
        # the archive verifier, and a repacked archive.
        #
        # A hand list can only replay the attacks already suffered. So the
        # matrix below is DERIVED FROM THE SCHEMA: every declared field of
        # every level gets a cross-type mutation, and every level with keys
        # gets an undeclared-key mutation. The coverage assertion at the end
        # closes the loop — add a field or a level to the schema without a
        # mutation and this test fails, which is the check that did not exist
        # when R15-1 was written.
        clean = {"ran": len(clean_rows), "wall_ms": 1, "workers": 1, "mode": "full",
                 "skipped": skipped, "commands": clean_rows}

        def _cross_type(v):
            """Values of every JSON type the clean value is NOT. Every schema
            check pins an exact type, so all of these must be rejected —
            including `True` for an int field, which is R13-1's attack
            regenerated rather than remembered."""
            bank = [None, True, 7, 4.5, "x", ["x"], {"k": "v"}]
            return [b for b in bank if type(b) is not type(v)]

        def _at_top(doc, field, value):
            return {**doc, field: value}

        def _at_command(doc, field, value):
            head = dict(doc["commands"][0], **{field: value})
            return {**doc, "commands": [head] + doc["commands"][1:]}

        LEVELS = (("top", TOP_SCHEMA, _at_top, "`%s`"),
                  ("command", COMMAND_SCHEMA, _at_command, "`%s`"))
        covered = set()
        for level, schema, place, needle_fmt in LEVELS:
            for field in schema:
                for bad in _cross_type(clean[field] if level == "top"
                                       else clean["commands"][0][field]):
                    doc = place(clean, field, bad)
                    t.write_text(json.dumps(doc))
                    ps = validate(t, d / "specs")
                    assert ps, (f"{level} `{field}` = {bad!r} "
                                f"({type(bad).__name__}) was ACCEPTED")
                    assert any((needle_fmt % field) in x or "missing" in x
                               or "not a JSON object" in x for x in ps), \
                        f"{level} `{field}` = {bad!r}: wrong complaint {ps}"
                covered.add((level, field))

                # and the key REMOVED — a schema that only type-checks present
                # keys is satisfied by an empty object
                doc = place(clean, field, None)
                doc = ({k: v for k, v in doc.items() if k != field}
                       if level == "top" else
                       {**clean, "commands": [
                           {k: v for k, v in clean["commands"][0].items()
                            if k != field}] + clean["commands"][1:]})
                t.write_text(json.dumps(doc))
                assert validate(t, d / "specs"), (
                    f"{level} with `{field}` REMOVED was accepted")

            # R15-1 ITSELF, at every level that has keys: an undeclared key
            doc = place(clean, "undeclared_%s_level" % level, "accepted")
            t.write_text(json.dumps(doc))
            ps = validate(t, d / "specs")
            assert ps, (f"an undeclared {level}-level key was ACCEPTED — "
                        f"R15-1 exactly")
            assert any("undeclared" in x for x in ps), ps
            covered.add((level, "<undeclared key>"))

        # THE COVERAGE CLOSURE: the mutation domain is the schema's domain.
        # This is the assertion whose absence let R15-1 exist — the old list
        # tested what had been attacked, not what was declared.
        expected = {(lvl, f) for lvl, schema, _, _ in LEVELS for f in schema}
        expected |= {(lvl, "<undeclared key>") for lvl, _, _, _ in LEVELS}
        assert covered == expected, (
            f"the mutation matrix does not cover the schema: "
            f"missing {sorted(expected - covered)}")

        # THE REVIEWER'S EXACT ATTACKS, replayed. The matrix above generates
        # cross-type mutations; these are SAME-TYPE near misses no generator
        # would invent, each one an attack that was actually made.
        for name, doc, needle in (
            ("R14-1 float ran", {**clean, "ran": float(len(clean_rows))},
             "`ran`"),
            ("R14-1 int digest", {**clean, "commands": [
                dict(r, output_sha256=int("1" * 64)) for r in clean_rows]},
             "`output_sha256`"),
            ("R14-1 duplicated skipped", {**clean, "skipped": skipped * 2},
             "duplicates"),
            ("R13-1 non-hex 64-char digest", {**clean, "commands": [
                dict(r, output_sha256="x" * 64) for r in clean_rows]},
             "`output_sha256`"),
            ("R13-1 relative cwd", {**clean, "commands": [
                dict(r, cwd="relative/path") for r in clean_rows]}, "`cwd`"),
            ("R14-1 undeclared command field", {**clean, "commands": [
                dict(r, sneaky="x") for r in clean_rows]}, "undeclared field"),
            ("R15-1 undeclared top-level field",
             {**clean, "undeclared_top_level": "accepted"},
             "undeclared top-level"),
        ):
            t.write_text(json.dumps(doc))
            ps = validate(t, d / "specs")
            assert ps and any(needle in x for x in ps), f"{name}: {ps}"

        # and the CLEAN transcript must still pass, or the schema is just a
        # wall — a check that rejects everything passes all its rejection tests
        t.write_text(json.dumps(clean))
        assert not validate(t, d / "specs"), (
            "the schema rejects a well-formed transcript")

        # (e) RECORDS THAT DO NOT MATCH THE LEDGER
        t.write_text(json.dumps({
            "ran": 1, "wall_ms": 1, "workers": 1, "mode": "full", "skipped": [],
            "commands": [{"spec": "0022", "finding": "INVENTED",
                          "argv": "echo hi", "cwd": "/tmp", "exit": 0,
                          "output_sha256": "0" * 64, "duration_ms": 1}]}))
        problems = validate(t, d / "specs")
        assert any("matches no closure row" in p for p in problems), problems


def test_every_k_atom_in_the_closure_ledger_selects_a_test():
    """External round 13, R13-3. R11-2's evidence selected
    `sealed_environment or reports_a_count`, but `reports_a_count` had been
    replaced — so the command reported "1 passed, 80 deselected" and exercised
    only half of what its label claimed. It EXITED 0, so the
    every-command-runs gate was satisfied by a check that had quietly stopped
    covering its own finding.

    A `-k` expression that matches nothing is the sharpest form of this
    review's recurring defect: it passes, it looks like evidence, and it tests
    nothing. Every atom must select at least one test."""
    import re, subprocess, sys, pathlib
    root = pathlib.Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(root / "specs"))
    from closure_findings import CLOSURES

    atoms = set()
    for c in CLOSURES:
        for m in re.finditer(r"-k\s+'([^']+)'|-k\s+(\S+)", c[6]):
            expr = m.group(1) or m.group(2)
            for a in re.split(r"\s+(?:or|and)\s+", expr):
                a = a.strip().strip("()")
                if a:
                    atoms.add(a)
    assert atoms, "no -k atoms found — has the evidence format changed?"

    # ONE COLLECTION, not one per atom. This spawned `pytest --collect-only -k
    # <atom>` for each of the 19 atoms, and collection costs ~6.5s on this tree
    # — almost all of it interpreter start and importing the project — so the
    # gate paid two minutes to ask a question about strings. Collect once, then
    # answer every atom against the same list.
    #
    # THE PROPERTY IS UNCHANGED: `-k <atom>` for a bare atom selects the tests
    # whose node id contains it as a substring, which is exactly the test
    # below. The controls guard the equivalence rather than assuming it — a
    # known-present atom must be found and a deliberately absent one must not,
    # so a collection that returned nothing (or everything) cannot pass this.
    r = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "--collect-only",
         "tests/test_spec_gate.py"],
        cwd=root, capture_output=True, text=True)
    node_ids = [l.strip() for l in r.stdout.splitlines() if "::" in l]
    assert len(node_ids) > 50, (
        f"the single collection returned {len(node_ids)} node ids — too few "
        f"for this file, so every atom below would pass or fail for the wrong "
        f"reason:\n{r.stdout[-400:]}")

    def selects(atom):
        return any(atom in nid for nid in node_ids)

    assert selects("k_atom_in_the_closure"), (
        "the collection does not contain THIS test — the matcher is broken")
    assert not selects("definitely_not_a_test_name_9f3a"), (
        "the matcher claims an absent atom selects something")

    empty = sorted(a for a in atoms if not selects(a))
    assert not empty, (
        f"these -k atoms select NO test, so the evidence citing them exercises "
        f"nothing while exiting 0: {empty}")


def test_no_closure_evidence_reads_an_artifact_the_runner_produces():
    """CLASS 5 of specs/REVIEW_LESSONS.md — self-reference — and the only class
    that had no mechanical gate.

    Evidence commands validated the transcript the evidence runner was WRITING
    as it executed them (external R12-1/R12-2), and I REINTRODUCED it at R13-3
    while repointing a stale selector — the same defect, in the fix for a
    different one. Re-finding a class after fixing its first instance is the
    pattern this gate exists to break.

    An evidence command must not read an artifact whose production it is part
    of. Two forms are forbidden: naming the transcript path directly, and
    selecting a test that reads it."""
    import re, sys, pathlib
    root = pathlib.Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(root / "specs"))
    from closure_findings import CLOSURES
    from evidence_transcript import REL_PATH

    # tests that READ the live transcript — found by source, not by memory
    def _readers(source_text):
        found = set()
        for m in re.finditer(r"^def (test_\w+)\(", source_text, re.M):
            nxt = source_text.find("\ndef ", m.end())
            body = source_text[m.end():nxt if nxt > 0 else len(source_text)]
            # READS THE LIVE FILE, not merely mentions the constant. The
            # counterfeit test imports REL_PATH and writes its own fixtures
            # into a temp dir; flagging it would be this gate committing class
            # 4's mirror — a domain too WIDE — in the fix for class 5.
            if re.search(r"root\s*/\s*REL_PATH|root\s*/\s*[\"']specs[\"']\s*/\s*"
                         r"[\"']generated[\"']", body):
                found.add(m.group(1))
        return found

    # THE DETECTOR'S POSITIVE AND NEGATIVE CONTROLS, on synthetic source.
    # This assertion used to be `len(readers) >= 2` against the real file —
    # "the producer plus at least one genuine reader must be found, or the
    # regex matches nothing". That tied the gate's own validity to the codebase
    # CONTAINING a hazard, so removing the last live reader (the order-dependent
    # transcript test, deleted when pytest-randomly exposed it) broke the gate
    # rather than satisfying it. A control belongs on a fixture, never on the
    # continued existence of the thing being guarded against.
    #
    # The hazard fixture is COMPOSED from fragments instead of written as a
    # literal: spelled out in full, it would make this gate detect ITSELF as a
    # reader, and the ledger row that points at this test would then be flagged
    # for selecting it. Mention-versus-use, which this review has now produced
    # seven times — a docstring counted as a skip site, a finding id read as a
    # citation, a placeholder guard firing on prose about placeholders, a
    # grep-for-absence rendered into the document it searched. The rule that
    # keeps coming back: a checker's own text is inside its domain.
    hazard = "def test_hazard():\n    p = root /" + " REL_PATH\n"
    mention = "def test_safe():\n    x = REL" + "_PATH\n    d / \"f.json\"\n"
    assert _readers(hazard) == {"test_hazard"}, (
        "the reader detector matches nothing — it is vacuous")
    assert _readers(mention) == set(), (
        "the reader detector flags a mere mention — its domain is too wide")

    source = pathlib.Path(__file__).read_text()
    readers = _readers(source)
    producer = "test_every_closure_evidence_command_actually_runs"
    assert producer in source, "the evidence runner was renamed"
    assert producer in readers, (
        "the producer no longer reads the transcript it writes — if the "
        "validation moved out of it, this gate is guarding the wrong function")
    readers.add(producer)          # it WRITES the transcript

    problems = []
    for spec, kind, rno, fid, _s, _c, ev in CLOSURES:
        if "run_offline.sh" in ev:
            continue
        if REL_PATH in ev or "evidence_run.json" in ev:
            problems.append(f"{spec} {fid}: names the transcript path")
        for m in re.finditer(r"-k\s+'([^']+)'|-k\s+(\S+)", ev):
            expr = m.group(1) or m.group(2)
            for atom in re.split(r"\s+(?:or|and)\s+", expr):
                atom = atom.strip().strip("()")
                for reader in readers:
                    if atom and atom in reader:
                        problems.append(
                            f"{spec} {fid}: selects `{atom}` -> {reader}, which "
                            f"reads the transcript the runner is writing")
    assert not problems, (
        "closure evidence that reads an artifact the runner produces:\n  "
        + "\n  ".join(problems))


def _p1_binding_problems(root, artifact, test_file, test_name):
    """P1's binding, PROCESS-R23-1 form: the artifact must be referenced
    INSIDE the named test's own body (AST source segment) — a mention
    anywhere else in the file is the proxy the gate exists to refuse."""
    import ast
    problems = []
    tpath = root / test_file
    if not tpath.exists():
        return [f"matrix file {test_file} does not exist"]
    ttext = tpath.read_text()
    try:
        tree = ast.parse(ttext)
    except SyntaxError as e:
        return [f"matrix file {test_file} does not parse: {e}"]
    fn = next((n for n in ast.walk(tree)
               if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
               and n.name == test_name), None)
    if fn is None:
        return [f"matrix test {test_name} not found in {test_file}"]
    body = ast.get_source_segment(ttext, fn) or ""
    if artifact.name not in body and artifact.stem not in body:
        problems.append(
            f"{test_name}'s BODY never references the artifact by "
            f"filename or module name — the pointer binds an unrelated "
            f"test (PROCESS-R23-1: a mention elsewhere in the file is "
            f"the proxy this binding refuses)")
    return problems


def _p1_sidecar_pointer(root, artifact, reviewed):
    """P1's pointer for REVIEWED bytes (0018 v9's fold, research's design): a directory in `reviewed` may declare its
    files' pointers in MUTATION-MATRIX.txt instead of an in-file comment, because editing reviewed bytes would change
    what was verified. Admitted ONLY while the directory's SHA256SUMS hashes to its pinned value (so editing a file AND
    its SUMS line re-chains nothing: the pin is outside the directory) and the file equals its SUMS line. Returns
    ((test_file, test_name), None) or (None, the reason)."""
    import hashlib, re
    d = artifact.parent
    rel = str(d.relative_to(root))
    if rel not in reviewed:
        return None, "not a reviewed-evidence directory"
    sums = d / "SHA256SUMS"
    if not sums.exists() or hashlib.sha256(sums.read_bytes()).hexdigest() != reviewed[rel]:
        return None, f"{rel}/SHA256SUMS does not hash to its pinned value: the reviewed bytes moved"
    lines = dict((m.group(2), m.group(1)) for m in re.finditer(r"^([0-9a-f]{64})  (?:\./)?(\S+)$", sums.read_text(), re.M))
    if lines.get(artifact.name) != hashlib.sha256(artifact.read_bytes()).hexdigest():
        return None, f"{artifact.name} does not equal its SHA256SUMS line"
    side = d / "MUTATION-MATRIX.txt"
    if not side.exists():
        return None, "no MUTATION-MATRIX.txt"
    m = re.search(rf"^{re.escape(artifact.name)}:\s*(tests/\S+?\.py)::(\w+)\s*$", side.read_text(), re.M)
    if not m:
        return None, f"MUTATION-MATRIX.txt names no matrix for {artifact.name}"
    return (m.group(1), m.group(2)), None


def test_every_evidence_artifact_declares_a_mutation_matrix():
    """P1 (adopted 2026-08-24; claim narrowed at PROCESS-M24-1): every
    checker declares and BINDS its mutation matrix — this gate enforces
    the pointer convention (the matrix test exists and references the
    artifact in its body); the kill evidence is the matrix tests
    themselves, which CI runs. Seven consecutive external rounds were the
    reviewer mutation-testing ONE evidence script at one mutant per
    round — the most expensive way to test a parser. Every evidence
    artifact (specs/check_*.py, specs/verify_*.py, validate_*.py under
    specs/) must carry a `# Mutation-Matrix:` pointer at a NAMED pytest
    test that (a) exists and (b) references the artifact by filename —
    so an artifact cannot ship before its adversarial matrix, and a
    stale pointer at an unrelated test refuses."""
    import pathlib, re
    root = pathlib.Path(__file__).resolve().parent.parent
    # pre-rule artifacts, each covered by an ACCEPTED review surface
    # with its own regressions; enumerated so a NEW file is never
    # silently grandfathered
    GRANDFATHERED = {
        "check_spec_reference.py",   # the CI citation gate; its own
                                     # tests in this file predate P1
        "verify_extracted.py",       # the accepted C-plus extraction
                                     # surface (COLLECTED_HEADER_DESIGN)
        # pre-rule artifacts of ACCEPTED lines, pulled in when the glob
        # widened (0011 own campaign, 2026-08-28): 0020's package verifier
        # ships its own selftest (verify_package_selftest.py IS its
        # matrix), and the wheelset check is the offline launcher's
        # bootstrap guard with the launcher's own transcript as evidence
        "verify_package.py",
        "verify_package_selftest.py",
        "verify_wheelset.py",
    }
    # RECURSIVE on purpose (0011 own campaign): check_* under specs/evidence/
    # was OUTSIDE this domain, so two evidence checkers on a line the
    # reviewer was actively mutation-testing carried no matrix pointer and
    # nothing demanded one — the gate covered the artifacts nobody was
    # attacking and missed the ones under attack.
    # PROCESS-R6-1: the filename convention is a PROXY for "is a checker",
    # and subject_census.py — a validator that had already produced findings
    # in three consecutive rounds — sat outside it because of its name. The
    # convention stays for discovery, and this EXPLICIT registry carries the
    # checkers the convention cannot see; a checker added under any name
    # belongs here or under a matching name, and the reviewer's alternative
    # (a full registry replacing the convention) is the escalation path if
    # this list grows.
    EXPLICIT_ARTIFACTS = [
        root / "specs" / "evidence" / "0011" / "subject_census.py",
        # the offline launcher's two-phase split (2026-11-08): its check decides whether the release battery's suite line
        # covers the whole collection, so it carries a matrix like any checker
        root / "specs" / "evidence" / "offline" / "two_phase.py",
        # specs/0053, the adapter conformance suite: the canonical store comparison verdicts two stores, the checks verdict
        # an adapter family by family, and the mutant row refuses a site that moved: checkers by what they do
        root / "specs" / "evidence" / "0053" / "adapter_conformance" / "canon.py",
        root / "specs" / "evidence" / "0053" / "adapter_conformance" / "checks.py",
        root / "specs" / "evidence" / "0053" / "adapter_conformance" / "mutants.py",
        # specs/0039: a measurement transcript generator, not a checker by
        # name — it produced findings in two external rounds, which is R6-1's
        # test for belonging here
        root / "specs" / "evidence" / "0039" / "answer_shapes.py",
        root / "specs" / "evidence" / "0039" / "answer_shapes_research_instrument.py",
        # the §6a manual-CLI driver: an instrument whose OUTPUT is committed
        # evidence, so it carries a matrix like the other two — its pointer
        # binds the test that re-runs it against the committed transcript
        root / "specs" / "evidence" / "0039" / "manual_cli_driver.py",
        root / "specs" / "evidence" / "0039" / "retention_measurement.py",
        # 0041 round 5: `--check` re-verifies the frozen pre-restriction
        # store against its manifest, which makes it a checker whatever its
        # name says. Registered rather than left to the naming convention:
        # the convention is a PROXY for "is a checker" and this file would
        # have sat outside it for the same reason subject_census.py did.
        root / "specs" / "evidence" / "0041" / "pre_restriction_fixture.py",
        # specs/0042 INV-7: the four-arm decision-trace harness VERDICTS (identical /
        # divergent, the cross-checks) under a name the convention does not see;
        # its matrix drives compare() on fabricated arms and fails it on each mutant
        root / "specs" / "evidence" / "0042" / "inv7_harness.py",
        # specs/0043 tranche 2: the run driver whose OUTPUT is committed evidence (run_report.txt,
        # run_ledger.json) — its exclusion screen, class join and support mapping are the
        # decisions a mutant would move; the matrix drives them on canned inputs
        root / "specs" / "evidence" / "0043" / "run_harness.py",
        # specs/0043 round-9 follow-up: the derived-marker snapshot's `--check` verifies a committed artifact against a
        # fresh derivation, which makes it a checker whatever its name says (0041's fixture precedent above)
        root / "specs" / "evidence" / "0043" / "derived_markers.py",
        # ...and the mechanism mutation table: its `--check` asserts a committed table current and every row good
        root / "specs" / "evidence" / "0043" / "mutation_campaign.py",
        # specs/0047 §4d: the carrier inventory by complement REFUSES an unclassified, stale or undecided render site —
        # a checker whatever its name says; its matrix drives each refusal on a planted source tree
        root / "specs" / "evidence" / "0047" / "carrier_inventory.py",
        # package II's model citations: refuses a §6 row whose "(model Gn)" no mutant of model II answers, and the
        # reverse; its matrix breaks each carrier once
        root / "specs" / "evidence" / "0045" / "model_citations.py",
        # package I's obligation map (R2-08): refuses an unmapped §6 row, a model comparison across time domains, a live
        # edge read on the replay/receipt paths, and a shared 0008am row model II does not answer
        root / "specs" / "evidence" / "0044" / "obligations.py",
        # specs/0048 §2c-ii row 8: the census exits 1 on a confidence write it cannot resolve; row 12's reproductions
        # exit 1 when one stops reproducing. Checkers by what they do, whatever their names say
        root / "specs" / "evidence" / "0048" / "census_0048.py",
        root / "specs" / "evidence" / "0048" / "pin_repro.py",
        # ...and round 2's token tripwire, whose hits a classified snapshot compares: a new one fails the suite
        root / "specs" / "evidence" / "0048" / "tripwire_0048.py",
        # specs/0018 v9 §4j (R2-03): the head-bound census's `--check` refuses any difference from its expectation — a
        # checker whatever its name says; reviewed bytes, so its pointer is the directory's sidecar (REVIEWED_EVIDENCE)
        root / "specs" / "evidence" / "0018-adjacent-rungs" / "dev-model" / "head_bound_census.py",
        # ...and round 2's contract harness, a model of §4 that exits 1 on a surviving or crashed mutant
        root / "specs" / "evidence" / "0048" / "contract_harness_0048.py",
        # the offline launcher's import preflight REFUSES an interpreter missing a measured module, and the list it
        # reads is the trace reader's committed OUTPUT (manual_cli_driver's precedent above): both carry matrices
        root / "specs" / "evidence" / "offline" / "stdlib_preflight.py",
        root / "specs" / "evidence" / "offline" / "stdlib_extensions_from_trace.py",
        # the status index: `--check` refuses a stale STATUS.md, research's blocking-question check imports its row
        # rule, and its first grammar produced a finding (54 question rows unseen, 2026-10-11)
        root / "specs" / "render_index.py",
        # 0013 §5f.1 INV-SA10 (0007 v17 I1): the commit-time gate over the ladder's writes, and its replay
        # comparator — both verdict a tree, so both are checkers whatever their names say (R6-1)
        root / "specs" / "evidence" / "0013" / "sa10_gate.py",
        root / "specs" / "evidence" / "0013" / "sa10_digest.py",
        # ...and its mutation table's runner (0007 I2), whose --check verdicts the table
        root / "specs" / "evidence" / "0013" / "sa10_mutants.py",
        # 0007 §4g.6 4d (I4): the attestation-record writer REFUSES on v19's order, the HEAD binding, fixture marks
        # and the reader's own validators — a checker whatever its name says; its matrix kills each refusal's mutant
        root / "specs" / "attestation_writer.py",
        # ...and I5's attestation jobs: the suite rule REFUSES a job that ran another module set, the job DECIDES a
        # closed outcome, the aggregator refuses a disagreeing key, the constraints check refuses an unpinned or
        # out-of-bound set, and the row generator's --check refuses a stale rows.json — checkers by what they do
        root / "specs" / "attestation_suite.py",
        root / "specs" / "attestation_job.py",
        root / "specs" / "attestation_aggregate.py",
        root / "specs" / "attestation_constraints.py",
        root / "specs" / "evidence" / "attestation" / "gen_rows.py",
        # 0007 I6: INV-SA1–SA12's mutation table, whose --check verdicts the table and the spec-phrase complement
        root / "specs" / "evidence" / "0007" / "sa_mutants.py",
        # 0013 §5f.3: the A1–A16/P1–P3 acceptance matrix's mutation table, whose --check verdicts the table and the
        # spec-phrase complement
        root / "specs" / "evidence" / "0013" / "a_matrix_mutants.py",
    ]
    # REVIEWED evidence, whose bytes must not be edited: directory -> the sha256 of its SHA256SUMS, pinned HERE (outside
    # the directory, so a file and its SUMS line edited together cannot re-chain). A pin moves only by a visible edit to
    # this table. The sidecar only ADDS a pointer: a checker in these directories with neither is refused as anywhere.
    REVIEWED_EVIDENCE = {
        # the round-3 sealed package 0018-adjacent-rungs-round3-review-package (sha256 95aa8f09…), its evidence/ byte for
        # byte: the bytes the external reviewer reproduced
        "specs/evidence/0018-adjacent-rungs/research-v0.3": "be51b7076f4df912c781227a2c878e07f1337d6a02473409c91ab9bc790b5243",
        "specs/evidence/0018-adjacent-rungs/dev-model": "771ac9b4bcba4ec5a61625300c4c974a340e8ab33f58dc4d8a10a831dd3da313",
        # closure/: bytes run by BOTH SEATS for the round-3 closure (veracium-research commits 617a17a3, 4bfedbdd and
        # 657d4bc4), NOT an external round's package; the pin is its SUMS as of the fold commit
        "specs/evidence/0018-adjacent-rungs/closure": "9f5ec7ff39f56c7929620d2f3b781ae58d8ae917a5423056fc3cc94d69091534",
    }
    for f in EXPLICIT_ARTIFACTS:
        assert f.exists(), f"EXPLICIT_ARTIFACTS names a missing file: {f}"
    candidates = sorted(
        list((root / "specs").rglob("check_*.py"))
        + list((root / "specs").rglob("verify_*.py"))
        + list((root / "specs").rglob("validate_*.py"))
        + EXPLICIT_ARTIFACTS)
    assert candidates, "the artifact domain is unexpectedly empty"
    for f in candidates:
        if f.name in GRANDFATHERED:
            continue
        text = f.read_text()
        m = re.search(r"^# Mutation-Matrix:\s*(tests/\S+?\.py)::(\w+)\s*$",
                      text, re.M)
        if m:
            tf, tname = m.group(1), m.group(2)
        else:
            side, why = _p1_sidecar_pointer(root, f, REVIEWED_EVIDENCE)
            assert side, (
                f"{f.name} declares no `# Mutation-Matrix: tests/<file>.py::"
                f"<test>` pointer — no unmutated checker ships (P1); sidecar: {why}")
            tf, tname = side
        problems = _p1_binding_problems(root, f, tf, tname)
        assert not problems, f"{f.name}: " + "; ".join(problems)

    # PROCESS-R23-1's planted mutant, as a self-test: a checker whose
    # pointer names an unrelated test, with the filename mentioned
    # ELSEWHERE in the test file, must refuse — the first gate searched
    # the whole file and passed it
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        troot = pathlib.Path(td)
        (troot / "specs").mkdir()
        (troot / "tests").mkdir()
        art = troot / "specs" / "check_planted.py"
        art.write_text("# Mutation-Matrix: tests/test_x.py::test_unrelated\n")
        (troot / "tests" / "test_x.py").write_text(
            "# check_planted.py is mentioned here, outside any test\n"
            "def test_unrelated():\n    assert True\n")
        probs = _p1_binding_problems(troot, art, "tests/test_x.py",
                                     "test_unrelated")
        assert probs, (
            "the planted unrelated-matrix mutant passed — the binding "
            "reads the file, not the test body (PROCESS-R23-1)")

    # the reviewed-evidence sidecar's planted mutants (research, the 0018 v9 fold): M1 a file != its SUMS line; M2 a file
    # AND its SUMS line edited together (the SUMS no longer hashes to its pin); M3 a checker in neither the sidecar nor
    # an in-file pointer; M4 a sidecar test whose body never names the file. Each must refuse; the honest form must pass.
    import hashlib
    def plant(td, *, edit_file=False, edit_sums=False, side_names=True, test_names=True):
        troot = pathlib.Path(td)
        d = troot / "specs" / "evidence" / "x"; d.mkdir(parents=True)
        (troot / "tests").mkdir()
        art = d / "check_reviewed.py"; art.write_text("print('reviewed')\n")
        sums = f"{hashlib.sha256(art.read_bytes()).hexdigest()}  check_reviewed.py\n"
        (d / "SHA256SUMS").write_text(sums)
        pin = {"specs/evidence/x": hashlib.sha256(sums.encode()).hexdigest()}
        if edit_file:
            art.write_text("print('edited')\n")
        if edit_sums:
            (d / "SHA256SUMS").write_text(f"{hashlib.sha256(art.read_bytes()).hexdigest()}  check_reviewed.py\n")
        (d / "MUTATION-MATRIX.txt").write_text("check_reviewed.py: tests/test_y.py::test_m\n" if side_names else "other.py: tests/test_y.py::test_m\n")
        (troot / "tests" / "test_y.py").write_text("def test_m():\n    " + ("'check_reviewed.py'" if test_names else "pass") + "\n")
        side, why = _p1_sidecar_pointer(troot, art, pin)
        return side and not _p1_binding_problems(troot, art, side[0], side[1])
    for label, kw, want in (("honest", {}, True), ("M1 file edited", {"edit_file": True}, False),
                            ("M2 file and SUMS re-chained", {"edit_file": True, "edit_sums": True}, False),
                            ("M3 no sidecar line", {"side_names": False}, False),
                            ("M4 an unrelated test", {"test_names": False}, False)):
        with tempfile.TemporaryDirectory() as td:
            assert bool(plant(td, **kw)) is want, f"reviewed-evidence sidecar {label}: admitted={not want}"


def _p4_evidence_problem(evidence: str):
    """P4's grammar, PROCESS-R23-1 form: the evidence must INVOKE a
    named pytest test or a named specs/ script — `startswith("$PY")`
    blessed `$PY -c "pass"`, an inline no-op wearing the prefix."""
    import re
    e = evidence.strip()
    if re.match(r"\$PY\s+-m\s+pytest\s+tests/\S+::\w+", e):
        return None
    if re.match(r"\$PY\s+specs/[\w/.-]+\.py(\s|$)", e):
        return None
    return ("must invoke `$PY -m pytest tests/<file>::<test>` or "
            "`$PY specs/<script>.py`")


def test_new_closure_evidence_is_behavioral():
    """P4 (adopted 2026-08-24): closure evidence for NEW findings runs a
    named script or pytest test, never an inline lexical command — a
    grep for a diagnostic string is satisfied by a no-op artifact
    containing the string (EVIDENCE-R17-1, verbatim). DECLARED DOMAIN:
    rows BEYOND the per-line round cutoffs frozen at adoption; the
    historical rows keep their evidence as dispatched. Growing a cutoff
    is a visible diff, never silent."""
    import pathlib, sys
    root = pathlib.Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(root / "specs"))
    import importlib
    import closure_findings
    importlib.reload(closure_findings)
    CUTOFFS = {
        ("0001", "external"): 10, ("0001", "internal"): 1,
        ("0022", "external"): 20, ("0022", "internal"): 21,
        ("0023", "external"): 6, ("0023", "internal"): 2,
        ("0024", "external"): 22,   # A1-R22-1 is the last pre-P4 row
        ("0025", "external"): 11,
        # 0011 and 0026 are DRAFTS — accepted-but-unimplemented is not their
        # state; they are not implemented at all. P4 exists because a grep
        # for a diagnostic string can be satisfied by a no-op artifact
        # CONTAINING that string, which is a real substitution when there is
        # behaviour the evidence could have run instead. For a spec whose
        # folds live only in its own text, the document IS the artifact and
        # reading it is the evidence, not a proxy for it.
        #
        # Bounded deliberately at the rounds that exist: internal 1-2 on each
        # line (0011's round 1 predates P4's 2026-08-24 adoption outright).
        # Round 3 onward is governed, and so is every external round — which
        # is where these specs are going next, and where behaviour will exist
        # to point at. Growing a cutoff is meant to be a visible diff.
        ("0011", "internal"): 2,
        ("0026", "internal"): 2,
        # 0031 (2026-09-04, the ledger written at acceptance after sixteen
        # rounds): rounds 1-4 folded SPEC TEXT — the lattice, the direct
        # bridge, the identity boundary, the digest minting, the retired
        # umbrella — before behaviour existed to point at; their text-only
        # closures cite the fold commit (`git show`), and their mechanism
        # closures already cite pytest nodes. Every round from 5 on is
        # governed and behavioral (the connection-acquisition ladder's
        # permanent batteries). Growing this is a visible diff.
        ("0031", "external"): 4,
        # 0037 (2026-09-07, the ledger written at acceptance after five
        # external rounds in one day): a SPEC WITH NO IMPLEMENTATION — every
        # fold changed spec text and the frozen corpus, never src/. Its
        # text-only closures cite the fold commit (`git show`); its corpus
        # closures already cite pytest nodes in tests/test_0037_corpus_pin.py
        # (the binding, the domain, the golden vector). Implementation is a
        # separate arc, whose closures will be behavioral. Growing this is a
        # visible diff.
        ("0037", "external"): 4,
        # 0007 (2026-11-01, TRACKED entry at the SQLite attestation amendment's acceptance fold): rounds 1-14
        # (2026-08) closed in their own disposition sections (§11-§24) before P4 existed, so their rows OPEN
        # the section; the amendment's rounds 15-19 run pytest nodes, each killed by its closure mutants.
        ("0007", "external"): 14,
        # 0018 (2026-11-08, TRACKED entry at the adjacent rungs' implementation-acceptance fold): its August rounds (external 1-4,
        # internal 1) were folded as spec text before P4 existed, and their rows open the spec's own Review closure rows. The
        # adjacent-rungs rounds (0018 rounds 5-10) run pytest nodes, each killed by its closure table, but for TEXT_ONLY's two.
        ("0018", "external"): 4, ("0018", "internal"): 1,
    }
    # 0030 (2026-09-04, the joint arc's ledger written after acceptance):
    # its text-only closures are NOT prefix-shaped — design/prose findings
    # interleave with mechanism findings (round 1 entirely text: the
    # spec-designated tests do not exist because implementation is coupled
    # to acceptance; then R2 F1/F3/F7/F8 and R3 F5 beside mechanism rows in
    # the same rounds). A round cutoff would silently exempt every
    # mechanism finding in those rounds too. So: a PER-FINDING table,
    # finding id → reason, which keeps exactly the property the cutoff
    # bought (growing it is a visible diff) at finding grain. Every exempt
    # row must STILL cite an openable fold (`git show`), never prose —
    # tests/test_0030_closure_ledger.py holds that and the table's totality.
    TEXT_ONLY = {
        '0030-R1-1': 'both: [F1] The pair cannot reconstruct `EdgeStateAt(known_as_of)` — same-ID ',
        '0030-R1-2': 'both: [F2] Current trust and historical knowledge require two separate state',
        '0030-R1-3': '0029: [F3] 0029\'s event cuts can split an atomic mutation — a cutoff between',
        '0030-R1-4': '0029: [F4] V-TOTAL misses a shipped classification-relevant mutation — four ',
        '0030-R1-5': '0029: [F5] 0029\'s event schema remains unresolved — one `content_digest` col',
        '0030-R1-6': '0030: [F6] 0030\'s exact classifier still does not implement its input contra',
        '0030-R1-7': '0030: [F7] 0030 evaluates hidden records before applying visibility — a hidd',
        '0030-R1-8': '0030: [F8] 0030\'s prior fixes were not swept through every carrier — six rem',
        '0030-R2-1': '0029: [F1] migrated edges still lack reconstructable epoch state (no baselin',
        '0030-R2-3': '0030: [F3] current valid-time and semantic changes do not subtract (snapshot',
        '0030-R2-7': '0030: [F7] datetime normalization is not total (`as_utc(None) -> None` lets ',
        '0030-R2-8': 'both: [F8] 0029 \'digest-only\'/\'one digest\'/data-handling residue; 0030 unkno',
        '0030-R3-5': '0030: [F5] 0030 — the reason×cutoff matrix contradicts rule 8 and V-SUBTRACT',
        # 0028 (2026-09-07, the ledger written at acceptance after seven external
        # rounds, the owner's pause between rounds 1 and 2): a SPEC WHOSE APIs ARE
        # UNWRITTEN — facts_valid_at, read_window and edges_superseding are OWED at
        # implementation, and the reviewer's acceptance says so in those words.
        # Its text-only closures interleave with mechanism closures in the same
        # rounds (the generated §4b table from round 2, the absence proof from
        # round 3, the window transcript from round 3's supplemental, the successor
        # model from rounds 4-6 all cite pytest nodes), so a round cutoff would
        # exempt mechanism rows too; the per-finding form keeps the property at
        # finding grain. Every entry cites the fold commit that landed the text.
        '0028-R1-2': 'known_as_of is unimplementable from the stated fields: invalidated_at is a valid-t',
        '0028-R1-4': 'Chain/arity mechanics undefined: backward supersedes, note-carried absorption links',
        '0028-R1-6': 'The recall baseline is misstated (active_only=False history already flows) and V-D',
        '0028-R1-7': 'The result/gap carriers and the acceptance corpus are not finite',
        '0028-R2-3': 'T > now was declared clamp OR refuse, both conforming — 0011 R1-4\'s unconformable ',
        '0028-R2-4': 'Three of §4b-iii\'s four absorbed-duplicate rows were unreachable (canonical absorp',
        '0028-R2-5': 'The inventory said ten checks where §6 has thirteen',
        '0028-R3-3': 'facts_valid_at promises scoped behaviour without carrying scope',
        '0028-R3-4': 'MCP exposure remained an unresolved product-interface decision',
        '0028-R3-C6': 'Remove the disclosed stale numeral in the v8 history rather than changing it from ',
        '0028-R4-2': 'A second wall-clock exception remained (the current-truth pointer named as the one exempt step)',
        '0028-R4-4': 'MCP remained simultaneously closed and open',
        '0028-R4-5': 'Pointer-walk text still consumed the old list return',
        '0028-R4-M1': 'The orphaned "moot." after the corrected lane statement',
        '0028-R4-M2': 'Several §6 rows described future checks while §6a said every invariant already c',
        '0028-R5-3': 'The reviewer checklist contradicted the cause-free result contract',
        '0028-R5-C1': 'README and §9 claimed a state count (nine) while EXPECTED executed a different one (eight)',
        '0028-R5-C2': 'The model header said supersession is asserted when the reason equals only correc',
        '0028-R5-C3': 'The test and model headers still described a fixed state count (six) for a builder of more',
        '0028-R5-C4': '§6a said nineteen invariants and then "no count is stated here, deliberately"',
        '0028-R6-1': '§4b\'s outcome definition still required a cause for every INDETERMINATE, contradi',
        '0028-R6-C1': '§9 carried a malformed duplicated phrase (the round-5 "no count" replacement fused',
        '0028-R6-C2': 'The model\'s introduction called itself "the design v11 specifies" while its querie',
        # 0038 (2026-09-08, the ledger written at acceptance after four external rounds in
        # two days): the mechanism closures cite the enforcement tests, the two pin tests
        # and the disposition test by node; the text-only closures below cite the fold
        # commit that landed them — a dependency declaration, restored sections, the
        # protocol note in the reviewer guide, the owner's option-3 ruling, a retracted
        # editorial item, and a claim closed by NARROWING it. Per-finding, as 0030 and 0028.
        '0038-R1-5': '0037 not declared as a dependency',
        '0038-R1-6': 'The full-spec sections omitted for guarded surfaces (§4 field-consumer table, §3b',
        '0038-P1': 'collected_header.json promised by the reviewer guide, absent from the package',
        '0038-R2-1': 'The document says the validation gate passed even though a mandatory condition (bli',
        '0038-R2-4': 'Editorial duplication: the §4 heading appears twice consecutively',
        '0038-R3-3': 'Fidelity of the pseudonymised validation-gate copy to the absent original is not in',
        # 0039 (2026-09-10, the ledger written at acceptance after four external rounds in
        # two days): the mechanism closures cite the answer-shape transcript tests, the §6
        # table gate and the separated pin bindings by node; the text-only closures below
        # cite the fold commit that landed the text — the guarded callback helper, the
        # no-inline-send rule, the digest contract, the record-plus-error choice, the
        # equivalence fixture, the carrier re-derivation and the fixture's API names.
        '0039-R1-2': 'A failing callback can change the operation outcome; the invariant only covered a mi',
        '0039-R1-3': '"Never delays" conflicts with synchronous pre-authorised automatic reporting (a 15-se',
        '0039-R1-4': 'The metadata disclosure contract needs tightening: length + unkeyed digest is not cont',
        '0039-R2-1': 'The primary null/numeric/boolean outcome contradicts itself across §2a, §2c, row P6 an',
        '0039-R2-2': 'The byte-identical callback test is not executable as written — independent ingestion',
        '0039-R2-3': 'Carrier-completeness drift: five passages still describe the superseded three-site / e',
        '0039-R3-3': 'The deterministic fixture pseudocode does not match the shipped API (store.conn, "prim',
        # 0041 (2026-09-17, the ledger written at acceptance after eight external
        # rounds in three days): a SPEC WITH NO IMPLEMENTATION, like 0037 — every fold
        # changed spec text or evidence, never src/. Its text-only closures interleave
        # with behavioural ones INSIDE the same rounds (round 1's carrier inventory is
        # closed by the enumeration script while its six siblings are spec text; round
        # 2's cross-connection finding by a two-connection regression beside six text
        # folds), so a round cutoff would exempt the behavioural rows too. Per-finding,
        # as 0030, 0028, 0038 and 0039. Every entry cites the fold commit that landed
        # the text. The 15 behavioural rows cite pytest nodes and the mutant campaign,
        # and rounds 7-8 are behavioural WITHOUT EXCEPTION — by then the findings were
        # in the evidence layer, where there is behaviour to point at.
        '0041-R1-2': 'clearing the wiki inside the redaction transaction does not prevent its later re',
        '0041-R1-3': 'redacted state and episode handling were underspecified, and the supporting clai',
        '0041-R1-4': 'D4 did not explain how affected supersession receipts are LOCATED: `supersession',
        '0041-R1-5': 'exporting redaction events needed a complete IMPORT contract: record/event bindi',
        '0041-R1-6': 'the scope of dependent content was an open PRODUCT question: §10.1 left consolid',
        '0041-R1-7': "the owner's four decisions had not reached the operative contract consistently —",
        '0041-R2-2': 'the tombstone was not reserved by the stated mechanism — the marker survives `sa',
        '0041-R2-3': 'the five-value reason vocabulary conflicted with existing lifecycle behaviour: a',
        '0041-R2-4': 'import failure row 9 rejected an event with an invalid reason but imported its r',
        '0041-R2-5': 'receipt selection was incomplete for CURRENT-format operations too: a reproduced',
        '0041-R2-6': 'the expanded inventory still lacked a complete treatment map — 64 candidates dis',
        '0041-R2-7': '§11 did not provide a consistent invariant contract: it re-pointed EXISTING iden',
        '0041-R3-2': 'marker, migration and absence handling were still incomplete: §4b left pre-exist',
        '0041-R3-3': 'the corrected reason contract named the WRONG existing vocabulary: a twelve-valu',
        '0041-R3-4': 'the supposedly authoritative sections still disagreed about treatment: rows 21 a',
        '0041-R4-1': 'the marker decisions the README reported as completed were still missing: §4b la',
        '0041-R4-3': '§11.2 still described the reason fields incorrectly: the journal already enforce',
        '0041-R5-2': 'the source-revocation rule changed D1 without recording a replacement decision:',
        '0041-R6-3': 'the source-revocation vocabulary was still marked PROPOSED — `policy`, `subject_',
        # 0042 + 0043 (2026-09-18, the ledgers written at the design-level acceptance after
        # five packages, one line split in two on the owner's ruling at round 2): both are
        # SPECS WITH NO IMPLEMENTATION — every fold changed spec text or evidence, never
        # src/. Text-only closures interleave with behavioural ones inside the same rounds
        # (round 1's counter lifecycle by the trace-diff test beside four amendments that
        # travelled to 0043 at the split; round 3's A5 by a pytest node beside A-0-ter's
        # text), so per-finding, as 0030/0028/0038/0039/0041. Eleven entries are closures
        # where the fold WAS the text; the twelfth, 0043-R2-4, is an acceptance WITH A LIMIT
        # whose evidence must OPEN the limit (§8's relation-quarantined exclusion) rather
        # than run the supplementary check the reviewer called insufficient proof.
        '0042-R1-1': 'the rates and their measurement windows were undefined (§§1, 4B, 5; INV-3/4): th',
        '0042-R1-2': 'the proposed examiner input violated blindness (§4B step 1; INV-6)',
        '0042-R1-3': 'no independent outcome judge and no question-level reference labels (§§3, 4B; IN',
        '0042-R1-6': 'the baseline treatment was unspecified (§4B step 3; INV-5)',
        '0042-R3-1': 'reviewed and declared does not establish installed: with every candidate reviewe',
        '0042-R4-2': 'advisory: consolidating the superseded passages would help prevent old installat',
        '0042-R5-2': 'superseded normative wording still readable as live requirements — the class the',
        '0043-R1-4': 'the baseline lacked a reproducible comparison procedure',
        '0043-R2-4': 'A2, an acceptance WITH A LIMIT: "Accept the examiner view within its stated fixt',
        '0043-R3-7': 'advisory: consolidating the superseded passages would help prevent old timeout w',
        '0043-R3-6': 'A6 residue: the final implementation must capture the baseline at its actual mod',
        '0043-R4-3': 'superseded normative wording still readable as live requirements: the old prompt',
        # 0018's adjacent-rungs arc (2026-11-08): R1-07 was closed by narrowing the claim in the spec text, and C5-02 in the round-6
        # package's stage, outside the tree; its record is the terminal copy under specs/evidence/0018/round-6/.
        '0018-AR-R1-07': 'intermediate schema acceptance did not establish compatibility with older release readers',
        '0018-AR-C5-02': 'the backward-control count was stale: measured before an assertion was added to the file it described',
    }
    offenders = []
    for row in closure_findings.CLOSURES:
        spec, kind, rnd, fid = row[0], row[1], row[2], row[3]
        evidence = row[6]
        if rnd <= CUTOFFS.get((spec, kind), 0):
            continue
        if fid in TEXT_ONLY and evidence.startswith("git show "):
            continue
        if _p4_evidence_problem(evidence):
            offenders.append(f"{spec} {kind} {rnd} {fid}: "
                             f"{_p4_evidence_problem(evidence)} — "
                             f"{evidence[:60]!r}")
    assert not offenders, (
        "closure evidence past the P4 cutoff must run a named script or "
        "pytest test, never an inline command:\n  "
        + "\n  ".join(offenders))

    # PROCESS-R23-1's planted mutant, as a self-test: `$PY -c "pass"`
    # starts with $PY and does nothing — the first gate's startswith
    # accepted it
    assert _p4_evidence_problem('$PY -c "pass"'), (
        "the planted $PY -c mutant passed (PROCESS-R23-1)")
    assert _p4_evidence_problem("$PY -m timeit 1+1"), (
        "a non-pytest -m module passed")
    assert not _p4_evidence_problem(
        "$PY -m pytest tests/test_x.py::test_y -q -p no:randomly"), (
        "a legitimate pytest invocation was refused")
    assert not _p4_evidence_problem("$PY specs/check_a1_carriers.py"), (
        "a legitimate named script was refused")


def test_the_lessons_taxonomy_is_total_and_its_counts_are_generated():
    """External round 15, R15-2. `specs/REVIEW_LESSONS.md` was hand-written: it
    said 39 external findings collapsed into six classes while the six headings
    summed to THIRTY — nine findings had no class and the prose could not show
    it — and it restated a suite duration three carriers in the same package
    measured at 16:45, 15:06 and 1:33.

    A count is a second copy of a list, and this was a count of a list nobody
    had written down. The list exists now (`MECHANISM`), the counts are
    rendered from it, and the drift gate below is what makes that true rather
    than intended. Every mutation the classification could suffer is injected:
    a finding with no class, a class naming a finding that does not exist, a
    class with nothing in it, and a document that has drifted from the source.
    The clean control runs last, because a validator that rejects everything
    passes all its rejection tests."""
    import pathlib, sys
    root = pathlib.Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(root / "specs"))
    import review_lessons as rl

    real_mech, real_classes = rl.MECHANISM, rl.CLASSES
    try:
        # (a) A FINDING WITH NO CLASS — R15-2 itself. Nine of these were live
        # in the shipped document and the prose read as if they were covered.
        victim = sorted(real_mech)[0]
        rl.MECHANISM = {k: v for k, v in real_mech.items() if k != victim}
        problems = rl.validate()
        assert any("NOT classified" in p for p in problems), problems
        assert any(victim[2] in p for p in problems), (
            f"the unclassified finding {victim} must be NAMED, not counted: "
            f"{problems}")

        # (b) A CLASS NAMING A FINDING THAT DOES NOT EXIST — the same defect
        # mirrored: a renamed or deleted closure row leaves a classification
        # behind, and the count stays plausible.
        rl.MECHANISM = {**real_mech, ("0022", 99, "R99-1"): ("proxy", "packaging", "x")}
        assert any("matches no closure row" in p for p in rl.validate()), \
            rl.validate()

        # (c) A CLASS WITH NOTHING IN IT — a taxonomy grows classes to look
        # complete; an empty one is a claim about the world, not an
        # observation of it.
        rl.MECHANISM = real_mech
        rl.CLASSES = real_classes + (("phantom", "t", "r", "m"),)
        rl.CLASS_KEYS = tuple(k for k, *_ in rl.CLASSES)
        assert any("NO finding" in p for p in rl.validate()), rl.validate()
        rl.CLASSES, rl.CLASS_KEYS = real_classes, tuple(
            k for k, *_ in real_classes)

        # (d) AN UNDECLARED CLASS on an otherwise valid entry
        rl.MECHANISM = {**real_mech, victim: ("not-a-class", "packaging", "x")}
        assert any("undeclared class" in p for p in rl.validate()), rl.validate()

        # (e) A CLASSIFICATION WITH NO REASON — the reason is the part that
        # can be argued with; without it the table is an assertion again.
        rl.MECHANISM = {**real_mech, victim: (real_mech[victim][0], "packaging", "   ")}
        assert any("no reason" in p for p in rl.validate()), rl.validate()

        # (f) MALFORMED ENTRIES — R15-1's lesson applied to this module:
        # totality over the KEY SET is not totality. A key set that matches the
        # ledger exactly still admits a value of the wrong shape, and the
        # unpacking loop would then raise instead of reporting — a `--check`
        # gate that crashes has returned no verdict at all.
        for label, mutant in (
            ("a 4-tuple value",
             {**real_mech, victim: (real_mech[victim][0], "packaging", "why", "x")}),
            ("a bare string value", {**real_mech, victim: "domain"}),
            ("a stringified round in the key",
             {**real_mech, (victim[0], str(victim[1]), victim[2]):
              real_mech[victim]}),
        ):
            rl.MECHANISM = mutant
            ps = rl.validate()
            assert ps and any("not (" in p for p in ps), f"{label}: {ps}"

        # and the class rows themselves, at their own level
        rl.MECHANISM = real_mech
        rl.CLASSES = real_classes[:-1] + (("key", "title", "rule"),)
        rl.CLASS_KEYS = tuple(k for k, *_ in rl.CLASSES)
        assert any("class row" in p for p in rl.validate()), rl.validate()
        rl.CLASSES, rl.CLASS_KEYS = real_classes, tuple(
            k for k, *_ in real_classes)
    finally:
        rl.MECHANISM, rl.CLASSES = real_mech, real_classes
        rl.CLASS_KEYS = tuple(k for k, *_ in real_classes)

    # (f) THE DOCUMENT ITSELF — total classification is worth nothing if the
    # shipped block is a stale copy of it. This is the assertion that makes
    # the counts generated rather than merely generatable.
    assert not rl.validate(), rl.validate()
    text = rl.DOC.read_text()
    assert rl.BEGIN in text and rl.END in text, "the generated block is gone"
    shipped = text.split(rl.BEGIN, 1)[1].split(rl.END, 1)[0]
    assert shipped.strip() == rl.render().strip(), (
        "specs/REVIEW_LESSONS.md has drifted from specs/review_lessons.py — "
        "regenerate with `python3 specs/review_lessons.py --write`")

    # and the CLEAN control: the real classification passes, so the gate is
    # not passing by rejecting everything
    assert rl.main(["review_lessons.py", "--check"]) == 0


def test_one_generated_block_verifier_refuses_every_marker_mutation():
    """External round 16, R16-2. `review_lessons.py` located its block with
    `split(BEGIN, 1)` — the FIRST marker pair, with nothing requiring there be
    only one — so an appended second block claiming "999 external findings"
    passed `--check`, the dedicated gate, and full archive verification after
    repacking.

    The defect is not that the parsing was weak. THE STRICT RULE ALREADY
    EXISTED IN THIS REPO: `skip_inventory.verify_collected`, written for 0014's
    round-15 finding, where `split(begin, 1)` accepted exactly this mutation.
    I wrote a second, weaker copy of a verifier that already existed, and the
    copy carried the bug the original was written to fix. An implementation is
    a second copy of a rule and it goes stale the same way a count does.

    So this exercises the ONE implementation both carriers now call, over the
    full mutation domain rather than the mutation that was reported."""
    import pathlib, sys
    root = pathlib.Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(root / "specs"))
    import generated_block as gb

    B, E = "<!-- B -->", "<!-- /B -->"
    body = "one\ntwo"
    good = f"prose\n{B}\n{body}\n{E}\ntail\n"
    gb.verify(good, B, E, body, at_start=False)                    # the CLEAN control, first

    for label, text in (
        ("a duplicated complete block — the reviewer's mutation",
         good + f"{B}\n999 findings\n{E}\n"),
        ("a second OPENING marker only", good + f"{B}\n"),
        ("a second CLOSING marker only", good + f"{E}\n"),
        ("no markers at all", "prose\n"),
        ("the opening marker missing", f"prose\n{body}\n{E}\n"),
        ("the closing marker missing", f"prose\n{B}\n{body}\n"),
        ("end before begin", f"{E}\n{body}\n{B}\n"),
    ):
        with pytest.raises(gb.BlockError):
            gb.verify(text, B, E, body, at_start=False)
        # and the WRITE path must refuse too — regenerating the first block of
        # a duplicated carrier leaves the second one lying, which is how the
        # reviewer's mutation would have survived a `--write`
        with pytest.raises(gb.BlockError):
            gb.replace(text, B, E, body, at_start=False)

    # R19-2: THE ANCHOR, both directions. A carrier that must start at the
    # marker refuses anything above it; one that legitimately carries a header
    # (COLLECTED) must still pass. Neither is a default — both call sites state
    # their policy, because the unstated one is what shipped.
    anchored = f"{B}\n{body}\n{E}\ntail\n"
    gb.verify(anchored, B, E, body, at_start=True)
    for label, text in (("a prepended title", "# What 9999 rounds\n" + anchored),
                        ("a prepended blank line", "\n" + anchored)):
        with pytest.raises(gb.BlockError):
            gb.verify(text, B, E, body, at_start=True)
        # the SAME text is fine for an unanchored carrier — the anchor is the
        # only thing being tested here, not the marker rules
        gb.verify(text, B, E, body, at_start=False)

    # and indenting the marker breaks it for BOTH policies, because it is no
    # longer a standalone line — a different rule, asserted as a different case
    for policy in (True, False):
        with pytest.raises(gb.BlockError):
            gb.verify(" " + anchored, B, E, body, at_start=policy)

    # MARKERS COUNT ONLY AS STANDALONE LINES: prose that mentions one is prose.
    # (Mention-versus-use, which this review has produced seven times.)
    mentioned = f"prose about {B} inline\n{B}\n{body}\n{E}\n"
    gb.verify(mentioned, B, E, body, at_start=False)

    # CONTENT, with no normalization: a boundary newline is a difference
    for label, text in (
        ("stale content", f"{B}\nSTALE\n{E}\n"),
        ("a boundary newline after the opening marker",
         f"{B}\n\n{body}\n{E}\n"),
        ("a boundary newline before the closing marker",
         f"{B}\n{body}\n\n{E}\n"),
    ):
        with pytest.raises(gb.BlockError):
            gb.verify(text, B, E, body, at_start=False)

    # BOTH CARRIERS CALL IT — the point of the fix is that there is no second
    # copy left to drift. Checked by behaviour: each refuses the duplicate.
    import review_lessons as rl
    from skip_inventory import BEGIN_MARKER, END_MARKER, verify_collected
    dup = rl.DOC.read_text() + f"\n{rl.BEGIN}\n\n**999 external findings.**\n\n{rl.END}\n"
    with pytest.raises(gb.BlockError):
        gb.verify(dup, rl.BEGIN, rl.END, "\n" + rl.render() + "\n",
                  at_start=True)
    with pytest.raises(ValueError):     # BlockError subclasses ValueError
        verify_collected(f"{BEGIN_MARKER}\nx\n{END_MARKER}\n{BEGIN_MARKER}\ny\n{END_MARKER}\n")


def test_the_packages_three_identity_carriers_must_agree():
    """External round 16, R16-1. The archive was named v16 while both shipped
    carriers said v15 / ROUND 15: `build_collected(..., version, ...)` received
    the requested version and never used it, so `--version` controlled the
    FILENAME alone and the identity line a reviewer reads first came from a
    hand-edited template.

    Round 4 made the two carriers agree about the COMMIT. Nothing made them
    agree about WHICH PACKAGE THEY ARE. Identity has three carriers here, so
    every one-carrier disagreement is injected below, plus the agreeing
    control — and the templates are asserted to be tokenized, because a
    template that carries a literal version is the defect itself."""
    import pathlib, re, sys
    root = pathlib.Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(root / "specs"))
    from seal_package import identity_problems

    # R17-1 made the identity record the source of the packaged revisions, so
    # the fixtures are built from the GOVERNED package rather than pinned to
    # the round this test was written in — a fixture that names a version the
    # record no longer governs tests nothing about today's seal.
    import package_identity as pid
    LINE = "0022-0023"           # the fixtures below are written in this
    #                              line's names; the record went per-line when
    #                              the 0024-0025 send opened a second line
    V = max(pid.PACKAGES[LINE], key=lambda v: int(v[1:]))
    MEMBERS = {"./" + m for m in re.findall(
        r"(specs/\S+\.md) — [a-z][a-z -]* v", pid.render_candidate_lines(LINE, V))}
    RND = pid.PACKAGES[LINE][V][0]
    STALE = f"v{RND - 1}"
    NAME = f"0022-0023-{V}-20260819T0136Z.tar.gz"
    COL = (f"0022 source revocation (A3a) + 0023 non-revival (A3b) — COUPLED "
           f"round-{RND} external-review package ({V})\nsource commit: abc1234\n"
           f"{pid.render_candidate_field(LINE, V)}\n")
    MAN = f"PACKAGE: 0022-0023-{V} — external ROUND {RND}\nCOMMIT:  abc1234\n"
    assert identity_problems(NAME, COL, MAN, MEMBERS) == [], (
        f"the agreeing case must pass: {identity_problems(NAME, COL, MAN, MEMBERS)}")

    # ONE CARRIER WRONG AT A TIME — including the exact shipped defect
    for label, name, col, man in (
        ("the archive shipped with the PREVIOUS round's carriers (R16-1)",
         NAME, COL.replace(f"round-{RND}", f"round-{RND - 1}").replace(f"({V})", f"({STALE})"),
         MAN.replace(V, STALE).replace(f"ROUND {RND}", f"ROUND {RND - 1}")),
        ("the manifest alone is stale", NAME, COL,
         MAN.replace(V, STALE).replace(f"ROUND {RND}", f"ROUND {RND - 1}")),
        ("the COLLECTED header alone is stale", NAME,
         COL.replace(f"round-{RND}", f"round-{RND - 1}").replace(f"({V})", f"({STALE})"), MAN),
        ("the archive alone is renamed",
         f"0022-0023-v{RND + 1}-20260819T0136Z.tar.gz", COL, MAN),
        ("the round disagrees with the version", NAME,
         COL.replace(f"round-{RND}", f"round-{RND - 1}"), MAN),
        ("the manifest names a different SPEC SET", NAME, COL,
         MAN.replace(f"0022-0023-{V}", f"0022-0099-{V}")),
        ("the manifest has no identity line", NAME, COL, "COMMIT: abc1234\n"),
        ("COLLECTED has no identity line", NAME, "source commit: abc1234\n", MAN),
        ("the archive name carries no version",
         "0022-0023-20260819T0136Z.tar.gz", COL, MAN),
    ):
        assert identity_problems(name, col, man, MEMBERS), f"ACCEPTED: {label}"

    # THE TEMPLATES MUST BE TOKENIZED. Substitution is what makes the identity
    # produced rather than typed, and `refuse_placeholders` already fails the
    # seal on any token that survives — so the only way back to R16-1 is a
    # template with a literal version in it again.
    for rel in ("specs/package/collected_header.txt", "specs/package/manifest.txt"):
        head = (root / rel).read_text().split("\n")[0]
        assert not re.search(r"\bv\d+\b|ROUND\s+\d+|round-\d+", head), (
            f"{rel} carries a LITERAL version/round in its identity line "
            f"({head!r}) — it must be __VERSION__/__ROUND__/__PACKAGE__ and "
            f"substituted at seal (R16-1)")
        assert re.search(r"__(VERSION|ROUND|PACKAGE)__", head), (
            f"{rel} names no identity token")


def test_the_whole_lessons_summary_is_byte_verified_by_check():
    """External round 18, R18-2. The summary above the table was hand-written
    prose guarded by a pytest heuristic that hunted for cardinal words and
    digits. Two things were wrong with that.

    It lived only in this file, so `review_lessons.py --check` — the command
    the ARCHIVE VERIFIER runs, and the only check a reviewer's extraction
    exercises — never saw it. And detecting quantities in natural language is a
    PROXY for the property that matters: the scrubber dropped every four-digit
    number as though all of them were spec ids, so "has not moved in 9999
    rounds" read as clean and both checks passed.

    A proxy for "this prose is what the generator says" is unnecessary when the
    generator can just say it. The whole summary — title, prologue, table,
    derived paragraphs — is generated and byte-verified now, so ANY edit fails,
    quantitative or not, in the tree and in the extraction alike."""
    import pathlib, sys, tempfile
    root = pathlib.Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(root / "specs"))
    import review_lessons as rl

    rendered = rl.render()
    assert rendered.lstrip().startswith("# "), (
        "the TITLE is outside the generated region — it carried a stale count "
        "once already")
    assert "Spec-Status:" in rendered and "## The classes" in rendered, (
        "the prologue is outside the generated region")

    original = rl.DOC.read_text()
    assert rl.main(["review_lessons.py", "--check"]) == 0, "the clean control"

    # EVERY MUTATION BELOW RUNS ON A COPY, never on the shipped document.
    #
    # It used to edit specs/REVIEW_LESSONS.md in place and restore it in a
    # `finally`, which was safe only because nothing else ran at the same time.
    # When the evidence runner became concurrent, this test and the evidence
    # command `$PY specs/review_lessons.py --check` began racing over the same
    # file — one mutating it, the other reading it — and CI failed on exactly
    # that pair (R15-2 and R19-2) in two of five jobs. Class 5 again: a check
    # reading an artifact another check is producing. The fix is not to
    # serialize them; it is to stop sharing the file.
    #
    # It also removes a worse failure mode: a process killed mid-test used to
    # leave a tracked file mutated on disk.

    # THE REVIEWER'S MUTATION, and it must be `--check` that refuses it — not a
    # test, because a test does not ship inside the archive.
    for label, mutant in (
        ("a quantitative sentence inserted mid-prologue",
         original.replace("The findings are not a pile",
                          "The design has not moved in 9999 rounds.\n\nThe "
                          "findings are not a pile", 1)),
        ("a word-form quantity, R17-2's original defect",
         original.replace("The findings are not a pile",
                          "The design has not moved in eight rounds.\n\nThe "
                          "findings are not a pile", 1)),
        ("the title edited", original.replace(
            "# What the external review", "# What fifteen rounds", 1)),
        # R19-2: everything BETWEEN the markers was verified and the text
        # BEFORE the opening marker was not, so a prepended markdown title
        # became the document's title while every check passed. Verifying the
        # block is not verifying the document.
        ("a title PREPENDED above the opening marker",
         "# What 9999 rounds actually found\n\n" + original),
        ("a single blank line prepended", "\n" + original),
        ("a table row edited", original.replace("| 1 | **self-assertion**",
                                                "| 1 | **self-assertions**", 1)),
        ("a derived paragraph edited",
         original.replace("The last finding that required a change",
                          "The last finding that required no change", 1)),
    ):
        assert mutant != original, f"{label}: the mutation did not apply"
        real_doc = rl.DOC
        with tempfile.TemporaryDirectory() as td:
            copy = pathlib.Path(td) / "REVIEW_LESSONS.md"
            copy.write_text(mutant)
            rl.DOC = copy
            try:
                assert rl.main(["review_lessons.py", "--check"]) == 1, (
                    f"--check ACCEPTED {label} — the summary is not "
                    f"byte-verified, which is R18-2")
            finally:
                rl.DOC = real_doc

    assert rl.DOC.read_text() == original, (
        "the shipped document was modified by this test")
    assert rl.main(["review_lessons.py", "--check"]) == 0


def test_the_package_identity_record_governs_every_candidate_carrier():
    """External round 17, R17-1. Round 16 made the package version PRODUCED and
    enumerated three carriers of it. There were five: COLLECTED lines 6-7 name
    each specification's own candidate revision, and those were still template
    literals — so the v17 package shipped saying `draft v16` for both specs
    while its SENT rows described them as v18, and identity verification found
    nothing wrong because it read only the carriers the previous finding had
    named.

    Enumerating the carriers a reviewer NAMED is not enumerating the carrier
    domain. Identity is structured data now, and every carrier is filled from
    it and checked against it."""
    import pathlib, re, sys
    root = pathlib.Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(root / "specs"))
    import package_identity as pid
    from seal_package import identity_problems

    assert pid.validate() == [], pid.validate()

    # R19-1: the member set is REQUIRED, and derived from the record's own
    # rendered paths so the fixture cannot drift from what the generator emits.
    def _members(v):
        return {"./" + m for m in re.findall(
            r"(specs/\S+\.md) — [a-z][a-z -]* v",
            pid.render_candidate_lines("0022-0023", v))}

    LINE = "0022-0023"
    version = max(pid.PACKAGES[LINE], key=lambda v: int(v[1:]))
    MEMBERS = _members(version)
    rnd, cands = pid.PACKAGES[LINE][version]
    specs = "-".join(sorted(cands))
    name = f"{specs}-{version}-20260819T0000Z.tar.gz"
    col = (f"0022 source revocation (A3a) + 0023 non-revival (A3b) — COUPLED "
           f"round-{rnd} external-review package ({version})\n"
           f"source commit: abc1234\n"
           f"{pid.render_candidate_field(LINE, version)}\n")
    man = f"PACKAGE: {specs}-{version} — external ROUND {rnd}\nCOMMIT: abc1234\n"
    assert identity_problems(name, col, man, MEMBERS) == [], (
        f"the agreeing package is refused: {identity_problems(name, col, man, MEMBERS)}")

    # ONE DRAFT LINE AT A TIME — the reviewer's required regression. Each spec's
    # own revision is an identity carrier, so each must be able to fail alone.
    for spec, rev in sorted(cands.items()):
        stale = col.replace(f"{spec}-", f"{spec}-", 1)
        # PACKAGE-R13-1: the status word is DERIVED from Spec-Status now,
        # so the mutation matches any status, not the old draft literal
        stale = re.sub(rf"(specs/{spec}-\S+\.md — [a-z][a-z -]* )v\d+",
                       r"\g<1>v1", col)
        assert stale != col, f"could not mutate {spec}'s candidate line"
        assert identity_problems(name, stale, man, MEMBERS), (
            f"a stale `draft vN` on {spec} ALONE was accepted — R17-1 exactly")

    # and the whole block missing, and a package with no identity row
    assert identity_problems(name, col.split("specs:")[0], man, MEMBERS)

    # EXTERNAL ROUND 20, R20-1: THE FIELD IS THE CARRIER, AND WHERE IT SITS
    # IS PART OF IT. The check asked whether the rendered block occurred
    # ANYWHERE in COLLECTED, so a package could answer `specs: none — this
    # package has no external candidates` on the line a reviewer reads and
    # carry the correct block further down; the contradiction passed every
    # check and the repacked archive verified clean. Presence somewhere
    # stood in for the field's value — the proxy class one level up from
    # where R19-1 closed it.
    import skip_inventory as _si
    field = pid.render_candidate_field(LINE, version)
    lines = pid.render_candidate_lines(LINE, version)
    lie = "specs: none — this package has no external candidates"
    body = f"{_si.BEGIN_MARKER}\ninventory\n{_si.END_MARKER}\n"
    anchored = col + body
    assert identity_problems(name, anchored, man, MEMBERS) == [], (
        "the anchored control must pass: "
        f"{identity_problems(name, anchored, man, MEMBERS)}")
    for label, mutant in (
        ("the reviewer's reproducer: a LIE in the field, the correct "
         "lines appended after the inventory block",
         anchored.replace(field, lie) + lines + "\n"),
        ("a lie in the field, a whole second FIELD appended below",
         anchored.replace(field, lie) + field + "\n"),
        ("the field relocated below the inventory block",
         anchored.replace(field + "\n", "") + field + "\n"),
        ("two specs: fields", anchored + field + "\n"),
        ("the field replaced by a plausible lie", anchored.replace(field, lie)),
    ):
        assert mutant != anchored, f"{label}: the mutation did not apply"
        assert identity_problems(name, mutant, man, MEMBERS), (
            f"ACCEPTED {label} — R20-1")

    assert identity_problems(name.replace(version, "v999"),
                             col.replace(version, "v999"),
                             man.replace(version, "v999"), MEMBERS)

    # EXTERNAL ROUND 18, R18-1: three mutations the record accepted, kept here
    # because each one is a different way for a "structured" record to be
    # untotal over the domain it claims.
    #
    # (b) A DUPLICATE CARRIER. The candidate lines were read with
    # `dict(re.findall(...))`, so a PREPENDED conflicting line collapsed and the
    # later correct value won — R14-1's mechanism (a duplicate vanishing into a
    # set) inside a check written after R14-1.
    dup = col.replace(
        pid.LABEL,
        pid.LABEL + "specs/0022-source-revocation.md — draft v999 "
        "(external candidate)\n" + pid.INDENT, 1)
    assert dup != col
    assert identity_problems(name, dup, man, MEMBERS), (
        "a carrier stating one spec's revision TWICE, with different values, "
        "was accepted — R18-1")

    # (c) CONTINUITY FROM THE BOUND. `FIRST_GOVERNED` was enforced and the run
    # from it was not, so deleting the oldest governed row left the record
    # valid while a governed package went undeclared. A bound is not a domain.
    saved = {k: dict(v) for k, v in pid.PACKAGES.items()}
    try:
        if len(pid.PACKAGES[LINE]) > 1:
            pid.PACKAGES[LINE].pop(f"v{pid.FIRST_GOVERNED[LINE]}")
            assert any("contiguous" in x for x in pid.validate()), (
                f"a gap at the bottom of the governed run was accepted: "
                f"{pid.validate()}")
        pid.PACKAGES.clear()
        pid.PACKAGES.update({k: dict(v) for k, v in saved.items()})
        _top = max(int(v[1:]) for v in saved[LINE])
        pid.PACKAGES[LINE][f"v{_top + 2}"] = (
            _top + 2, {"0022": "v1", "0023": "v1"})
        assert any("contiguous" in x for x in pid.validate()), (
            "a HOLE in the governed run was accepted")
    finally:
        pid.PACKAGES.clear()
        pid.PACKAGES.update({k: dict(v) for k, v in saved.items()})
    assert pid.validate() == [], pid.validate()

    # (a) THE SENT PROSE IS A SECOND COPY of the candidate revisions, and it was
    # unchecked: a row could say `0022 at v999` beside a record saying v19 and
    # validate() returned clean, because it only asked whether the row NAMED
    # the package and the round.
    import reviews
    real = [dict(r) for r in reviews.REVIEWS]
    real_reviews = pid._reviews
    try:
        pid._reviews = lambda: reviews.REVIEWS
        hit = 0
        for r in reviews.REVIEWS:
            if (r["kind"] == "external" and r["verdict"].startswith("SENT")
                    and f"0022-0023-{version}" in r["verdict"]
                    and re.search(r"\b0022 at v\d+", r["verdict"])):
                r["verdict"] = re.sub(r"\b0022 at v\d+", "0022 at v999",
                                      r["verdict"])
                hit += 1
        assert hit, "no SENT row carries a candidate claim to mutate"
        assert any("second copy" in x for x in pid.validate()), (
            f"a SENT row contradicting the identity record was accepted: "
            f"{pid.validate()}")
    finally:
        reviews.REVIEWS[:] = real
        pid._reviews = real_reviews
    assert pid.validate() == [], pid.validate()

    # EXTERNAL ROUND 19, R19-1: THE PATH IS PART OF THE IDENTITY. The check
    # extracted the four-digit spec id and the revision from each candidate
    # line and compared only those, so renaming the PATH kept both correct and
    # every identity check passed — COLLECTED could point the reviewer at a
    # file that does not exist. The fields I chose to extract stood in for the
    # artifact; the block is compared byte for byte against the generator now.
    renamed = col.replace("specs/0022-source-revocation.md",
                          "specs/0022-not-the-shipped-spec.md")
    assert renamed != col
    assert identity_problems(name, renamed, man, MEMBERS), (
        "a renamed candidate PATH with the right id and revision was accepted "
        "— R19-1 exactly")

    # and a path the archive does not carry, which a byte-perfect block cannot
    # rule out on its own
    assert identity_problems(name, col, man, set()), (
        "a candidate path that is not an archive member was accepted (R19-1)")
    for drop in sorted(MEMBERS):
        assert identity_problems(name, col, man, MEMBERS - {drop}), (
            f"a package missing {drop} was accepted (R19-1)")

    # a candidate line OUTSIDE the verified block: the block matching exactly
    # says nothing about what else the carrier says
    stray = col + ("\n" + pid.INDENT + "specs/0022-source-revocation.md — "
                   "draft v99 (external candidate)\n")
    assert identity_problems(name, stray, man, MEMBERS), (
        "a second candidate line outside the block was accepted")

    # THE TEMPLATE MUST NOT CARRY THE LITERALS AGAIN
    header = (root / "specs" / "package" / "collected_header.txt").read_text()
    assert "__CANDIDATES__" in header, (
        "collected_header.txt must fill its candidate field from the identity "
        "record, not carry `draft vN` literals (R17-1)")
    assert "specs:" not in header, (
        "collected_header.txt still carries the `specs:` LABEL — the label and "
        "the lines must be ONE rendered field, or verification can only ask "
        "whether the lines appear somewhere (R20-1)")
    assert not re.search(r"draft v\d+", header), (
        "collected_header.txt carries a literal `draft vN` — that is the "
        "defect, restored")


def test_a_repacked_archive_with_a_relocated_candidate_field_is_refused(capsys):
    """External round 20, R20-1, at the ARCHIVE level — the reviewer asked for
    both a pure-function and a full-repack regression, because the pure
    function is not what shipped: `verify_archive` is.

    The reviewer built a contradictory package — `specs: none ...` on the
    reviewer-facing line, the correct candidate lines appended lower down — and
    the complete extracted-archive verifier accepted it. This repacks the most
    recent sealed archive with that same mutation and requires the verifier to
    REFUSE.

    It skips when no archive is present (they are gitignored, so a clone has
    none), which is the inventoried `no archives present` condition."""
    import pathlib, re, sys, tarfile, tempfile
    root = pathlib.Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(root / "specs"))
    import package_identity as pid
    import seal_package as sp

    archives = sorted((root / "specs" / "archives").glob("*.tar.gz"),
                      key=lambda p: p.stat().st_mtime, reverse=True)
    if not archives:
        pytest.skip("no archives present (they are gitignored; a clone has none)")
    src = archives[0]
    m = re.match(r".+-(v\d+)-\d{8}T\d{4}Z\.tar\.gz$", src.name)
    if not m or m.group(1) not in pid.PACKAGES:
        pytest.skip("the newest archive predates the identity record's domain")
    version = m.group(1)

    with tempfile.TemporaryDirectory() as td:
        d = pathlib.Path(td)
        with tarfile.open(src) as tf:
            tf.extractall(d / "x")
        col_path = d / "x" / "COLLECTED.txt"
        col = col_path.read_text()
        field = pid.render_candidate_field(LINE, version)
        assert field in col, (
            "the sealed archive does not carry the rendered candidate field — "
            "this test would otherwise pass by mutating nothing")

        # THE REVIEWER'S EXACT MUTATION
        lie = "specs: none — this package has no external candidates"
        col_path.write_text(col.replace(field, lie)
                            + pid.render_candidate_lines(version) + "\n")

        repacked = d / src.name
        with tarfile.open(repacked, "w:gz") as tf:
            # FILES ONLY, and non-recursive. Adding directories as well made
            # every child appear twice, so verify_archive refused for
            # `duplicate members` and this test passed WITHOUT the identity
            # check ever running — which is precisely why the refusal reason is
            # asserted below rather than just the refusal.
            for f in sorted((d / "x").rglob("*")):
                if f.is_file():
                    tf.add(f, arcname="./" + str(f.relative_to(d / "x")),
                           recursive=False)

        # the UNMUTATED carriers must pass the same check, or this test could
        # be satisfied by an archive that was already broken. (The control is
        # the pure function, not a second verify_archive: a clean run executes
        # nine extraction subprocesses, and the identity refusal below happens
        # before any of them.)
        man = (d / "x" / "PACKAGE_MANIFEST.txt").read_text()
        with tarfile.open(src) as tf:
            members = set(tf.getnames())
        assert sp.identity_problems(src.name, col, man, members) == [], (
            "the sealed archive's own carriers do not verify — this test would "
            "then prove nothing about the mutation")

        with pytest.raises(SystemExit):
            sp.verify_archive(repacked, ["0022", "0023"])
        # AND FOR THE RIGHT REASON: a seal can abort for many reasons, and a
        # test that accepts any of them would pass while the identity check
        # slept.
        refusal = capsys.readouterr().err
        assert "R20-1" in refusal or "specs:" in refusal, (
            f"the archive was refused, but not by the identity check: "
            f"{refusal[-400:]}")


def test_changed_from_previous_orders_numerically_and_skips_same_version():
    """0025 round 10, R10-2; reshaped round 11, PACKAGE-R11-1. The
    lexicographic selector would diff v11 against v9 and could pick a
    same-version predecessor. Round 11: the SELECTION is a pure helper
    with no git call, so this regression runs in an EXTRACTED review
    package too — the v11 form invoked `git archive` and crashed with
    tarfile.ReadError exactly there, taking the closure-evidence gate
    with it."""
    import sys, tempfile, pathlib
    root = pathlib.Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(root / "specs"))
    import seal_package

    with tempfile.TemporaryDirectory() as td:
        outbox = pathlib.Path(td)
        for n in ("0024-0025-v9-20260821T2210Z.tar.gz",
                  "0024-0025-v10-20260821T2249Z.tar.gz",
                  "0024-0025-v11-20260821T2300Z.tar.gz"):
            (outbox / n).write_bytes(b"placeholder")   # selection reads NAMES
        pick = seal_package._select_prior_archive
        # a v11 seal must pick v10 numerically — not v9 lexicographically —
        # and must EXCLUDE the existing v11 (the same-version reseal case)
        assert pick("0024-0025", "v11", outbox).name.startswith(
            "0024-0025-v10-")
        assert pick("0024-0025", "v12", outbox).name.startswith(
            "0024-0025-v11-")
        # no prior below the current version: None, which the caller turns
        # into the NAMED skip
        assert pick("0024-0025", "v9", outbox) is None
        # a malformed name never matches
        (outbox / "0024-0025-vX-garbage.tar.gz").write_bytes(b"x")
        assert pick("0024-0025", "v12", outbox).name.startswith(
            "0024-0025-v11-")


def test_citation_version_matches_the_released_version():
    """CITATION.cff sat at 0.2.4 through eleven releases — GitHub renders
    it, so every citation carried the wrong version, and the Aug-1 TASKS
    reconciliation had marked it done on PRESENCE alone. A rendered second
    copy of the version needs a gate: this binds it to pyproject's, so a
    release bump that forgets the citation fails the suite instead of
    shipping."""
    import pathlib, re
    root = pathlib.Path(__file__).resolve().parent.parent
    pyproject = (root / "pyproject.toml").read_text()
    released = re.search(r'^version = "([^"]+)"', pyproject, re.M).group(1)
    citation = (root / "CITATION.cff").read_text()
    cited = re.search(r"^version: (\S+)$", citation, re.M).group(1)
    assert cited == released, (
        f"CITATION.cff says {cited}, pyproject says {released} — the "
        f"citation is rendered by GitHub and must move with the release")


# ---------------------------------------------------------------------------
# CITED TEST NODES RESOLVE — the ratchet (2026-09-08; 0025 v14's X14 cited
# four nodes that did not exist, in the fold closing a finding about a cited
# artifact that did not exist: "a spec is not verified until its citations
# are resolved against the thing built").
_CIT_ROOT = Path(__file__).resolve().parent.parent


def _citation_debt():
    import importlib.util
    spec = importlib.util.spec_from_file_location("citation_debt", _CIT_ROOT / "specs" / "citation_debt.py")
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    return mod


def test_accepted_specs_cite_only_test_nodes_that_exist_or_recorded_debt():
    """Every backticked `test_*` name an ACCEPTED spec cites resolves to a
    `def` in tests/ or specs/evidence/, or is in `specs/citation_debt.py` —
    which the live derivation must EQUAL: a new unresolved citation fails
    (fix the spec or declare it), and a citation that starts resolving must be
    removed (the list only shrinks). Drafts are exempt; acceptance is where a
    planned node becomes a claim."""
    mod = _citation_debt()
    assert mod.problems(_CIT_ROOT) == [], "\n".join(mod.problems(_CIT_ROOT))
    # every entry carries a reason from the closed vocabulary
    for spec, entries in mod.CITATION_DEBT.items():
        for name, reason in entries.items():
            assert reason.split(":", 1)[0] in mod.REASONS, (spec, name, reason)
    # THE GRANDFATHER CEILING. GENERATION_SET is derived from CITATION_DEBT at import,
    # so problems()' "reserved for the frozen set" check cannot refuse an entry EDITED
    # INTO THE FILE with the grandfather reason — it is in the set by construction (an
    # ocr review of the v0.21.0 range found the tautology, 2026-09-11). What can refuse
    # it is a number pinned OUTSIDE the module: the grandfather count was 138 when this
    # pin was written and may only fall. Raising the pin is a deliberate act in this
    # file, never a side effect of editing the table.
    UNCLASSIFIED_CEILING = 138
    assert mod.unclassified_remaining() <= UNCLASSIFIED_CEILING, (
        f"{mod.unclassified_remaining()} entries carry unclassified_at_generation, above the "
        f"ceiling of {UNCLASSIFIED_CEILING}: a NEW entry was declared with the grandfather reason")
    assert len(mod.GENERATION_SET) == mod.unclassified_remaining() == mod.UNCLASSIFIED_REMAINING
    # the mutant the tautology admitted: a new pair with the grandfather reason, as if
    # edited into the file — problems() cannot see it once imported; the ceiling can
    import copy
    planted = copy.deepcopy(mod.CITATION_DEBT)
    planted.setdefault("0001", {})["test_planted_grandfather_zzz"] = "unclassified_at_generation"
    assert mod.unclassified_remaining(planted) == UNCLASSIFIED_CEILING + 1 > UNCLASSIFIED_CEILING
    # the mutants: a new key with no reason, a wrong reason, and the frozen
    # reason on an unfrozen pair are each refused by the derivation
    import copy
    saved = copy.deepcopy(mod.CITATION_DEBT)
    try:
        mod.CITATION_DEBT.setdefault("0001", {})["test_planted_zzz"] = "never_written"
        assert any("test_planted_zzz" in p and "now resolves" in p for p in mod.problems(_CIT_ROOT))
        del mod.CITATION_DEBT["0001"]["test_planted_zzz"]
        spec, name = next((s, n) for s, e in saved.items() for n in e)
        mod.CITATION_DEBT[spec][name] = "guessed"
        assert any("outside" in p for p in mod.problems(_CIT_ROOT))
    finally:
        mod.CITATION_DEBT.clear(); mod.CITATION_DEBT.update(saved)


def test_the_citation_derivation_detects_a_planted_name_and_resolves_a_real_one(tmp_path):
    """RULE ZERO: the negative control. A planted nonexistent name in an
    accepted spec is reported; a real def resolves; a draft's planned node
    is not reported."""
    import shutil
    mod = _citation_debt()
    root = tmp_path / "tree"
    (root / "specs").mkdir(parents=True); (root / "tests").mkdir()
    (root / "tests" / "test_x.py").write_text("def test_real_node():\n    pass\n")
    (root / "specs" / "0900-a.md").write_text("Spec-Status: accepted\n\ncites `test_real_node` and `test_planted_zzz` and `tests/test_x.py::test_real_node`\n")
    (root / "specs" / "0901-b.md").write_text("Spec-Status: draft\n\ncites `test_planned_node`\n")
    assert mod.unresolved_by_spec(root) == {"0900": ["test_planted_zzz"]}


# --- the retrospective deadline (PROCESS §3b's carve-out; research's check,
# landed 2026-09-08 on the owner's word "Fix the deadline check first, then
# name the variant"). check_spec_reference.py verifies at COMMIT TIME that a
# security-hotfix commit carries a Spec-Retrospective-Due that parses; nothing
# read the date again, and seven obligations passed their dates in silence.
# Obligations are DERIVED from the commit trailers; a discharge is DECLARED by
# a `Discharges: <sha>` line inside a `## Retrospective` section; a deferral
# needs a future date, a reason and an authoriser; zero obligations is not a
# pass.

def _hermetic_git_env(home) -> dict:
    """The battery's git environment, the same discipline as the `Repo` fixture at the
    top of this file: no global or system gitconfig (a `commit.gpgsign = true` or a
    `core.hooksPath` set on the machine would hang or fail every commit and clone
    below — the 0007 v3 incident), no terminal prompt, fixed identity. An ocr review
    of the v0.21.0 range (2026-09-11) found four env dicts here redirecting HOME but
    still reading /etc/gitconfig, with no timeouts."""
    return {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@x", "GIT_COMMITTER_NAME": "t",
            "GIT_COMMITTER_EMAIL": "t@x", "HOME": str(home), "PATH": os.environ["PATH"],
            "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull,
            "GIT_TERMINAL_PROMPT": "0", "GIT_OPTIONAL_LOCKS": "0"}



def test_the_retrospective_gate_resolves_its_root_from_its_own_file_not_the_cwd(monkeypatch, capsys):
    """Ocr review of v0.21.0 (2026-09-11): `main()` defaulted to `Path.cwd()` and the
    docstring said to run it from `specs/`, where `specs/specs/` is empty — every
    obligation reported outstanding, every SUPERSEDED closure refused, exit 1, all
    from a wrong root that `git -C` still resolved. The root is now the file's parent's
    parent, and the bare invocation from `specs/` equals the explicit-root one."""
    mod = _retrospective_debt()
    assert mod.REPO == _CIT_ROOT                      # needs no git: the root is the file's
    if not (_CIT_ROOT / ".git").exists():
        # the v0.22.0 cut's offline launcher went red HERE (2026-09-12): the bare
        # invocation derives obligations from git history, and a `git archive`
        # tree has none — the same visible skip the battery's other nodes carry
        pytest.skip("no repository here (a git archive or a bare tree): the bare invocation derives the obligation set from git history, and a tree with none is SKIPPED visibly, never passed")
    monkeypatch.chdir(_CIT_ROOT / "specs")
    bare = mod.main(["retrospective_debt.py", "--json"]); bare_out = capsys.readouterr().out
    explicit = mod.main(["retrospective_debt.py", str(_CIT_ROOT), "--json"]); explicit_out = capsys.readouterr().out
    assert (bare, bare_out) == (explicit, explicit_out)
    import json as _json
    assert len(_json.loads(bare_out)["obligations"]) >= 9, "the derivation found fewer than the nine in history"

def test_the_hermetic_git_env_reads_no_config_outside_the_scratch_home(tmp_path):
    """Negative control for `_hermetic_git_env`: with it, `git config --show-origin`
    lists no origin outside tmp_path; with the old dict (HOME redirected only), the
    system file is still an origin whenever the machine has one — so the control
    asserts the PROPERTY on the hermetic env and shows the old env is weaker."""
    env = _hermetic_git_env(tmp_path)
    # a global config planted in the scratch HOME with the setting that hung 0007 v3
    (tmp_path / ".gitconfig").write_text("[commit]\n\tgpgsign = true\n")
    def listing(e):
        return subprocess.run(("git", "config", "--show-origin", "--list"), env=e, cwd=tmp_path,
                              capture_output=True, text=True, timeout=60).stdout
    assert "gpgsign" not in listing(env), listing(env)                  # hermetic: not read
    assert not [l for l in listing(env).splitlines() if l.startswith("file:")], listing(env)
    weaker = {k: v for k, v in env.items() if not k.startswith("GIT_CONFIG_")}   # the old dicts
    assert "commit.gpgsign=true" in listing(weaker), "the control is vacuous: the old env does not read the planted global config"

def _retrospective_debt(*, bare=False):
    """A fresh module instance per call. `bare=True` empties the live
    disposition tables: they describe THIS tree's obligations and covering
    specs, and the check rightly refuses them against a throwaway tree where
    those specs do not exist — which is the property, not noise."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("retrospective_debt", _CIT_ROOT / "specs" / "retrospective_debt.py")
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    if bare:
        mod.DEFERRED.clear(); mod.SUPERSEDED.clear()
    return mod


def _hotfix_repo(tmp_path, due, *, discharges=None, subject="hotfix"):
    """A one-commit git repo whose commit carries the carve-out trailers, and
    a specs/ dir with an optional `## Retrospective` section. `discharges` may
    carry a `{sha}` placeholder, filled with THIS repo's commit AFTER it
    exists: the first version of the closing control interpolated the caller's
    previous repo's sha, and passed locally only because throwaway repos built
    in the same second with identical content get identical shas — CI py3.13
    at aea8168 straddled a second and refused it."""
    import subprocess
    repo = tmp_path / "repo"
    (repo / "specs").mkdir(parents=True)
    env = _hermetic_git_env(tmp_path)
    g = lambda *a: subprocess.run(("git", "-C", str(repo), *a), check=True, env=env,
                                  capture_output=True, text=True, timeout=60).stdout
    g("init", "-q", "-b", "main")
    (repo / "specs" / "0900-a.md").write_text("Spec-Status: accepted\n\n## Body\n\ntext\n")
    g("add", "-A")
    # the repo's own directory name in the subject: two throwaway repos must
    # never share a sha, so a control that names the wrong repo's sha fails
    # deterministically instead of by the second boundary
    g("commit", "-q", "-m", f"{subject} ({repo.parent.name})\n\nSpec-Exception: security-hotfix\n"
      f"Spec-Exception-Reason: a live defect, twelve+ chars\nSpec-Retrospective-Due: {due}\n")
    sha = g("rev-parse", "HEAD").strip()
    if discharges is not None:
        (repo / "specs" / "0900-a.md").write_text(
            "Spec-Status: accepted\n\n## Body\n\ntext\n\n## Retrospective\n\nprose mentioning "
            f"{sha[:7]} in passing\n{discharges.format(sha=sha[:7])}\n\n## Review closure\n\nafter\n")
    return repo, sha


def test_no_security_hotfix_obligation_is_past_its_date_without_a_declared_discharge_or_deferral():
    """The live gate: every `Spec-Retrospective-Due` in this repo's history is
    either not yet due, discharged by an explicit `Discharges:` line in a
    `## Retrospective` section, or deferred in specs/retrospective_debt.py
    with a future date, a reason and an authoriser. A deferral is refused on
    each missing part, and the check refuses to pass on a tree with no
    obligation at all."""
    if not (_CIT_ROOT / ".git").exists():
        # 0039 round-1 package finding: the obligation set is DERIVED from git
        # history, and a `git archive` tree has none — the reviewer's suite
        # went red on this node for a reason that is not a 0039 regression.
        # The throwaway battery below builds its own repos and still runs.
        pytest.skip("no repository here (a git archive or a bare tree): the retrospective obligation set derives from git history, and a tree with none is SKIPPED visibly, never passed — a zero is not a pass")
    mod = _retrospective_debt()
    probs = mod.problems(_CIT_ROOT)
    assert probs == [], "\n".join(probs)
    obs = mod.obligations(_CIT_ROOT)
    assert obs, "the derivation found no obligation — the trailer name or the tree is wrong"
    # every declared discharge names an obligation that exists in history
    known = {o["sha"] for o in obs}
    for spec, shas in mod.discharges(_CIT_ROOT).items():
        for s in shas:
            assert s in known, (spec, s, "discharges a sha that carries no obligation")
    # every deferral and every superseded closure names an obligation that
    # exists in history, and no sha is disposed twice
    for key in mod.DEFERRED:
        assert key in known, (key, "deferral for a sha that carries no obligation")
    for key in mod.SUPERSEDED:
        assert key in known, (key, "superseded closure for a sha that carries no obligation")
    assert not set(mod.DEFERRED) & set(mod.SUPERSEDED)
    # every obligation is accounted for by exactly one kind or is not yet due:
    # the derivation's nine at landing were 6 superseded, 1 deferred, 1
    # discharged, 1 pending (b8a4489, due 2026-09-11) — nothing dropped out
    discharged = {s for shas in mod.discharges(_CIT_ROOT).values() for s in shas}
    for o in obs:
        kinds = [o["sha"] in discharged, o["sha"] in mod.DEFERRED, o["sha"] in mod.SUPERSEDED]
        assert sum(kinds) <= 1, (o["sha"], "disposed more than one way")
    # the deferral-hygiene mutants, injected into the live table and withdrawn
    saved = dict(mod.DEFERRED)
    try:
        mod.DEFERRED["0000000"] = {"new_due": "someday", "reason": "", "authorized_by": ""}
        out = "\n".join(mod.problems(_CIT_ROOT))
        assert "must be YYYY-MM-DD" in out and "needs a reason" in out and "needs who authorised" in out
    finally:
        mod.DEFERRED.clear(); mod.DEFERRED.update(saved)
    # the superseded-hygiene mutants: a missing field, a covering spec that is
    # deferred (0002), and one that does not exist — each refused by name
    saved_s = {k: dict(v) for k, v in mod.SUPERSEDED.items()}
    try:
        key = next(iter(mod.SUPERSEDED))
        mod.SUPERSEDED[key]["limit"] = ""
        assert any(f"superseded closure for {key}: needs `limit`" in p for p in mod.problems(_CIT_ROOT))
        mod.SUPERSEDED[key]["limit"] = saved_s[key]["limit"]
        mod.SUPERSEDED[key]["covered_by"] = ["0002", "9999"]
        out = "\n".join(mod.problems(_CIT_ROOT))
        assert "spec 0002, whose Spec-Status is 'deferred', not accepted" in out
        assert "spec 9999, which does not exist" in out
    finally:
        mod.SUPERSEDED.clear(); mod.SUPERSEDED.update(saved_s)
    assert mod.problems(_CIT_ROOT) == []


def test_the_retrospective_derivation_owes_past_dates_closes_declared_ones_and_refuses_vacuity(tmp_path):
    """RULE ZERO: the negative controls, on a throwaway git repo. A past date
    with no section is owed; a section that merely MENTIONS the sha does not
    close it; an explicit `Discharges:` line does; a future date is not yet
    owed and becomes owed the day after; a deferral to a future date parks it
    and a deferral in the past does not; a tree with no obligation is refused
    rather than passed."""
    mod = _retrospective_debt(bare=True)
    # the live tables against a throwaway tree: every superseded closure is
    # refused because its covering specs are not there — the escape hatch is
    # checked against the tree it runs in, never taken on faith
    live = _retrospective_debt()
    repo0, _ = _hotfix_repo(tmp_path / "live", "2026-08-07")
    refusals = [p for p in live.problems(repo0, "2026-09-08") if "does not exist in specs/" in p]
    assert len(refusals) >= len(live.SUPERSEDED) > 0
    today = "2026-09-08"
    # owed: past date, no section at all
    repo, sha = _hotfix_repo(tmp_path / "a", "2026-08-07")
    probs = mod.problems(repo, today)
    assert len(probs) == 1 and sha[:7] in probs[0] and "no `## Retrospective`" in probs[0]
    # a mention is not a discharge
    repo, sha = _hotfix_repo(tmp_path / "b", "2026-08-07", discharges="no declaration here")
    assert mod.discharges(repo) == {}
    assert [p for p in mod.problems(repo, today) if sha[:7] in p]
    # a declared discharge closes it — and the key is the sha, not the date
    repo, sha = _hotfix_repo(tmp_path / "c", "2026-08-07", discharges="Discharges: {sha}")
    assert mod.discharges(repo) == {"0900-a.md": [sha[:7]]}
    assert mod.problems(repo, today) == []
    repo, sha = _hotfix_repo(tmp_path / "c2", "2026-08-07", discharges="Discharges: 0000000")
    assert [p for p in mod.problems(repo, today) if sha[:7] in p], "a discharge of a different sha on the same date must not close this one"
    # not yet owed today, not owed the day before its date, owed ON its date
    # (a deadline that only bites the day after is a deadline plus a day)
    repo, sha = _hotfix_repo(tmp_path / "d", "2026-09-14")
    assert mod.problems(repo, today) == []
    assert mod.problems(repo, "2026-09-13") == []
    assert [p for p in mod.problems(repo, "2026-09-14") if sha[:7] in p]
    assert [p for p in mod.problems(repo, "2026-09-15") if sha[:7] in p]
    # a deferral parks it only while its new date is in the future
    repo, sha = _hotfix_repo(tmp_path / "e", "2026-08-07")
    saved = dict(mod.DEFERRED); saved_s = dict(mod.SUPERSEDED)
    try:
        mod.DEFERRED.clear(); mod.SUPERSEDED.clear()
        mod.DEFERRED[sha[:7]] = {"new_due": "2026-12-01", "reason": "r", "authorized_by": "owner"}
        assert mod.problems(repo, today) == []
        mod.DEFERRED[sha[:7]]["new_due"] = "2026-09-01"
        assert any("deferred to 2026-09-01" in p for p in mod.problems(repo, today))
        # a superseded closure closes it only when every covering spec is
        # ACCEPTED in the tree: 0900 is; a draft 0901 and a missing 0999 refuse
        mod.DEFERRED.clear()
        (repo / "specs" / "0901-b.md").write_text("Spec-Status: draft\n")
        entry = {"covered_by": ["0900"], "reason": "r", "limit": "l", "authorized_by": "owner"}
        mod.SUPERSEDED[sha[:7]] = dict(entry)
        assert mod.problems(repo, today) == []
        mod.SUPERSEDED[sha[:7]]["covered_by"] = ["0900", "0901", "0999"]
        out = "\n".join(mod.problems(repo, today))
        assert "0901, whose Spec-Status is 'draft'" in out and "0999, which does not exist" in out
        for field in ("reason", "covered_by", "limit", "authorized_by"):
            mod.SUPERSEDED[sha[:7]] = dict(entry); mod.SUPERSEDED[sha[:7]][field] = ""
            assert any(f"needs `{field}`" in p for p in mod.problems(repo, today)), field
    finally:
        mod.DEFERRED.clear(); mod.DEFERRED.update(saved)
        mod.SUPERSEDED.clear(); mod.SUPERSEDED.update(saved_s)
    # a hotfix on a branch NOT reachable from HEAD is still derived: `--all`
    # is load-bearing (b8a4489 on release/0.18 was named only because of it)
    import subprocess as _sp
    repo, sha = _hotfix_repo(tmp_path / "br", "2026-08-07")
    env = _hermetic_git_env(tmp_path)
    g = lambda *a: _sp.run(("git", "-C", str(repo), *a), check=True, env=env, capture_output=True, text=True, timeout=60).stdout
    g("branch", "release-x")                      # the hotfix lives on the branch
    # an orphan main with no common history, so the hotfix is unreachable from HEAD
    g("checkout", "-q", "--orphan", "main2"); (repo / "m").write_text("m"); g("add", "-A"); g("commit", "-q", "-m", "main without the hotfix")
    assert sha not in g("rev-list", "HEAD").split(), "fixture: the hotfix must be unreachable from HEAD"
    assert [o["sha"] for o in mod.obligations(repo)] == [sha[:7]], "an unreachable-branch hotfix must still be derived"
    assert [p for p in mod.problems(repo, today) if sha[:7] in p]
    # vacuity: a history with no obligation is a refusal, not a pass
    import subprocess
    empty = tmp_path / "f" / "repo"; (empty / "specs").mkdir(parents=True)
    env = _hermetic_git_env(tmp_path)
    subprocess.run(("git", "-C", str(empty), "init", "-q", "-b", "main"), check=True, env=env, timeout=60)
    (empty / "x").write_text("x")
    subprocess.run(("git", "-C", str(empty), "add", "-A"), check=True, env=env, timeout=60)
    subprocess.run(("git", "-C", str(empty), "commit", "-q", "-m", "plain commit"), check=True, env=env, timeout=60)
    probs = mod.problems(empty, today)
    assert len(probs) == 1 and "not a pass" in probs[0]


def test_the_retrospective_derivation_refuses_a_shallow_clone_rather_than_under_reporting(tmp_path):
    """RULE ZERO for the hole research measured after the check was written:
    a shallow clone deep enough to hold ONE obligation and shallow enough to
    miss the rest reports one problem and goes GREEN once it is disposed —
    green because the history is absent, not because the debt is paid. The
    derivation must RAISE on a shallow repository, and the same repository
    cloned in full must answer."""
    import subprocess
    mod = _retrospective_debt(bare=True)
    src, sha = _hotfix_repo(tmp_path / "src", "2026-08-07")
    env = _hermetic_git_env(tmp_path)
    # a second commit so a depth-1 clone genuinely lacks the hotfix commit
    (src / "later").write_text("x")
    subprocess.run(("git", "-C", str(src), "add", "-A"), check=True, env=env, timeout=60)
    subprocess.run(("git", "-C", str(src), "commit", "-q", "-m", "later plain commit"), check=True, env=env, timeout=60)
    shallow = tmp_path / "shallow"
    subprocess.run(("git", "clone", "-q", "--depth", "1", f"file://{src}", str(shallow)), check=True, env=env, capture_output=True, timeout=60)
    assert subprocess.run(("git", "-C", str(shallow), "rev-parse", "--is-shallow-repository"),
                          capture_output=True, text=True).stdout.strip() == "true"
    with pytest.raises(RuntimeError, match="shallow repository"):
        mod.obligations(shallow)
    with pytest.raises(RuntimeError, match="shallow repository"):
        mod.problems(shallow, "2026-09-08")
    full = tmp_path / "full"
    subprocess.run(("git", "clone", "-q", f"file://{src}", str(full)), check=True, env=env, capture_output=True, timeout=60)
    assert [o["sha"] for o in mod.obligations(full)] == [sha[:7]]
    assert len(mod.problems(full, "2026-09-08")) == 1


# --- §6 table structure (0039 round-3 R3-1): a fold script inserted an
# invariant row by replacing the OPENING of a neighbouring row and re-emitting
# the new row after it, which left one row with two cells and the next with
# six — neither invariant mapped to a check, and nothing failed. The reviewer
# asked for a structural gate: every row of every §6 table carries exactly the
# header's cell count. Parsing respects escaped pipes and code spans (a naive
# split flagged correct rows). The gate's starting debt — rows in ACCEPTED
# specs that already break the rule — is recorded so it can only shrink.
def _table_cells(line):
    out, buf, i, incode = [], "", 0, False
    while i < len(line):
        ch = line[i]
        if ch == "\\" and i + 1 < len(line) and line[i + 1] == "|":
            buf += "\\|"; i += 2; continue
        if ch == "`":
            incode = not incode
        if ch == "|" and not incode:
            out.append(buf); buf = ""
        else:
            buf += ch
        i += 1
    out.append(buf)
    return out[1:-1] if line.rstrip().endswith("|") else out[1:]


def _section6_row_mismatches(text):
    """(row-prefix, cells, header cells) for every §6 table row whose cell count
    differs from its table's header. A table is a contiguous block of pipe
    lines; a blank line ends it."""
    import re
    bad, in6, header = [], False, None
    for line in text.splitlines():
        if line.startswith("## "):
            in6, header = line.startswith("## 6"), None; continue
        if not in6:
            continue
        if not line.startswith("|"):
            header = None; continue
        n = len(_table_cells(line))
        if header is None:
            header = n; continue
        if re.match(r"^\|\s*:?-", line):
            continue
        if n != header:
            bad.append((line[:40], n, header))
    return bad


#: rows in ACCEPTED specs that broke the rule before the gate existed —
#: recorded, never edited silently; an entry that stops mismatching must be
#: removed (the set only shrinks), and a NEW mismatch anywhere fails.
_SECTION6_KNOWN_SHORT_ROWS = {
    ('0008', '| **C3** *(SUPERSEDED — `0012` accepted '),
    ('0017', '| I10 — every 0015 invariant keeps runni'),
    ('0017', '| I6 — whitelisted ⇒ populated (the `276'),
    ('0023', '| **N15** the consumer inventory is GENE'),
    ('0030', '| **V-BIND** (round-2 F4; C7; round-8 F1'),
    ('0030', '| **V-WINDOW** one read window, one worl'),
}


def test_every_section_6_table_row_has_its_headers_cell_count():
    root = Path(__file__).resolve().parent.parent
    found = set()
    for spec in sorted((root / "specs").glob("[0-9][0-9][0-9][0-9]-*.md")):
        for prefix, n, h in _section6_row_mismatches(spec.read_text(encoding="utf-8")):
            found.add((spec.name[:4], prefix))
    new = found - _SECTION6_KNOWN_SHORT_ROWS
    gone = _SECTION6_KNOWN_SHORT_ROWS - found
    assert not new, f"§6 table rows whose cell count differs from the header (fold damage?): {sorted(new)}"
    assert not gone, f"recorded short rows that no longer mismatch — remove them from the set: {sorted(gone)}"


def test_a_planted_split_row_is_caught_and_escaped_pipes_are_not(tmp_path):
    """RULE ZERO: the exact damage of 0039 v11 — a row with two cells and the
    next with six — is reported; a row whose extra pipes sit inside a code span
    or are escaped is not."""
    good = "## 6. Invariants\n\n| id | invariant | check | node |\n|---|---|---|---|\n| **A** | a `x | y` thing \\| escaped | c | n |\n"
    assert _section6_row_mismatches(good) == []
    split = good + "| **B** | only two cells |\n| **C** | c1 | c2 | c3 | displaced | displaced |\n"
    assert [(n, h) for _, n, h in _section6_row_mismatches(split)] == [(2, 4), (6, 4)]
    assert _section6_row_mismatches("## 5. Other\n\n| a | b |\n|---|---|\n| one |\n") == [], "only §6 is gated"

def test_a_reproduction_that_quotes_test_source_freezes_it_at_the_pin():
    """A reproduction script makes claims about A PIN. If it reads those claims
    out of the working tree, it inverts the moment the defect is fixed: it stops
    saying "here is the defect" and starts saying "here is the absence of one",
    and it passes or fails on whichever the tree happens to say today.

    TWICE, IN CONSECUTIVE ROUNDS, BY THE SAME HAND. `round5_reproductions.py`
    inverted and its pin-era bodies were frozen as quotations. Hours later
    `round6_reproductions.py` was written re-reading the tree and inverted
    identically — caught only by running the evidence from a sealed package's
    bytes, where the tree's version is not available to paper over it. The repair
    had been applied to the FILE and not to the CLASS.

    So the property is asserted rather than remembered: a reproduction that reads
    source under `tests/` must carry the pin's own digest and a frozen quotation
    of what it is quoting. Reading the live tree is still allowed — both scripts
    do, to assert the repair LANDED — but the pin-era claim may not depend on it.

    Scope, stated: scripts that reproduce PRODUCT behaviour (rounds 1-4) read
    exported data, not source, and are untouched by this. The trigger is reading
    a file under `tests/`, which is a claim about what a test said at a commit.
    """
    import ast
    import pathlib
    import re
    root = pathlib.Path(__file__).resolve().parents[1]
    scripts = sorted((root / "specs" / "evidence").rglob("round*_reproductions.py"))
    assert scripts, "no reproduction scripts found — the gate would pass vacuously"

    quoting, problems = [], []
    for s in scripts:
        text = s.read_text()
        # DOES IT READ source under tests/ — not merely MENTION a test file.
        # The first version of this trigger matched any occurrence of
        # `tests/test_*.py`, and fired on round 1's docstring, which names the
        # test beside the claim in a sentence. A heuristic that keys on a token
        # fires on text about that token; this project has the rule and this gate
        # broke it on its first run. So: find the actual reads, by syntax.
        try:
            tree = ast.parse(text)
        except SyntaxError:                                  # pragma: no cover
            problems.append(f"{s.name}: does not parse")
            continue
        reads_test_source = False
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            fn = node.func
            reader = getattr(fn, "attr", "") in ("read_text", "read_bytes", "open")
            if not reader:
                continue
            if "tests" in ast.unparse(fn):
                reads_test_source = True
                break
        if not reads_test_source:
            continue
        quoting.append(s.name)
        if not re.search(r"^PIN_FILE_SHA16\s*=", text, re.M):
            problems.append(f"{s.name}: quotes test source but names no PIN_FILE_SHA16")
        if not re.search(r"^PIN_BOD(Y|IES)\s*=", text, re.M):
            problems.append(f"{s.name}: quotes test source but carries no frozen PIN_BODY/PIN_BODIES")

    assert quoting, (
        "no reproduction script reads test source — either the convention changed "
        "or this gate's trigger no longer matches, and a gate that never fires is "
        "indistinguishable from one that cannot")
    assert not problems, (
        "a reproduction script quotes test source without freezing it at the pin, "
        "so it will invert when the defect is fixed:\n  " + "\n  ".join(problems))
