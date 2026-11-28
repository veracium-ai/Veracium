"""The exception carrier sweep: research's own derivation of the exception boundary's carriers, ported into the gate.

Author: research (veracium-research 03079665, `proposals/evidence-0055-r6-stage2-b75620ed/probes/p_carrier_sweep.py`),
ported by dev with research's four conditions (the 0055 rounds 1-6 review doc, strategy 3, 2026-11-28):
  1. It shares nothing with the fix: it calls `credentials.withheld_defect` and `credentials.outward_text`, the two
     functions under test, and reads no table the fix maintains (no `DISPLAY_CARRIERS`, no declared sets).
  2. It is bounded by its subject: it loads exactly the modules named in `MODS`, in a fresh `python -I` process, and
     the test asserts a minimum class and instance count, so the sweep cannot shrink silently on another host.
  3. It asserts (the test reads this script's JSON and fails by name), never prints a verdict.
  4. `--plant-echo` replaces both functions with ones that echo their input: the sweep must then report leaks.

Every exception class loaded is built with the sentinel in each constructor argument set it accepts, and again with
the sentinel set on each writable public attribute (as `str` and as `bytes`) and as a note. Each instance is raised
and caught (so it carries a traceback, as at the CLI), then goes through `withheld_defect` (the rendered traceback of
the object returned, frames included) and `outward_text`. A row is a LEAK when the sentinel is in either output and
RAISED when either function raised.

Usage: python -I -B support_0055_carrier_sweep.py <src-dir> [--plant-echo]   (prints one JSON object)
"""
import collections
import importlib
import json
import sys
import traceback
import warnings

sys.path.insert(0, sys.argv[1])
warnings.simplefilter("ignore")
MODS = ["subprocess", "json", "sqlite3", "urllib.error", "ssl", "socket", "http.client", "email.errors", "csv",
        "zipfile", "tarfile", "configparser", "xml.etree.ElementTree", "xml.parsers.expat", "decimal",
        "concurrent.futures", "asyncio", "re", "tomllib", "pickle", "zlib", "binascii", "struct", "locale", "shutil",
        "getopt", "argparse", "unittest", "queue", "select", "signal", "uuid", "ipaddress", "base64", "codecs",
        "pydantic", "pydantic_core", "mcp", "mcp.server.fastmcp", "veracium", "veracium.credentials", "veracium.cli",
        "veracium.mcp_server", "veracium.trust_tools", "veracium.store.base", "veracium.store.schema_version",
        "veracium.store.release_migration", "veracium.adapters._surface"]
failed_imports = []
for m in MODS:
    try:
        importlib.import_module(m)
    except Exception as e:                                       # noqa: BLE001 - recorded; the test refuses it
        failed_imports.append(f"{m}: {type(e).__name__}")
from veracium import credentials as C                            # noqa: E402

withheld_defect, outward_text = C.withheld_defect, C.outward_text
if "--plant-echo" in sys.argv[2:]:
    def withheld_defect(exc):                                    # noqa: F811 - the control: echo the input
        return exc

    def outward_text(exc):                                       # noqa: F811
        return f"{type(exc).__name__}: {exc}"

S = "researchsentinel7f3a"
SB = S.encode()
ARGSETS = [(S,), (S, S), (S, S, S), (1, S), (1, S, S), (1, S, S, None, S), (S, 1), (S, S, 1), ("utf-8", SB, 0, 1, S),
           ("utf-8", S, 0, 1, S), (S, [ValueError(S)]), (1, S, S, S)]


def classes():
    seen, todo = [], [BaseException]
    while todo:
        c = todo.pop()
        if c in seen:
            continue
        seen.append(c)
        try:
            todo.extend(c.__subclasses__())
        except TypeError:
            todo.extend(type.__subclasses__(c))
    return [c for c in seen if c not in (SystemExit, GeneratorExit)]


def fresh(c):
    """A new instance from the first argument set the class accepts, or None."""
    for a in ARGSETS:
        try:
            return c(*a)
        except BaseException:                                    # noqa: BLE001
            continue
    return None


def instances(c):
    out = []
    for a in ARGSETS:
        try:
            out.append((f"args{len(a)}:{a[0]!r:.8}", c(*a)))
        except BaseException:                                    # noqa: BLE001
            continue
    for label, e in out[:1]:
        for attr in sorted(set(dir(e))):
            if attr.startswith("__"):
                continue
            try:
                v = getattr(e, attr)
            except BaseException:                                # noqa: BLE001
                continue
            if callable(v):
                continue
            for val in (S, SB):
                f = fresh(c)
                if f is None:
                    break
                try:
                    setattr(f, attr, val)
                except BaseException:                            # noqa: BLE001
                    continue
                out.append((f"{label}+{attr}={type(val).__name__}", f))
        n = fresh(c)
        if n is not None:
            try:
                n.add_note(S)
                out.append((f"{label}+note", n))
            except BaseException:                                # noqa: BLE001
                pass
    return out


def raised(e):
    """The object as the CLI has it: raised and caught, so it carries a traceback."""
    try:
        raise e
    except BaseException as x:                                   # noqa: BLE001
        return x


stats = collections.Counter()
leaks, raises = [], []
for c in classes():
    inst = instances(c)
    if not inst:
        stats["unconstructed"] += 1
        continue
    stats["classes"] += 1
    name = f"{c.__module__}.{c.__qualname__}"
    for label, e in inst:
        stats["instances"] += 1
        e = raised(e)
        try:
            r = withheld_defect(e)
            shown = "".join(traceback.format_exception(type(r), r, r.__traceback__))
            if S in shown or "7f3a" in shown:
                leaks.append(["withheld_defect", name, label])
        except BaseException as x:                               # noqa: BLE001
            raises.append(["withheld_defect", name, label, type(x).__name__])
        try:
            if S in outward_text(e):
                leaks.append(["outward_text", name, label])
        except BaseException as x:                               # noqa: BLE001
            raises.append(["outward_text", name, label, type(x).__name__])
print(json.dumps({"modules": MODS, "failed_imports": failed_imports, "classes": stats["classes"],
                  "instances": stats["instances"], "unconstructed": stats["unconstructed"],
                  "leaks": leaks, "raises": raises, "python": sys.version.split()[0]}))
