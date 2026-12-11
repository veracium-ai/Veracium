"""0055 round 7's RETURN, closed (R7-01, R7-02, R7-03; research's stage-1 read, research a8ace094).

R7-01: displays that never reach the shared formatters (argparse's own refusals, the MCP entry's start and
configuration refusals, a migration error printed inside its verb). R7-02: terminating exceptions escaped the CLI, and
the interpreter prints a `SystemExit`'s text code, a display carrier outside the table. R7-03: research's stage-2
"equivalent" `formats-as-prefix-any` is not: an exception's own formatter can put input before the withheld suffix.

The rule now sits at each ENTRY POINT and at every derived SINK, not only at the formatters:
  - specs/evidence/0055/outward_sinks.py derives every display sink in src/ and holds each to an INDEX row (data to
    data), and the syntax rules below hold the rows marked literal, int, product-exit, template and runtime;
  - each input-bearing row is driven here with a SENTINEL through the caller's three carriers (argv, environment and
    path) at the real entry, and read back from actual stderr/stdout, with a mutation-table row that bypasses it.

The sentinel is plain text, not credential-shaped: these tests show REACH (any caller text echoed), and a plain
sentinel adds no structural span to the tree's self-scan.
"""
from __future__ import annotations

import ast
import asyncio  # noqa: F401 - the hook program imports it in its own process
import importlib.util
import json
import os
import pathlib
import re
import sqlite3
import subprocess
import sys
import tomllib
import traceback

import pytest

from veracium import cli
from veracium import credentials as C

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
S = "r7-caller-text-sentinel-50917"


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


OS = _load("veracium_r7_outward_sinks", "specs/evidence/0055/outward_sinks.py")


def _env(tmp_path, **over):
    """A child process that imports THIS tree's src (a git-less copy included), with temporary config."""
    env = {**os.environ, "PYTHONPATH": str(SRC) + os.pathsep + os.environ.get("PYTHONPATH", ""),
           "XDG_CONFIG_HOME": str(tmp_path / "cfg"), "XDG_STATE_HOME": str(tmp_path / "state"),
           "VERACIUM_DB_PATH": str(tmp_path / "memory.db"), "PYTHONDONTWRITEBYTECODE": "1"}
    for k in ("VERACIUM_AUDIT_LOG", "VERACIUM_MCP_CAPABILITY", "VERACIUM_MCP_ERASURE", "ANTHROPIC_API_KEY"):
        env.pop(k, None)
    env.update(over)
    return env


def _run(tmp_path, program, *args, stdin=None, **over):
    return subprocess.run([sys.executable, "-c", program, *args], env=_env(tmp_path, **over), input=stdin,
                          capture_output=True, text=True, timeout=120, cwd=tmp_path)


# The stock MCP start constructs the reference provider, whose SDK is an optional extra (absent in CI's shard lanes):
# where it is absent the provider class is stubbed, as 0031's start-failure test does, so the failure is the store's.
_PROVIDER = ("import importlib.util\nif importlib.util.find_spec('anthropic') is None:\n"
             "    import veracium.llm.anthropic as _p\n    _p.AnthropicComplete = lambda *a, **k: (lambda *x, **y: '')\n")
CLI = _PROVIDER + "import sys; from veracium.cli import main; sys.exit(main(sys.argv[1:]))"
MCP = _PROVIDER + "from veracium.mcp_server import main; main([])"


# ==== the index: derived, complete, and each row's rule ==============================================================

def _site_nodes():
    """{key: the AST node} for every derived site, by re-walking with the derivation's own keys."""
    out = {}
    for key, (rel, line) in OS.derive(SRC / "veracium").items():
        tree = ast.parse((SRC / rel).read_text(encoding="utf-8"))
        kind = key.split(":")[2]
        hits = [n for n in ast.walk(tree) if getattr(n, "lineno", None) == line and OS._kind(n, OS._loggers(tree)) == kind]
        assert len(hits) == 1, key
        out[key] = hits[0]
    return out


def test_the_index_is_exactly_the_derived_sinks():
    """Data to data, both ways: every sink the derivation finds has a row, and every row names a derived sink."""
    derived = set(OS.derive(SRC / "veracium"))
    assert derived == set(OS.INDEX), (sorted(derived - set(OS.INDEX)), sorted(set(OS.INDEX) - derived))
    carriers = {c for c, _ in OS.INDEX.values()}
    assert carriers <= {"literal", "int", "product-exit", "closed-fields", "closed-renderer", "template", "runtime",
                        "diagnostic-log", "hook", "lock-byte"}, carriers


def test_each_index_row_names_tests_and_mutants_that_exist():
    """A row's witness is a test in this file (or a named path) and its bypass is a row of the mutation table."""
    here = {n.name for n in ast.parse(pathlib.Path(__file__).read_text()).body if isinstance(n, ast.FunctionDef)}
    mut = _load("veracium_r7_impl_mutants", "specs/evidence/0055/implementation_mutants.py")
    rows = {m[0] for m in mut.MUTANTS}
    for key, (_, held) in OS.INDEX.items():
        for word in held.replace(",", " ").replace(";", " ").split():
            if word.startswith("test_"):
                assert word in here, (key, word)
            elif re.match(r"R\d+-", word):                  # any round's row (round 8: an R8- name was unchecked)
                assert word in rows, (key, word)


def _constant_parts(node) -> bool:
    """Every value the call prints is a constant: string/int constants, f-strings with no field, and the program's
    own name (`self.prog`)."""
    vals = list(node.args) + [k.value for k in node.keywords if k.arg not in ("file", "end", "sep")]
    for v in vals:
        for sub in ast.walk(v):
            if isinstance(sub, ast.FormattedValue) and ast.unparse(sub.value) != "self.prog":
                return False
            if isinstance(sub, ast.Name) and sub.id not in ("sys", "self"):
                return False
    return True


def _product_exit_ids(key, call) -> list:
    """The ids a `ProductExit(...)` site can raise: a literal; both arms of a conditional of literals; or the enclosing
    function's parameter, whose default and every call site's argument must then be literals."""
    (arg,) = call.args
    if isinstance(arg, ast.Constant):
        return [arg.value]
    if isinstance(arg, ast.IfExp) and isinstance(arg.body, ast.Constant) and isinstance(arg.orelse, ast.Constant):
        return [arg.body.value, arg.orelse.value]
    assert isinstance(arg, ast.Name), key
    mod, fn = key.split(":")[:2]
    tree = ast.parse((SRC / (mod.replace(".", "/") + ".py")).read_text(encoding="utf-8"))
    (f,) = [x for x in ast.walk(tree) if isinstance(x, ast.FunctionDef) and x.name == fn]
    params = [a.arg for a in f.args.args]
    assert arg.id in params, key
    i = params.index(arg.id)
    defaults = dict(zip(params[len(params) - len(f.args.defaults):], f.args.defaults))
    ids = []
    if arg.id in defaults:
        assert isinstance(defaults[arg.id], ast.Name) or isinstance(defaults[arg.id], ast.Constant), key
        d = defaults[arg.id]
        if isinstance(d, ast.Name):                       # a module constant bound to a literal
            (bind,) = [x.value for x in tree.body if isinstance(x, ast.Assign) and any(
                getattr(tg, "id", None) == d.id for tg in x.targets)]
            assert isinstance(bind, ast.Constant), key
            d = bind
        ids.append(d.value)
    for c in ast.walk(tree):
        if isinstance(c, ast.Call) and OS._dotted(c.func) == fn:
            given = c.args[i] if len(c.args) > i else next((k.value for k in c.keywords if k.arg == arg.id), None)
            if given is not None:
                assert isinstance(given, ast.Constant), (key, ast.unparse(c))
                ids.append(given.value)
    return ids


def test_the_syntax_rules_hold_each_closed_by_construction_row():
    """literal: every printed part a constant. int: an int literal, a status the parser checks, or main()'s return.
    product-exit: a literal id of PRODUCT_EXITS, every id raised somewhere."""
    nodes = _site_nodes()
    used = set()
    for key, (carrier, _) in OS.INDEX.items():
        n = nodes[key]
        if carrier == "literal":
            call = n if isinstance(n, ast.Call) else None
            assert call is not None and _constant_parts(call), key
        elif carrier == "int":
            arg = n.exc.args[0]
            assert (isinstance(arg, ast.Constant) and type(arg.value) is int) or \
                ast.unparse(arg) in ("main()", "status if type(status) is int else 2"), (key, ast.unparse(arg))
        elif carrier == "product-exit":
            ids = _product_exit_ids(key, n)
            assert ids and all(i in C.PRODUCT_EXITS for i in ids), (key, ids)
            used |= set(ids)
    assert used == set(C.PRODUCT_EXITS), set(C.PRODUCT_EXITS) - used


def test_every_veracium_log_template_withholds_its_arguments():
    """template rows: the message is a literal template, and on a process stream `closed_log_line` prints each of
    its arguments as `[withheld]` when it is text (here, the sentinel in every argument position)."""
    import logging
    nodes = _site_nodes()
    for key, (carrier, _) in OS.INDEX.items():
        if carrier != "template":
            continue
        call = nodes[key]
        tmpl = call.args[0]
        assert isinstance(tmpl, ast.Constant) and type(tmpl.value) is str, key
        n_args = len(call.args) - 1
        rec = logging.LogRecord("veracium.x", logging.INFO, __file__, 1, tmpl.value, tuple([S] * n_args), None)
        line = C.closed_log_line(rec)
        assert S not in line and tmpl.value.split("%")[0][:20] in line, (key, line)
    # a ClosedText of a declared value is printed (the capability line)
    rec = logging.LogRecord("veracium.mcp", logging.INFO, __file__, 1, "capability %r", (C.ClosedText("direct"),), None)
    assert C.closed_log_line(rec).endswith("capability 'direct'")


def test_every_closed_text_wraps_a_declared_members_value():
    for f in sorted((SRC / "veracium").rglob("*.py")):
        for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if isinstance(n, ast.Call) and OS._dotted(n.func).split(".")[-1] == "ClosedText":
                (arg,) = n.args
                assert isinstance(arg, ast.Attribute) and arg.attr == "value", (f, ast.unparse(n))


def test_the_parser_is_closed_at_every_construction():
    """Only `_ClosedParser` is constructed; `argparse.ArgumentParser` appears only as its base; no subparsers call
    chooses another `parser_class` (argparse's default is `type(self)`)."""
    tree = ast.parse((SRC / "veracium" / "cli.py").read_text(encoding="utf-8"))
    calls = [OS._dotted(n.func) for n in ast.walk(tree) if isinstance(n, ast.Call)]
    assert "argparse.ArgumentParser" not in calls
    bases = [OS._dotted(b) for n in ast.walk(tree) if isinstance(n, ast.ClassDef) for b in n.bases]
    assert bases.count("argparse.ArgumentParser") == 1
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and OS._dotted(n.func).endswith("add_subparsers"):
            assert not any(k.arg == "parser_class" for k in n.keywords)
    for f in sorted((SRC / "veracium").rglob("*.py")):
        if f.name != "cli.py":
            assert "ArgumentParser(" not in f.read_text(encoding="utf-8"), f


def test_a_store_refusal_shows_its_remedy_only_where_every_raise_builds_it_closed():
    """CLOSED_DIFF_REASONS: at every `StoreVersionError(...)` of those reasons, the diff is a literal, an f-string of
    versions, or the runtime's own refusal text; the shape reasons' diffs (the store's objects) are not in the set."""
    allowed_names = {"found", "target", "base", "SCHEMA_VERSION", "_HEAD", "stamped"}
    seen = set()
    for f in sorted((SRC / "veracium" / "store").rglob("*.py")):
        for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if not (isinstance(n, ast.Call) and OS._dotted(n.func).split(".")[-1] == "StoreVersionError"):
                continue
            args = n.args + [k.value for k in n.keywords if k.arg == "reason"]
            reasons = {a.value for a in args if isinstance(a, ast.Constant) and a.value in C.CLOSED_DIFF_REASONS}
            if not reasons:
                continue
            seen |= reasons
            diff = next((k.value for k in n.keywords if k.arg == "diff"), None)
            if diff is None:
                continue
            for sub in ast.walk(diff):
                if isinstance(sub, ast.FormattedValue):
                    assert isinstance(sub.value, ast.Name) and sub.value.id in allowed_names, (f, ast.unparse(diff))
                if isinstance(sub, ast.Call):
                    assert OS._dotted(sub.func) == "refusal_text", (f, ast.unparse(diff))
    assert seen == set(C.CLOSED_DIFF_REASONS), C.CLOSED_DIFF_REASONS - seen
    assert not C.CLOSED_DIFF_REASONS & {"foreign-shape", "stamped-shape-mismatch"}


def test_the_product_exit_lines_name_the_closed_values():
    from veracium.mcp_server import ErasureSetting, HostCapability
    assert str([c.value for c in HostCapability]) in C.PRODUCT_EXITS["mcp:capability-invalid"]
    assert str([c.value for c in ErasureSetting]) in C.PRODUCT_EXITS["mcp:erasure-invalid"]


def test_the_entry_points_are_the_scripts_and_each_is_the_boundary():
    """research's addition 3: the entry points come from [project.scripts]; there is no __main__ module; each entry's
    ONLY statement (after its docstring) hands everything to the one boundary, `credentials.run_entry`, whose ONLY
    statement is the `try`: the hooks' installation, the entry's setup and its body all run inside `except
    BaseException` -> `entry_exit(exc) from None`. Round 8 (R8-01): this test had pinned the installation BEFORE the
    `try`, which kept the defect; it now asserts the property, and tests/test_0055_r8_closure.py drives a fault at
    each setup step through both real entries."""
    scripts = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["scripts"]
    assert scripts == OS.ENTRY_POINTS
    assert not (SRC / "veracium" / "__main__.py").exists()
    for target in scripts.values():
        mod, fn = target.split(":")
        tree = ast.parse((SRC / (mod.replace(".", "/") + ".py")).read_text(encoding="utf-8"))
        (f,) = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == fn]
        body = f.body[1:] if ast.get_docstring(f) is not None else f.body
        assert len(body) == 1, (target, [ast.unparse(x) for x in body])
        only = body[0].value if isinstance(body[0], (ast.Return, ast.Expr)) else None
        assert isinstance(only, ast.Call) and ast.unparse(only.func) == "_cred.run_entry", (target, ast.unparse(body[0]))
        assert [ast.unparse(a) for a in only.args[:2]] == ["_main", "argv"] and len(only.args) <= 3, target
        assert not only.keywords, target
    cred = ast.parse((SRC / "veracium" / "credentials.py").read_text(encoding="utf-8"))
    (run,) = [n for n in cred.body if isinstance(n, ast.FunctionDef) and n.name == "run_entry"]
    body = run.body[1:] if ast.get_docstring(run) is not None else run.body
    assert len(body) == 1 and isinstance(body[0], ast.Try), [ast.unparse(x) for x in body]
    tr = body[0]
    assert [ast.unparse(h.type) for h in tr.handlers] == ["BaseException"] and not tr.orelse and not tr.finalbody
    assert [ast.unparse(x) for x in tr.handlers[0].body] == ["raise entry_exit(exc) from None"]
    assert ast.unparse(tr.body[0]) == "install_outward_hooks()"           # inside the try, first


_PLANTED = '''
import logging, os, sys, traceback, warnings, argparse, threading
log = logging.getLogger(__name__)
def a(e):
    text = f"{e}"
    print(text, file=sys.stderr)
def b():
    traceback.print_exc()
def c(e):
    traceback.print_exception(e)
def d(e):
    log.error("x %s", e)
def e_(e):
    sys.stderr.write(str(e))
def f(e):
    os.write(2, str(e).encode())
def g(e):
    warnings.warn(str(e))
def h(e):
    sys.exit(str(e))
def i(e):
    raise SystemExit(str(e))
def j():
    p = argparse.ArgumentParser()
    p.error("x")
def k(e):
    self_logger = logging.getLogger("x")
    self._logger.warning(str(e))
def m():
    sys.unraisablehook = print
    threading.excepthook = print
'''


def test_the_derivation_finds_each_planted_form(tmp_path):
    """research's stage-1 addition 2: one planted row per form, including text assigned to a variable and then
    printed (found by the print it reaches), traceback's print_*, a logging call, a stream write, os.write, warnings,
    sys.exit, a parser and its error, and a hook assignment."""
    pkg = tmp_path / "veracium"
    pkg.mkdir()
    (pkg / "planted.py").write_text(_PLANTED)
    kinds = {k.split(":", 1)[1].rsplit(":", 1)[0] for k in OS.derive(pkg)}
    assert kinds == {"a:print-file", "b:traceback-print", "c:traceback-print", "d:logging", "e_:stream-write",
                     "f:os-write", "g:warning", "h:sys-exit", "i:raise-systemexit", "j:parser", "j:parser-call",
                     "k:logging", "m:hook-assign"}, kinds


# ==== R7-01: argv =====================================================================================================

@pytest.mark.parametrize("argv,label", [
    ([S], "invalid choice"),
    (["selfcheck", "--" + S], "unrecognized arguments"),
    (["credentials", S], "invalid choice"),
    (["telemetry", S], "invalid choice"),
    (["diagnostics", S], "invalid choice"),
    (["why", "--user", "u", "edge", S], "unrecognized arguments"),
    (["recall", "--user"], "an option is missing its value"),
    (["credentials"], "a required argument is missing"),
], ids=["command", "option", "sub-choice", "telemetry-choice", "diagnostics-choice", "extra", "no-value", "required"])
def test_argparse_refusals_print_a_closed_label(argv, label, capsys):
    with pytest.raises(SystemExit) as caught:
        cli.main(argv)
    err = capsys.readouterr().err
    assert caught.value.code == 2 and type(caught.value) is SystemExit
    assert "usage: veracium" in err and label in err, err
    assert S not in err


def test_the_mcp_entry_refuses_an_argument_without_it(tmp_path):
    for program, argv in ((CLI, ["mcp", S]), (_PROVIDER + "from veracium.mcp_server import main; import sys; main(sys.argv[1:])", [S])):
        run = _run(tmp_path, program, *argv)
        assert run.returncode == 1 and "unknown argument" in run.stderr, run.stderr
        assert S not in run.stderr + run.stdout


@pytest.mark.parametrize("argv", [["--help"], ["mcp", "--help"], ["credentials", "--help"]])
def test_help_still_exits_cleanly(tmp_path, argv):
    run = _run(tmp_path, CLI, *argv)
    assert run.returncode == 0 and ("usage" in run.stdout.lower() or "options" in run.stdout.lower())


# ==== R7-01: environment ==============================================================================================

@pytest.mark.parametrize("variable", ["VERACIUM_MCP_CAPABILITY", "VERACIUM_MCP_ERASURE"])
@pytest.mark.parametrize("route", ["veracium-mcp", "veracium mcp"])
def test_the_mcp_configuration_refusal_names_the_variable_only(tmp_path, variable, route):
    # the entry reaches the configuration check only with the SDK installed (without it, it stops at the closed
    # mcp:needs-sdk exit), so the case skips in the pydantic-floor lane
    pytest.importorskip("mcp")
    program, argv = (MCP, []) if route == "veracium-mcp" else (CLI, ["mcp"])
    run = _run(tmp_path, program, *argv, **{variable: S})
    assert run.returncode == 1 and "refusing to start" in run.stderr and variable in run.stderr, run.stderr
    assert S not in run.stderr + run.stdout


# ==== R7-01: path =====================================================================================================

def _newer_store(path):
    with sqlite3.connect(path) as conn:
        conn.execute("PRAGMA user_version = 999")


def _foreign_store(path):
    with sqlite3.connect(path) as conn:
        conn.execute(f'CREATE TABLE "{S}" (x)')


@pytest.mark.parametrize("route", ["veracium-mcp", "veracium mcp"])
def test_the_mcp_start_failure_prints_no_path(tmp_path, route):
    """A newer store: the reason, both versions and the remedy, never the path. A foreign store whose own table is
    named with the sentinel: the shape diff (the store's objects) is withheld, with a pointer to doctor."""
    pytest.importorskip("mcp")                     # the store is opened only after the SDK import (the floor lane skips)
    program, argv = (MCP, []) if route == "veracium-mcp" else (CLI, ["mcp"])
    newer = tmp_path / f"{S}-newer.db"
    _newer_store(newer)
    run = _run(tmp_path, program, *argv, VERACIUM_DB_PATH=str(newer))
    assert run.returncode == 1 and "failed to start" in run.stderr and "newer" in run.stderr, run.stderr
    assert "SCHEMA_VERSION" in run.stderr                    # the remedy (0031 §4a-ii)
    assert S not in run.stderr + run.stdout
    foreign = tmp_path / f"{S}-foreign.db"
    _foreign_store(foreign)
    run = _run(tmp_path, program, *argv, VERACIUM_DB_PATH=str(foreign))
    assert run.returncode == 1 and "failed to start" in run.stderr, run.stderr
    assert "veracium doctor" in run.stderr
    assert S not in run.stderr + run.stdout


def test_the_backup_refusal_names_the_rule_not_the_reference(tmp_path, capsys):
    target = tmp_path / "unused.db"
    assert cli.main(["migrate", "--db", str(target), "--i-have-quiesced", "--backup", S + " has spaces"]) == 2
    err = capsys.readouterr().err
    assert "invalid --backup" in err and "[A-Za-z0-9]" in err and not target.exists()
    assert S not in err


_R4 = None


def _fixtures():
    global _R4
    if _R4 is None:
        _R4 = _load("veracium_r7_migration_fixtures", "tests/test_0018_r4_closures.py")
    return _R4


@pytest.mark.parametrize("base", [1, 13, 15])
def test_a_migration_write_failure_keeps_recovery_without_the_path(tmp_path, monkeypatch, capsys, base):
    """The reviewer's case: a real migration of a store at a sentinel-bearing path, the third sidecar fsync faulted
    (the package's own technique). One rung commits, the terminal write fails, and the CLI prints the recovery: the
    operation id, the publication and commit facts and the prescribed lines, never the path."""
    t = _fixtures()
    path = t._store(tmp_path / f"{S}.db", base)
    calls = t._fsync_fault(monkeypatch, nth=3)
    code = cli.main(["migrate", "--db", path, "--i-have-quiesced", "--backup", "review-copy"])
    out = capsys.readouterr()
    assert len(calls) >= 3 and t._stamp(path) == base + 1
    assert code == 3 and "MigrationAuditWriteError: audit write failed" in out.err
    assert "[path withheld from this stream" in out.err and "operation_id: op-" in out.err
    assert "audit_committed: False" in out.err and "rungs committed by this walk: 1" in out.err
    assert "action: audit-record-not-published:" in out.err
    assert S not in out.out + out.err


def test_a_migration_read_failure_prints_closed_fields(tmp_path, monkeypatch, capsys):
    from veracium.store import release_migration as rm
    op = "op-00000000-0000-4000-8000-000000000001"

    def read_failure(path, **kw):
        e = rm.MigrationAuditReadError(op, "missing", "migrated", cause=ValueError(S))
        e.rung_context = (op, 13, 14)
        raise e
    monkeypatch.setattr(rm, "run_release_rung", read_failure)
    db = tmp_path / f"{S}.db"
    t = _fixtures()
    t._store(db, 13)
    assert cli.main(["migrate", "--db", str(db), "--i-have-quiesced", "--backup", "review-copy"]) == 3
    err = capsys.readouterr().err
    assert "MigrationAuditReadError: audit readback missing" in err and f"operation_id: {op}" in err
    assert S not in err


def test_a_migration_package_escape_prints_no_path(tmp_path, monkeypatch, capsys):
    from veracium.store import release_migration as rm
    from veracium.store.schema_version import PackageConsistencyError

    def escape(path, **kw):
        e = PackageConsistencyError(f"store {path!r} could not be read by this package ({S})")
        e.rung_context = None
        raise e
    monkeypatch.setattr(rm, "run_release_rung", escape)
    db = tmp_path / f"{S}.db"
    _fixtures()._store(db, 13)
    assert cli.main(["migrate", "--db", str(db), "--i-have-quiesced", "--backup", "review-copy"]) == 3
    err = capsys.readouterr().err
    assert err.startswith("PackageConsistencyError: ") and "resulting_state: unavailable" in err, err
    assert S not in err


def test_a_migration_diagnostic_withholds_the_callers_values(tmp_path, capsys):
    """0018's result diagnostic names the path ("nothing at <path>"); the verb prints it with the caller's values
    withheld by identity."""
    missing = tmp_path / f"{S}-dir" / "x.db"
    assert cli.main(["migrate", "--db", str(missing), "--i-have-quiesced", "--backup", "review-copy"]) == 1
    out = capsys.readouterr()
    assert "outcome: migration-source-missing" in out.out and "[a value you passed" in out.out, out.out
    assert S not in out.out + out.err


# The CLI's stdout is a verb's RESULT channel (the index's module docstring): which of these cases may name the
# operator's own argument there is pinned here as data: a success result (introspect's and forget's) or the operator's
# own doctor report. A miss or an error exit that starts echoing one goes red (why's misses: research's ruling, R7-01's
# class).
_STDOUT_ECHO_ALLOWED = {"introspect-user", "forget-user", "doctor-path"}   # research 2026-11-29: a miss never echoes


def test_the_cli_sweep_echoes_no_argument_on_stderr_and_only_declared_results_on_stdout(tmp_path):
    sp = tmp_path / f"{S}.db"
    garbage = tmp_path / f"{S}-garbage.db"
    garbage.write_bytes(b"not a database " * 10)
    nodir = tmp_path / f"{S}-missing" / "x.db"
    cases = {
        "recall-nodir": ["recall", "--user", "u", "--db", str(nodir)],
        "recall-garbage": ["recall", "--user", "u", "--db", str(garbage)],
        "introspect-user": ["introspect", "--user", S, "--db", str(sp)],
        "why-edge": ["why", "--user", "u", S, "--db", str(sp)],
        "why-find": ["why", "--user", "u", "--find", S, "--db", str(sp)],
        "why-edge-json": ["why", "--user", "u", S, "--json", "--db", str(sp)],
        "why-find-json": ["why", "--user", "u", "--find", S, "--json", "--db", str(sp)],
        "doctor-path": ["doctor", "--db", str(garbage)],
        "export-nodir": ["export", "--user", "u", "--db", str(sp), "--out", str(nodir)],
        "import-missing": ["import", "--db", str(sp), str(nodir)],
        "import-garbage": ["import", "--db", str(sp), str(garbage)],
        "forget-user": ["forget", "--user", S, "--db", str(sp), "--yes"],
        "migrate-garbage": ["migrate", "--db", str(garbage), "--i-have-quiesced", "--backup", "ok-ref"],
        "migrate-nodir": ["migrate", "--db", str(nodir), "--i-have-quiesced", "--backup", "ok-ref"],
        "credentials-garbage": ["credentials", "scan", "--db", str(garbage)],
        "remember-nokey": ["remember", "--user", "u", S, "--db", str(sp)],
    }
    echoed = set()
    for name, argv in cases.items():
        run = _run(tmp_path, CLI, *argv)
        assert S not in run.stderr, (name, run.stderr[-400:])
        if S in run.stdout:
            echoed.add(name)
    assert echoed <= _STDOUT_ECHO_ALLOWED, echoed - _STDOUT_ECHO_ALLOWED


# ==== R7-02: terminating exceptions at the CLI boundary, by an allow-list =============================================

class _Stop(BaseException):
    """A user subclass of BaseException ("bare BaseException" does not name it: research's addition)."""
    def __str__(self):
        return f"stopped: {self.args[0]}"


class _CodeExit(SystemExit):
    """A SystemExit subclass whose code is its own attribute."""
    @property
    def code(self):
        return S


def _forged_product_exit():
    e = C.ProductExit("cli:no-llm")
    e.code = S
    return e


@pytest.mark.parametrize("make", [
    lambda: SystemExit(S), lambda: GeneratorExit(S), lambda: BaseException(S), lambda: _Stop(S),
    lambda: KeyboardInterrupt(S), lambda: _CodeExit(), _forged_product_exit,
], ids=["systemexit", "generatorexit", "baseexception", "user-subclass", "keyboardinterrupt", "code-property",
        "forged-product-exit"])
def test_a_terminating_exception_leaves_the_cli_withheld(monkeypatch, make):
    reached = []

    def fault(*a):
        reached.append(True)
        raise make()
    monkeypatch.setitem(cli._VERBS, "selfcheck", fault)
    with pytest.raises(BaseException) as caught:
        cli.main(["selfcheck"])
    assert reached == [True]
    exc = caught.value
    assert not isinstance(exc, Exception)                        # still a termination, never a clean refusal
    assert S not in "".join(traceback.format_exception_only(exc))
    if isinstance(exc, SystemExit):
        assert S not in str(exc.code)                            # the interpreter's display (R7-02)
    assert exc.__suppress_context__


@pytest.mark.parametrize("code", [None, 0, 2, True])
def test_an_exit_status_passes_unchanged(monkeypatch, code):
    def fault(*a):
        raise SystemExit(code)
    monkeypatch.setitem(cli._VERBS, "selfcheck", fault)
    with pytest.raises(SystemExit) as caught:
        cli.main(["selfcheck"])
    assert type(caught.value) is SystemExit and caught.value.code is code


def test_the_product_guidance_survives_the_entry(monkeypatch):
    """research's addition 2: the product's own line passes because its RAISING SITE chose it by id."""
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(SystemExit) as caught:
        cli.main(["selfcheck"])
    assert type(caught.value) is C.ProductExit and caught.value.exit_id == "cli:provider-help:selfcheck"
    assert caught.value.code == C.PRODUCT_EXITS["cli:provider-help:selfcheck"]
    assert "needs an LLM provider" in str(caught.value) and "pip install" in str(caught.value)


class _IntExit(SystemExit):
    """A SystemExit subclass whose code is an int."""


class _ProductExitSubclass(C.ProductExit):
    """A ProductExit subclass: its type is not the product's, so it is not passed as the product's line."""


def _unknown_product_exit():
    return C.ProductExit("no-such-id")                       # raises KeyError at its raising site: a defect


# R7-02's axis, EXCEPTION KIND (research's condition on strategy 1, seats 2026-11-29 13:16 UTC): every kind at BOTH
# entries. (kind id, factory, the outcome: "pass" with the code it keeps, or "withheld" with whether it stays a
# termination, i.e. not an Exception)
KINDS = [
    ("exit-none", lambda: SystemExit(None), ("pass", None)),
    ("exit-0", lambda: SystemExit(0), ("pass", 0)),
    ("exit-3", lambda: SystemExit(3), ("pass", 3)),
    ("exit-true", lambda: SystemExit(True), ("pass", True)),
    ("exit-text", lambda: SystemExit(S), ("withheld", True)),
    ("exit-subclass-int", lambda: _IntExit(4), ("pass", 4)),
    ("generatorexit", lambda: GeneratorExit(S), ("withheld", True)),
    ("keyboardinterrupt", lambda: KeyboardInterrupt(S), ("withheld", True)),
    ("baseexception", lambda: BaseException(S), ("withheld", True)),
    ("user-subclass", lambda: _Stop(S), ("withheld", True)),
    ("group-with-exit-text", lambda: BaseExceptionGroup("g", [SystemExit(S)]), ("withheld", True)),
    ("product-exit-unknown-id", _unknown_product_exit, ("withheld", False)),
    ("product-exit-subclass", lambda: _ProductExitSubclass("cli:no-llm"), ("withheld", True)),
]


def _raise_at(entry, monkeypatch, make):
    """Raise the kind inside the real entry's boundary: the CLI's verb dispatch, or the MCP entry's whole body."""
    reached = []

    def fault(*a):
        reached.append(True)
        raise make()
    if entry == "veracium":
        monkeypatch.setitem(cli._VERBS, "selfcheck", fault)
        call = lambda: cli.main(["selfcheck"])
    else:
        from veracium import mcp_server
        monkeypatch.setattr(mcp_server, "_main", fault)
        call = lambda: mcp_server.main([])
    with pytest.raises(BaseException) as caught:
        call()
    assert reached == [True]
    return caught.value


@pytest.mark.parametrize("entry", ["veracium", "veracium-mcp"])
@pytest.mark.parametrize("kind,make,outcome", KINDS, ids=[k[0] for k in KINDS])
def test_every_exception_kind_at_both_entries(monkeypatch, entry, kind, make, outcome):
    exc = _raise_at(entry, monkeypatch, make)
    assert exc.__suppress_context__ or isinstance(exc, SystemExit) and exc.__context__ is None
    if outcome[0] == "pass":
        assert type(exc) is SystemExit and exc.code is outcome[1], (kind, type(exc), exc.code)
        return
    assert S not in "".join(traceback.format_exception(exc)), kind
    if isinstance(exc, SystemExit):
        assert S not in str(exc.code) and not (exc.code is None or type(exc.code) is int), kind
        assert type(exc) is SystemExit                           # never a subclass's own code or attributes
    if outcome[1]:
        assert not isinstance(exc, Exception), kind              # a termination stays a termination


_SYSTEMEXIT_PROGRAM = """import sys
from veracium import cli
def fault(*a):
    raise SystemExit(sys.argv[1])
cli._VERBS["selfcheck"] = fault
sys.exit(cli.main(["selfcheck"]))
"""


def test_the_interpreter_prints_no_text_code(tmp_path):
    """The process display itself: a verb's SystemExit(text) ends the real process with status 1 and the withheld
    message, read from actual stderr (the reviewer's ask: a subprocess assertion, not only a traceback's)."""
    run = _run(tmp_path, _SYSTEMEXIT_PROGRAM, S)
    assert run.returncode == 1 and "SystemExit: its message is withheld" in run.stderr, run.stderr
    assert S not in run.stderr + run.stdout


def test_a_withheld_systemexit_is_safe_where_the_interpreter_reads_it(tmp_path):
    """The reviewer's helper case: `withheld_defect(SystemExit(text))` raised uncaught prints no text."""
    program = ("import os\nfrom veracium import credentials as C\n"
               "e = C.withheld_defect(SystemExit(os.environ['R7_S']))\nassert C._display_safe(e)\nraise e from None\n")
    run = _run(tmp_path, program, R7_S=S)
    assert run.returncode == 1 and "AssertionError" not in run.stderr, run.stderr
    assert S not in run.stderr


def test_a_missing_extra_is_named_by_its_module_not_its_message():
    e = ModuleNotFoundError(f"No module named 'anthropic' ({S})", name="anthropic")
    text = C.closed_failure_text(e)
    assert "'anthropic' is not importable" in text and S not in text
    assert S not in C.closed_failure_text(ImportError(S))                # no module name: outward_text


def test_the_final_check_reads_a_systemexit_code():
    """The interpreter's row: an object whose ARGS were replaced but whose code still holds the text (round 6's helper,
    the reviewer's case) renders cleanly as a traceback and is refused only by reading the code."""
    stale = SystemExit(S)
    stale.args = (f"SystemExit{C._WITHHELD_SUFFIX}",)
    assert stale.code == S and S not in "".join(traceback.format_exception_only(stale))
    assert not C._display_safe(stale)
    assert not C._display_safe(SystemExit(S))
    fresh = SystemExit(f"SystemExit{C._WITHHELD_SUFFIX}")
    assert C._display_safe(fresh)
    assert C._display_safe(C.withheld_defect(SystemExit(S)))


_MCP_BOUNDARY_PROGRAM = _PROVIDER + """import sys
from veracium import mcp_server
def boom():
    raise SystemExit(sys.argv[1])
mcp_server.build_memory = boom
mcp_server.main([])
"""


def test_the_mcp_entry_withholds_a_text_exit(tmp_path):
    # the entry reaches build_memory only with the SDK installed (without it, it stops at the closed mcp:needs-sdk exit)
    pytest.importorskip("mcp")
    run = _run(tmp_path, _MCP_BOUNDARY_PROGRAM, S)
    assert run.returncode == 1 and "its message is withheld" in run.stderr, run.stderr
    assert S not in run.stderr + run.stdout


# ==== R7-01: the process's display hooks and log lines ================================================================

_HOOK_PROGRAM = """import sys, gc, threading, warnings, logging, asyncio
S, which, entry = sys.argv[1], sys.argv[2], sys.argv[3] == "entry"
def fault(*a):
    if which == "unraisable":
        class D:
            def __del__(self):
                raise ValueError(S)
        D()
        gc.collect()
    elif which == "thread":
        def boom():
            raise ValueError(S)
        t = threading.Thread(target=boom)
        t.start()
        t.join()
    elif which == "warning":
        warnings.warn(UserWarning(S))
    elif which == "log":
        logging.getLogger("thirdparty").error("failed on %s", S)
    elif which == "asyncio":
        loop = asyncio.new_event_loop()
        fut = loop.create_future()
        fut.set_exception(ValueError(S))
        del fut
        gc.collect()
        loop.close()
    return 0
if entry:
    from veracium import cli
    cli._VERBS["selfcheck"] = fault
    sys.exit(cli.main(["selfcheck"]))
fault()
"""
_HOOK_MARK = {"unraisable": "Exception ignored:", "thread": "Exception in a thread:", "warning": "UserWarning:",
              "log": "thirdparty ERROR:", "asyncio": "asyncio ERROR:"}


@pytest.mark.parametrize("which", list(_HOOK_MARK))
def test_the_entry_hooks_withhold_each_display(tmp_path, which):
    """Each display the interpreter makes of an exception or warning the product did not raise to the entry:
    through the entry, it prints its closed line; the same program WITHOUT the entry prints the sentinel, so the
    case reaches its sink (the control that makes the witness discriminating)."""
    bare = _run(tmp_path, _HOOK_PROGRAM, S, which, "bare")
    assert S in bare.stderr, (which, bare.stderr[-300:])
    run = _run(tmp_path, _HOOK_PROGRAM, S, which, "entry")
    assert run.returncode == 0, run.stderr[-500:]
    assert _HOOK_MARK[which] in run.stderr, (which, run.stderr[-500:])
    assert S not in run.stderr + run.stdout


_NUDGE_AFTER_S, _NUDGE_MAX, _NUDGE_BASE = 5.0, 12, 100000


def _stdio(tmp_path, lines, wait_for=(), **over):
    """Drive the real stdio server: send `lines` after the handshake, keep stdin OPEN until a response to each id in
    `wait_for` and to a final ping has arrived (the SDK drops requests still in flight when stdin closes), then close
    it and collect both streams.

    Round 9: after `_NUDGE_AFTER_S` with no output while a response is still owed, the driver sends a `ping` of its own
    (ids from `_NUDGE_BASE`), at most `_NUDGE_MAX` times. CORRECTED 2026-12-10: rounds 8 to 12 explained the stall this
    answered as the MCP SDK's. It was this driver's. Round 8 waited in select() and then called a buffered readline(), so
    replies that arrived together sat in our own buffer (modelcontextprotocol/python-sdk#3964, closed by its maintainer
    and confirmed here). Reading the descriptor, below, is the fix; the nudge stays for a server that is only slow, and
    because R9-01's closure tests exercise it.

    Round 9's RETURN (R9-01): the nudge must never narrow what a content assertion reads. `.stdout` and `.stderr` are
    the RAW streams: every byte the child wrote, read with os.read under the selector (never readline, which blocks on
    a partial line), a final unterminated line included, decoded once with surrogateescape (lossless). Nothing is
    dropped, and a nudge's reply stays in `.stdout`. Separately, for matching expected ids: `.parsed` is every complete
    JSON line but the replies to the ids this driver ACTUALLY issued as nudges (`.nudge_ids`, a recorded set, never a
    numeric range); `.raw_line_count` counts every line the child wrote. `.stdout_bytes`/`.stderr_bytes` are the bytes
    as read."""
    import os
    import selectors
    import time

    def rpc(i, method, params=None):
        m = {"jsonrpc": "2.0", "id": i, "method": method}
        if params is not None:
            m["params"] = params
        return json.dumps(m)
    first = [rpc(1, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                   "clientInfo": {"name": "r7", "version": "0"}}),
             json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"})]
    msgs = first + [x if isinstance(x, str) else rpc(*x) for x in lines] + [rpc(999, "ping")]
    proc = subprocess.Popen([sys.executable, "-c", MCP], env=_env(tmp_path, **over), cwd=tmp_path,
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    proc.stdin.write(("\n".join(msgs) + "\n").encode())
    proc.stdin.flush()
    raw = {proc.stdout.fileno(): bytearray(), proc.stderr.fileno(): bytearray()}
    sel = selectors.DefaultSelector()
    for f in (proc.stdout, proc.stderr):
        sel.register(f.fileno(), selectors.EVENT_READ)
    open_fds = set(raw)
    want, nudge_ids, scanned = set(wait_for) | {999}, set(), 0
    out_fd = proc.stdout.fileno()

    def pump(timeout):
        """Read whatever is ready, as bytes; True if stdout produced anything."""
        got = False
        for key, _ in sel.select(timeout=timeout):
            chunk = os.read(key.fd, 65536)
            if not chunk:
                sel.unregister(key.fd)
                open_fds.discard(key.fd)
                continue
            raw[key.fd].extend(chunk)
            got = got or key.fd == out_fd
        return got

    def ids_in_new_complete_lines():
        nonlocal scanned
        buf = raw[out_fd]
        end = buf.rfind(b"\n") + 1
        for line in bytes(buf[scanned:end]).splitlines():
            try:
                rid = json.loads(line).get("id")
            except (ValueError, AttributeError):
                rid = None
            want.discard(rid)
        scanned = max(scanned, end)

    deadline = time.monotonic() + 90
    quiet_since = time.monotonic()
    while want and out_fd in open_fds and time.monotonic() < deadline:
        if pump(1):
            quiet_since = time.monotonic()
            ids_in_new_complete_lines()
        elif time.monotonic() - quiet_since >= _NUDGE_AFTER_S and len(nudge_ids) < _NUDGE_MAX:
            nid = _NUDGE_BASE + len(nudge_ids) + 1
            nudge_ids.add(nid)
            proc.stdin.write((rpc(nid, "ping") + "\n").encode())
            proc.stdin.flush()
            quiet_since = time.monotonic()
    proc.stdin.close()
    end_by = time.monotonic() + 60
    while open_fds and time.monotonic() < end_by:
        pump(1)
    proc.wait(timeout=max(1, end_by - time.monotonic()))
    ids_in_new_complete_lines()
    out_b, err_b = bytes(raw[out_fd]), bytes(raw[proc.stderr.fileno()])
    err = err_b.decode("utf-8", "surrogateescape")
    assert not want, ("no response for", want, err[-500:])
    run = subprocess.CompletedProcess(proc.args, proc.returncode, out_b.decode("utf-8", "surrogateescape"), err)
    run.stdout_bytes, run.stderr_bytes, run.nudge_ids = out_b, err_b, frozenset(nudge_ids)
    run.raw_line_count = len(out_b.splitlines())
    parsed = []
    for line in out_b.splitlines():
        try:
            m = json.loads(line)
        except ValueError:
            continue
        if isinstance(m, dict) and m.get("id") in nudge_ids:
            continue                                      # a reply to a nudge this driver sent: id matching only
        parsed.append(m)
    run.parsed = parsed
    return run


def test_the_stdio_server_echoes_no_protocol_input(tmp_path):
    """The live stdio server (dev's probe beside R7-01): the MCP SDK logs protocol input (a malformed line, an unknown
    method, an unknown tool or prompt) and answered an unknown tool with its name. Read back from actual stderr and
    stdout: no sentinel; the SDK's log lines are reached and withheld; the unknown tool's result is the closed text."""
    pytest.importorskip("mcp")
    from veracium.mcp_server import UNKNOWN_TOOL_TEXT
    run = _stdio(tmp_path, [
        "{not json " + S,
        json.dumps({"jsonrpc": "2.0", "id": 2, "method": S}),
        (3, "tools/call", {"name": S, "arguments": {}}),
        (4, "tools/call", {"name": "recall", "arguments": {S: S}}),
        json.dumps({"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": S}),
        json.dumps([S]),
        (6, "prompts/get", {"name": S}),
        (7, "resources/read", {"uri": "file:///" + S}),
    ], wait_for=(3, 4, 6, 7))
    assert S not in run.stderr and S not in run.stdout
    assert C._WITHHELD_LOG in run.stderr                          # the SDK's lines were reached, and withheld
    by_id = {m.get("id"): m for m in run.parsed if isinstance(m, dict)}
    assert by_id[3]["result"]["isError"] and by_id[3]["result"]["content"][0]["text"] == UNKNOWN_TOOL_TEXT, by_id[3]
    from veracium.mcp_server import REQUEST_REFUSED_TEXT
    assert by_id[6]["error"]["message"] == REQUEST_REFUSED_TEXT.format(kind="GetPromptRequest"), by_id[6]
    assert by_id[7]["error"]["message"] == REQUEST_REFUSED_TEXT.format(kind="ReadResourceRequest"), by_id[7]


def test_the_stdio_server_still_logs_its_capability(tmp_path):
    """Control: the closed handler still prints a declared value (0031's operator line)."""
    pytest.importorskip("mcp")
    run = _stdio(tmp_path, [], VERACIUM_MCP_CAPABILITY="direct")
    assert "host capability 'direct'" in run.stderr, run.stderr[-600:]


# ==== R7-03: an exception's own formatter can put input BEFORE the withheld suffix =====================================

class PrefixedError(Exception):
    """The reviewer's case: a fixed formatter over a separate input-bearing attribute; class and module are fixed."""
    def __init__(self, message):
        super().__init__(message)
        self.prefix = message

    def __str__(self):
        return f"{self.prefix}: {self.args[0]}"


@pytest.mark.parametrize("make,kind", [
    (lambda: PrefixedError(S), "leaf"),
    (lambda: ExceptionGroup("g", [PrefixedError(S)]), "group-child"),
    (lambda: ValueError(S), "control-leaf"),
    (lambda: ExceptionGroup("g", [ValueError(S)]), "control-group-child"),
], ids=["leaf", "group-child", "control-leaf", "control-group-child"])
def test_an_input_bearing_prefix_is_withheld(monkeypatch, make, kind):
    """R7-03 (research's addition: the group child is a second route, a leaf child keeps its object with args
    replaced). The prefix check refuses the prefixed display, so the object is replaced; the controls are withheld
    as themselves."""
    original = make()
    assert S in "".join(traceback.format_exception(original))
    monkeypatch.setitem(cli._VERBS, "selfcheck", lambda *a: (_ for _ in ()).throw(make()))
    with pytest.raises(BaseException) as caught:
        cli.main(["selfcheck"])
    shown = "".join(traceback.format_exception(caught.value))
    assert S not in shown
    if kind == "control-leaf":
        assert type(caught.value) is ValueError
    if kind.endswith("group-child"):
        assert isinstance(caught.value, BaseExceptionGroup)


# ==== the reviewer's round-7 file, as shipped =========================================================================

def test_the_reviewers_round_7_file_is_stored_byte_for_byte():
    manifest = json.loads((ROOT / "specs/evidence/0055/reviewer-obligations/DIGESTS.json").read_text())
    r7 = manifest["files"]["round7"]
    import hashlib
    for member, digest in r7["members"].items():
        assert hashlib.sha256((ROOT / "specs/evidence/0055/reviewer-obligations" / member).read_bytes()).hexdigest() \
            == digest, member
