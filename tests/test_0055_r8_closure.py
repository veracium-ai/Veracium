"""specs/0055 round 8: the external build review's R8-01 and the sink index's allow-list (the reviewer's answer 0), with
research's stage-1 read (research d393e765) taken whole.

R8-01: the entry boundary (`credentials.run_entry`) covered the command body but not its own setup. The closed display
hooks were installed BEFORE its `try`, and the MCP entry configured its log handler before calling it, so a failure in
either left through the interpreter's ordinary display, its message unwithheld. Both now run inside the `try`. Here:

- a fault injected at EACH setup step, through each REAL entry in its own process (nothing replaced but the faulting
  step): the `threading` import (the reviewer's fault), each of the four hook assignments in turn (so the hooks
  installed before the fault are left installed: partial installation), and the MCP entry's logging configuration;
  each case asserts the hooks' state after the fault, a nonzero exit with the withheld defect, and the fault's value on
  no stream (stdout, stderr and the log handler's output, which writes to stderr);
- the census of the property research named: every module-level statement in src/veracium reads no input (environment,
  argv, stdin, a path or a file), since importing the entry module is the one step no boundary covers; with a planted
  control per form, so an empty census is not a blind one.

The sink index's allow-list: every `.write(`/`.writelines(` in src/veracium is a derived row or a declared non-sink, and
an unresolved receiver fails; one plant per receiver form.
"""
from __future__ import annotations

import ast
import importlib.util
import os
import pathlib
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
S = "r8-setup-fault-sentinel-61803"


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


OS = _load("veracium_r8_outward_sinks", "specs/evidence/0055/outward_sinks.py")


def _env(tmp_path, **over):
    env = {**os.environ, "PYTHONPATH": str(SRC) + os.pathsep + os.environ.get("PYTHONPATH", ""),
           "XDG_CONFIG_HOME": str(tmp_path / "cfg"), "XDG_STATE_HOME": str(tmp_path / "state"),
           "VERACIUM_DB_PATH": str(tmp_path / "memory.db"), "PYTHONDONTWRITEBYTECODE": "1", "R8_S": S}
    for k in ("VERACIUM_AUDIT_LOG", "VERACIUM_MCP_CAPABILITY", "VERACIUM_MCP_ERASURE", "ANTHROPIC_API_KEY"):
        env.pop(k, None)
    env.update(over)
    return env


# ==== R8-01: a fault at each setup step, through each real entry ======================================================

# The child program: it records the real modules first, injects ONE fault, runs the real entry with `--help` (which
# reaches no store and no provider), and on the way out reports each hook's state by identity, then re-raises so the
# interpreter displays the entry's own result. The fault's value comes from the environment, so it is in no source
# line a traceback could quote.
_PROGRAM = '''import builtins, logging, os, sys, threading, types, warnings
S = os.environ["R8_S"]
from veracium import credentials as C
from veracium import {entry} as entry
REAL = {{"sys": sys, "threading": threading, "warnings": warnings, "logging": C._logging}}

class Faulty(types.ModuleType):
    """A stand-in for one module: reads go to the real module; assigning the named attribute raises."""
    def __init__(self, real, attr):
        super().__init__(real.__name__)
        object.__setattr__(self, "_real", real)
        object.__setattr__(self, "_attr", attr)
    def __getattr__(self, name):
        return getattr(object.__getattribute__(self, "_real"), name)
    def __setattr__(self, name, value):
        if name == object.__getattribute__(self, "_attr"):
            raise RuntimeError(S)
        setattr(object.__getattribute__(self, "_real"), name, value)

FAULT = {fault!r}
if FAULT == "import-threading":                       # the reviewer's fault: the installer's own import fails
    original = builtins.__import__
    def importing(name, *a, **k):
        if name == "threading":
            print("FAULT-REACHED", flush=True)
            raise RuntimeError(S)
        return original(name, *a, **k)
    builtins.__import__ = importing
elif FAULT == "hook-1-unraisable":
    sys.modules["sys"] = Faulty(sys, "unraisablehook")
elif FAULT == "hook-2-thread":
    sys.modules["threading"] = Faulty(threading, "excepthook")
elif FAULT == "hook-3-showwarning":
    sys.modules["warnings"] = Faulty(warnings, "showwarning")
elif FAULT == "hook-4-lastresort":
    C._logging = Faulty(C._logging, "lastResort")
elif FAULT == "mcp-logging-setup":                     # research's addition 1: the MCP entry's log handler setup
    def failing(*a, **k):
        print("FAULT-REACHED", flush=True)
        raise RuntimeError(S)
    logging.basicConfig = failing

def state():
    rs, rt, rw, rl = REAL["sys"], REAL["threading"], REAL["warnings"], REAL["logging"]
    return [
        "closed" if rs.unraisablehook is C._withheld_unraisable else
        "default" if rs.unraisablehook is rs.__unraisablehook__ else "other",
        "closed" if rt.excepthook is C._withheld_thread_exception else
        "default" if rt.excepthook is rt.__excepthook__ else "other",
        "closed" if rw.showwarning is C._withheld_showwarning else
        "default" if rw.showwarning is rw._showwarning_orig else "other",
        "closed" if type(rl.lastResort) is C.WithheldStderrHandler else
        "default" if type(rl.lastResort) is rl._StderrHandler else "other",
    ]

try:
    entry.main(["--help"])
except BaseException:
    sys.modules["sys"], sys.modules["threading"], sys.modules["warnings"] = REAL["sys"], REAL["threading"], REAL["warnings"]
    C._logging = REAL["logging"]
    print("HOOKS", *state(), flush=True)
    raise
print("NO-FAULT", *state(), flush=True)
'''

# (fault, the entries it applies to, the hooks' state after it: unraisable, thread, showwarning, lastResort)
SETUP_FAULTS = [
    ("import-threading", ("cli", "mcp_server"), ["default", "default", "default", "default"]),
    ("hook-1-unraisable", ("cli", "mcp_server"), ["default", "default", "default", "default"]),
    ("hook-2-thread", ("cli", "mcp_server"), ["closed", "default", "default", "default"]),
    ("hook-3-showwarning", ("cli", "mcp_server"), ["closed", "closed", "default", "default"]),
    ("hook-4-lastresort", ("cli", "mcp_server"), ["closed", "closed", "closed", "default"]),
    ("mcp-logging-setup", ("mcp_server",), ["closed", "closed", "closed", "closed"]),
]
CASES = [(entry, fault, hooks) for fault, entries, hooks in SETUP_FAULTS for entry in entries]


def _run(tmp_path, entry, fault):
    program = _PROGRAM.format(entry=entry, fault=fault)
    return subprocess.run([sys.executable, "-c", program], env=_env(tmp_path), capture_output=True, text=True,
                          timeout=120, cwd=tmp_path)


@pytest.mark.parametrize("entry,fault,hooks", CASES, ids=[f"{e}-{f}" for e, f, _ in CASES])
def test_a_setup_fault_at_either_entry_is_withheld(tmp_path, entry, fault, hooks):
    """R8-01: the fault leaves as the withheld defect (nonzero, its class and the withheld message), never its value;
    the hooks installed before it stay the closed ones and the rest stay the interpreter's defaults (no half-restored
    state); the value is on no stream."""
    run = _run(tmp_path, entry, fault)
    out = run.stdout.splitlines()
    assert run.returncode != 0, (run.returncode, run.stdout, run.stderr)
    assert S not in run.stdout and S not in run.stderr, (fault, run.stderr[-800:])
    assert f"RuntimeError{_withheld_suffix()}" in run.stderr, run.stderr[-800:]
    assert [ln.split()[1:] for ln in out if ln.startswith("HOOKS ")] == [hooks], (fault, out)
    if fault in ("import-threading", "mcp-logging-setup"):
        assert "FAULT-REACHED" in out, out                # the fault was reached, not bypassed


def _withheld_suffix() -> str:
    sys.path.insert(0, str(SRC))
    try:
        from veracium import credentials as C
        return C._WITHHELD_SUFFIX
    finally:
        sys.path.remove(str(SRC))


@pytest.mark.parametrize("entry", ["cli", "mcp_server"])
def test_the_setup_fault_harness_installs_every_hook_without_a_fault(tmp_path, entry):
    """The control: the same program with no fault runs `--help` cleanly and leaves all four hooks closed, so a
    fault case's `default` states are the fault's doing, not the harness's."""
    run = _run(tmp_path, entry, "none")
    assert run.returncode == 0, run.stderr[-800:]                  # the CLI's `--help` ends as SystemExit(0)
    reports = [ln.split() for ln in run.stdout.splitlines() if ln.startswith(("NO-FAULT ", "HOOKS "))]
    assert [r[1:] for r in reports] == [["closed"] * 4], run.stdout


# ==== the import-time census: module-level code reads no input ========================================================

_INPUT_ATTRS = {"environ", "argv", "stdin", "getenv", "getcwd", "cwd", "home", "expanduser", "expandvars", "listdir",
                "scandir", "iterdir", "glob", "rglob", "read_text", "read_bytes", "exists", "is_file", "is_dir",
                "stat", "open"}
_INPUT_CALLS = {"open", "input", "getenv"}
_INPUT_NAMES = {"environ", "argv"}


def import_time_inputs(tree) -> list:
    """Every read of an input in code that runs when the module is imported: module and class bodies, decorators and
    argument defaults (function bodies and lambdas run later, inside a boundary)."""
    found = []

    def expr(e):
        stack = [e]
        while stack:
            n = stack.pop()
            if isinstance(n, ast.Lambda):
                continue
            if isinstance(n, ast.Attribute) and n.attr in _INPUT_ATTRS:
                found.append((n.lineno, ast.unparse(n)))
            elif isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in _INPUT_CALLS:
                found.append((n.lineno, ast.unparse(n.func)))
            elif isinstance(n, ast.Name) and n.id in _INPUT_NAMES:
                found.append((n.lineno, n.id))
            stack.extend(ast.iter_child_nodes(n))

    def stmt(node):
        for ch in ast.iter_child_nodes(node):
            if isinstance(ch, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for d in ch.decorator_list:
                    expr(d)
                for d in ch.args.defaults + [x for x in ch.args.kw_defaults if x is not None]:
                    expr(d)
            elif isinstance(ch, ast.expr):
                expr(ch)
            else:
                stmt(ch)
    stmt(tree)
    return found


def test_no_module_reads_input_when_imported():
    """The one step no boundary covers is importing the entry module, which the console script does before `main`
    runs; so no module in src/veracium (the entry modules import the whole package) reads an input at import."""
    hits = {}
    for f in sorted((SRC / "veracium").rglob("*.py")):
        found = import_time_inputs(ast.parse(f.read_text(encoding="utf-8")))
        if found:
            hits[str(f.relative_to(SRC))] = found
    assert hits == {}, hits


_PLANTED_IMPORT_READS = {
    "environ": "import os\nX = os.environ.get('A')\n",
    "getenv": "import os\nX = os.getenv('A')\n",
    "argv": "import sys\nX = sys.argv[1:]\n",
    "stdin": "import sys\nX = sys.stdin\n",
    "open": "X = open('a').read()\n",
    "read_text": "import pathlib\nX = pathlib.Path('a').read_text()\n",
    "home": "import pathlib\nX = pathlib.Path.home()\n",
    "cwd": "import os\nX = os.getcwd()\n",
    "class-body": "import os\nclass K:\n    X = os.environ['A']\n",
    "decorator": "import os\n@deco(os.environ['A'])\ndef f():\n    pass\n",
    "default": "import os\ndef f(x=os.environ.get('A')):\n    pass\n",
    "comprehension": "import os\nX = [k for k in os.environ]\n",
}


@pytest.mark.parametrize("form", sorted(_PLANTED_IMPORT_READS))
def test_the_import_census_finds_each_planted_read(form):
    """The census's controls: each form, planted at import time, is found; the same read inside a function body (run
    later, inside the boundary) is not."""
    assert import_time_inputs(ast.parse(_PLANTED_IMPORT_READS[form])), form
    assert import_time_inputs(ast.parse("import os\ndef f():\n    return os.environ.get('A')\n")) == []


# ==== the sink index: closed by allow-list for writes =================================================================

def test_every_write_call_is_a_sink_row_or_a_declared_non_sink():
    """Every `.write(`/`.writelines(` in src/veracium is a derived row or in NON_SINK_WRITES, and none is unresolved;
    each declared non-sink still exists; the warning hook's `(file or sys.stderr).write` is a derived row."""
    w = OS.write_calls()
    assert w["unresolved"] == [], w["unresolved"]
    assert set(w["declared"]) == set(OS.NON_SINK_WRITES), sorted(set(w["declared"]) ^ set(OS.NON_SINK_WRITES))
    assert "veracium.credentials:_withheld_showwarning:stream-write:1" in OS.derive()
    assert "veracium.credentials:_withheld_showwarning:stream-write:1" in OS.INDEX


_PLANTED_WRITES = {
    # receiver form: (source, the expected classification)
    "boolop-stream": ("import sys\ndef f(file=None):\n    (file or sys.stderr).write('x')\n", "sink"),
    "ifexp-stream": ("import sys\ndef f(a, b):\n    (a if b else sys.stdout).write('x')\n", "sink"),
    "dunder-stream": ("import sys\ndef f():\n    sys.__stderr__.write('x')\n", "sink"),
    "writelines-stream": ("import sys\ndef f():\n    sys.stderr.writelines(['x'])\n", "sink"),
    "boolop-no-stream": ("def f(a, b):\n    (a or b).write('x')\n", "unresolved"),
    "subscript": ("import sys\ndef f():\n    [sys.stderr][0].write('x')\n", "unresolved"),
    "call-result": ("import sys\ndef f():\n    getattr(sys, 'stderr').write('x')\n", "unresolved"),
    "bound-name": ("import sys\ndef f():\n    err = sys.stderr\n    err.write('x')\n", "unresolved"),
    "attribute-other": ("def f(self):\n    self.out.write('x')\n", "unresolved"),
}


@pytest.mark.parametrize("form", sorted(_PLANTED_WRITES))
def test_the_write_allow_list_classifies_each_planted_receiver(tmp_path, form):
    """One plant per receiver form: a stream (or a choice that may be one) is a derived row; anything else that is not
    declared fails as unresolved, so a new receiver form cannot pass unseen."""
    source, want = _PLANTED_WRITES[form]
    pkg = tmp_path / "veracium"
    pkg.mkdir()
    (pkg / "planted.py").write_text(source)
    w = OS.write_calls(pkg)
    got = "sink" if w["sinks"] else "unresolved" if w["unresolved"] else "declared"
    assert got == want, (form, w)
