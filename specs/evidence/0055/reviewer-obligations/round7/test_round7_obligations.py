"""Independent 0055 R7 boundary obligations. All stores and faults are temporary.

Run with REVIEW_PIN pointing at the supplied source and its src on PYTHONPATH.
Failure assertions deliberately report booleans, not the echoed fixture text.
"""
from pathlib import Path
import asyncio
import importlib.util
import inspect
import os
import sqlite3
import subprocess
import sys
import traceback

import pytest

ROOT = Path(os.environ['REVIEW_PIN'])
SENTINEL = 'review-round7-caller-text-40813'


def load(name, relative):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def startup(tmp_path, argv, **overrides):
    """Actual process stderr; no library formatter or exception wrapper is stubbed."""
    env = {**os.environ, 'XDG_CONFIG_HOME': str(tmp_path/'config'),
           'XDG_STATE_HOME': str(tmp_path/'state'),
           'ANTHROPIC_API_KEY': 'review-only-unused',
           'VERACIUM_DB_PATH': str(tmp_path/'memory.db')}
    for k in ('VERACIUM_AUDIT_LOG', 'VERACIUM_MCP_CAPABILITY', 'VERACIUM_MCP_ERASURE'):
        env.pop(k, None)
    env.update(overrides)
    return subprocess.run([sys.executable, '-c',
        'import sys; from veracium.cli import main; sys.exit(main(sys.argv[1:]))', *argv],
        env=env, capture_output=True, text=True, timeout=60)


@pytest.mark.parametrize('route', ['direct', 'cli-dispatch'])
def test_r7_01_mcp_store_startup_does_not_print_input_path(tmp_path, route):
    path = tmp_path / (SENTINEL + '.db')
    with sqlite3.connect(path) as conn:
        conn.execute('PRAGMA user_version = 999')
    env = {'VERACIUM_DB_PATH': str(path)}
    if route == 'cli-dispatch':
        run = startup(tmp_path, ['mcp'], **env)
    else:
        # The standalone entry point; the shared setup installs only temporary config.
        env.update(XDG_CONFIG_HOME=str(tmp_path/'config'), XDG_STATE_HOME=str(tmp_path/'state'),
                   ANTHROPIC_API_KEY='review-only-unused')
        e = {**os.environ, **env}
        for k in ('VERACIUM_AUDIT_LOG', 'VERACIUM_MCP_CAPABILITY', 'VERACIUM_MCP_ERASURE'):
            e.pop(k, None)
        run = subprocess.run([sys.executable, '-c', 'from veracium.mcp_server import main; main([])'],
                             env=e, capture_output=True, text=True, timeout=60)
    assert run.returncode == 1
    assert 'newer' in run.stderr and 'failed to start' in run.stderr
    leaked = SENTINEL in run.stderr
    assert not leaked, 'the real MCP startup refusal printed the supplied path'


@pytest.mark.parametrize('variable', ['VERACIUM_MCP_CAPABILITY', 'VERACIUM_MCP_ERASURE'])
def test_r7_01_mcp_configuration_refusal_is_closed(tmp_path, variable):
    run = startup(tmp_path, ['mcp'], **{variable: SENTINEL})
    assert run.returncode == 1 and 'refusing to start' in run.stderr and variable in run.stderr
    leaked = SENTINEL in run.stderr
    assert not leaked, 'the real configuration refusal printed the supplied value'


@pytest.mark.parametrize('argv', [[SENTINEL], ['selfcheck', '--'+SENTINEL], ['mcp', SENTINEL]])
def test_r7_01_argument_refusal_does_not_echo_input(tmp_path, argv):
    run = startup(tmp_path, argv)
    assert run.returncode in (1, 2)
    assert ('invalid choice' in run.stderr or 'unrecognized arguments' in run.stderr or
            'unknown argument' in run.stderr)
    leaked = SENTINEL in run.stderr
    assert not leaked, 'the real parser or MCP argument refusal echoed caller input'


def test_r7_01_migration_backup_refusal_does_not_echo_input(tmp_path):
    run = startup(tmp_path, ['migrate', '--db', str(tmp_path/'unused.db'),
                            '--i-have-quiesced', '--backup', SENTINEL+' contains spaces'])
    assert run.returncode == 2 and 'invalid --backup' in run.stderr
    assert not (tmp_path/'unused.db').exists(), 'the refusal must precede opening a store'
    leaked = SENTINEL in run.stderr
    assert not leaked, 'migration backup validation printed the supplied value'


@pytest.mark.parametrize('base', [1, 13, 15])
def test_r7_01_migration_write_failure_keeps_recovery_without_path(tmp_path, monkeypatch, capsys, base):
    """Real migration and real exception; only terminal sidecar fsync is faulted."""
    t = load('r7_migration_fixtures', 'tests/test_0018_r4_closures.py')
    path = t._store(tmp_path/(SENTINEL+'.db'), base)
    calls = t._fsync_fault(monkeypatch, nth=3)
    from veracium import cli
    code = cli.main(['migrate', '--db', path, '--i-have-quiesced', '--backup', 'review-copy'])
    output = capsys.readouterr()
    assert len(calls) >= 3 and t._stamp(path) == base + 1
    assert code == 3 and 'MigrationAuditWriteError:' in output.err
    assert 'audit_committed: False' in output.err and 'rungs committed by this walk: 1' in output.err
    assert 'action: audit-record-not-published:' in output.err
    leaked = SENTINEL in output.out + output.err
    assert not leaked, 'migration reached terminal-write failure and printed the caller path'


@pytest.mark.parametrize('kind', ['SystemExit', 'GeneratorExit', 'bare-BaseException'])
def test_r7_02_cli_defect_outside_caught_kinds_withholds_text(monkeypatch, kind):
    from veracium import cli
    cls = {'SystemExit': SystemExit, 'GeneratorExit': GeneratorExit, 'bare-BaseException': BaseException}[kind]
    reached = []
    def fault(*args):
        reached.append(True)
        raise cls(SENTINEL)
    monkeypatch.setitem(cli._VERBS, 'selfcheck', fault)
    with pytest.raises(BaseException) as caught:
        cli.main(['selfcheck'])
    assert reached == [True]
    assert not isinstance(caught.value, Exception), 'retain termination/control-flow category'
    shown = ''.join(traceback.format_exception_only(caught.value))
    leaked = SENTINEL in shown
    assert not leaked, 'a verb-raised terminating exception escaped with its message'


@pytest.mark.parametrize('code', [None, 0, 2])
def test_control_numeric_systemexit_preserves_exit_status(monkeypatch, code):
    from veracium import cli
    def fault(*args):
        raise SystemExit(code)
    monkeypatch.setitem(cli._VERBS, 'selfcheck', fault)
    with pytest.raises(SystemExit) as caught:
        cli.main(['selfcheck'])
    assert caught.value.code == code


def test_r7_02_final_formatter_covers_interpreter_systemexit_display(tmp_path):
    """SystemExit's process display reads code, not args or format_exception_only."""
    program = '''import os, traceback
from veracium import credentials as C
token = os.environ['REVIEW_SENTINEL']
error = C.withheld_defect(SystemExit(token))
assert C._display_safe(error)
assert token not in ''.join(traceback.format_exception_only(error))
raise error from None
'''
    run = subprocess.run([sys.executable, '-c', program],
                         env={**os.environ, 'REVIEW_SENTINEL': SENTINEL},
                         capture_output=True, text=True, timeout=60)
    assert run.returncode == 1 and 'AssertionError' not in run.stderr
    leaked = SENTINEL in run.stderr
    assert not leaked, 'the final render check accepted an object whose SystemExit.code prints raw'


def test_control_migration_read_exception_contains_only_closed_fields():
    from veracium.store import release_migration as rm
    op = 'op-00000000-0000-4000-8000-000000000001'
    for failure in ('missing', 'malformed', 'mismatched'):
        exc = rm.MigrationAuditReadError(op, failure, 'migrated', cause=ValueError(SENTINEL))
        assert SENTINEL not in str(exc)
        assert failure in str(exc) and op in str(exc)


def test_control_ordinary_cli_defect_is_withheld(monkeypatch):
    from veracium import cli
    def fault(*args):
        raise ValueError(SENTINEL)
    monkeypatch.setitem(cli._VERBS, 'selfcheck', fault)
    with pytest.raises(ValueError) as caught:
        cli.main(['selfcheck'])
    assert SENTINEL not in ''.join(traceback.format_exception_only(caught.value))
    assert caught.value.__suppress_context__


def test_control_fixed_provider_guidance_is_preserved(monkeypatch):
    from veracium import cli
    monkeypatch.delenv('ANTHROPIC_API_KEY', raising=False)
    with pytest.raises(SystemExit) as caught:
        cli.main(['selfcheck'])
    assert 'needs an LLM provider' in str(caught.value)
    assert 'pip install' in str(caught.value)


class PrefixedError(Exception):
    """A fixed formatter: both prefix and argument are ordinary instance data."""
    def __init__(self, message):
        super().__init__(message)
        self.prefix = message

    def __str__(self):
        return f'{self.prefix}: {self.args[0]}'


def prefix_display(monkeypatch, *, relax):
    from veracium import cli, credentials as C
    assert SENTINEL in ''.join(traceback.format_exception_only(PrefixedError(SENTINEL)))
    if relax:
        # The EXACT replacement of research's formats-as-prefix-any row.
        old = 'if line.endswith(tail) and _TYPE_PREFIX.fullmatch(line[: -len(tail)]):'
        new = 'if line.endswith(tail):'
        source = inspect.getsource(C._formats_as)
        assert source.count(old) == 1
        namespace = dict(C.__dict__)
        exec(compile(source.replace(old, new), '<review-prefix-mutation>', 'exec'), namespace)
        monkeypatch.setattr(C, '_formats_as', namespace['_formats_as'])
    reached = []
    def fault(*args):
        reached.append(True)
        raise PrefixedError(SENTINEL)
    monkeypatch.setitem(cli._VERBS, 'selfcheck', fault)
    with pytest.raises(Exception) as caught:
        cli.main(['selfcheck'])
    assert reached == [True]
    return ''.join(traceback.format_exception_only(caught.value))


def test_control_current_prefix_check_withholds_exception_prefix(monkeypatch):
    assert SENTINEL not in prefix_display(monkeypatch, relax=False)


def test_r7_03_classified_equivalent_prefix_mutant_cannot_display_input(monkeypatch):
    """The package classes this exact mutant as equivalent; observe the distinction."""
    leaked = SENTINEL in prefix_display(monkeypatch, relax=True)
    assert not leaked, 'the purportedly equivalent prefix mutation accepts input before the withheld suffix'


@pytest.mark.parametrize('argv', [['--help'], ['mcp', '--help']])
def test_control_help_still_exits_cleanly(tmp_path, argv):
    run = startup(tmp_path, argv)
    assert run.returncode == 0 and ('usage:' in run.stdout.lower() or 'options:' in run.stdout.lower())
