"""pytest plugin for classify_cells.py: record, per cell FILE, what its tests read under tests/ (never imported by the
product; loaded only with `-p _cell_audit` from classify_cells.py's own subprocess).

Audit events (sys.addaudithook): `open` of a path under tests/ (bytecode under __pycache__ is excluded: it is derived from
a source already recorded), `os.listdir`/`os.scandir` of a directory under tests/ (a verdict that depends on which files
EXIST), and `subprocess.Popen` (a child's reads are invisible to this hook). Reads during collection are recorded under
"<collect>"; each test's under its file.

Research's read of 205207f4 closed two latent gaps here: a module's COLLECTION (its import, its parametrize arguments) is
attributed to that module's cell file, not to "<collect>", so a module that globs tests/ at import is WIDE; and a
fixture of session, package, module or class scope is recorded under "<shared:NAME>", whatever cell first set it up,
with every cell's fixture names recorded so the classifier can give each cell that USES it the fixture's reads, and
mark it WIDE if the fixture lists or spawns."""
import collections
import json
import os
import sys

import pytest

TESTS = os.path.realpath("tests")
REPO = os.path.realpath(".")
# research's read of 7424b67f: core cells load oracles from specs/evidence/ (run_model.py, grounding_model.py,
# generate_oracle.py) that no pin held; OPENS are recorded repo-wide, so a file a cell reads outside tests/ joins its
# part's pin. Excluded: git's own files, bytecode, and virtualenvs (installed packages are not the tree under test).
_SKIP_DIRS = {".git", "__pycache__", ".venv", "venv", ".tox", ".mypy_cache", ".pytest_cache"}
CUR = ["<collect>"]
R = collections.defaultdict(lambda: {"reads": set(), "lists": set(), "spawns": set(), "uses": set()})


def _rel(arg):
    try:
        p = os.path.realpath(os.fsdecode(arg))
    except (TypeError, ValueError):
        return None
    return os.path.relpath(p) if (p == TESTS or p.startswith(TESTS + os.sep)) else None


def _rel_repo(arg):
    try:
        p = os.path.realpath(os.fsdecode(arg))
    except (TypeError, ValueError):
        return None
    if not p.startswith(REPO + os.sep):
        return None
    rel = os.path.relpath(p, REPO)
    # src/veracium is pinned WHOLE in both parts, and its modules are imported once per process, so recording them
    # charged whichever cell imported first (a -n 4 / -n 6 difference): not recorded
    if rel.startswith("src" + os.sep + "veracium" + os.sep):
        return None
    return None if _SKIP_DIRS & set(rel.split(os.sep)) else rel


def _from_import_machinery() -> bool:
    """True when the event is raised under Python's import system (research's addendum on 09e37064): FileFinder filling
    its directory cache, or importlib.metadata scanning every sys.path entry (tests/ is on sys.path). Those listings
    are cached ONCE PER PROCESS, so they charge whichever cell first triggers them in each xdist worker: counting them
    made the classification depend on scheduling. Import resolution is covered by the static closure and the modules
    each worker holds, so these listings are not a cell's dependency on directory membership."""
    # research's read of 40ccf6d7: judge only the frame that CALLED os.listdir/os.scandir. Every ancestor is not a
    # cause: a module's own top-level code runs inside importlib's loader frames, so walking the whole stack ignored a
    # cell's own import-time listing (its parametrize source), the collection-time case this plugin exists to see.
    f = sys._getframe(2)
    name = f.f_code.co_filename if f is not None else ""
    return ("importlib" in name and ("_bootstrap" in name or "metadata" in name)) or name.startswith("<frozen importlib")


def _hook(event, args):
    rec = R[CUR[0].split("::")[0]]
    if event == "open" and args and isinstance(args[0], (str, bytes, os.PathLike)):
        rel = _rel_repo(args[0])
        if rel and os.path.isfile(rel):
            rec["reads"].add(rel)
    elif event in ("os.listdir", "os.scandir") and args and not _from_import_machinery():
        rel = _rel(args[0] if args[0] is not None else ".")
        if rel and "__pycache__" not in rel.split(os.sep):
            rec["lists"].add(rel)
    elif event == "subprocess.Popen" and args:
        exe = os.fsdecode(args[0]) if isinstance(args[0], (str, bytes)) else str(args[0])
        argv = args[1] if len(args) > 1 and isinstance(args[1], (list, tuple)) else []
        rec["spawns"].add(" ".join([os.path.basename(exe)] + [str(a) for a in argv[1:3]])[:120])


sys.addaudithook(_hook)


def pytest_runtest_setup(item):
    CUR[0] = item.nodeid
    R[item.nodeid.split("::")[0]]["uses"].update(item.fixturenames)


@pytest.hookimpl(hookwrapper=True)
def pytest_make_collect_report(collector):
    """A module's collection (import, parametrize arguments) belongs to its cell file."""
    if isinstance(collector, pytest.Module):
        prev, CUR[0] = CUR[0], os.path.relpath(str(collector.path))
        try:
            yield
        finally:
            CUR[0] = prev
    else:
        yield


@pytest.hookimpl(hookwrapper=True)
def pytest_fixture_setup(fixturedef, request):
    """A shared fixture's reads belong to the fixture, and through it to every cell that uses it."""
    if fixturedef.scope != "function":
        prev, CUR[0] = CUR[0], f"<shared:{fixturedef.argname}>"
        try:
            yield
        finally:
            CUR[0] = prev
    else:
        yield


def pytest_runtest_teardown(item):
    CUR[0] = item.nodeid


def pytest_sessionfinish(session):
    # a module imported at run time is usually loaded from its cached bytecode, which `open` above excludes; record
    # every tests/ module this process holds, unattributed ("<modules>"), so the core pin names its SOURCE regardless
    for m in list(sys.modules.values()):
        f = getattr(m, "__file__", None)
        rel = _rel(f) if f else None
        if rel and rel.endswith(".py"):
            R["<modules>"]["reads"].add(rel)
    wid = os.environ.get("PYTEST_XDIST_WORKER", "main")
    out = {k: {a: sorted(b) for a, b in v.items()} for k, v in R.items()}
    with open(os.path.join(os.environ["CELL_AUDIT_DIR"], f"{wid}.json"), "w") as f:
        json.dump(out, f)
