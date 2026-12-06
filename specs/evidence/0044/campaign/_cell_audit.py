"""pytest plugin for classify_cells.py: record, per cell FILE, what its tests read under tests/ (never imported by the
product; loaded only with `-p _cell_audit` from classify_cells.py's own subprocess).

Audit events (sys.addaudithook): `open` of a path under tests/ (bytecode under __pycache__ is excluded: it is derived from
a source already recorded), `os.listdir`/`os.scandir` of a directory under tests/ (a verdict that depends on which files
EXIST), and `subprocess.Popen` (a child's reads are invisible to this hook). Reads during collection are recorded under
"<collect>"; each test's under its file."""
import collections
import json
import os
import sys

TESTS = os.path.realpath("tests")
CUR = ["<collect>"]
R = collections.defaultdict(lambda: {"reads": set(), "lists": set(), "spawns": set()})


def _rel(arg):
    try:
        p = os.path.realpath(os.fsdecode(arg))
    except (TypeError, ValueError):
        return None
    return os.path.relpath(p) if (p == TESTS or p.startswith(TESTS + os.sep)) else None


def _hook(event, args):
    rec = R[CUR[0].split("::")[0]]
    if event == "open" and args and isinstance(args[0], (str, bytes, os.PathLike)):
        rel = _rel(args[0])
        if rel and "__pycache__" not in rel.split(os.sep) and os.path.isfile(rel):
            rec["reads"].add(rel)
    elif event in ("os.listdir", "os.scandir") and args:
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
