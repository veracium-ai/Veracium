"""The CONNECTION-ACQUISITION CENSUS — a standalone evidence module (round-7
F1's package feedback, taken, mirroring the joint arc's binding_census move).

The gate's seventh rung, and the ladder's terminal shape: rounds 4-6 taught
the census what a REFERENCE to `sqlite3.connect` is (name -> alias -> dynamic
-> parenthood); round 7 proved the question was wrong one level up — the
census equated CONNECTION ACQUISITION with one function's spelling, and the
reviewer opened working connections through `sqlite3.Connection(path)` (the
constructor, deliberately waved through by the round-6 "non-connect
attributes are harmless" rule) and `sqlite3.dbapi2.connect(path)` (the
submodule re-export). THE SURFACE IS NOW DEFINED POSITIVELY:

  * `sqlite3.connect` — the ONE blessed opener spelling, legal only as a
    direct call (parenthood, rounds 6's rule), counted into the inventory;
  * `sqlite3.Connection` — legal ONLY IN ANNOTATION POSITION (src/veracium
    uses it ten times, all type annotations); as a Call's func it is an
    OPENER and refuses; captured anywhere else it refuses (round 6's
    capture lesson applied at definition) — with ONE carve-out (0031 v23.3,
    §4f's TT-R3-03 phase hook; its body PINNED in v23.4, TT-R4-01): the sole
    base of ONE module-level class whose only use is the `factory=` keyword
    of a blessed `sqlite3.connect` call in the same file, in
    `store/sqlite.py`, its body, the class docstring removed, equal by
    `ast.dump` to `CONNECTION_SUBCLASS_BODY`. It acquires nothing: the
    blessed call still opens, and is still counted. `_factory_subclass`
    states the rule; `factory_subclass_problems` holds it across the tree
    (one such class, its name in no other file);
  * the `with` surface (research's stage 2 on f25ff044, N2; stage 1 on
    66bbb0a1): `with conn:` on the factory subclass commits WITHOUT calling
    its overridden `commit()` (CPython 3.14.7), so a writer ending a
    transaction that way escapes the commit-phase record. This census has no
    facts about where an opened connection flows, so the rung is a POSITIVE
    surface, not a dataflow rule: every `with`/`async with` item in src/ is a
    call (never a `sqlite3.connect(...)` call itself;
    `contextlib.closing(sqlite3.connect(...))` stays legal), an `IfExp` judged
    by its branches, or a name or attribute whose IDENTIFIER every binding
    in src/ assigns a `threading.Lock()`/`RLock()` (so `self._lock = conn`
    cannot launder one; a LITERAL-name `setattr`, `__setattr__`,
    `globals()[...]`, `vars(...)[...]` or `__dict__[...]` store is a binding
    too, v23.6.1). TT-R6-01 (round 6): the key is the identifier alone,
    receiver- and scope-blind, so a class-body or module binding is judged at
    the key its attribute item uses; and the binding domain is decided form by
    form (`BINDING_FORMS`: the grammar's identifier, string and context fields,
    3.10-3.14; `NAMESPACE_FORMS`: every call or construct that binds by a
    LITERAL identifier). Pattern captures, type parameters, def/class/except
    names and parameters bind; a literal identifier (a str literal or a
    placeholder-free f-string) anywhere in a call's arguments, in a
    dict-literal key or in a subscript store's key, and a keyword name, binds
    (setattr/__setattr__ with a
    Lock()/RLock() value the one lock-capable call); an annotation alone in a
    class body, under any statement container in it too (TT-R7-01), is a
    field and binds, at module or function level it binds nothing, and
    `global`/`nonlocal` bind nothing. v23.7.2: in those literal positions a
    string of identifiers separated by commas or whitespace binds each token
    (namedtuple's and Enum's field grammar; in a call's or class statement's
    arguments every identifier token, as rename=True renames the others and
    binds the identifiers; in a dict-literal or subscript key, and in a value
    assigned to `_fields_`, only when every token is one, since a key or a
    ctypes field binds the whole string), and
    every literal identifier in
    a value assigned to `_fields_` binds (ctypes' fields). Three tree-wide
    refusals: a star import refuses every name and attribute item; a binding
    of `__getattr__`/`__getattribute__`, an import included (TT-R7-02),
    refuses every attribute item; a binding of
    `threading`, `Lock`, `RLock` or their import aliases other than the import
    refuses every name and attribute item. `with_item_problems` holds it across
    the tree. The limits, stated: a helper CALL that returns the connection
    (getattr included) is outside the rung, and so is a binding by a COMPUTED
    name (a name reaching a binding call or subscript through a variable or
    any non-literal expression, an f-string whose placeholder is not a
    literal, a concatenation or a computed key included; a custom
    `__setattr__` storing under the name it is given; exec/eval; a field
    name reaching `_fields_` or a field-name string through a variable or
    any non-literal expression (a helper's return, a string method, a class
    attribute an `__init_subclass__` reads); `_fields_` bound by a for, with
    or match target; a name a library derives
    from data, argparse's '--review-lock' becoming review_lock). A
    subscript store on ANY receiver binds every literal identifier in its key
    (a frame's f_globals and a namespace alias included);
  * every other attribute of `sqlite3` must be in ALLOWED_ATTRS (exception
    classes, Row/Binary, version constants) or it REFUSES — unknown names
    (dbapi2 included) are refused-until-classified, never waved through;
  * a submodule import (`import sqlite3.dbapi2`, `from sqlite3.dbapi2
    import ...`) REFUSES — a second name for the same surface;
  * the bare-name and dynamic-acquisition rules of rounds 4-6 stand.

Every rung reads RUNTIME spellings (0031 round 9, TT-R8-01): `_parse` rewrites each identifier the compiler mangles
(`__lock` in the body of class `Holder` runs as `_Holder__lock`) before any rung sees the tree, so a binding, a
`with` item, an import alias, the lock constructor's names and every module alias are keyed as the compiler binds
them, whichever class spelled them. Strings, keyword names and dunders are never mangled; a source whose private
names a PEP 695 construct makes version-dependent (a generic class's own private type parameter included), or that
imports a dotted private package without an alias, is refused whole (`PrivateNameSpellingUnknown`). Under
`from __future__ import annotations` an annotation's expression is a string the compiler never mangles, and is read as
written.

The runtime MATRIX (in the driver's tests) derives every opener spelling
from the interpreter itself — every sqlite3 attribute that IS the connect
function or the Connection class, one submodule level down included — and
asserts the census refuses each one except the blessed direct call, so a
future stdlib re-export fails loudly instead of quietly widening the
surface.
"""
import ast


class PrivateNameSpellingUnknown(ValueError):
    """A class-private identifier whose RUNTIME spelling this census will not guess, so the source is refused whole
    (every rung parses through `_parse`): its lexical class holds a PEP 695 construct, or is one (a generic class or
    function, or a `type` statement; round 9 stage 1, B3: CPython mangles names around those by version-dependent
    rules; a generic class's own type parameters belong to it, research's fold read 1, F2), or it is the first part of
    a dotted import without an alias (R1: `import __x.y` binds the package to the mangled name, which no import alias
    can say)."""


def _runtime_name(ident, cls):
    """CPython's private-name rule (the language reference, private-name mangling; the compiler's `_Py_Mangle`): an
    identifier `__x`, not a dunder and with no dot (a dotted module name is never mangled), in the body of class `cls`
    runs as `_<cls>__x`, the class name's leading underscores stripped; a class named only with underscores mangles
    nothing."""
    if cls is None or not ident.startswith("__") or ident.endswith("__") or "." in ident:
        return ident
    stripped = cls.lstrip("_")
    return f"_{stripped}{ident}" if stripped else ident


_GENERIC_DEFS = tuple(t for t in (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef) if "type_params" in t._fields)
_TYPE_STATEMENT = getattr(ast, "TypeAlias", None)
#: every identifier field the compiler mangles (round 9, TT-R8-01, measured against compile() by the matrix in
#: tests/test_0031_proposal_ddl.py); a call's or class statement's keyword names, MatchClass.kwd_attrs and every
#: string are never mangled and are not here
_MANGLED_FIELDS = tuple((getattr(ast, t), f) for t, f in (
    ("Name", "id"), ("Attribute", "attr"), ("arg", "arg"), ("FunctionDef", "name"), ("AsyncFunctionDef", "name"),
    ("ClassDef", "name"), ("ExceptHandler", "name"), ("MatchAs", "name"), ("MatchStar", "name"),
    ("MatchMapping", "rest"), ("TypeVar", "name"), ("ParamSpec", "name"), ("TypeVarTuple", "name"))
    if hasattr(ast, t))


def to_runtime_spellings(tree):
    """Rewrite `tree` IN PLACE so every identifier the compiler mangles takes its runtime spelling (0031 round 9,
    TT-R8-01: `__lock` in the body of class `Holder` runs as `_Holder__lock`, and every rung of this census keys,
    compares and reports names as the compiler binds them). A node's lexical class is the innermost ClassDef whose
    BODY holds it (stage 1, B2: a nested class's name, decorators, bases and keywords belong to the class around it);
    a function or lambda does not stop the climb. The prefix comes from the class's ORIGINAL name. Imports are mangled
    as the compiler mangles them (measured with dis on 3.14.7): `import __m` imports the module `_C__m`, `from os
    import __f` fetches the attribute `_C__f`, `from __pkg import x` imports `_C__pkg`; a dotted module name is never
    mangled. Under `from __future__ import annotations` an annotation's EXPRESSION is a string evaluated outside the
    class, so it is left as written (its target is still mangled; research's fold read 1, F1). Raises
    PrivateNameSpellingUnknown for the two cases it will not spell (its docstring)."""
    parent = {c: p for p in ast.walk(tree) for c in ast.iter_child_nodes(p)}
    stringified = set()                 # ids of the nodes in annotation expressions the compiler turns into strings
    if any(isinstance(s, ast.ImportFrom) and s.module == "__future__" and any(a.name == "annotations" for a in s.names)
           for s in tree.body):
        for n in ast.walk(tree):
            for e in ((n.annotation,) if isinstance(n, (ast.arg, ast.AnnAssign)) else
                      (n.returns,) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) else ()):
                if e is not None:
                    stringified.update(id(x) for x in ast.walk(e))
    names = {id(n): n.name for n in ast.walk(tree) if isinstance(n, ast.ClassDef)}

    def lexical_class(node):
        c, p = node, parent.get(node)
        while p is not None:
            if isinstance(p, ast.ClassDef) and (any(c is b for b in p.body)
                                                or any(c is b for b in getattr(p, "type_params", ()))):
                return p
            c, p = p, parent.get(p)
        return None

    tainted = set()
    for n in ast.walk(tree):
        if ((isinstance(n, _GENERIC_DEFS) and getattr(n, "type_params", None))
                or (_TYPE_STATEMENT is not None and isinstance(n, _TYPE_STATEMENT))):
            if isinstance(n, ast.ClassDef):
                tainted.add(id(n))
            owner = lexical_class(n)
            if owner is not None:
                tainted.add(id(owner))

    def spell(node, ident):
        if not isinstance(ident, str) or not ident.startswith("__"):      # the climb below only for a candidate
            return ident
        cls = lexical_class(node)
        new = ident if cls is None else _runtime_name(ident, names[id(cls)])
        if new != ident and id(cls) in tainted:
            raise PrivateNameSpellingUnknown(
                f"line {getattr(node, 'lineno', '?')}: `{ident}` in class `{names[id(cls)]}`, whose private names a "
                "PEP 695 construct makes version-dependent (0031 round 9, B3)")
        return new

    edits = []                                  # applied after every read, so each lookup sees the ORIGINAL tree
    for n in ast.walk(tree):
        if id(n) in stringified:
            continue
        for t, f in _MANGLED_FIELDS:
            if isinstance(n, t):
                v = getattr(n, f, None)
                new = spell(n, v)
                if new != v:
                    edits.append((n, f, new, None))
        if isinstance(n, (ast.Global, ast.Nonlocal)):
            for i, v in enumerate(n.names):
                new = spell(n, v)
                if new != v:
                    edits.append((n, "names", new, i))
        if isinstance(n, ast.ImportFrom) and n.module:
            new = spell(n, n.module)
            if new != n.module:
                edits.append((n, "module", new, None))
        if isinstance(n, ast.alias) and n.name != "*":
            if n.asname is None and "." in n.name:
                bound = n.name.split(".")[0]
                if spell(n, bound) != bound:
                    raise PrivateNameSpellingUnknown(
                        f"line {getattr(n, 'lineno', '?')}: `import {n.name}` binds the package `{bound}` under its "
                        "mangled name, which no import statement can spell (0031 round 9, R1)")
            for f in ("name", "asname"):
                v = getattr(n, f)
                new = spell(n, v)
                if new != v:
                    edits.append((n, f, new, None))
    for n, f, v, i in edits:
        if i is None:
            setattr(n, f, v)
        else:
            getattr(n, f)[i] = v
    return tree


def _parse(source):
    """THE census's parse of a source: `ast.parse`, then `to_runtime_spellings`. Every rung reads the tree this
    returns (round 9, R2: a test asserts by AST that `ast.parse` is called only here and in the string-annotation
    sub-parse, whose names the compiler does not mangle)."""
    return to_runtime_spellings(ast.parse(source))


#: Non-opening sqlite3 attributes the codebase may use freely. POSITIVE
#: surface: anything not listed here (and not the two special-cased names
#: above) refuses until a human classifies it into this list or the
#: inventory. Derived from src/veracium's actual usage plus the standard
#: exception hierarchy and constants; a new legitimate attribute is one
#: line here, reviewed.
#: THE PROTECTED IMPORT ORIGINS (round-10 F1's feedback, taken as the
#: reviewer asked: one structured table instead of rules distributed
#: between literal-name checks and annotation recursion). The census
#: classifies acquisition BY PROVENANCE from these modules, never by
#: searching text for a spelling — round 10's lesson: recursion is no
#: fail-closed floor if ENTERING it depends on the forbidden capability
#: keeping one spelling ("_sqlite3" opened connections invisibly).
PROTECTED_MODULES = {
    "sqlite3": "the public module — the blessed opener's home; every use "
               "governed by the positive surface below",
    "_sqlite3": "the underlying C extension — src/veracium has NO legal "
                "use (verified round 10); EVERY reference refuses: import, "
                "from-import, attribute, bare name, and any alias derived "
                "from it, in code and inside parsed string annotations",
}

ALLOWED_ATTRS = frozenset({
    "Error", "Warning", "DatabaseError", "DataError", "IntegrityError",
    "InterfaceError", "InternalError", "NotSupportedError",
    "OperationalError", "ProgrammingError",
    "Row", "Binary",
    "sqlite_version", "sqlite_version_info", "version", "version_info",
    "PARSE_DECLTYPES", "PARSE_COLNAMES",
    "complete_statement", "enable_callback_tracebacks", "register_adapter",
    "register_converter",
})

#: THE CAPABILITY-DISCOVERY FORMS INVENTORY (renamed at round 12 on the
#: reviewer's feedback — "module-access forms" named the round-11 class;
#: the round-12 class, NAMESPACE MAPPINGS, showed the real subject is
#: every route by which running code can DISCOVER a capability it did
#: not import: module registries, namespace mappings, frames, loaders,
#: and future equivalent carriers). Originally round-11 F1 — the ELEVENTH RUNG:
#: the census recognized only import syntax and two dynamic-import
#: spellings, and `sys.modules["sqlite3"]` — the interpreter's own module
#: registry, a STANDARD alternate access form — obtained the capability
#: uncounted; so did a from-imported `import_module` under any local
#: name, `importlib.reload`, and introspective `vars(sys)` access).
#: The reviewer's feedback taken as asked: the supported forms are
#: EXPLICITLY ENUMERATED here and MECHANICALLY CHECKED — every entry
#: must have a probe in the permanent battery naming it (the causal-
#: coverage move applied to module access), and any machinery form
#: OUTSIDE this enumeration is REJECTED CONSERVATIVELY, so the
#: completeness claim is exactly as wide as this table and no wider.
#: FROZEN at round 16 (2026-09-04): the reviewer ACCEPTED 0031 v21 on this
#: invariant surface — both attribute-access syntaxes use the same
#: classifier; protected and machinery-bearing modules remain governed by
#: conservative rules; ordinary imported modules form a separate permitted
#: category; receivers whose runtime type cannot be established are
#: explicitly outside the completeness claim; non-literal attribute names
#: remain conservatively refused; all source accesses belong to exactly
#: one measured class; the measured partition is bound mechanically to
#: the specification. THE GOVERNING RULE, in the reviewer's words (quoted
#: from the banked verdict, never paraphrased): "Further discoveries
#: inside the expressly excluded object-dataflow category should be
#: treated as implementation considerations unless they invalidate the
#: stated boundary. Changes to the five-class partition or the
#: completeness scope would reopen design review." Editing
#: CAPABILITY_DISCOVERY_FORMS or ATTRIBUTE_CLASSES below is that
#: reopening, not a constant edit; SRC_ATTRIBUTE_PARTITION_AT_ACCEPTANCE
#: is the frozen measurement the spec quotes, and SRC_ATTRIBUTE_PARTITION
#: is the LIVE row, regenerated from the measurement at every src change
#: (an implementation consideration under the same rule).
CAPABILITY_DISCOVERY_FORMS = {
    "static-import": "import M / import M as A / from M import n as A — "
                     "HANDLED by provenance (protected modules refuse; "
                     "aliases tracked)",
    "dunder-import": "__import__(name) — HANDLED: literal unprotected "
                     "name allowed, protected or non-literal refused, "
                     "and an UNCALLED reference to __import__ refuses "
                     "(a captured module-returning capability)",
    "import-module": "importlib.import_module, as an attribute OR "
                     "from-imported under ANY local name — HANDLED: same "
                     "argument rules as __import__; uncalled references "
                     "refuse",
    "sys-modules-registry": "sys.modules (subscript or .get, through any "
                            "alias of sys) — HANDLED: a literal "
                            "unprotected key is allowed, a protected or "
                            "non-literal key refuses, and ANY other use "
                            "of the registry object (aliasing, "
                            "iteration, passing) refuses — the registry "
                            "escaping analysis IS the capability "
                            "escaping analysis",
    "from-sys-modules": "from sys import modules [as X] — REFUSED at the "
                        "import; the bound name is tracked and every use "
                        "refuses",
    "importlib-machinery": "any importlib attribute beyond import_module "
                           "(util, reload, machinery, resources, ...) — "
                           "REFUSED conservatively: unknown machinery "
                           "forms are outside the enumerated claim. "
                           "EXEMPT: importlib.metadata, by what it "
                           "CANNOT do — it reads distribution metadata "
                           "and returns no module (three legitimate src "
                           "uses)",
    "introspective-machinery": "vars(X) / getattr(X, ...) / X.__dict__ "
                               "where X is sys or importlib (or an alias) "
                               "— REFUSED conservatively: an "
                               "introspective read of the interpreter's "
                               "module machinery cannot be ruled out as "
                               "registry access. ROUND-13: vars(X) with "
                               "ANY argument refuses — the argument's "
                               "runtime type is not statically "
                               "establishable, and a module's vars() IS "
                               "its namespace (src has no use). ROUND-14: "
                               "getattr with a plain literal name is "
                               "allowed ONLY at a site tabled in "
                               "GETATTR_ALLOWANCES by (file, receiver, "
                               "attribute) with its receiver category and "
                               "result consumption — the name is proven, "
                               "the receiver is not, and a literal probe "
                               "is a declared uncertainty about its "
                               "receiver; untabled sites refuse; the table "
                               "is swept both directions against src",
    "dynamic-evaluation": "eval(...) / exec(...) — REFUSED "
                          "conservatively: evaluated text can reach any "
                          "machinery form above (src has no use; the "
                          "floor costs nothing)",
    "machinery-modules": "import of pkgutil / runpy / zipimport / ctypes "
                         "/ builtins / inspect / gc / __main__ / pickle / "
                         "marshal / shelve / pydoc / code / codeop / "
                         "unittest / doctest — REFUSED conservatively at "
                         "the import: each can load modules, reach "
                         "frames or namespaces, or unpickle an import "
                         "by spellings of its own (pkgutil.resolve_name, "
                         "runpy.run_module, inspect.currentframe, "
                         "gc.get_objects, pickle.loads, pydoc.locate, "
                         "mock.patch's dotted resolution, ...); src has "
                         "no legitimate use of any (verified rounds "
                         "11-12), and refusing the module wholesale is "
                         "cheaper and stronger than enumerating its "
                         "surface. builtins carries __import__ under its "
                         "own roof; __builtins__ as a bare name refuses "
                         "too",
    "namespace-mappings": "globals() / locals() / vars() with no argument "
                          "— the round-12 route: the current namespace "
                          "mapping carries __builtins__ — HANDLED like "
                          "the module registry: a keyed lookup "
                          "(subscript or .get) with a LITERAL key that "
                          "is provably harmless (not a dunder, not a "
                          "protected or machinery module name) is "
                          "allowed; a dunder or otherwise unsafe literal "
                          "key, a non-literal key, and the mapping "
                          "escaping any keyed lookup (aliased, passed, "
                          "iterated) all refuse; inside a deferred type "
                          "expression the call itself refuses",
    "frame-introspection": "attributes that BY DOCUMENTED SEMANTICS carry "
                           "a namespace, a frame, or a loader, on ANY "
                           "base — f_globals f_locals f_builtins f_back "
                           "tb_frame gi_frame cr_frame ag_frame "
                           "__globals__ __builtins__ __dict__ __loader__ "
                           "__spec__ __subclasses__ — REFUSED "
                           "conservatively, as are sys._getframe and "
                           "sys._current_frames; getattr() with such a "
                           "name as a literal refuses, and getattr() "
                           "with a NON-literal name refuses REGARDLESS "
                           "of the receiver's name (round-13: the "
                           "round-12 `self`/`cls` exemption rested on a "
                           "naming convention Python does not enforce — "
                           "an unbound method takes any receiver — so it "
                           "was DELETED, not replaced; the one legitimate "
                           "src use was rewritten to literal access; "
                           "`cls` adjudicated separately, refused for "
                           "the same reason). Exemptions are classified "
                           "by ENFORCEABLE receiver properties, never by "
                           "conventional names. "
                           "exc.__traceback__ itself stays allowed (one "
                           "legitimate src formatting use) — the "
                           "discovery step is tb_frame, and that "
                           "refuses. An __mro__ walk and dir() are "
                           "inert by what they cannot do: classes and "
                           "names, not namespaces",
    "captured-primitive": "a discovery PRIMITIVE — getattr, __import__, "
                          "import_module (any local name), eval, exec, "
                          "compile, vars, globals, locals — referenced as "
                          "a bare VALUE rather than as the func of a call "
                          "(passed to functools.partial, aliased, stored, "
                          "handed to map/reduce/a default argument) — "
                          "REFUSED: capturing the primitive IS the "
                          "violation, whoever the courier is, so no "
                          "currying vehicle ever needs a row (round-12, "
                          "research's red-team; the round-6 captured-"
                          "opener lesson generalized). Principle: a "
                          "refused name does not become permitted by "
                          "becoming a value",
    "accessor-constructors": "operator.attrgetter / methodcaller / "
                             "itemgetter (attribute form, or from-"
                             "imported under any local name) — these "
                             "MINT an accessor from a string, so the "
                             "captured-primitive rule cannot see them — "
                             "HANDLED with the getattr name rules: a "
                             "dunder, frame-attribute, unsafe, or "
                             "non-literal argument refuses; a benign "
                             "literal is clean (operator has a large "
                             "legitimate surface, so wholesale refusal "
                             "would be the builtins false-fire shape "
                             "without the zero-cost receipt). itemgetter "
                             "against an ESCAPED mapping needs nothing: "
                             "the escape already refused upstream",
}

#: The discovery primitives (round-12): each is a door when CALLED under
#: its own rules, and a captured door when referenced as a value.
DISCOVERY_PRIMITIVES = frozenset({
    "getattr", "__import__", "eval", "exec", "compile",
    "vars", "globals", "locals",
})

#: Attributes whose documented semantics carry a namespace, a frame, or a
#: loader (round-12): reaching one is the discovery step, whatever the
#: base. __closure__ is deliberately absent, for a LANGUAGE property (the
#: round-13 sharpening — a reason, not a convention): a cell carries a
#: binding the enclosing scope already made, and every binding was
#: classified at its own site — a closure over a protected module needs
#: `m = sqlite3`, which the bare-name rule refuses upstream; a cell can
#: reach nothing its scope could not. __traceback__ is absent because the
#: traceback is not the frame: its public surface is exactly tb_frame,
#: tb_lasti, tb_lineno, tb_next (enumerated from the runtime object, and
#: pinned by test) — two ints, a traceback-or-None, and the one
#: object-typed attribute, tb_frame, which is here.
FRAME_ATTRS = frozenset({
    "f_globals", "f_locals", "f_builtins", "f_back", "tb_frame", "gi_frame",
    "cr_frame", "ag_frame", "__globals__", "__builtins__", "__dict__",
    "__loader__", "__spec__", "__subclasses__",
    # ROUND-15: the LOOKUP dunders — getattr by another name, and the
    # import primitive as an attribute — join the enumerated set, and the
    # set is the ONE dunder rule for BOTH forms: membership, never shape
    # (a dunder like __name__ / __class__ / __version__ / __traceback__
    # is ordinary data; 96 dotted dunders in src are exactly those).
    "__getattribute__", "__getattr__", "__import__",
})

#: The no-argument namespace-mapping calls (round-12).
NAMESPACE_CALLS = frozenset({"globals", "locals", "vars"})

#: THE GETATTR ALLOWANCE TABLE (round-14 F1 — the FOURTEENTH RUNG: a
#: literal attribute name proves the NAME, not what the RECEIVER returns;
#: a custom __getattr__ makes the same literal data on one receiver and a
#: facility on another). The positive-surface move (round 7's lesson)
#: applied to attribute probes: a literal getattr is a DECLARED
#: UNCERTAINTY about its receiver — that is why the probing form is used
#: instead of dotted access — and every declared uncertainty src carries
#: is tabled here by (file, receiver expression, attribute) with its
#: receiver category, how the RESULT is consumed, and its site count. A
#: literal getattr not in this table REFUSES; a tabled site is swept both
#: directions against src by test (every row observed with its count;
#: every allowed site tabled). THE INVARIANT EVERY ROW SATISFIES: the
#: result is consumed as data (compared, tested for truth, used as a
#: number or label) or invoked as the receiver's OWN behaviour in the
#: host's own process — no tabled result is ever used to open a
#: connection or reach a module facility. Whatever a receiver returns,
#: src does nothing with it that discovers a capability.
GETATTR_ALLOWANCES = {
    # (file relative to src/veracium, receiver expression, attribute):
    #     (count, receiver category, consumption)
    # specs/0030 §4a-iii (the raw adapter, lifted from the seam model): the
    # field-rule derivation reads MinLen/MaxLen off pydantic's FieldInfo
    # metadata objects — the contract is DERIVED from the shipped model, never
    # restated (round-5 F4), and a constraint object lacking the bound yields
    # the running default
    # specs/0037 (implemented 2026-09-08): the procedural markers ride
    # duck-typed reads at four boundaries — the registry's per-relation
    # declaration (a host `Relation` may predate the field; the running
    # default is "declarative"), a forged EvidenceContext subclass that
    # bypassed __init__ (0011's refusal tests build one; repr/eq/hash must
    # still work so the refusal can NAME it), a record of either kind
    # (`is_procedural` is total over Edges and Episodes), and the named
    # refusal an MCP adapter reads off a library exception
    ("schema.py", "self", "basis"):
        (3, "EvidenceContext (or a forged subclass that skipped __init__)",
         "None-defaulted; rendered into repr, compared in __eq__, hashed"),
    ("schema.py", "other", "basis"):
        (1, "EvidenceContext (or a forged subclass that skipped __init__)",
         "None-defaulted; compared in __eq__"),
    ("schema.py", "r", "relation_kind"):
        (1, "project Relation (a host registry entry may predate the field)",
         "compared to \"procedural\"; \"declarative\"-defaulted"),
    ("schema.py", "record", "provenance"):
        (1, "project Edge or Episode",
         "None-checked, then its `procedural` property read"),
    ("registry.py", "v", "arity"):
        (1, "host Relation value (validated for name/functional above)",
         "specs/0044 §2c: compared with single/multi and with `functional` (refused unless they agree); a None reads as undeclared and is derived from `functional`; never stored"),
    ("registry.py", "v", "relation_kind"):
        (1, "host Relation value (validated for name/functional above)",
         "copied into the FrozenRel snapshot; \"declarative\"-defaulted"),
    ("ingest.py", "context", "basis"):
        (1, "EvidenceContext (type-checked by _resolve_context first)",
         "None-checked; a present basis REFUSES the declarative event"),
    # specs/0031 §4a-ii (v22.1, N1): serverInfo.version is set on the SDK's low-level server, which FastMCP keeps on a
    # private attribute; an SDK line without it is handled by setting the version on the server itself
    ("mcp_server.py", "server", "_mcp_server"):
        (1, "the MCP SDK's server object (FastMCP wraps a low-level Server; another SDK line may not)",
         "None falls back to the server itself; its `version` is set to veracium's (0031 §4a-ii, N1)"),
    ("mcp_server.py", "mem", "store"):
        (1, "a Memory, or a test's fake memory with no store (INV-TT11's fake raising each class)",
         "None when absent (the phase cell then records nothing); else its `_conn`, the store's ONE connection, is "
         "what the cell binds (0031 v23.3, TT-R3-03)"),
    # specs/0055 §4g E1: the outward formatter reads an exception's closed refusal name, when it has one, to name the
    # reason without the message (which may echo the caller's value)
    ("credentials.py", "exc", "reason"):
        (1, "any exception reaching a served boundary (a library refusal carrying a closed `.reason`, or none)",
         "None-defaulted; used only when it is a member of credentials.DECLARED_REASONS (round 6's R6-01: a spelling "
         "check established no membership), as the formatted text's reason"),
    # specs/0055 round 6 (R6-01): the final check on a withheld defect reads a group's notes, absent on most exceptions
    ("credentials.py", "exc", "__notes__"):
        (1, "a withheld exception group (the built-in group `withheld_defect` rebuilt)",
         "None-defaulted; any notes refuse the group (a note is displayed and may quote the input)"),
    ("mcp_server.py", "exc", "reason"):
        (2, "library TypeError/ValueError (ProcedureTypeError/ProcedureValueError carry it)",
         "\"malformed\"-defaulted; serialized as the tool refusal name"),
    ("asof/adapter.py", "m", "min_length"):
        (1, "pydantic FieldInfo.metadata constraint object (annotated_types)",
         "read as an int lower bound, None-defaulted when the object lacks it; "
         "compared to len(value)"),
    ("asof/adapter.py", "m", "max_length"):
        (1, "pydantic FieldInfo.metadata constraint object (annotated_types)",
         "read as an int upper bound, None-defaulted when the object lacks it; "
         "compared to len(value)"),
    ("__init__.py", "llm", "metering_capability"):
        (1, "host-supplied LLM adapter (duck-typed protocol)",
         "compared to the METERING_CAPABILITY constant"),
    ("__init__.py", "llm", "add_usage_listener"):
        (1, "host-supplied LLM adapter (duck-typed protocol)",
         "None-checked, then invoked as the host's own method with a "
         "listener — host code in the host's process"),
    ("__init__.py", "self.llm", "remove_usage_listener"):
        (1, "host-supplied LLM adapter (duck-typed protocol)",
         "None-checked, then invoked as the host's own method with the "
         "metered handle"),
    ("__init__.py", "self.store", "local_origin"):
        (1, "Store (project SqliteStore or a host implementation)",
         "None-checked (ScopeError), then passed to validate_policy as "
         "the origin value"),
    ("cli.py", "e", "readback_route"):
        (1, "project PackageConsistencyError instance",
         "compared to the five route names"),
    # queue item 12 (2026-12-07; moved from cli.py to refusal_lines.py the same
    # day, when the MCP boundary and start path took the same line): the closed
    # store-refusal line reads SQLite's result code and its name off the error,
    # or off its explicit sqlite3 cause chain (the store's lock refusal re-raises
    # FROM SQLite's error); both are absent on an error built by hand
    ("refusal_lines.py", "src", "sqlite_errorcode"):
        (2, "sqlite3.Error instance, or one in its explicit cause chain (absent on one built by hand)",
         "the chain walk's stop test; then an int check, masked to the primary code, looked up in SQLITE_REFUSALS"),
    ("refusal_lines.py", "src", "sqlite_errorname"):
        (1, "sqlite3.Error instance, the one that carries the code",
         "printed only when it fullmatches SQLITE_[A-Z_]+"),
    ("compile.py", "llm", "_veracium_no_llm"):
        (2, "host-supplied LLM adapter (duck-typed protocol)",
         "truthiness flag (provider-free reader)"),
    ("lifecycle.py", "config", "consolidate_lease_seconds"):
        (1, "project Config (optional field, default 300)",
         "numeric lease passed to the store"),
    # specs/0048 §4D and the owner's ruling (2026-11-02, "Refuse, name it"): expire() refuses at entry on a store whose
    # class does not override the Store base's refusing default
    ("lifecycle.py", "impl", "__func__"):
        (1, "the store's resolved expiry_transition (a bound method, or a wrapper's delegated one)",
         "identity-compared with Store.expiry_transition; never called through this read"),
    ("lifecycle.py", "store", "expiry_transition"):
        (1, "the store instance (a project Store, a host's, or a delegating wrapper)",
         "presence check only (None refuses); the transition is called by name"),
    ("llm/anthropic.py", "b", "type"):
        (1, "third-party SDK content block (anthropic)",
         "compared to \"text\""),
    ("proactive.py", "config", "item_cap_tokens"):
        (3, "project Config (optional field, default 512)",
         "numeric budget, validated downstream"),
    ("proactive.py", "config", "proactive_default_budget_tokens"):
        (1, "project Config (optional field, default 1200)",
         "numeric budget, validated by validate_budget"),
    ("proactive.py", "config", "group_heading_allowance_tokens"):
        (1, "project Config (optional field)",
         "numeric allowance"),
    ("proactive.py", "unit", "id"):
        (1, "project Edge or Episode record",
         "label string, repr fallback"),
    ("registry.py", "v", "desc"):
        (2, "project RelationSpec value",
         "string compared to the canonical desc"),
    ("scope_read.py", "record", "lineage"):
        (2, "project scope record model",
         "truthiness / len as a count"),
    ("semantic.py", "embed", "id"):
        (1, "host-supplied Embed protocol",
         "None-checked identity, used as a string"),
    ("semantic.py", "embed", "dim"):
        (1, "host-supplied Embed protocol",
         "None-checked, then invoked as the host's own method"),
    ("store/release_migration.py", "event", "event"):
        (1, "project migration event record",
         "compared to \"migration_attempted\""),
}


def getattr_census(source, rel):
    """The observed TABLED literal-getattr sites in `source` under `rel`,
    as {(rel, receiver, attr): count} — the reader the both-directions
    sweep compares against GETATTR_ALLOWANCES. Refusals (untabled sites)
    are connect_census's business; this reader only counts allowances."""
    seen, untabled = {}, []
    for n in ast.walk(_parse(source)):
        if (isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                and n.func.id == "getattr" and len(n.args) >= 2
                and isinstance(n.args[1], ast.Constant)
                and isinstance(n.args[1].value, str)):
            key = (rel, ast.unparse(n.args[0]), n.args[1].value)
            if key in GETATTR_ALLOWANCES:
                seen[key] = seen.get(key, 0) + 1
            else:
                untabled.append(key)
    seen["__untabled__"] = tuple(untabled)
    return seen


#: THE SHARED ATTRIBUTE-ACCESS CLASSES (round-15 F1 — the FIFTEENTH RUNG:
#: the round-14 dotted-access boundary was SYNTACTIC — `obj.a` and
#: `getattr(obj, "a")` perform the same receiver-dependent resolution,
#: and "declared uncertainty" was authoring style, not a property the
#: census can establish). ONE semantic rule classifies BOTH forms:
#:   refused         — a dunder or FRAME_ATTRS name on ANY receiver
#:                     (attribute-based discovery, whatever the base)
#:   module-protected — the receiver is a protected module (sqlite3 /
#:                     _sqlite3 / their aliases): the positive-surface
#:                     rules govern (dotted: blessed opener only as a
#:                     direct call, Connection annotation-only, ALLOWED_
#:                     ATTRS or refuse; getattr: always a string-named
#:                     lookup, never the blessed direct call — refused)
#:   module-machinery — the receiver is sys / importlib / a machinery
#:                     module: the registry and machinery rules govern
#:                     (getattr: refused)
#:   module-plain    — the receiver is an UNPROTECTED module-valued name
#:                     (every import tracked, propagated through simple
#:                     assignments): an ordinary attribute of an ordinary
#:                     module — allowed, both forms
#:   dataflow        — the receiver cannot be established as module-
#:                     valued: OBJECT DATAFLOW. Outside the census's
#:                     completeness claim for BOTH forms, stated: the
#:                     census does not know the receiver's runtime type
#:                     under either syntax, and dotted syntax proves
#:                     nothing about it. The receiver was constructed
#:                     somewhere under the rules governing its
#:                     construction; a hostile __getattr__ returning a
#:                     facility is that object's behaviour, not ambient-
#:                     facility discovery by src.
#: The ONE mechanically justified difference between the forms: a
#: getattr name can be NON-LITERAL (computed), which dotted syntax cannot
#: express — non-literal names refuse (round 13). GETATTR_ALLOWANCES is
#: retained as the INVENTORY of literal-getattr sites with their
#: consumption — hygiene swept both directions, no longer a safety claim
#: for one syntax.
ATTRIBUTE_CLASSES = ("refused", "module-protected", "module-machinery",
                     "module-plain", "dataflow")

#: THE MEASURED PARTITION OF src/veracium, the ONE row the spec quotes and
#: the sweep asserts by EQUALITY (round-16 pre-dispatch refusal: a
#: narrated measurement nobody asserted went stale — 4,487 was taken before
#: the membership rule moved the 96 data-dunders INTO dataflow, and the
#: test certified only "> 1000"). GENERATED from the measurement, never
#: retyped; a drift fails test_shared_attribute_inventory_over_src, and
#: the spec's cited figures are bound to this row by test. The 96
#: ordinary-data dunders are INSIDE dotted/dataflow (no sixth bucket).
SRC_ATTRIBUTE_PARTITION_AT_ACCEPTANCE = {
    "dotted/dataflow": 4583,
    "dotted/module-machinery": 19,
    "dotted/module-plain": 248,
    "dotted/module-protected": 35,
    "getattr/dataflow": 21,
}
SRC_ATTRIBUTE_TOTAL_AT_ACCEPTANCE = 4906
SRC_DATA_DUNDERS_AT_ACCEPTANCE = 96

#: THE LIVE PARTITION at HEAD — regenerated from the measurement (never
#: retyped) at EVERY change to src, and asserted by EQUALITY in the sweep.
#: The row above is the measurement AT THE ACCEPTANCE PIN (c0affa03…,
#: quoted by the accepted spec and bound to it by test); this row is the
#: census's current fact. Per the reviewer's governing rule, a change to
#: these NUMBERS is an implementation consideration — the S2 valid_from
#: predicate (2026-09-04) added its attribute accesses to schema.py and
#: moved dotted/dataflow 4,583 -> 4,594; 0031 Phase A (2026-09-04) moved it
#: to 4,604; 0029's carrier (2026-09-05: the choke point, the write
#: transaction, the read surface, the event helpers) moved dotted/dataflow
#: 4,604 -> 4,687, module-plain 251 -> 253, module-protected 35 -> 43 (the
#: store's own `_txn_alloc`/`_journal_scope`/`_write_txn` uses), data
#: dunders 96 -> 97; 0030's classifier package + the store's current-state
#: derivation (2026-09-05) moved dotted/dataflow 4,687 -> 4,776 (-> 4,781 and
#: dunders 100 -> 101 with the post-merge follow-up: the argued standing-read
#: region and the read window's rollback path; -> 4,779 / module-plain
#: 255 with the str-in-datetime fix, 2026-09-06: the recompute parse's
#: two dotted calls replaced by one normalizer call), module-plain
#: 253 -> 255, module-protected 43 -> 44, getattr/dataflow 21 -> 23 (the
#: adapter's two inventoried FieldInfo reads), data dunders 97 -> 100; 0038's
#: ingest enforcement (2026-09-07, security-hotfix: the comparison key, the
#: declared-instruction set, the refusal at the pass-1 filter) moved
#: dotted/dataflow 4,779 -> 4,787, the other four classes and the dunders
#: unchanged; 0029 v11's lock-refusal form (2026-09-07: the commit wrapper in
#: `_write_txn`, six in-body commits removed, two duplicate handlers folded)
#: moved dotted/dataflow 4,787 -> 4,777 and module-protected 44 -> 46 (the
#: `sqlite3.OperationalError` references), dunders unchanged; 0028's
#: implementation (2026-09-08: `asof/resolve.py`, `asof/recall.py`, the
#: store's `read_window`/`edges_superseding`, the schema's successor
#: registry and vocabulary, the predicate hooks in graph/scope_read/__init__)
#: moved dotted/dataflow 4,777 -> 4,950, module-plain 255 -> 257 (the
#: `SuccessorDisposition` members) and the dunders 101 -> 105, the other
#: three classes unchanged; 0037's implementation (2026-09-08:
#: `procedures.py`, the schema's markers and registry kind, the ingest
#: refusals and vocabulary filter, the choke-point exclusion at four render
#: sites, the store's immutability guard, the format-11 boundary in
#: portability, the two MCP adapters) moved dotted/dataflow 4,950 -> 5,143,
#: module-plain 257 -> 265, getattr/dataflow 23 -> 34 (eight new literal
#: allowances, tabled) and the dunders 105 -> 117, the other two classes
#: unchanged; its first measurement had FOUR refused forms (a variable-named
#: getattr in the store guard, `__dict__` reads in a serializer) — rewritten
#: to literal forms rather than tabled, because a refused form is the
#: completeness claim's own boundary; the 0025 subject-refusal amendment
#: (2026-09-08: `subject_off_grammar` and the `subject_refused` counter in
#: ingest, the selfcheck's mandatory supersession pair) moved dotted/dataflow
#: 5,143 -> 5,145 and module-plain 265 -> 266, the rest unchanged — while a
#: change to the five CLASSES or the completeness scope
#: reopens design review. Each regeneration is recorded in the implementing
#: spec's closure/implementation notes (0032 §; 0029 closure; 0030 closure;
#: 0038's enforcement commit; 0028's implementation commit; 0037's
#: implementation commit; the 0025 amendment commit); 0039's degradation
#: visibility (2026-09-10: the `_emit_degrade`/`_answer_fields` helpers and the
#: five call sites in ingest, `Reporter.record_degrade`, `Memory._on_degrade` and
#: the `remember` callback, the CLI's two reporter attachments) moved
#: dotted/dataflow 5,145 -> 5,161 and module-plain 266 -> 268 (the two `hashlib`
#: module references the digest helpers add), the other three classes and the
#: dunders unchanged; the 0025 §4b(1) normalization amendments (2026-09-10) moved
#: dotted/dataflow 5,161 -> 5,160 — the wider rule replaced the loop's
#: `data.get("triples", [])` and the member counter's `isinstance(data.get(...))`
#: with one `.get` bound to a name — the other four classes and the dunders
#: unchanged; `veracium why` (2026-09-12: the new read-only `why.py` module —
#: the biography gatherer, its diff over journal states, the two renderers —
#: and the CLI's `why` verb) moved dotted/dataflow 5,160 -> 5,393, module-plain
#: 268 -> 272 (the `json`/`asdict` module references) and the dunders
#: 117 -> 120 (the three `type(ex).__name__` reads in the notes), the other
#: three classes unchanged; its first measurement had ONE refused form (a
#: `__dataclass_fields__` read in the JSON renderer) and nine literal getattr
#: sites — both rewritten to plain attribute access rather than tabled;
#: `veracium doctor` (2026-09-12: the new read-only `doctor.py` linter — its
#: eight checks, the report and its two renderers — and the CLI's `doctor`
#: verb) moved dotted/dataflow 5,393 -> 5,597, module-plain 272 -> 281 (the
#: `os`/`re`/`shutil`/`tempfile`/`json`/`sv` module references), module-
#: protected 46 -> 48 (the `sqlite3.DatabaseError`/`Row` type references and
#: the snapshot store's `_conn`, read the way `revocation.project_store` reads
#: it) and the dunders 120 -> 122, the other two classes unchanged. The
#: doctor opens NO connection of its own: 0031 §4b-ii's inventory allows no
#: second file-backed opener, so it copies the file and opens the copy
#: through the constructor (see doctor.py's docstring); `remember --dry-run`
#: (2026-09-12: the new `dryrun.py` module — a real ingest into a snapshot
#: copy, the before/after delta, two renderers — and the two CLI flags)
#: moved dotted/dataflow 5,597 -> 5,698, module-plain 281 -> 289 (the
#: `os`/`shutil`/`tempfile` module references) and the dunders 122 -> 123,
#: the other three classes unchanged; the CLI's two literal `getattr(args,
#: ...)` reads were rewritten to plain access rather than tabled; the
#: confirmation-episode id fix (2026-09-12, `confirm_edge`: the row id is now
#: derived from the confirmation id, so the second `uuid.uuid4().hex` mint is
#: gone) moved dotted/dataflow 5,698 -> 5,697 and module-plain 289 -> 288,
#: the other three classes and the dunders unchanged; 0027 v11's policy lane
#: (2026-09-12, `graph.fused_subgraph`: the `policy_rank` parameter's one
#: `.items()` read) moved dotted/dataflow 5,697 -> 5,698, the rest unchanged;
#: the doctor's `sources` check (2026-09-12, option C stage 1: twelve `.get`
#: reads over the parsed payloads and the report's `add`) moved
#: dotted/dataflow 5,698 -> 5,710, the rest unchanged; 0006 v7's
#: `require_source_id` (2026-09-12, option C stage 2: the refusal in ingest,
#: the flag threaded from `Memory.remember`, the MCP deployment binding and
#: the adapter's refusal mapping, the CLI flag) moved dotted/dataflow
#: 5,710 -> 5,719 and module-plain 288 -> 289 (`exc.reason` and the
#: `os.environ` read in `main`), the rest unchanged; 0037 v16's quote-gated
#: capture (2026-09-12: the `quote` read and its whitespace-collapse, the
#: `procedural`/`quote` row reads, the direct `store.add_edge` on the
#: procedural branch) moved dotted/dataflow 5,719 -> 5,727, and the
#: renderer's literal `getattr(r, "relation_kind", …)` is gone with the
#: kind filter, getattr/dataflow 34 -> 33 (its allowance removed above),
#: the rest unchanged; the doctor's `procedural` tripwire (2026-09-12: the
#: payload `.get` reads, the screen's `.search`, the two list `.append`s and
#: the report writes) moved dotted/dataflow 5,727 -> 5,739 and module-plain
#: 289 -> 291 (`re.compile`, `re.I` for the screen), the rest unchanged; 0006
#: v9 / 0037 v17 (2026-09-12: the procedure path's source-id refusal reads
#: `context.derived_from`, the author and the config flag) moved
#: dotted/dataflow 5,739 -> 5,744, the rest unchanged; 0037 v19 (2026-09-13: the
#: `procedural_gate` module's regex/list/dict reads, ingest's gate call, the
#: store's successor guard, correct()'s refusal) moved dotted/dataflow
#: 5,744 -> 5,790, module-plain 291 -> 302 (`re.compile`/`re.I`/`re.split`/
#: `re.findall` in the new module) and module-machinery 19 -> 20, the rest
#: unchanged; 0037 v20 (2026-09-13: the positive-form head in
#: `procedural_gate` — three head regexes, the frequency regex, the class set)
#: moved dotted/dataflow 5,790 -> 5,800 and module-plain 302 -> 310
#: (`re.compile`/`re.I` for the new patterns), the rest unchanged; 0027 v12
#: (2026-09-13: graph.py's baseline order — `e.id`/`e.valid_from` reads in
#: Stage 3/4) moved dotted/dataflow 5,800 -> 5,804, the rest unchanged; 0037 v21
#: (2026-09-13: the round-2 return — the grounding DELETED for a derived gloss,
#: the directive/second-person/sentence-boundary refusals, `str.translate` on
#: the tokenizer) moved dotted/dataflow 5,804 -> 5,807, module-plain 310 -> 312
#: and module-machinery 20 -> 19, the rest unchanged; 0027 v13 (2026-09-13: the
#: policy receipt — `policy.ranks`/`policy_id`/`policy_version`/`tags_matched`
#: reads in recall, the receipt dict's edge-id reads in graph.py) moved
#: dotted/dataflow 5,807 -> 5,824, the rest unchanged; 0037 v22 (2026-09-13: the
#: whole-sentence rule's string reads, the withdrawn cut) moved dotted/dataflow
#: 5,824 -> 5,828 (with the `no_event` outcome and the type guards) and
#: module-plain 312 -> 310, the rest unchanged; 0037 v23 / 0006 v10 (2026-09-14:
#: the frozen Provenance — eight mutation sites now read the stamp's fields to
#: build a copy — the producer stamp's reads at the store choke point, the
#: import boundary and the doctor's split) moved dotted/dataflow 5,828 -> 5,856,
#: the rest unchanged; 0037 v24 (2026-09-14: the boundary kinds — `text[i]`,
#: `.isupper()`/`.isdigit()`/`.isspace()` reads in `boundary_kind` and
#: `sentence_segments`; the compiled `_SENTENCE_BOUNDARY.search` gone) moved
#: dotted/dataflow 5,856 -> 5,870 and module-plain 310 -> 309, the rest unchanged;
#: 0037 v24.1 (2026-09-14: the fail-closed boundary rule — the abbreviation list
#: and its word scan removed, the start-kind read in `whole_sentence`; the
#: import boundary's inheritance check reads `.provenance`, `.procedural`,
#: `.producer` on existing records) moved dotted/dataflow 5,870 -> 5,885, the
#: rest unchanged; 0037 v24.2 (2026-09-14: the parenthetical depth in
#: `sentence_segments`, the lineage lookup's `.supersedes`/`.provenance` reads
#: on existing records) moved dotted/dataflow 5,885 -> 5,889, the rest
#: unchanged; 0037 v24.3 (2026-09-14: `enclosure_structure`'s reads and the
#: lineage helper's `.provenance.producer` on existing records) moved
#: dotted/dataflow 5,889 -> 5,893, the rest unchanged; 0027 v14 (2026-09-14:
#: the durable policy receipt — the store's receipt methods, the `Store`
#: base's refusing defaults, `receipt_row`/`receipt_from_row` and the write
#: in `recall`) moved dotted/dataflow 5,893 -> 5,925 and module-plain
#: 309 -> 313 (`json`/`dataclasses` uses), the rest unchanged; 0037 v24.4
#: (2026-09-14: the import boundary resolves conflicting ids before lineage —
#: `raw_copies`, the stored record's `.provenance.*`/`.supersedes` read first)
#: moved dotted/dataflow 5,925 -> 5,937, the rest unchanged; 0037 v24.5
#: (2026-09-14: the persisted producer read in `lineage`; the five local
#: `_date.today()` defaults replaced by one `_today_utc` helper) moved
#: dotted/dataflow 5,937 -> 5,929, the rest unchanged; 0027 v14.1 (2026-09-14:
#: the identifier constraint at `PolicyLane` — `IDENTIFIER_RE.match`, the
#: `tags_matched` reads) moved dotted/dataflow 5,929 -> 5,933 and module-plain
#: 313 -> 314, the rest unchanged; 0027 v15 (2026-09-15: the displacement
#: budget — `max_displaced` reads on the lane, the breach fallback in
#: `fused_subgraph`) moved dotted/dataflow 5,933 -> 5,941, the rest unchanged;
#: the 0018 ladder diagnostic (2026-09-18: `_release_heads` reads the shipped
#: release record — `sv.RELEASES.read_text`, `json.loads`, `r.get`,
#: `out.setdefault`, `heads[v]` — and the derived `_ladder_diagnostic`) moved
#: dotted/dataflow 5,941 -> 5,950 and module-plain 314 -> 315, the rest unchanged.
#: the 0042 census module (2026-09-19: `src/veracium/census.py` — the Site counters, the
#: registry, the report; literal attribute names only) moved dotted/dataflow 5,950 -> 6,002, dotted/module-machinery 19 -> 20, dotted/module-plain 315 -> 326, the rest unchanged.
#: the 0042 census module without the frame capture (2026-09-19: `inspect` refused by the connection inventory, rightly; the registry records ids only): moved dotted/dataflow 6,002 -> 5,987, dotted/module-machinery 20 -> 19, dotted/module-plain 326 -> 324, the rest unchanged.
#: the contested-render cap (2026-09-19: `contested_render_share` in config and at the recall call site): moved dotted/dataflow 5,987 -> 5,992, the rest unchanged.
#: the recall report's contested class (I10b amended 2026-09-19): ContestedLoss carried from the renderer to the fitter; the recall report reserve 40: moved dotted/dataflow 5,992 -> 5,996, the rest unchanged.
#: the report-line builders (recall_report_line / proactive_report_line) and the reserve control, same amendment: moved nothing, the rest unchanged.
#: the provider refuses an empty completion (text_of / EmptyCompletion in llm/anthropic.py): moved dotted/dataflow 5,996 -> 6,004, getattr/dataflow 33 -> 38, the rest unchanged.
#: text_of reads msg.content / stop_reason / usage.output_tokens as plain attributes (the 0031 getattr inventory refused five new literal getattr sites): moved dotted/dataflow 6,004 -> 6,009, getattr/dataflow 38 -> 33, the rest unchanged.
#: 0042 tranche 2: 28 sites bound in gate, schema, compile, grounding, authority, asof (consult brackets, fire wraps); census Site is its own context manager with a declared declining value: moved dotted/dataflow 6,009 -> 6,081, dotted/module-plain 324 -> 323, the rest unchanged.
#: 0042 tranche 2b: the census bypass at the four hot Edge predicates (q computed once; machinery only when enabled) and discovery's Boolean-name rule: moved dotted/dataflow 6,081 -> 6,085, the rest unchanged.
#: 0042 tranche 3: forty more sites bound (graph, proactive, ingest, procedures, procedural_gate, registry, mcp_server, __init__, diagnostics, telemetry): moved dotted/dataflow 6,085 -> 6,181, the rest unchanged.
#: 0042 tranche 4: 33 more sites bound (scope, scope_linkage, scope_read, portability): moved dotted/dataflow 6,181 -> 6,288, the rest unchanged.
#: 0042 tranche 5: the store's 46 sites bound (migration, revocation, revocation_sweep, schema_version, sqlite); 147 ids in all: moved dotted/dataflow 6,288 -> 6,437, the rest unchanged.
#: 0043 tranche 1: the gate's rendering seam (render_gate_input) and answer(render=): moved nothing, the rest unchanged.
#: 0041 tranche 1: redaction.py (new), the five refusal sites in sqlite.py, the registry rows: moved dotted/dataflow 6,437 -> 6,471, the rest unchanged.
#: 0041 tranche 2 (schema 14 -> 15: schema_version, migration, sqlite, doctor): moved dotted/dataflow 6,471 -> 6,485, dotted/module-plain 323 -> 325, the rest unchanged.
#: 0041 tranche 3 (redact: sqlite, schema, base, why, redaction): moved dotted/dataflow 6,485 -> 6,643, dotted/module-plain 325 -> 336, the rest unchanged.
#: 0041 tranche 3 (redact: sqlite, schema, base, why, redaction, combining): moved nothing, the rest unchanged.
#: 0041 tranche 3 (redact; the disposition reads made explicit, the combining registry row): moved nothing, the rest unchanged.
#: 0041 tranche 3 (the base refusal without a dunder): moved dotted/dataflow 6,643 -> 6,642, the rest unchanged.
#: 0041 tranche 4a (the readers: classify, resolve, carrier, current_state, compile, procedures, recall): moved dotted/dataflow 6,642 -> 6,664, the rest unchanged.
#: 0041 tranche 4b (export format 13, the §4g import contract: portability, sqlite, doctor): moved dotted/dataflow 6,664 -> 6,761, dotted/module-plain 336 -> 341, the rest unchanged.
#: 0041 tranche 5 (the delayed writers: sqlite, base, compile): moved dotted/dataflow 6,761 -> 6,774, dotted/module-plain 341 -> 342, dotted/module-protected 48 -> 50, the rest unchanged.
#: 0042 round-6 pre-seal: the redact both-or-neither site: moved nothing, the rest unchanged.
#: 0042 round 7 (2026-09-20): the four hot Edge predicates return through ONE statement in every arm, the census's measurement failures are contained and typed, the consult statement form: moved dotted/dataflow 6,774 -> 6,800, the rest unchanged.
#: 2026-09-29, 0007 (schema_version's in-memory probe connections closed on every path, `contextlib.closing`): moved dotted/dataflow 6,800 -> 6,797 (three `c.close()` calls gone), dotted/module-plain 342 -> 346 (four `contextlib.closing`), the rest unchanged.
#: 2026-10-02, 0041 round 10 P-TXN (add_episode's attestation and X21 checks and the consolidation claim inside `_write_txn`; the claim's attested-input refusal; cold selection by `redacted_targets`): moved dotted/dataflow 6,797 -> 6,800, the rest unchanged.
#: 2026-10-02, 0041 round 10 P-TYPED (the ledger treatment keyed by kind in both redaction branches; `_surviving_derived` matches lineage in its historical form; `contributions_naming` typed): moved dotted/dataflow 6,800 -> 6,804, the rest unchanged.
#: 2026-10-02, 0041 round 10 (the notice identity bound to its destination, the foreign body kept and compared, the two-fact receipt, the marker kind under attestation, field names as carrier paths): moved dotted/dataflow 6,804 -> 6,833, dotted/module-plain 346 -> 351, the rest unchanged.
#: 2026-10-02, 0041 round 10 P-CLOSED (the D1 reason closures: invalidation_reason and retired_reason at the writers and import, a revoke's reason at revoke_source): moved dotted/dataflow 6,833 -> 6,859, the rest unchanged.
#: 2026-10-02, 0041 round 10 P-READ (backfill, expiry and proactive exclude attested records at their read; expiry skips a write-back refused for a redaction landing in its gap; the compile's one bounded recompile): moved dotted/dataflow 6,859 -> 6,876, the rest unchanged.
#: 2026-10-02, 0041 round 10 (the lift vocabulary at revoke_source; the one admitted updater of source_revocations and its call from the redaction): moved dotted/dataflow 6,876 -> 6,887, the rest unchanged.
#: 2026-10-02, 0041 round 10 (store.atomic() and the re-entrant instance lock; dispute, record_outcome and correct inside one write transaction with the attested refusal; the outcome CAS under _write_txn): moved dotted/dataflow 6,887 -> 6,901, dotted/module-plain 351 -> 353, the rest unchanged.
#: 2026-10-02, 0041 round 10 (§11.5(3) widened by the owner: the receipt names records by an identifier join in either direction, and the dispute/correct quoting domain): moved dotted/dataflow 6,901 -> 6,932, dotted/module-plain 353 -> 358, the rest unchanged.
#: 2026-10-02, 0041 round 10 (only a redaction writes `redacted`: the refusal at every other writer and at unattested import): moved dotted/dataflow 6,932 -> 6,955, the rest unchanged.
#: 2026-10-02, 0041 round 10 stage 2 (S2-1: the notice body compared on the SOURCE identity, across remapped targets and destination users): moved dotted/dataflow 6,955 -> 6,959, the rest unchanged.
#: 2026-10-03, 0041 round 11 (R10-03: the notice's source identity held in three columns and compared exactly; the row id a framed digest; the split-and-parse decoder removed): moved dotted/dataflow 6,959 -> 6,958, the rest unchanged.
#: 2026-10-03, 0041 round 11 (R10-04: provenance read from the record's source identity, never the reason; the witness label refused at redact and in a notice's own reason; the doctor's standing test on structure): moved dotted/dataflow 6,958 -> 6,959, the rest unchanged.
#: 2026-10-03, 0041 round 11 (R10-01: one held-differs verdict for edges, episodes and outcome links; the outcome branch's named structure, checked first): moved dotted/dataflow 6,959 -> 6,968, the rest unchanged.
#: 2026-10-03, 0041 round 11 (R10-02: an arrival under a completed attestation written in its treated shape, by one pure helper for both kinds; the doctor's deleted-attested-episode state): moved dotted/dataflow 6,968 -> 6,988, the rest unchanged.
#: 2026-10-03, 0041 round 11 (what an attestation names: treated plus already-treated carriers, `redaction.already_treated`; nothing to redact refuses): moved dotted/dataflow 6,988 -> 6,999, the rest unchanged.
#: 2026-10-04, 0041 round 12 (R11-01: the attestation domain, carriers plus named bookkeeping; the §4h repair inside the pure treat_edge): moved dotted/dataflow 6,999 -> 7,003, the rest unchanged.
#: 2026-10-04, 0041 round 12 (R11-02: nothing to redact decided at the end over the whole surface; the journal tombstone attested as journal.state): moved dotted/dataflow 7,003 -> 7,006, the rest unchanged.
#: 2026-10-04, 0041 round 12 (R11-03: one canonical source projection for the export and the comparison, native rows included; the attestation's fields a set): moved dotted/dataflow 7,006 -> 7,013, the rest unchanged.
#: 2026-10-05, 0041 round 13 (R12-01/N12-01: the 0014 §2c rider's one admitted class, held_output_redaction, and the notice rebound to the held output): moved dotted/dataflow 7,013 -> 7,019, the rest unchanged.
#: 2026-10-05, 0041 round 13 (N12-02: a shared revocation row already at the marker attested, revocation_reason_marked): moved dotted/dataflow 7,019 -> 7,022, the rest unchanged.
#: 2026-10-05, 0041 round 14 (R13-02: the rider's marker condition the whole value, compared exactly): moved dotted/dataflow 7,022 -> 7,024, the rest unchanged.
#: 2026-10-05, 0041 round 14 (N13-01: a supersession-refusal row shared by its two edges, attested when already at the marker): moved dotted/dataflow 7,024 -> 7,028, the rest unchanged.
#: 2026-10-11, 0019 U5 on the as-of surface (the 0045-0047 round-1 reviewer's R1-05 witness: `render_line` placed no marker; `e.ungrounded` now read once, in asof/resolve.py): moved dotted/dataflow 7,028 -> 7,029, the rest unchanged.
#: 2026-10-13, the 0041 notice-binding hotfix (a notice binds only to a record the import inserts on the default path; a standing notice refuses no local write and completes only on an inserted record of its own origin; the CLI prints the notices not applied; a notice applies only where the file shows its record already treated, `redaction.shows_redaction`; a file pairing a notice with its record unredacted refuses whole): moved dotted/dataflow 7,029 -> 7,061 and dotted/module-plain 358 -> 362, the rest unchanged.
#: 2026-10-14, 0013 v33 §4f (0013-PA1: each migration step's postcondition, checked at the step; the one clock read; the raw-row comparison as declared field types; the stamp read back at the post-migration end state): moved dotted/dataflow 7,061 -> 7,134, dotted/module-plain 362 -> 366, dotted/module-protected 50 -> 51, the rest unchanged.
#: 2026-10-14, 0013-PA1 stage-2 (research's F1/F2: the chain postcondition classifies outcome rows from its own pre-step read; an unparseable converted row refuses): moved dotted/dataflow 7,134 -> 7,142, dotted/module-plain 366 -> 365, the rest unchanged.
#: 2026-10-14, 0029 v12 (the reinstatement reason: REINSTATEMENT_REASONS validated at the emission choke point; 0022's lift writes source_restored; `why` reads a pre-v12 NULL as source_restored): moved dotted/dataflow 7,142 -> 7,146, the rest unchanged.
#: 2026-10-14, 0019 v7 implemented (a flagged triple from a non-user-effective event refused and counted; user_effective from the resolved trust): moved dotted/dataflow 7,146 -> 7,147, the rest unchanged.
#: 2026-10-14, 0008 v7's request registry implemented (schema v16: the registry-first replay, the act counter, the v16 migration step and its postconditions): moved dotted/dataflow 7,147 -> 7,195 and dotted/module-protected 51 -> 52, the rest unchanged.
#: 2026-10-15, 0041 §11.6.6 implemented (T4: the notice state machine, confirm_notice, pending_notices, the export filter, the v16 notice-state step): moved dotted/dataflow 7,195 -> 7,257 and dotted/module-plain 365 -> 366 (one more `json.loads` in store/sqlite.py, measured against HEAD), the rest unchanged.
#: 2026-10-15, 0044 T5-1 (Relation.arity: the model's validator, the registry boundary's arity refusals, declared_arity, FrozenRel.arity): moved dotted/dataflow 7,257 -> 7,267 and getattr/dataflow 33 -> 34 (registry.py's getattr(v, "arity", None), tabled in GETATTR_ALLOWANCES), the rest unchanged.
#: 2026-10-15, R-A round 2 (RA-01: the X21 guard moved into _redact_in_txn; RA-02: the import's notice predicates staged over one pre-treatment snapshot; RA-03: Memory.confirm's registry decision before any target read, UnknownEdge): moved dotted/dataflow 7,267 -> 7,275, the rest unchanged.
#: 2026-10-15, 0044 T5-2 (the flip; the v16 arity tables and the step's era/inventory blocks with postconditions; the lifetime hook at the choke point; contention.is_live_refusal; doctor's pre-plan phase): moved dotted/dataflow 7,275 -> 7,334, dotted/module-plain 366 -> 369 and dotted/module-protected 52 -> 53, the rest unchanged.
#: 2026-10-16, 0044 T5-3 (compile._policy_digest binds the arity map through registry.declared_arity, not the functional names): moved dotted/dataflow 7,334 -> 7,333, the rest unchanged.
#: 2026-10-16, 0044 T5-2 stage-2 N1 (lifetime._instant reads through schema.as_utc_required, not a second parser): moved dotted/dataflow 7,333 -> 7,328, the rest unchanged.
#: 2026-10-16, 0044 T6-1 (0018 §4i: store/data_migration.py — run_data_migration, its carrier, status and receipt, five declared sites; revocation.would_retire_if_active; doctor's three remaining phases; the reinstate writer's reason from its caller): moved dotted/dataflow 7,328 -> 7,460 and dotted/module-plain 369 -> 381, the rest unchanged.
#: 2026-10-16, 0044 T7-1 (research's T6 stage-2 N1: one store-path predicate, release_migration._usable_store_path over _path_encoding_problem, replacing the inline `len(os.fsencode(path))` checks of run_release_migration and data_migration._preflight): moved dotted/dataflow 7,460 -> 7,461 and dotted/module-plain 381 -> 379, the rest unchanged.
#: 2026-10-16, 0044 T7-2 (0044 §4i undo: store/data_migration.undo_restoration with nine declared sites, the shared registry lookup SqliteStore._registry_held, UndoRefused, Memory.undo_restoration, doctor's §4k refs split): moved dotted/dataflow 7,461 -> 7,513, dotted/module-plain 379 -> 380 and dotted/module-protected 53 -> 54 (`sqlite3.IntegrityError`, an ALLOWED attribute, in undo's C8 fallback), the rest unchanged.
#: 2026-10-18, 0044 T8 (0003 §4c-iii: contention.contested_group_key, the contested group order applied in _build_contested from the published members): moved dotted/dataflow 7,513 -> 7,522 and dotted/module-plain 380 -> 381 (`math.inf`, the key's +∞), the rest unchanged.
#: 2026-10-18, 0044 T9 (0045's write half: attest_v3.py, ATTEST-3 vendored byte-identical; attestation.py; Edge.att/src/attv and their validator; ingest's write; the same-id guard and confirm's source-redacted guard in store/sqlite.py; the import strip and default stamp in portability.py): moved dotted/dataflow 7,522 -> 7,604 and dotted/module-plain 381 -> 392, the rest unchanged. Measured per file: attest_v3.py +31/+9 (its `re.` calls), attestation.py +6/+1, store/sqlite.py +20/+1, schema.py +13, portability.py +7, ingest.py +5.
#: 2026-10-19, 0044 T10a (0047's reply store and verb: SqliteStore.add_reply and its reads, confirm's active-challenge guard, the absorption verifier _absorbs_an_act, the reply treatment in _redact_in_txn; Memory.reply; the Reply model, ReplyActor and reply_request_digest; graph's acted-prior skip; doctor's two reply rows): moved dotted/dataflow 7,604 -> 7,754, dotted/module-plain 392 -> 396 and dotted/module-protected 54 -> 55, the rest unchanged.
#: 2026-10-19, 0044 T10b (0047's read half: veracium/challenge.py — the ChallengeSnapshot, its withholding and twin predicates and EdgeInspection; SqliteStore.challenge_snapshot; withholding and the withheld line in query recall, the contested render, proactive, as-of and the wiki's input; the wiki eviction in add_reply and the fence's challenge branch; Recall.inspection, AsOfFact.inspection, why's grounding/replies/challenge, introspect's unit; acts-aware collapse): moved dotted/dataflow 7,754 -> 7,926, the rest unchanged.
#: 2026-10-20, 0044 T10b stage 2 (research's S2-1..S2-5: as-of recall's collapse reads the call's snapshot through asof.resolve._resolve_as_of's pair; _kept_by_acts keeps a withheld member; proactive counts only what it would have volunteered; introspect's twin phrase): moved dotted/dataflow 7,926 -> 7,932, the rest unchanged.
#: 2026-10-20, 0051 (speaker turns: veracium/attest_turns.py, ATTEST-5 vendored frozen; veracium/speaker_backstop.py; attestation's ATTEST-5 call; ingest's backstop and speaker_restricted counter): moved dotted/dataflow 7,932 -> 7,989 and dotted/module-plain 396 -> 403, the rest unchanged.
#: 2026-10-20, 0044 T11a (outcome portability: the arity era's records exported and imported, the staged-union preflight, D3's refusal/conversion/unknown-linkage, the store's three arity reads and the commit's outcome rows and conversion, data_migration.convert_rows): moved dotted/dataflow 7,989 -> 8,113 and dotted/module-plain 403 -> 409, the rest unchanged.
#: 2026-10-20, 0044 T11a stage 2 (research's S2-1..S2-5: the decision-blind restore refusal, the unit's successor check, the encodability check): moved dotted/dataflow 8,113 -> 8,115, the rest unchanged.
#: 2026-10-20, 0044 T11b (act and attestation portability: confirmation and reply lines exported and imported — _act_records, _remap_acts with the remap namespace, _axis_records, _act_preflight over the staged union with §6f chronology; the store's act_rows/act_state reads, the commit's act re-check and insert; why's act origin; the CLI's act counts): moved dotted/dataflow 8,115 -> 8,256 and dotted/module-plain 409 -> 411, the rest unchanged.
#: 2026-10-20, 0044 T11b stage 2 (research's S2-2 and S2-6: export's acts_orphaned count, the CLI's orphan warning, why's absent-request-id phrase): moved dotted/dataflow 8,256 -> 8,257, the rest unchanged.
#: 2026-10-20, 0044 T12 (the closing gate: the v16 step's step-8 selection by the relation column OR the json's (research's T5 S2 N3); the per-user inventory-integrity refusal and doctor's damaged-row warn (T6 S2 F5); the act-preflight noun; IDENTIFIER_RE.fullmatch): moved dotted/dataflow 8,257 -> 8,264, the rest unchanged.
#: 2026-10-21, R-II round 2 (RII-01: compile.bound_wiki, the _bind record in compile_wiki/ensure_wiki and its evicted-row branch, recall's (wiki, snap) pair; RII-02: ATTEST-6's has_user; the import's wiki eviction): moved dotted/dataflow 8,264 -> 8,275 and getattr/dataflow 34 -> 35 (a second literal `getattr(llm, "_veracium_no_llm", False)` in ensure_wiki's evicted-row branch, its allowance 1 -> 2), the rest unchanged; total 8,783 -> 8,795.
#: 2026-10-21, R-II round 2 stage 2 (research's redaction probe: compile._unbound_by binds a compiled body against redaction and erasure too, and compile_wiki records the episodes it drew on; the bind decides through one declared site, compile.bind.unbound, in compile._bind_withholds): moved dotted/dataflow 8,275 -> 8,287, the rest unchanged; total 8,795 -> 8,807.
#: 2026-10-22, R-II round 2 landing read L1 (compile._unbound_by reads the drawn episodes' presence, so an erasure of an episodes-only body withholds it): moved dotted/dataflow 8,287 -> 8,290, the rest unchanged; total 8,807 -> 8,810.
#: 2026-10-22, R-II round 2 D10 (specs/0004 W9, the owner's ruling: compile._unbound_by withholds a body whose drawn fact was invalidated for a reason schema.wiki_drops_on drops; the store's eviction calls the same helper): moved dotted/dataflow 8,290 -> 8,294, the rest unchanged; total 8,810 -> 8,814.
#: 2026-10-23, R-II round 2's RII-R2-01 (specs/0004 v3.4 §4c: schema.assertion_view, read at every edge and episode write and by compile._unbound_by; the consolidation cutover and discard_wiki): moved dotted/dataflow 8,294 -> 8,357, the rest unchanged; total 8,814 -> 8,877.
#: 2026-10-23, R-II round 3's RII-R3-01 (specs/0004 v3.5 §2c: add_episode's persisted-owner refusal and its id-keyed X21 and INV-11 refusals, SqliteStore._id_reserved and _attested_by_another_owner, the import's episode admission's two refusals, _attested_fields's _ANY_OWNER key): moved dotted/dataflow 8,357 -> 8,381, the rest unchanged; total 8,877 -> 8,901.
#: 2026-10-24, R-II round 3 NEXT-ROUND (research N2: commit_outcome_import_plan refuses an edge or episode id another user holds as an owner conflict, two `_SITE_IMPORT_PLAN.fire` calls, instead of a lost race): moved dotted/dataflow 8,381 -> 8,383, the rest unchanged; total 8,901 -> 8,903.
#: 2026-10-26, 0007 I1–I7's first commit (schema_version.py's dead first copies of active_records, artifact_problems and manifestation_problems deleted, bodies ast-identical to the live copies): moved dotted/dataflow 8,383 -> 8,341, the rest unchanged; total 8,903 -> 8,861.
#: 2026-10-26, 0007 I3+I4 production (0007 §4g: runtime_status(), the canonical attestation key, attestation records, the near-miss set, the gate swap at open_versioned and _preflight_classify, doctor's pre-open check, 0013 INV-SA11's MigrationRuntime on both kernel events and the 0018 sidecar): moved dotted/dataflow 8,341 -> 8,452, dotted/module-plain 411 -> 433, dotted/module-protected 55 -> 53, the rest unchanged; total 8,861 -> 8,992.
#: 2026-10-26, 0007 I3+I4 production, research's stage 2 on ce6117f (RuntimeStatus carries the build it measured; the validator total per record; migration_runtime reads the status; the shared runtime_refused decision; doctor names a poisoned artifact): moved dotted/dataflow 8,452 -> 8,465, the rest unchanged; total 8,992 -> 9,005.
#: 2026-10-26, 0007 I3(b), the model's runtime seam (production: verify_reproduction over explicit schemas, the shared attested_key with an explicit revision, RUNTIME_STATUSES, manifestation_problems and _digest_of_identity over an explicit registry, the malformed-revision message naming its field): moved dotted/dataflow 8,465 -> 8,472, the rest unchanged; total 9,005 -> 9,012.
#: 2026-10-26, 0007 I4 (A): the legacy runtime record class retired (the interim predicate, qualified_runtimes, _RUNTIME_OVERRIDE, runtime_record_problems, artifact_problems, active_records, build_identity, _identity_key, _keyable_runtime, _structure_problems, the store.runtime-supported site): moved dotted/dataflow 8,472 -> 8,403, dotted/module-plain 433 -> 431, the rest unchanged; total 9,012 -> 8,941.
#: 2026-10-26, 0007 I4 (B): the attestation writer's production half (W1's one-commit rule and record_commit's `r.get`): moved dotted/dataflow 8,403 -> 8,404, the rest unchanged; total 8,941 -> 8,942.
#: 2026-10-27, 0007 CI run 1: _pt_interp seeks to its segment instead of reading a 1 MiB window (uv's aarch64 CPython keeps PT_INTERP at ~19.7 MiB): moved dotted/dataflow 8,404 -> 8,407, the rest unchanged; total 8,942 -> 8,945.
#: 2026-10-29, the held minor release's batch (0003/within-episode: graph.within_episode_order, the planner's within_episode path, the ingest loop split into build-then-apply, the refusal draft's rule_version serializer and the store's closed-set check; the empty-grounded body in compile and recall): moved dotted/dataflow 8,407 -> 8,451, the rest unchanged; total 8,945 -> 8,989.
#: 2026-10-31, 0.28.0's release read (research B1/B2): doctor lists the attested builds (_attested_builds over attestations / attestation_artifact_problems / attestation_revision), reports the build with no store, and names unreadable key fields (_attested_lines, the per-level mark in the unreadable render): moved dotted/dataflow 8,451 -> 8,470, the rest unchanged; total 8,989 -> 9,008.
#: 2026-10-31, research's n1/n2 on eea0e76: doctor's refused line names the build, and a listing escape is named (attested_list_error) instead of reading as "no build is attested": moved dotted/dataflow 8,470 -> 8,474, the rest unchanged; total 9,008 -> 9,012.
#: 2026-11-01, 0003/obligations (A): the briefing's contested carrier (_proactive's groups), proactive's contested commitment unit (_ContestedCommitment, _commitment_subject, the group block's member reads) and doctor's _check_obligation_chains: moved dotted/dataflow 8,474 -> 8,535, the rest unchanged; total 9,012 -> 9,073.
#: 2026-11-01, research's stage-2 B1 on 6d10dc6: a contested line's slots are its members' clamped objects (the sort key's m.object/m.id and the clamp check's m.object): moved dotted/dataflow 8,535 -> 8,539, the rest unchanged; total 9,073 -> 9,077.
#: 2026-11-01, the 0003/obligations N1–N4 batch (proactive._commit_line holds a plain commitment line to its cap; _contested_line composes a group line of a line cap, at composition and on the first-item path): moved dotted/dataflow 8,539 -> 8,548, the rest unchanged; total 9,077 -> 9,086.
#: 2026-11-02, the 0.29.0 release blockers B1+B2 (schema.is_obligation and its `kind:` pattern; speaker_backstop._date_restricts, the obligation branch and its relation/session-date arguments; ingest's two new keyword arguments; graph._lexical_scored's obligation branch): moved dotted/dataflow 8,548 -> 8,559 and dotted/module-plain 431 -> 432 (`re.compile` in schema), the rest unchanged; total 9,086 -> 9,098.
#: 2026-11-02, specs/0022 §4g's host API (Memory.revoke_source / unrevoke_source / source_revocations and their shared _source_revocation; store.revocation.revocation_history): moved dotted/dataflow 8,559 -> 8,583, the rest unchanged; total 9,098 -> 9,122; data dunders 153 -> 155 (`type(self.store).__name__` in the two NotImplementedError refusals).
#: 2026-11-02, the specs/0048 implementation (config.validate_decay_bound and MemoryConfig.__setattr__; lifecycle.expire's
#: entry capture and its transition call; Store/SqliteStore.expiry_transition; sqlite._validated_edge_json at every edges
#: writer): moved dotted/dataflow 8,583 -> 8,595, dotted/module-plain 432 -> 433 (`math.isfinite`), getattr/dataflow 35 ->
#: 37 (expire's two capability reads, `getattr(store, …)` and `getattr(impl, "__func__", …)`, allowed above); total 9,122 -> 9,137; data dunders
#: 155 -> 158.
#: 2026-11-02, 0007 v24.1's doctor rows (doctor._attested_records / _nearest / NEAREST_FIELDS, the nearest line, to_json's drop) and the interim below-head remedy (schema_version's refusal text, doctor's package-consistency label): moved dotted/dataflow 8,595 -> 8,621, the rest unchanged; total 9,137 -> 9,163.
#: 2026-11-03, 0048 round 4 (R3-01 + R3-02 (a′)): `sqlite._validated_edge_json` serialises once and validates the capture; `SqliteStore._write_edge_row`, the one edges-json write site, and `_DeferredJournal` (its state, store, bytes and prior); the seven writers call it: moved dotted/dataflow 8,621 -> 8,632, the rest unchanged; total 9,163 -> 9,174.
#: 2026-11-04, 0048 round 5 (R4-01 (a), R4-02): the write method's layout check (`hashlib.sha256(sql.encode()).hexdigest()` against `_JSON_LAYOUT`) and config._shown's bounded rendering (`value.bit_length()` and `type(value).__name__`, the latter also a data dunder below; with `sql.encode` and `.hexdigest` the four dataflow reads): moved dotted/dataflow 8,632 -> 8,636 and dotted/module-plain 433 -> 434 (`hashlib.sha256`), the rest unchanged; total 9,174 -> 9,179.
#: 2026-11-06, 0018 §4j adjacent rungs (T4): the CLI walk and the recovery classifier moved dotted/dataflow 8,834 -> 8,896 and dotted/module-machinery 19 -> 23 (the walk's `sys.stderr` reads).
#: 2026-11-06, 0018 §4j adjacent rungs (T3): the one-rung orchestrator, `_open_rung`'s `mode=rw` open and the `_Forward` run state moved dotted/dataflow 8,733 -> 8,834, dotted/module-plain 434 -> 436, and dotted/module-protected 53 -> 56 (`sqlite3.connect`, `os.lstat`, `urllib.parse.quote_from_bytes`, each a read of a protected module). 0031 §4b-ii's table gains the third file-backed site in the same commit.
#: 2026-11-07, 0018 round 5 (external R4-01 to R4-03): `_terminal_published`'s read-back and its field-type comparison, `_attempted_proven_absent`'s trail read, the minted endpoints into `_route_delegated`, and the walk's N2 id line and E1 sentence: moved dotted/dataflow 8,896 -> 8,906, the rest unchanged; total 9,448 -> 9,458.
#: 2026-11-08, 0018 round 6 (external R5-01, research's S2): `_absent`'s one `os.lstat` replaces four `os.path.exists` reads; the writers' stage and publish split, the proving window's `_NotPublished`, and the recovery read's mapping: moved dotted/dataflow 8,906 -> 8,902 and dotted/module-plain 436 -> 433, the rest unchanged; total 9,458 -> 9,451.
#: 2026-11-09, specs/0053's framework adapters (veracium/adapters/_surface.py, the served-surface read and the host's
#: bindings; veracium/adapters/langchain.py): moved dotted/dataflow 8,902 -> 8,944 and dotted/module-plain 433 -> 435 (the
#: schema copy's `json.loads`/`json.dumps`), the rest unchanged; total 9,451 -> 9,495. No new getattr: the tool manager is
#: read by attribute.
#: 2026-11-09, research's stage 1 on 77a1ef59 (S1-3): the binding reads the registration once, under the host's capability,
#: and serves it as `tools()` (`self._tools`, `binding.tools()`, the capability passed through): moved dotted/dataflow
#: 8,944 -> 8,949, the rest unchanged; total 9,495 -> 9,500.
#: 2026-11-09, specs/0053's Pydantic AI adapter (veracium/adapters/pydantic_ai.py, the LangChain module's shape, and the
#: host's `max_retries` set on each tool): moved dotted/dataflow 8,949 -> 8,956, the rest unchanged; total 9,500 -> 9,507.
#: 2026-11-10, shipped-changes round 2 (SR1-01, SR1-03): the contested line's distinct values read `m.object`, and recall's
#: empty-view line reads `self.store.episodes` and `self.store.edges` (the no-principal, no-record condition): moved
#: dotted/dataflow 8,956 -> 8,961, the rest unchanged; total 9,507 -> 9,512.
#: 2026-11-11, shipped-changes round 3 (SR2-01, found in its fix): needs_recompile's cached-empty-body clause compares
#: the row with the writer's own construction (`_budgets.append_compile_marker`, `_budgets.sanitize_llm_body`): moved
#: dotted/dataflow 8,961 -> 8,963, the rest unchanged; total 9,512 -> 9,514.
#: 2026-11-12, research's stage 2 on the round-3 fix (N2): the provider-free notice chosen by the cached row
#: (`store.get_wiki` and the two notices in `_provider_free_notice`; the new notice in `_WIKI_NOTICES`; ensure_wiki's
#: own notice read gone): moved dotted/dataflow 8,963 -> 8,966, the rest unchanged; total 9,514 -> 9,517.
#: 2026-11-13, C3-01 and 0031 v22.1 (0003 v18.7–v18.9): the empty body's basis and bind read, revocation's and the
#: restoration's bumps in their transactions, and serverInfo.version (the new getattr inventoried above): moved
#: dotted/dataflow 8,966 -> 8,975 and getattr/dataflow 37 -> 38, the rest unchanged; total 9,517 -> 9,527.
#: 2026-11-15, specs/0031 v23 §4f's slices 1–5 (the trust tools: the call path and scope gate on the four verbs, the
#: render receipt at the admission points, the two-step erase and its token module, the seven MCP tools and the
#: adapters' bindings): moved dotted/dataflow 8,975 -> 9,200 and dotted/module-plain 435 -> 451 (the token module's
#: base64/hashlib/hmac/json/secrets calls), the rest unchanged; total 9,527 -> 9,768. No new getattr: the receipt
#: projection reads the receipt's model dump and the unit's subject by an isinstance test.
#: 2026-11-15, 0042's census over the trust tools (research's stage-1 classification): the eleven new sites' `consult`
#: and `fire` calls, and two refactors (recall's receipt refusal moved, main's two start refusals folded): moved
#: dotted/dataflow 9,200 -> 9,228 and dotted/module-plain 451 -> 450, the rest unchanged; total 9,768 -> 9,795.
#: 2026-11-15, the token parser catches ValueError alone (binascii.Error and UnicodeDecodeError are both ValueErrors; 0048's
#: import gate refused the held `base64.binascii`): moved dotted/dataflow 9,228 -> 9,227 and dotted/module-plain
#: 450 -> 449; total 9,795 -> 9,793.
#: 2026-11-15, 0049 v2.2 (edges_since means learned): the read window, the two new census sites' `consult`/`fire`
#: calls, the first-record projection's reads and introspect's last_observed: moved dotted/dataflow 9,227 -> 9,247, the
#: rest unchanged; total 9,793 -> 9,813.
#: 2026-11-16, 0031 round 3 (TT-R3-01..03): the shown-values composer, the rendered subject, the commit-phase cell
#: and its connection subclass, the internal-failure class: moved dotted/dataflow 9,247 -> 9,287, dotted/module-plain
#: 449 -> 452 (`_contextvars.ContextVar` x2, `contextlib.contextmanager`), dotted/module-protected 56 -> 57
#: (`sqlite3.Connection` as the factory subclass's base, §4b-ii's v23.3 carve-out) and getattr/dataflow 38 -> 39
#: (`_trust_call`'s probe of the memory's store, tabled); total 9,813 -> 9,858.
#: 2026-11-17, 0031 round 4 N1: the store re-reads the phase mark after opening (`self._conn.execute` and
#: `self._conn.commit`, two calls of two reads each): moved dotted/dataflow 9,287 -> 9,291, the rest unchanged;
#: total 9,858 -> 9,862.
#: 2026-11-18, the `veracium mcp` subcommand (cli.py): `sub.add_parser("mcp", ...)` moved dotted/dataflow 9,291 ->
#: 9,292, and `sys.argv` (read once to dispatch before argparse) moved dotted/module-machinery 23 -> 24; total
#: 9,862 -> 9,864.
#: 2026-11-19, 0012 v18.2 (research's N3): `_framed_line` and its two callers and first-item branch (the subject line's
#: relation, subject, object, id and dates, the clamp registry) moved dotted/dataflow 9,292 -> 9,312, the rest
#: unchanged; total 9,864 -> 9,884.
#: 2026-11-22, 0041 v16.5 (`0041/confirm-quoting`): the receipt's confirm/dispute reference arm, the remapped-store
#: domain (`_remapped_quoting_domain`) and the import's rewrite R (`portability._rewrite_quoting_refs`) moved
#: dotted/dataflow 9,312 -> 9,331 and dotted/module-plain 452 -> 453 (`json.loads` in the domain's episode scan), the
#: rest unchanged; total 9,884 -> 9,904.
#: 2026-11-22, the specs/0055 build (credential-shaped text is never stored): the recogniser and its helpers
#: (`veracium.credentials`), the finder (`veracium.credential_finder`), the ingress, model-output, derived-write, store-guard,
#: read-backstop, import and outward-error screens, and the CLI verb moved dotted/dataflow 9,331 -> 9,880,
#: dotted/module-plain 453 -> 480 (re/unicodedata/bisect/json/hashlib/functools/dataclasses calls), dotted/module-machinery 24 ->
#: 25 (`sys.stderr` in the CLI's outward-error boundary) and getattr/dataflow 39 -> 40 (the outward formatter's `.reason`, allowance row above); total
#: 9,904 -> 10,482.
#: 2026-11-23, the same build's CLI boundary split by kind (a refusal is one line; a defect re-raises as itself, its
#: message withheld: `exc.args`, `type(exc).__name__`, `_cred.CredentialRefused`, `_cred.ArgumentRefused`) moved
#: dotted/dataflow 9,880 -> 9,884, the rest unchanged; total 10,482 -> 10,486.
#: 2026-11-23, specs/0055 v0.5.5's I19-F6 fix (a store refusal masks the stored value it quotes: seven
#: `_cred.mask_text(...)` reads in store/sqlite.py's reason and kind refusals) moved dotted/dataflow 9,884 -> 9,891,
#: the rest unchanged; total 10,486 -> 10,493.
#: 2026-11-24, specs/0011 v23.1 (amendment 0011/correct-refuses-unclassified): correct()'s check of `edge.relation`,
#: the raise through `graph.CorrectionOfUnclassified`, its `self.prior_edge_id`/`self.reason`, and _trust_call's
#: serving arm (`graph.CorrectionOfUnclassified`, `exc.reason`), and correct()'s call of the check's helper
#: (`self._refuse_unclassified_prior`) moved dotted/dataflow 9,891 -> 9,901, the rest unchanged; total 10,493 -> 10,503.
#: 2026-11-24, specs/0055 v0.5.7's disclosed removal of two §4e masks no product path reaches: credentials.masked_episode
#: (`episode.summary`, `episode.model_copy`) and gate.partition_parts' two `_cred.mask_text` reads moved dotted/dataflow
#: 9,901 -> 9,897, the rest unchanged; total 10,503 -> 10,499.
#: 2026-11-24, specs/0055 round 4's RETURN (R4-01..R4-06, A1; research's S1-S3): the finder's fail-closed read of every
#: per-user column (store/sqlite.py; one `json.loads` fewer, module-plain -1), the type gate at ingress, the
#: render-receipt and served-receipt locators, the masked cache read, the screened log tail, the CLI's
#: `withheld_defect` and the declared-field-name walk over the product's named root models (credentials.py:
#: `typing.get_args` +1 module-plain; the twenty `_schema.<Model>` reads are dataflow) moved dotted/dataflow
#: 9,897 -> 9,976, dotted/module-plain unchanged at 480 (+1 -1); total 10,499 -> 10,578.
#: 2026-11-25, specs/0055 round 5 (the carrier-to-boundary table's findings and D3's type gate): D3's type refusal in
#: _d3_legacy_source_or_refuse, the masked episode date at recall's and the compile's episode lines, mask_deep's key
#: masking, why.find's whole-hit mask and the journal's after-redaction class (store/sqlite.py) moved dotted/dataflow
#: 9,976 -> 9,986, the rest unchanged; total 10,578 -> 10,588.
#: 2026-11-26, specs/0055 round 5's RETURN (R5-01..R5-06): the exact-str conversion at _cred_ingress, D3 and four
#: unscreened sites, mapping keys read by the import screen and the store guard with declared-name labels, the served
#: result projection (`_projected` on every `*_impl`; mcp_server: `functools.wraps` +1 module-plain), the log window's
#: context (credentials.mask_from, chain_safe_offset, pem_open_before; diagnostics' read-back), the replacement's
#: settled notes and cause, introspect's masked report and dispute's masked relation moved dotted/dataflow
#: 9,986 -> 10,034 and dotted/module-plain 480 -> 482, the rest unchanged; total 10,588 -> 10,638.
#: 2026-11-27, specs/0055 round 5's RETURN, research's stage 2 (S2-1): pem_open_before judges only at a line start
#: (its refusal reads back one byte) and carries the previous view's partial first line across a chunk edge
#: (`raw.find`), and diagnostics judges at the head line's end, moved dotted/dataflow 10,034 -> 10,035, the rest
#: unchanged; total 10,638 -> 10,639.
#: 2026-11-28, specs/0055 round 6's RETURN (R6-01): the display-carrier rule (the rendering-based _formats_as, the
#: recursive group rebuild, the final _display_safe check, the declared titles, error types, reasons and argument
#: names), the CLI's wider defect catch and served_result's masked-key label moved dotted/dataflow 10,035 -> 10,060,
#: dotted/module-plain 482 -> 487 and getattr/dataflow 40 -> 41 (a group's `__notes__`), the rest unchanged; total
#: 10,639 -> 10,670.
#: 2026-11-28, specs/0055 round 6's RETURN, research's stage-1 BLOCKING item at the served routes: mcp_server._served's
#: and adapters/_surface.Binding.call's `_cred.withheld_defect` for a group that is not an Exception moved
#: dotted/dataflow 10,060 -> 10,062, the rest unchanged; total 10,670 -> 10,672.
#: 2026-11-29, specs/0055 round 7's RETURN (R7-01, R7-02): the entry boundaries (`entry_exit`, `ProductExit`, the closed
#: parser), the closed renderers (`closed_failure_text`, `outward_message`, `without_values`), the withholding log
#: handler and display hooks (`install_outward_hooks`: `sys.unraisablehook`, `threading.excepthook`,
#: `warnings.showwarning`, `logging.lastResort`), the MCP SDK's unknown-tool and request-error closures, and why's
#: closed misses moved dotted/dataflow 10,062 -> 10,174, dotted/module-plain 487 -> 506 and dotted/module-machinery
#: 25 -> 36, the rest unchanged; total 10,672 -> 10,814.
#: 2026-12-05, specs/0002's retrospective (the consolidation-provenance fix): `_derive_output_metadata` builds the
#: output from `_OUTPUT_PROVENANCE_RULES`, one rule per Provenance field, instead of copying `inputs[0]` and overriding;
#: moved dotted/dataflow 10,174 -> 10,179, the rest unchanged; total 10,814 -> 10,819.
#: 2026-12-05, the same fix corrected (0037 V-NO-EPISODE: record_kind, basis, producer and call_path are ABSENT on the
#: output, classified by _OUTPUT_PROVENANCE_ABSENT and refused at construction otherwise; _out_basis removed): moved
#: dotted/dataflow 10,179 -> 10,185, the rest unchanged; total 10,819 -> 10,825.
#: 2026-12-07, queue item 12 (cli._closed_refusal_line and _SQLITE_REFUSALS: the CLI's closed store-refusal line) moved
#: dotted/dataflow 10,185 -> 10,194, dotted/module-machinery 36 -> 37, dotted/module-plain 506 -> 507,
#: dotted/module-protected 57 -> 58 and getattr/dataflow 41 -> 43 (the two sites inventoried above); total
#: 10,825 -> 10,839. Measured by the census at the tree, every class from cli.py.
#: 2026-12-07, item 12's rest (the vocabulary moved to refusal_lines.py, used by cli._main, mcp_server._served and the
#: MCP start path; the store's lock refusal read through its explicit sqlite3 cause chain) moved dotted/dataflow
#: 10,194 -> 10,198, dotted/module-protected 58 -> 60 and getattr/dataflow 43 -> 44; total 10,839 -> 10,846.
#: 2026-12-07, queue item 13 (graph._subsuming_values: value_groups without the all-pairs scan) moved dotted/dataflow
#: 10,198 -> 10,205 (its dict and list method calls); total 10,846 -> 10,853. Measured by the census at the tree.
#: 2026-12-07, R390 (`veracium remember --direct`: the parser's exclusive group, `args.direct`, `EvidenceContext.direct()`)
#: moved dotted/dataflow 10,205 -> 10,209; total 10,853 -> 10,857. Measured by the census at the tree.
#: 2026-12-10, 0055's F2 (the doctor's locators and masked findings, the models' StoredModel base, the finder's id columns)
#: moved dotted/dataflow 10,209 -> 10,267 and dotted/module-plain 507 -> 506 (the doctor's own cf.scan); total 10,857 ->
#: 10,914. Measured by the census at the tree.
SRC_ATTRIBUTE_PARTITION = {
    "dotted/dataflow": 10267,
    "dotted/module-machinery": 37,
    "dotted/module-plain": 506,
    "dotted/module-protected": 60,
    "getattr/dataflow": 44,
}
SRC_ATTRIBUTE_TOTAL = 10914
#: 2026-11-15, 0049 v2.2: +1 data dunder — `type(self.store).__name__` in edges_since's no-journal refusal message
SRC_DATA_DUNDERS_IN_DATAFLOW = 206   # 2026-12-10, 0055's F2: +2 — in doctor.py, `type(ex).__name__` in _open_snapshot (a file SQLite cannot read, named by type) and `type(rid).__name__` in Report.name (an id that is not text). 2026-12-07, item 12's rest: +1 — `src.__cause__` in refusal_lines.closed_refusal_line (the store's lock refusal's cause chain). Item 12 (a): +1 — `type(exc).__name__` in cli._closed_refusal_line (the SQLite refusal's class name). Before: 2026-11-29, specs/0055 round 7's RETURN: +12 (measured as the tree's sites minus HEAD's, from the diff of src/: +15 -3) — `type(exc).__name__` x6 (class names in the closed renderers, the withheld hooks and the content-free fallback), `__traceback__` +1 net (a withheld SystemExit and the fallback keep the original frames; the old RuntimeError line went), a warning category's `__name__` and `__module__`, an MCP request type's `__name__` (the closed request-error text), `str.__str__` (a ClosedText log argument as its exact str), and `super().__init__` +1 net (ProductExit, the two migration errors' messages built by one method). Each a CLASS name, frames or a constructor, never content; was 190 since 2026-11-28, specs/0055 round 6's RETURN: +4 (measured as the tree's sites minus HEAD's in credentials.py: +5 -1) — the final check's `__cause__` and `__suppress_context__` reads on a withheld group, `__name__` in `_declared_titles`, and two more `__traceback__` reads (the rebuilt group's and the content-free defect's `with_traceback`); -1 `__notes__` (the old check's dotted read, now the final check's getattr); was 186 since 2026-11-26, specs/0055 round 5's RETURN: +3 (measured as the tree's sites minus HEAD's, per file; all in credentials.py) — `str.__str__` in `exact` (a str subclass's DATA as an exact str, R5-06), `exc.__notes__` READ in `_formats_as` (a replacement with notes is refused, R5-05) and `exc.__cause__` CLEARED in `_settled` (R5-05). A conversion, a read that refuses and a clearing, never content. Before: 2026-11-25, specs/0055 round 5: +1 — `type(value).__name__` in D3's type refusal (_d3_legacy_source_or_refuse: a CLASS name, never content). Before: 2026-11-24, specs/0055 round 4: +4 (measured as the tree's sites minus HEAD's, per file) — credentials.withheld_defect: `type(exc).__name__` (the withheld message names the class), `exc.__traceback__` x2 (a replacement carries the original frames) and `exc.__notes__` (DELETED: notes may quote the input); `type(value).__name__` in _cred_ingress's not_a_string refusal; the CLI's own `type(exc).__name__` moved into withheld_defect (-1). Each a CLASS name, frames or a deletion, never content. Before: 2026-11-24, specs/0011 v23.1: +1 — `super().__init__` in graph.CorrectionOfUnclassified (a refusal's message from the prior's id and a closed reason, never content). Before: 2026-11-22, the specs/0055 build: +10 (measured as the tree's sites minus HEAD's, per file; the tenth on 2026-11-23, the CLI boundary's split) — class names in refusal and outward texts (`type(exc).__name__` in the outward formatter and in the CLI's withheld message for a defect, `type(ex).__name__` in doctor's audit-log read, `type(dry_run).__name__` and `type(withhold_credentials).__name__` in two type refusals, `base.__name__` naming the SDK's hidden-input argument model), `super().__init__` in CredentialRefused, ArgumentRefused and CredentialImportRefused (a message from field, class and counts, never content), and `_RANK.__getitem__` as the recogniser's class-rank key. Before: 2026-11-16, 0031 round 3: +2 — `type(exc).__name__` in _trust_call's internal-failure message (a CLASS name, never content) and `super().__init__` in the commit-phase connection subclass's pass-through constructor. Before: 2026-11-15, specs/0031 §4f: +1 — `super().__init__` in trust_tools.TrustRefused (a refusal's message from a closed reason and its fixed detail, never content). Before: 0018 T3: +2, `super().__new__` in RungReport and `type(exc).__name__` in the rung's refusal text (each a class or the object's own constructor, never content). T2: +1, `type(migrate_to).__name__`. T1: +1, `super().__init__` in `_VersionFault`. 2026-11-04, 0048 round 5 (R4-02): +1 — `type(value).__name__` in config._shown's refusal text for a value whose repr fails (a CLASS name, never content). Before: 2026-11-02, the specs/0048 implementation: +3 — `object.__setattr__` in MemoryConfig.__setattr__, `type(self).__name__` in Store.expiry_transition's refusal, `type(store).__name__` in expire()'s. Before: 2026-11-02, specs/0022 §4g's host API: +2 — `type(self.store).__name__` in Memory.source_revocations' and _source_revocation's NotImplementedError refusals. Before: 2026-10-31, research's n2 on eea0e76: +1 — `type(exc).__name__` in doctor._attested_builds' named listing escape. Before: 2026-10-26, 0007 I4 (A): -6 — the `type(...).__name__` in the retired legacy record validators (_structure_problems ×4, artifact_problems ×2). Before: 2026-10-26, 0007 I3(b): +1 — `type(r).__name__` in attestation_artifact_problems' malformed-revision message (a non-mapping record). Before: 2026-10-26, 0007 I3+I4 production, stage 2 on ce6117f: +2 — `type(exc).__name__` in the per-record validator escape (attestation_artifact_problems) and `type(status).__name__` in migration_runtime's refusal of an unmeasured status. Before: 2026-10-26, 0007 I3+I4 production: +2 — `type(exc).__name__` in runtime_status's fail-closed reason, `type(records).__name__` and `type(r).__name__` in the attestation validators (+3), and one `type(ex).__name__` gone with doctor's old runtime check (-1). Before: 2026-10-26, 0007 I1–I7's first commit: -2 — the two `type(...).__name__` in the deleted dead first copy of schema_version.artifact_problems (the live copy keeps its own two). Before: 2026-10-23, R-II round 2's RII-R2-01: +1 — `m.__name__` in schema._check_assertion_view_partition's refusal (the model it names). Before: 2026-10-20, 0044 T11b: +2 — `type(self).__name__` in the Store base's refusing `act_rows` and `act_state` defaults (store/base.py). Before: 2026-10-20, 0044 T11a: +3 — `type(self).__name__` in the Store base's refusing `arity_plan_state`, `migration_outcomes` and `migration_outcomes_by_uid` defaults (store/base.py), the T10a/T10b defaults' shape. Before: 2026-10-19, 0044 T10b: +1 — `type(self).__name__` in the Store base's refusing `challenge_snapshot` default (store/base.py), the T10a defaults' shape
#   2026-10-19, 0044 T10a: +5 — in store/base.py, `super().__init__` in ReplyRefused (a refusal's message, from a closed reason and ids) and `type(self).__name__` in the Store base's four refusing reply defaults (add_reply, replies_for, active_challenges, acted_edge_ids)  # 2026-10-16, 0044 T7-2: +2 — in store/base.py, `super().__init__` in UndoRefused (a refusal's message, from a closed reason and ids) and `type(self).__name__` in the Store base's refusing `undo_restoration` default  # 2026-10-16, 0044 T6-1: +4 — in store/data_migration.py, `super().__new__` in DataMigrationResult's validating constructor, `super().__init__` in _Refusal, `type(registry).__name__` (the refused registry's CLASS name) and `type(x).__name__` (a failing user's exception CLASS name, never its message)  # 2026-10-15, 0044 T5-2: +1 — `type(self).__name__` in the Store base's refusing `refusal_inventory_ids` default  # 2026-10-14, 0008 v7: +1 — `super().__init__` in store/base.py's RequestRedacted (an exception's message, from ids and a verb)  # 2026-09-14 v14.1: +1 — `object.__setattr__` on the frozen PolicyLane (a list of tags taken as a tuple); +2 — the two `type(x).__name__` reads in the v22 type guards (procedural_gate.norm_ws, ingest_event)  # 2026-09-14, 0027 v14: +4 — `type(self).__name__` in the Store base's three refusing defaults, `type(d).__name__` in receipt_from_row  # 2026-09-19, 0042 census tranche 1: +1 — `type(decision).__name__` in census._label_of (a trace label is a CLASS NAME, never content)
#   2026-09-19 provider refusal: +1 — `super().__init__` in `EmptyCompletion` (llm/anthropic.py); the census counts it as a data dunder in dataflow
#   2026-09-20 0042 round 7: +1 — `type(exc).__name__` in `census.Site._measurement_failed` (the failure KIND recorded as a type name, R6-1)
#   2026-10-14 0013 v33 §4f: +2 — `super().__init__` in `MigrationPostconditionError` and `type(x).__name__` in the
#   v2→v3 postcondition's parse-failure message (store/migration.py)


def _classify_attribute(base, attr, ctx):
    """The shared decision for one attribute access, either form. `ctx`
    is the per-source binding context the main walk builds."""
    root = base.id if isinstance(base, ast.Name) else None
    if attr in FRAME_ATTRS:
        return "refused"
    if root in PROTECTED_MODULES or root in ctx["protected_aliases"]:
        return "module-protected"
    if root in ctx["sys_names"] or root in ctx["importlib_names"] \
            or root in MACHINERY_MODULES:
        return "module-machinery"
    if root in ctx["module_valued"] or ast.unparse(base) in ctx["module_valued"]:
        return "module-plain"
    return "dataflow"


def _binding_context(tree):
    """The per-source binding context the classifier needs — the same
    facts the main walk collects (kept in one place so both forms and
    the readers see ONE context)."""
    sys_names, importlib_names = {"sys"}, {"importlib"}
    protected_aliases, module_valued = {}, set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                local = alias.asname or alias.name.split(".")[0]
                module_valued.add(local)
                if alias.name == "sys" and alias.asname:
                    sys_names.add(alias.asname)
                elif alias.name == "importlib" and alias.asname:
                    importlib_names.add(alias.asname)
        elif isinstance(node, ast.ImportFrom) and node.module \
                and node.module.split(".")[0] in PROTECTED_MODULES:
            for alias in node.names:
                protected_aliases[alias.asname or alias.name] = (
                    node.module, alias.name)
    changed = True
    while changed:
        changed = False
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Name) \
                    and node.value.id in module_valued:
                for tgt in node.targets:
                    txt = ast.unparse(tgt)
                    if txt not in module_valued:
                        module_valued.add(txt); changed = True
    return {"sys_names": sys_names, "importlib_names": importlib_names,
            "protected_aliases": protected_aliases,
            "module_valued": module_valued}


def attribute_census(source, rel):
    """THE SHARED SEMANTIC INVENTORY (the reviewer's round-15 feedback):
    every attribute access in `source`, BOTH forms, classified by the one
    rule — [(form, receiver, attr, class)] with form in {"dotted",
    "getattr"}; a non-literal getattr name is reported as class
    "refused" with attr "<non-literal>". Paired tests compare the class
    of the same (receiver, attr) through both forms; the src sweep
    counts by form x class."""
    tree = _parse(source)
    ctx = _binding_context(tree)
    out = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Attribute):
            out.append(("dotted", ast.unparse(n.value), n.attr,
                        _classify_attribute(n.value, n.attr, ctx)))
        elif (isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
              and n.func.id == "getattr" and len(n.args) >= 2):
            name = n.args[1]
            if isinstance(name, ast.Constant) and isinstance(name.value, str):
                out.append(("getattr", ast.unparse(n.args[0]), name.value,
                            _classify_attribute(n.args[0], name.value, ctx)))
            else:
                out.append(("getattr", ast.unparse(n.args[0]),
                            "<non-literal>", "refused"))
    return out

#: The machinery-modules class (round-11, the class exhausted rather than
#: the named form fixed): stdlib modules that can produce modules or the
#: raw capability by spellings of their own. Refused at the import, like
#: _sqlite3 — no per-attribute surface to lag.
MACHINERY_MODULES = frozenset({"pkgutil", "runpy", "zipimport", "ctypes",
                               "builtins", "inspect", "gc", "__main__",
                               "pickle", "marshal", "shelve", "pydoc",
                               "code", "codeop", "unittest", "doctest"})


#: 3.12's `type` statement, absent from older parsers — the census must
#: RECOGNIZE it where the interpreter has it (availability is a parser
#: fact, the round-13 joint lesson) and cannot see it below 3.12, where
#: such sources are a SyntaxError before the census runs.
_TYPE_ALIAS = getattr(ast, "TypeAlias", None)


def _type_param_positions(node):
    """3.12 type-parameter bounds (and 3.13 defaults) are LAZILY
    evaluated annotation-like expressions — string-bearing positions the
    round-10 rules must visit, claimed here before a reviewer plants
    `type T[X: "sqlite3.Connection(':memory:')"] = int`."""
    for tp in getattr(node, "type_params", None) or []:
        for attr in ("bound", "default_value"):
            sub = getattr(tp, attr, None)
            if sub is not None:
                yield sub


def _harmless_literal_key(key):
    """A LITERAL mapping key that is provably harmless (round-12): a str
    that is not a dunder (the builtins facility and every loader live
    under dunder names) and names no protected or machinery module."""
    return (isinstance(key, ast.Constant) and isinstance(key.value, str)
            and not key.value.startswith("__")
            and key.value.split(".")[0] not in PROTECTED_MODULES
            and key.value.split(".")[0] not in MACHINERY_MODULES)


#: THE CONNECTION-SUBCLASS BODY (0031 v23.4 §4b-ii, the factory carve-out with its body PINNED; round 4, TT-R4-01, the
#: owner's "Pin the exact body (Recommended)"). A subclass makes the acquisition capability reachable as `self`, object
#: dataflow this census does not otherwise follow (round 15), so the class's body is not judged by a grammar: this is
#: the ONE admitted body, and the class is admitted only when `ast.dump` of its body, the class docstring removed,
#: equals `ast.dump` of this source's, both parsed by the running interpreter. A comment or the class docstring may
#: change; nothing else may. Reason: v23.3's positive-shape grammar admitted a second initializer after its parameters
#: were rebound and the instance passed to a helper that re-initializes it (round 4), and eleven neighbours of those
#: (research's stage 1: a loop, a branch, a closure, an alias, an unpacking, a bound method, a cursor, the commit cell,
#: an exception); a pinned body leaves no grammar domain to enumerate. Any change to it is a change to the spec.
CONNECTION_SUBCLASS_BODY = """\
def __init__(self, *args, **kwargs):
    super().__init__(*args, **kwargs)
    self._changes_mark = self._changes()

def _changes(self):
    return self.execute("SELECT total_changes()").fetchone()[0]

def _ended(self, committed: bool) -> None:
    try:
        now = self._changes()
    except Exception:
        now = None
    wrote = now is None or self._changes_mark is None or now != self._changes_mark
    self._changes_mark = now
    if committed and wrote:
        bound = _TRUST_COMMITS.get()
        if bound is not None and bound[0] is self:
            bound[1].append(now)

def commit(self):
    was = self.in_transaction
    super().commit()
    if was:
        self._ended(True)

def rollback(self):
    was = self.in_transaction
    super().rollback()
    if was:
        self._ended(False)
"""

#: Every use of the connection in that body: each maximal expression rooted at the method's `self` or at `super()`
#: (`connection_subclass_uses` derives them; tests/test_0031_proposal_ddl.py holds this table equal to the derivation),
#: each with why it cannot carry the connection out. What reaches anything outside the instance is an integer or a
#: boolean: the change counter and `in_transaction`.
CONNECTION_SUBCLASS_USES = (
    ("__init__", "super().__init__(*args, **kwargs)",
     "the ONE initializer: the constructor's first statement, its own parameters unchanged (the pinned body never "
     "rebinds them); its value, None, is discarded"),
    ("__init__", "self._changes_mark", "a store target: the integer counter kept on the instance itself"),
    ("__init__", "self._changes()", "the class's own counter read: an integer"),
    ("_changes", "self.execute('SELECT total_changes()').fetchone()[0]",
     "the one literal statement; its cursor and row are consumed inside the expression, only the integer returned"),
    ("_ended", "self._changes()", "the class's own counter read: an integer"),
    ("_ended", "self._changes_mark", "read in a comparison: an integer or None"),
    ("_ended", "self._changes_mark", "read in a comparison: an integer or None"),
    ("_ended", "self._changes_mark", "a store target: the integer (or None) kept on the instance itself"),
    ("_ended", "self", "an identity comparison, `bound[0] is self`: a boolean; the instance is not stored, passed, "
                       "returned or captured, and the cell receives only the integer `now`"),
    ("commit", "self.in_transaction", "a boolean"),
    ("commit", "super().commit()", "the base method itself, no arguments; its value, None, is discarded"),
    ("commit", "self._ended(True)", "the class's own recorder; its value, None, is discarded"),
    ("rollback", "self.in_transaction", "a boolean"),
    ("rollback", "super().rollback()", "the base method itself, no arguments; its value, None, is discarded"),
    ("rollback", "self._ended(False)", "the class's own recorder; its value, None, is discarded"),
)
#: the one file the carve-out admits the class in
FACTORY_SUBCLASS_FILE = "store/sqlite.py"


def _is_super_call(n) -> bool:
    return isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "super"


def _class_body_without_docstring(cls) -> list:
    body = list(cls.body)
    if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
            and isinstance(body[0].value.value, str):
        body = body[1:]
    return body


def _canonical_body_dump() -> list:
    return [ast.dump(s) for s in _parse(CONNECTION_SUBCLASS_BODY).body]


def connection_subclass_uses(body_source: str = CONNECTION_SUBCLASS_BODY) -> list:
    """Every use of the connection in a class body given as source (its methods at column 0): for each method, each
    maximal expression rooted at its first parameter or at a bare `super()` (climbing an attribute's value, a call's
    function and a subscript's value), as (method, unparsed expression), in source order."""
    tree = _parse(body_source)
    parent = {c: n for n in ast.walk(tree) for c in ast.iter_child_nodes(n)}
    out = []
    for fn in tree.body:
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        params = fn.args.posonlyargs + fn.args.args
        me = params[0].arg if params else None
        roots = [n for n in ast.walk(fn)
                 if (isinstance(n, ast.Name) and n.id == me) or (_is_super_call(n) and not n.args and not n.keywords)]
        for n in sorted(roots, key=lambda x: (x.lineno, x.col_offset)):
            top = n
            while True:
                up = parent.get(top)
                if (isinstance(up, ast.Attribute) and up.value is top) or (isinstance(up, ast.Call) and up.func is top) \
                        or (isinstance(up, ast.Subscript) and up.value is top):
                    top = up
                    continue
                break
            out.append((fn.name, ast.unparse(top)))
    return out


def canonical_free_names(body_source: str = CONNECTION_SUBCLASS_BODY):
    """The names the canonical body READS without binding them in its methods: (builtins, module globals). The pin
    compares syntax, so what these names mean is fixed by the FILE (rule 4), not by the body (stage 2 on 5e58373d:
    a module-level `def super()` made the identical body initialize nothing)."""
    import builtins as _builtins
    tree = _parse(body_source)
    free = set()
    for fn in tree.body:
        bound = {a.arg for a in fn.args.posonlyargs + fn.args.args + fn.args.kwonlyargs}
        bound |= {a.arg for a in (fn.args.vararg, fn.args.kwarg) if a is not None}
        bound |= {n.id for n in ast.walk(fn) if isinstance(n, ast.Name) and not isinstance(n.ctx, ast.Load)}
        free |= {n.id for n in ast.walk(fn) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)
                 and n.id not in bound}
    return frozenset(x for x in free if hasattr(_builtins, x)), frozenset(x for x in free if not hasattr(_builtins, x))


def _bindings_of(tree, names) -> list:
    """Every place in `tree` that binds, deletes, declares or names (as an attribute target or a string) one of
    `names`: (name, form, line)."""
    out = []
    for n in ast.walk(tree):
        line = getattr(n, "lineno", 0)
        if isinstance(n, ast.Name) and n.id in names and not isinstance(n.ctx, ast.Load):
            out.append((n.id, f"a {type(n.ctx).__name__.lower()} of the name", line))
        elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and n.name in names:
            out.append((n.name, "a def or class", line))
        elif isinstance(n, ast.alias) and (n.asname or n.name.split(".")[0]) in names:
            out.append((n.asname or n.name, "an import", line))
        elif isinstance(n, ast.arg) and n.arg in names:
            out.append((n.arg, "a parameter", line))
        elif isinstance(n, ast.ExceptHandler) and n.name in names:
            out.append((n.name, "an except target", line))
        elif isinstance(n, (ast.Global, ast.Nonlocal)):
            out.extend((x, "a global or nonlocal declaration", line) for x in n.names if x in names)
        elif isinstance(n, ast.Attribute) and n.attr in names and not isinstance(n.ctx, ast.Load):
            out.append((n.attr, "an attribute target", line))
        elif isinstance(n, ast.Constant) and isinstance(n.value, str) and n.value in names:
            out.append((n.value, "a string", line))
        else:
            for f in ("name", "rest"):                     # match patterns (MatchAs, MatchStar, MatchMapping)
                v = getattr(n, f, None) if type(n).__name__.startswith("Match") else None
                if isinstance(v, str) and v in names:
                    out.append((v, "a match target", line))
            for tp in getattr(n, "type_params", None) or []:
                if getattr(tp, "name", None) in names:
                    out.append((tp.name, "a type parameter", line))
    return out


def _free_name_problem(tree):
    """Rule 4 (0031 §4b-ii, v23.6): in the carve-out's file, a builtin the canonical body reads is never bound or named,
    and each module global it reads is bound or named exactly once, by one module-level assignment statement of a value
    with the name itself among its targets (a chained or an annotated assignment included; an annotation alone binds
    nothing, and neither an unpacking target nor an assignment inside a branch is one). To bind or name is any form
    `_bindings_of` reads: assigning, augmenting or deleting, importing, a def or a class, a parameter, an except target,
    a `global` or `nonlocal` declaration, an attribute target, a match capture, a type parameter, or a string literal
    whose value is the name. The value given is not judged (`None`, or the ContextVar class, is admitted; research's
    stage-1 limit), and every writing commit exercises it. None when the file holds; else
    the first reason. A binding by a COMPUTED name (`globals()`, `locals()` or `vars()` keyed by a non-literal,
    `setattr` on the module, `exec`/`eval`) is refused by this census's round-11 and round-12 rungs before this rule
    runs, so this rule needs no list of its own (a check of its own was unkillable: stage-2 mutants, 2026-11-17)."""
    builtin_names, global_names = canonical_free_names()
    hits = _bindings_of(tree, builtin_names)
    if hits:
        name, form, line = hits[0]
        return f"the file rebinds or names `{name}`, a builtin the pinned body reads ({form}, line {line})"
    for g in sorted(global_names):
        hits = _bindings_of(tree, {g})
        # an annotation without a value binds nothing (`_TRUST_COMMITS: object` leaves the name out of the module's
        # namespace, and the recorder raises NameError after a real commit): only an assignment OF A VALUE counts
        # (round 5, TT-R5-N1)
        top = [s for s in tree.body if (isinstance(s, ast.Assign) and any(isinstance(t, ast.Name) and t.id == g
                                                                          for t in s.targets))
               or (isinstance(s, ast.AnnAssign) and s.value is not None and isinstance(s.target, ast.Name)
                   and s.target.id == g)]
        if len(hits) != 1 or len(top) != 1:
            return (f"`{g}`, a global the pinned body reads, is named as a binding {len(hits)} time(s) and assigned a "
                    f"value at module level {len(top)} time(s), not once each")
    return None


def _factory_subclass(tree, parent, node, rel=None):
    """`sqlite3.Connection` at `node` as a class BASE: (name, None) when the class is admitted, else (name or None,
    reason). The carve-out (0031 v23.4, §4b-ii):
      1. ONE module-level ClassDef in `FACTORY_SUBCLASS_FILE`, no decorators, no keywords, Connection its ONLY base;
      2. its name occurs exactly twice in the file: the ClassDef, and ONE load that is the value of the `factory`
         keyword of a direct `sqlite3.connect(...)` call (any other position, attribute, alias or string refuses);
      3. its BODY, the class docstring removed, is `CONNECTION_SUBCLASS_BODY` by `ast.dump` equality, statement for
         statement, both parsed by the running interpreter;
      4. what that body's free names mean is fixed by the file: the builtins it reads (`super`, `Exception`, `bool`)
         are never bound or named anywhere in it, each global it reads (`_TRUST_COMMITS`) is bound or named exactly
         once, by one module-level assignment statement of a value with the name among its targets (v23.6;
         `_free_name_problem` states the forms; an annotation alone binds nothing, TT-R5-N1; the value itself is not
         judged; a binding by a computed name is refused by the
         round-11 and round-12 rungs)."""
    cls = parent.get(node)
    if not (isinstance(cls, ast.ClassDef) and node in cls.bases):
        return None, None
    name = cls.name
    if rel is not None and rel not in (FACTORY_SUBCLASS_FILE, "veracium/" + FACTORY_SUBCLASS_FILE):   # under src/veracium
        # or under src/ (0048's N4f census reads it from src/)
        return name, f"a factory subclass outside {FACTORY_SUBCLASS_FILE}"
    if not isinstance(parent.get(cls), ast.Module):
        return name, "not at module level"
    if cls.decorator_list or cls.keywords or len(cls.bases) != 1:
        return name, "a decorator, a keyword or a second base"
    uses = []
    for n in ast.walk(tree):
        if (isinstance(n, ast.Name) and n.id == name) or (isinstance(n, ast.Attribute) and n.attr == name) \
                or (isinstance(n, ast.alias) and name in (n.name, n.asname)) \
                or (isinstance(n, ast.Constant) and n.value == name) \
                or (isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and n is not cls
                    and n.name == name):
            uses.append(n)
    ok_use = False
    if len(uses) == 1 and isinstance(uses[0], ast.Name) and isinstance(uses[0].ctx, ast.Load):
        kw = parent.get(uses[0])
        call = parent.get(kw)
        ok_use = (isinstance(kw, ast.keyword) and kw.arg == "factory" and isinstance(call, ast.Call)
                  and kw in call.keywords and isinstance(call.func, ast.Attribute)
                  and call.func.attr == "connect" and isinstance(call.func.value, ast.Name)
                  and call.func.value.id == "sqlite3")
    if not ok_use:
        return name, "its name is used other than once, as factory= of a direct sqlite3.connect call"
    if [ast.dump(s) for s in _class_body_without_docstring(cls)] != _canonical_body_dump():
        return name, ("its body differs from CONNECTION_SUBCLASS_BODY (the pinned body: only a comment or the class "
                      "docstring may change)")
    why = _free_name_problem(tree)
    if why is not None:
        return name, why
    return name, None


def factory_subclass_names(source, rel=None) -> set:
    """The admitted factory subclasses in one source (for the tree-wide rule)."""
    tree = _parse(source)
    parent = {c: n for n in ast.walk(tree) for c in ast.iter_child_nodes(n)}
    out = set()
    for n in ast.walk(tree):
        if (isinstance(n, ast.Attribute) and n.attr == "Connection" and isinstance(n.value, ast.Name)
                and n.value.id == "sqlite3"):
            name, why = _factory_subclass(tree, parent, n, rel)
            if name is not None and why is None:
                out.add(name)
    return out


_LOCK_FACTORIES = frozenset({"Lock", "RLock"})


def _threading_names(tree):
    """(module aliases of `threading`, local names bound by `from threading import Lock/RLock`) in one source."""
    mods, locals_ = set(), set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            mods.update(a.asname or a.name for a in n.names if a.name == "threading")
        elif isinstance(n, ast.ImportFrom) and n.module == "threading" and not n.level:
            locals_.update(a.asname or a.name for a in n.names if a.name in _LOCK_FACTORIES)
    return mods, locals_


def _is_lock_call(value, mods, locals_) -> bool:
    if not isinstance(value, ast.Call):
        return False
    f = value.func
    return ((isinstance(f, ast.Attribute) and f.attr in _LOCK_FACTORIES and isinstance(f.value, ast.Name)
             and f.value.id in mods) or (isinstance(f, ast.Name) and f.id in locals_))


def _binding_key(target):
    """The key a with-item's name or attribute is classified by, and every binding is recorded under: the bare
    IDENTIFIER, whatever the receiver and whatever the scope. `self._lock`, `store._lock`, `Holder._lock`, a bare
    `_lock` and a module global `_lock` (reachable as `mod._lock`) share the key `_lock`, so a binding of that
    identifier ANYWHERE in src/, by any form, counts for every item that names it (TT-R6-01 B: a class-body or module
    binding was recorded as a name while the item `Holder._lock` was judged as an attribute, and an honest
    `self._lock = threading.Lock()` certified it). Receiver- and scope-blind on purpose: an over-approximation that can
    only refuse more, never admit more. The identifier is its RUNTIME spelling: every tree this census reads comes from
    `_parse`, which has rewritten a class-private `__lock` to `_Holder__lock` (round 9, TT-R8-01)."""
    if isinstance(target, ast.Name):
        return target.id
    if isinstance(target, ast.Attribute):
        return target.attr
    return None


#: the string-field binders (the bound identifier is a str field, never an `ast.Name(Store)`), by node type and field.
#: TT-R6-01 A: a structural-pattern capture rebinds a lock name invisibly to a Name(Store) walk. Python 3.12's type
#: parameters are in the table only where the running ast has them.
STRING_FIELD_BINDERS = tuple(
    (getattr(ast, node), field) for node, field in (
        ("FunctionDef", "name"), ("AsyncFunctionDef", "name"), ("ClassDef", "name"),
        ("ExceptHandler", "name"), ("MatchAs", "name"), ("MatchStar", "name"), ("MatchMapping", "rest"),
        ("TypeVar", "name"), ("ParamSpec", "name"), ("TypeVarTuple", "name"), ("arg", "arg"))
    if hasattr(ast, node))


#: TT-R6-01's decision table: every field of the Python grammar that carries an identifier as a string, and every node
#: that carries an expression context, with the with rung's decision for it. A test derives the same domain from the
#: running ast (`_field_types`, CPython 3.13+) and compares it with these keys both ways, and every decision has an
#: executable witness in tests/test_0031_proposal_ddl.py (`_BINDING_WITNESSES`).
_NON_LOCK = "binding, never a lock"
BINDING_FORMS = {
    "Name.id": "binding in a Store or Del context (a lock only as a direct Assign or valued AnnAssign target whose "
               "value is a Lock()/RLock() call); a Load is a use",
    "Attribute.attr": "binding in a Store or Del context, on any receiver, keyed by the identifier alone (as Name.id)",
    "FunctionDef.name": _NON_LOCK, "AsyncFunctionDef.name": _NON_LOCK, "ClassDef.name": _NON_LOCK,
    "ExceptHandler.name": _NON_LOCK, "arg.arg": _NON_LOCK,
    "MatchAs.name": _NON_LOCK, "MatchStar.name": _NON_LOCK, "MatchMapping.rest": _NON_LOCK,
    "TypeVar.name": _NON_LOCK, "ParamSpec.name": _NON_LOCK, "TypeVarTuple.name": _NON_LOCK,
    "alias.name": "binding, never a lock (its first dotted part when there is no asname); `*` refuses every name and "
                  "attribute item while it is in the tree",
    "alias.asname": _NON_LOCK,
    "Global.names": "not a binding: a declaration (the binding it redirects is counted; the key is scope-blind)",
    "Nonlocal.names": "not a binding: a declaration (as Global.names)",
    "MatchClass.kwd_attrs": "not a binding: an attribute matched against (the pattern beside it binds)",
    "keyword.arg": "binding, never a lock: a keyword name of ANY call, or of a class statement, binds by a literal "
                   "identifier (SimpleNamespace, a dataclass/NamedTuple constructor, dict methods on a namespace, "
                   "__init_subclass__); see NAMESPACE_FORMS",
    "ImportFrom.module": "not a binding: the module imported from (its aliases bind)",
    "Constant.kind": "not an identifier (the `u` prefix)", "TypeIgnore.tag": "not an identifier",
    **{f"{n}.type_comment": "not an identifier (a comment; ast.parse drops it by default)"
       for n in ("Assign", "For", "AsyncFor", "With", "AsyncWith", "FunctionDef", "AsyncFunctionDef", "arg")},
    "Subscript.ctx": "a store or delete binds every literal identifier anywhere in its key: on a namespace expression "
                     "(globals()/vars()/locals()/__dict__) with the literal as the whole key, a store is a lock only "
                     "for a Lock()/RLock() value; otherwise never a lock; a read binds nothing",
    "Starred.ctx": "a container: the targets inside it are judged", "List.ctx": "a container (as Starred.ctx)",
    "Tuple.ctx": "a container (as Starred.ctx); a target inside a tuple is never a lock binding",
    "Name.ctx": "the context Name.id is judged by", "Attribute.ctx": "the context Attribute.attr is judged by",
}


#: The namespace machinery, the forms that are calls or constructs rather than grammar fields. Its domain, by research's
#: principle (stage-1 read of the TT-R6-01 fold): every call or construct that binds a name or attribute by a LITERAL
#: identifier, the lock constructor's own names included. Each form decided, with witnesses as BINDING_FORMS.
NAMESPACE_FORMS = {
    "a literal identifier anywhere in a call's arguments": "a non-lock binding of it, however the callee is spelled "
                                                           "and however deep the literal sits (setattr, "
                                                           "builtins.setattr, an alias of it, delattr, "
                                                           "operator.setitem, vars().setdefault, getattr too; inside a "
                                                           "container or a nested call: update([('n', v)]), zip(...)): "
                                                           "an over-approximation",
    "setattr/__setattr__ by a literal name with a Lock()/RLock() value": "a lock binding (the one lock-capable call)",
    "a keyword name of any call": "a non-lock binding of it (as keyword.arg)",
    "a class statement's bases and keywords": "as a call's arguments (the statement calls its metaclass): a literal "
                                              "identifier anywhere in them, and every keyword name (passed to "
                                              "__init_subclass__), is a non-lock binding",
    "an identifier-shaped dict-literal key": "a non-lock binding of every literal identifier anywhere in the key "
                                             "(type('H', (), {...}), __dict__ |= {...}, an f-string key)",
    "a literal-key subscript of globals()/vars()/locals()/__dict__": "as Subscript.ctx: a store binds (a lock only "
                                                                     "for a Lock()/RLock() value), a delete binds "
                                                                     "non-lock, a read binds nothing",
    "a literal-key subscript store or delete on any other receiver": "a non-lock binding of every literal "
                                                                     "identifier anywhere in the key (a frame's "
                                                                     "f_globals, a namespace alias, any mapping, a "
                                                                     "method called on a literal: an "
                                                                     "over-approximation)",
    "an annotation alone in a class body": "a non-lock binding (a dataclass/NamedTuple field the generated __init__ "
                                           "binds), under any statement container in the body too (if, try, with, "
                                           "for, while, match: the nearest enclosing scope is the class, TT-R7-01); "
                                           "at module or function level it binds nothing",
    "a binding of __getattr__/__getattribute__": "refuses every attribute item: a class answers attributes it never "
                                                 "bound; every binding counts, an import included (TT-R7-02)",
    "a binding of threading/Lock/RLock or their import aliases, other than the import": "refuses every name and "
                                                                                        "attribute item: no Lock() "
                                                                                        "call can be trusted",
    "a star import": "refuses every name and attribute item (as alias.name `*`)",
    "a string literal of identifiers separated by commas or whitespace": "v23.7.2 rule (a): wherever a literal "
                                                                         "identifier is counted (a call's arguments, a "
                                                                         "class statement's bases and keyword values, "
                                                                         "a dict-literal key, a subscript key, a value "
                                                                         "assigned to `_fields_`), each "
                                                                         "token of s.replace(',', ' ').split() is a "
                                                                         "non-lock binding when every token is an "
                                                                         "identifier: the field names a generated "
                                                                         "class takes as data (namedtuple('H', "
                                                                         "'x review_lock'), Enum's functional API); "
                                                                         "in a call's arguments and a class "
                                                                         "statement's bases and keyword values, EVERY "
                                                                         "identifier token counts whatever the others "
                                                                         "are (namedtuple's rename=True renames the "
                                                                         "rest, and rename can arrive by a keyword, "
                                                                         "**, functools.partial, a wrapper or "
                                                                         "__init_subclass__); in a dict-literal key, a "
                                                                         "subscript key or a value assigned to "
                                                                         "`_fields_` only when every token is one (a "
                                                                         "key or a ctypes field binds the whole "
                                                                         "string; its tokens reach a field generator "
                                                                         "only inside a call's arguments, counted "
                                                                         "there, or through a variable, the COMPUTED "
                                                                         "limit); "
                                                                         "the exact lock-capable forms bind only a "
                                                                         "whole identifier. An over-approximation, "
                                                                         "stated: any call-argument string with an "
                                                                         "identifier token naming a with-item counts "
                                                                         "(print('waiting for _lock'), "
                                                                         "log('review_lock acquired.')), and one "
                                                                         "holding __getattr__ as a token trips the "
                                                                         "hook refusal",
    "an assignment to `_fields_`": "v23.7.2 rule (b): every literal identifier anywhere in the value is a non-lock "
                                   "binding (ctypes' Structure/Union initializer binds each field it names), on a "
                                   "Name, an Attribute or a literal-key subscript target, in a class body or after "
                                   "it, by an assignment, a valued annotation, an augmented assignment or a walrus",
    "a literal identifier string anywhere else (outside every call's arguments: a tuple or list assigned, "
    "__slots__)": "not a binding (`__slots__` and `__match_args__` bind nothing alone; `_fields_` is rule (b)); if it "
                  "reaches a binding call later through a variable, that is a COMPUTED name",
    "a COMPUTED name (stated limit)": "outside the rung: a name reaching a binding call or subscript through a "
                                      "variable or any non-literal expression (an f-string whose placeholder is "
                                      "not a literal, a concatenation or a computed key included; a placeholder-free "
                                      "f-string is a literal in every position and binds), a custom __setattr__ "
                                      "storing under the name it is given, exec/eval; a field name reaching `_fields_` "
                                      "or a field-name string through a variable or any non-literal expression (F = "
                                      "'x review_lock' then namedtuple('H', F); _fields_ = F; a helper's return, "
                                      "_fields_ = _mk(); a string method, 'X REVIEW_LOCK'.lower() or "
                                      "'x review-lock'.replace('-', '_'); a class attribute an __init_subclass__ "
                                      "reads, class C(B): fields = 'x review_lock'), `_fields_` bound by a for, with "
                                      "or match "
                                      "target, and a name a library DERIVES from data (argparse's '--review-lock' "
                                      "becomes review_lock)",
    "a helper call returning the connection (stated limit)": "outside the rung: the item is a call",
}

def _is_namespace_expr(e) -> bool:
    """`globals()`, `vars(...)`, `locals()` or `X.__dict__`: a namespace a literal string key can bind through."""
    return ((isinstance(e, ast.Call) and isinstance(e.func, ast.Name) and e.func.id in ("globals", "vars", "locals"))
            or (isinstance(e, ast.Attribute) and e.attr == "__dict__"))


#: TT-R7-01 (round 7): the nodes that open a scope. A valueless annotation is a field when the NEAREST of them above it
#: is a class, through any statement container between (if/elif/else, try/except/else/finally, try*, with, for/else,
#: while/else, match/case): the annotation's immediate parent is only the innermost container.
_SCOPE_NODES = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)


def _enclosing_scope(node, parent):
    """The nearest scope-opening node above `node` (`_SCOPE_NODES`), climbing through every statement container."""
    p = parent.get(node)
    while p is not None and not isinstance(p, _SCOPE_NODES):
        p = parent.get(p)
    return p


def _is_sqlite_connect(call, sq_mods, sq_connects) -> bool:
    f = call.func
    return ((isinstance(f, ast.Attribute) and f.attr == "connect" and isinstance(f.value, ast.Name)
             and f.value.id in sq_mods) or (isinstance(f, ast.Name) and f.id in sq_connects))


def with_item_problems(sources: dict) -> list:
    """The `with` surface across the tree (N2; see the module docstring): `[REFUSED: ...]` lines, empty when every
    `with`/`async with` item in every source is a call other than `sqlite3.connect(...)`, an IfExp whose branches
    each pass, or a name or attribute whose IDENTIFIER (`_binding_key`) every binding in the tree assigns a
    `threading.Lock()`/`RLock()` call. The binding domain is decided form by form (TT-R6-01 and research's stage-1
    read of its fold): `BINDING_FORMS` is every identifier, string and expression-context field of the grammar (a test
    derives that domain from the running ast and compares it both ways), and `NAMESPACE_FORMS` is every call or
    construct that binds a name or attribute by a LITERAL identifier, the lock constructor's own names included:
      - every `Name`/`Attribute` in a Store or Del context, on any receiver; only a direct assignment target (or a
        valued annotation) whose value is a Lock()/RLock() call is a lock binding;
      - every string-field binder (`STRING_FIELD_BINDERS`) and every import alias: non-lock;
      - an annotation without a value IN A CLASS BODY (a dataclass/NamedTuple field the generated __init__ binds),
        under any statement container in the body (its nearest enclosing scope is the class: TT-R7-01): non-lock;
        at module or function level it binds nothing (rule 4's TT-R5-N1 holding);
      - a literal identifier (a str literal or a placeholder-free f-string) ANYWHERE in a call's arguments
        (positional or keyword value, inside a container or a nested call included) or in a dict-literal key, and a
        keyword name: non-lock (setattr however spelled,
        SimpleNamespace(_lock=...), type('H', (), {'_lock': ...}), globals().update([('_lock', ...)]),
        operator.setitem), except `setattr(o, "n", Lock())`/`o.__setattr__("n", Lock())`, a lock;
      - v23.7.2 rule (a): in each of those positions, a string literal of identifiers separated by commas or whitespace
        (namedtuple's and Enum's field grammar, `namedtuple('H', 'x review_lock')`) binds each token, non-lock, when
        every token is an identifier, and in a call's arguments and a class statement's bases and keyword values every
        identifier token whatever the others are (namedtuple's rename=True, which can arrive from anywhere) -- an
        over-approximation, stated (a message naming a with-item in a call counts); in a dict-literal key, a
        subscript key and a value assigned to `_fields_` only when every token is one (a key or a ctypes field binds
        the whole string; its tokens reach a field generator only inside a call's arguments, where they count, or
        through a variable, the COMPUTED limit); v23.7.2 rule
        (b): every literal identifier anywhere in a value assigned to `_fields_` (ctypes' Structure/Union fields) is a
        non-lock binding, on a Name, an Attribute or a literal-key subscript target, by an assignment, a valued
        annotation, an augmented assignment or a walrus, in a class body or after it (a for, with or match target is
        the stated limit below);
      - a subscript store or delete binds every literal identifier anywhere in its key: on
        globals()/vars()/locals()/__dict__ with the literal as the whole key a store is a lock only for a Lock() value;
        on ANY other receiver (a frame's f_globals, a namespace alias, any mapping) never a lock; a read binds nothing;
      - tree-wide refusals: a star import (names its AST does not carry) refuses every name and attribute item; a
        binding of `__getattr__`/`__getattribute__` (a class answering attributes it never bound), an import
        included (TT-R7-02), refuses every attribute item; a binding of `threading`, `Lock`, `RLock` or their import aliases other than the import
        itself refuses every name and attribute item (no Lock() call can then be trusted);
      - NOT bindings: `global`/`nonlocal` (declarations; the binding they redirect is counted, the key being
        scope-blind), and a literal identifier string outside every call's arguments (a tuple or list assigned,
        `__slots__`), but in a value assigned to `_fields_` (rule (b)).
    The stated limits stay: a helper CALL that returns the connection (getattr included), and a binding whose name is
    COMPUTED (a name reaching a binding call or subscript through a variable or any non-literal expression, an f-string
    whose placeholder is not a literal, a concatenation or a computed key included; a custom `__setattr__` storing
    under the name it is given; exec/eval; a field name reaching `_fields_` or a field-name string through a variable
    or any non-literal expression (a helper's return, a string method, a class attribute an `__init_subclass__`
    reads); `_fields_` bound by a for, with or match
    target; a name a library derives from data, argparse's '--review-lock'
    becoming review_lock)."""
    trees = {rel: _parse(src) for rel, src in sources.items()}
    lock_ok: dict = {}
    non_import: dict = {}               # identifier -> its first binding site other than an import of the real thing
    bound_any: dict = {}                # identifier -> its first binding site, imports included (TT-R7-02: the hooks)
    star_imports = []
    ctor_ids = {"threading", *_LOCK_FACTORIES}
    for tree in trees.values():
        mods, locals_ = _threading_names(tree)
        ctor_ids |= mods | locals_

    def record(key, is_lock, site, genuine_import=False):
        if key is not None:
            lock_ok[key] = lock_ok.get(key, True) and is_lock
            bound_any.setdefault(key, site)
            if not genuine_import:
                non_import.setdefault(key, site)

    def literal_str(e):
        """The string a node spells LITERALLY: a str Constant, or a placeholder-free f-string (research's read of the
        cumulative fold, F2: the f-string is a literal in every position, not only inside a call's arguments)."""
        if isinstance(e, ast.Constant) and isinstance(e.value, str):
            return e.value
        if isinstance(e, ast.JoinedStr) and all(isinstance(v, ast.Constant) and isinstance(v.value, str)
                                                for v in e.values):
            return "".join(v.value for v in e.values)
        return None

    def literal_ident(e):
        """The identifier a literal spells WHOLE: the only name the exact lock-capable forms (setattr/__setattr__'s
        name, a namespace store's whole key) can bind; a string such as "x review_lock" there names an attribute no
        attribute item can spell, and the walk below counts its tokens as non-lock bindings instead."""
        s = literal_str(e)
        return s if s is not None and s.isidentifier() else None

    def literal_tokens(e, in_call=False):
        """v23.7.2 rule (a), research's stage-1 read of the round-7 verdict, item 4: the identifiers a literal spells as
        DATA for a generated class, by namedtuple's and Enum's own field grammar (`s.replace(',', ' ').split()`); a
        whole identifier is its own one token. In a call's arguments, a class statement's bases and keyword values
        included (the arguments of its metaclass call), EVERY identifier token counts whatever the others are:
        namedtuple(..., rename=True) renames the tokens that are not identifiers and binds the rest, and `rename` can
        reach it from anywhere (a keyword, a ** argument, functools.partial, a wrapper, __init_subclass__: research's
        reads of the round-8 fold, F1 and its class). In a dict-literal key or a subscript key, which binds the whole
        string, the tokens count only when every one is an identifier."""
        s = literal_str(e)
        if s is None:
            return []
        toks = s.replace(",", " ").split()
        if in_call:
            return [tok for tok in toks if tok.isidentifier()]
        return toks if toks and all(tok.isidentifier() for tok in toks) else []

    def walk_literals(e, skip=(), in_call=False):
        """Every identifier spelled literally anywhere in an expression (a container, a nested call, an f-string's
        literal parts and a method call's receiver included), a field-name string's tokens included (rule (a)), but
        inside `skip`."""
        for x in ast.walk(e):
            if id(x) not in skip:
                yield from literal_tokens(x, in_call)

    def names_fields(x):
        """A store target naming `_fields_`: a Name, an Attribute, or a subscript whose key is the literal `_fields_`
        (`vars()['_fields_']` in a class body writes the class namespace) — v23.7.2 rule (b)."""
        return (isinstance(getattr(x, "ctx", None), ast.Store)
                and ((isinstance(x, ast.Name) and x.id == "_fields_")
                     or (isinstance(x, ast.Attribute) and x.attr == "_fields_")
                     or (isinstance(x, ast.Subscript) and literal_ident(x.slice) == "_fields_")))
    for rel, tree in trees.items():
        mods, locals_ = _threading_names(tree)
        parent = {c: p for p in ast.walk(tree) for c in ast.iter_child_nodes(p)}
        by_statement = set()            # ids of the targets an Assign/AnnAssign records (below), never re-recorded
        for n in ast.walk(tree):
            if isinstance(n, ast.Assign):
                for tg in n.targets:
                    for x in ast.walk(tg):
                        if isinstance(x, (ast.Name, ast.Attribute)) and isinstance(x.ctx, ast.Store):
                            by_statement.add(id(x))
            elif isinstance(n, ast.AnnAssign):
                by_statement.add(id(n.target))
        for n in ast.walk(tree):
            site = f"{rel}:{getattr(n, 'lineno', '?')}"
            for node_type, field in STRING_FIELD_BINDERS:
                if isinstance(n, node_type) and getattr(n, field, None):
                    record(getattr(n, field), False, site)
            if isinstance(n, ast.Assign):
                for tg in n.targets:
                    for x in ast.walk(tg):
                        if isinstance(x, (ast.Name, ast.Attribute)) and isinstance(x.ctx, ast.Store):
                            record(_binding_key(x), tg is x and _is_lock_call(n.value, mods, locals_), site)
            elif isinstance(n, ast.AnnAssign):
                if n.value is not None:
                    record(_binding_key(n.target), _is_lock_call(n.value, mods, locals_), site)
                elif isinstance(_enclosing_scope(n, parent), ast.ClassDef):    # a field the generated __init__
                    # binds, under any statement container in the class body (TT-R7-01); at module or function
                    # level it binds nothing
                    record(_binding_key(n.target), False, site)
            elif isinstance(n, (ast.Name, ast.Attribute)) and isinstance(n.ctx, (ast.Store, ast.Del)):
                # every other store or delete (AugAssign, for/with/comprehension targets, walrus, type alias, del)
                # is a non-lock binding
                if id(n) not in by_statement:
                    record(_binding_key(n), False, site)
            elif isinstance(n, ast.Call):
                f, a = n.func, n.args
                exact = None                    # setattr(o, "n", v) / o.__setattr__("n", v): the one lock-capable form
                if isinstance(f, ast.Name) and f.id == "setattr" and len(a) == 3:
                    exact = (a[1], a[2])
                elif isinstance(f, ast.Attribute) and f.attr == "__setattr__":
                    exact = (a[1], a[2]) if len(a) == 3 else (a[0], a[1]) if len(a) == 2 else None
                exact_name = literal_ident(exact[0]) if exact else None
                if exact_name:
                    record(exact_name, _is_lock_call(exact[1], mods, locals_), site)
                # every literal identifier ANYWHERE in the call's arguments, positional or keyword value, inside a
                # container or a nested call included (research's read of the f_globals fold, F1:
                # globals().update([('_lock', conn)])), but the exact form's own name; and every keyword name
                skip = {id(x) for x in ast.walk(exact[0])} if exact_name else set()
                for arg in [*a, *(kw.value for kw in n.keywords)]:
                    for s in walk_literals(arg, skip, in_call=True):
                        record(s, False, site)
                for kw in n.keywords:
                    if kw.arg:
                        record(kw.arg, False, site)
            elif isinstance(n, ast.ClassDef):
                # a class statement calls its metaclass: a literal identifier anywhere in its bases or keyword values,
                # and every keyword name (passed to __init_subclass__), binds as a call's arguments do
                for part in [*n.bases, *(kw.value for kw in n.keywords)]:
                    for s in walk_literals(part, in_call=True):
                        record(s, False, site)
                for ck in n.keywords:
                    if ck.arg:
                        record(ck.arg, False, site)
            elif isinstance(n, ast.Dict):
                # every literal identifier anywhere in a dict-literal key (F2: the key's whole expression, as a call's
                # arguments)
                for k in n.keys:
                    if k is not None:
                        for s in walk_literals(k):
                            record(s, False, site)
            elif isinstance(n, (ast.Import, ast.ImportFrom)):
                for al in n.names:
                    if al.name == "*":
                        star_imports.append(site)
                        continue
                    ident = (al.asname or al.name).split(".")[0]
                    genuine = ((isinstance(n, ast.Import) and al.name == "threading")
                               or (isinstance(n, ast.ImportFrom) and n.module == "threading" and not n.level
                                   and al.name in _LOCK_FACTORIES)
                               or ident not in ctor_ids)
                    record(ident, False, site, genuine_import=genuine)
            if (isinstance(n, (ast.Assign, ast.AnnAssign, ast.AugAssign, ast.NamedExpr)) and n.value is not None
                    and any(names_fields(x) for tg in (n.targets if isinstance(n, ast.Assign) else [n.target])
                            for x in ast.walk(tg))):
                # v23.7.2 rule (b): ctypes' Structure/Union initializer binds every field `_fields_` names; every
                # literal identifier anywhere in a value assigned to `_fields_` (in a class body or after it, a valued
                # annotation, an augmented assignment or a walrus) is a non-lock binding
                for s in walk_literals(n.value):
                    record(s, False, site)
            if _is_namespace_expr(n):
                up = parent.get(n)
                if (isinstance(up, ast.Subscript) and up.value is n and literal_ident(up.slice)):
                    # globals()["n"] = v / vars(o)["n"] = v / o.__dict__["n"] = v (or del); a read binds nothing
                    if isinstance(up.ctx, ast.Store):
                        st = parent.get(up)
                        value = st.value if isinstance(st, ast.Assign) and up in st.targets else None
                        record(literal_ident(up.slice), value is not None and _is_lock_call(value, mods, locals_), site)
                    elif isinstance(up.ctx, ast.Del):
                        record(literal_ident(up.slice), False, site)
            if (isinstance(n, ast.Subscript) and isinstance(n.ctx, (ast.Store, ast.Del))
                    and not (_is_namespace_expr(n.value) and literal_ident(n.slice))):
                # a store or delete whose key holds a literal identifier anywhere (a frame's f_globals, a namespace
                # alias, any mapping, or a namespace with a key that is not itself the literal): a non-lock binding of
                # each (research's stage 2 at c9a3881f, and F2; the exact namespace form above is the one
                # lock-capable subscript)
                for s in walk_literals(n.slice):
                    record(s, False, site)
    ctor_rebound = sorted(f"`{k}` at {s}" for k, s in non_import.items() if k in ctor_ids)
    hooks = sorted(f"`{k}` at {bound_any[k]}" for k in ("__getattr__", "__getattribute__") if k in bound_any)
    problems = []
    for rel, tree in sorted(trees.items()):
        sq_mods = {a.asname or a.name for n in ast.walk(tree) if isinstance(n, ast.Import)
                   for a in n.names if a.name == "sqlite3"}
        sq_connects = {a.asname or a.name for n in ast.walk(tree)
                       if isinstance(n, ast.ImportFrom) and n.module == "sqlite3" and not n.level
                       for a in n.names if a.name == "connect"}

        def judge(e):
            if isinstance(e, ast.Call):
                return None if not _is_sqlite_connect(e, sq_mods, sq_connects) else "a sqlite3.connect(...) call"
            if isinstance(e, ast.IfExp):
                return judge(e.body) or judge(e.orelse)
            key = _binding_key(e)
            if key is None:
                return f"a {type(e).__name__} expression"
            if star_imports:
                return (f"`{ast.unparse(e)}`, a name while a star import binds names the census cannot see "
                        f"({', '.join(star_imports)})")
            if ctor_rebound:
                return (f"`{ast.unparse(e)}`, a name while the lock constructor's own names are rebound "
                        f"({', '.join(ctor_rebound)}), so no Lock()/RLock() call can be trusted")
            if isinstance(e, ast.Attribute) and hooks:
                return (f"`{ast.unparse(e)}`, an attribute while a class answers attributes it never bound "
                        f"({', '.join(hooks)})")
            if not lock_ok.get(key, False):
                return f"`{ast.unparse(e)}`, not bound only to threading.Lock()/RLock() in src/"
            return None
        for n in ast.walk(tree):
            if isinstance(n, (ast.With, ast.AsyncWith)):
                for item in n.items:
                    why = judge(item.context_expr)
                    if why:
                        problems.append(f"{rel}:{n.lineno} [REFUSED: a with item that is {why}: it could end a "
                                        f"transaction past the commit-phase record (0031 §4b-ii, N2)]")
    return problems


def factory_subclass_problems(sources: dict) -> list:
    """The carve-out across the tree: at most ONE admitted factory subclass, and its name occurs in no other file
    (a name, an attribute, an import alias or a string), so nothing else can import, call or rebind it."""
    owners = {rel: factory_subclass_names(src, rel) for rel, src in sources.items()}
    admitted = [(rel, name) for rel, names in owners.items() for name in sorted(names)]
    problems = []
    if len(admitted) > 1:
        problems.append(f"[REFUSED: more than one sqlite3.Connection factory subclass: {admitted}]")
    for rel, name in admitted:
        for other, src in sources.items():
            if other == rel:
                continue
            for n in ast.walk(_parse(src)):
                if ((isinstance(n, ast.Name) and n.id == name) or (isinstance(n, ast.Attribute) and n.attr == name)
                        or (isinstance(n, ast.alias) and name in (n.name, n.asname))
                        or (isinstance(n, ast.Constant) and n.value == name)):
                    problems.append(f"{other} [REFUSED: references the factory subclass {name} of {rel}]")
                    break
    return problems


def _annotation_nodes(tree):
    """Every node inside an annotation subtree — the positions where
    `sqlite3.Connection` names a TYPE rather than acquires a connection.

    The TypeAlias VALUE is one of these positions (the pre-round-11
    red-team seam, two-sided): `type T = sqlite3.Connection` is exactly
    the non-executing type reference the exemption exists to permit, and
    its string form defers evaluation the same way an annotation string
    does — so it is exempt as a reference, parsed as a string, and
    refused as a call, by the SAME rules, not a parallel set."""
    ann_roots = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            a = node.args
            for arg in (a.posonlyargs + a.args + a.kwonlyargs
                        + ([a.vararg] if a.vararg else [])
                        + ([a.kwarg] if a.kwarg else [])):
                if arg.annotation is not None:
                    ann_roots.append(arg.annotation)
            if node.returns is not None:
                ann_roots.append(node.returns)
            ann_roots.extend(_type_param_positions(node))
        elif isinstance(node, ast.ClassDef):
            ann_roots.extend(_type_param_positions(node))
        elif isinstance(node, ast.AnnAssign) and node.annotation is not None:
            ann_roots.append(node.annotation)
        elif _TYPE_ALIAS is not None and isinstance(node, _TYPE_ALIAS):
            ann_roots.append(node.value)
            ann_roots.extend(_type_param_positions(node))
    ids = set()
    for root in ann_roots:
        for n in ast.walk(root):
            ids.add(id(n))
    return ids, ann_roots


def connect_census(source, rel):
    """The census over one source text. Returns {key: count}: inventory
    counts for blessed direct `sqlite3.connect(...)` calls under `rel`,
    and `[REFUSED: ...]` keys for every violation of the positive surface."""
    out = {}

    def bump(key):
        out[key] = out.get(key, 0) + 1

    tree = _parse(source)
    ann_ids, ann_roots = _annotation_nodes(tree)
    parent = {}
    for n in ast.walk(tree):
        for c in ast.iter_child_nodes(n):
            parent[c] = n
    # Aliases bound (by from-import) to PROTECTED-module objects: tracked so
    # parsed string annotations resolve them back to their provenance
    # (round-10 requirement 3/5 — an alias such as C retains the identity of
    # _sqlite3.Connection even though the import that minted it refused).
    protected_aliases = {}
    # ROUND-11 F1 pre-pass: the names through which the interpreter's
    # module machinery is reachable in THIS source. Collected before the
    # rules run so an alias never outruns its rule.
    sys_names = {"sys"}
    importlib_names = {"importlib"}
    module_returning_fns = {"__import__"}
    registry_names = set()          # locals bound by `from sys import modules`
    getter_names = set()            # locals bound to operator.attrgetter/methodcaller
    # ROUND-14 (dev's red-team on the allowance table): the names that HOLD
    # A MODULE in this file — every import binds one, and a simple
    # assignment from a module-valued name propagates it (transitively,
    # first binding wins, the joint arc's binding-census rule). A getattr
    # whose receiver is module-valued is attribute-based discovery on a
    # namespace, never a tabled probe — the table asserts a receiver
    # CATEGORY, and this is the one category the census can establish by
    # itself, so it is enforced regardless of the table.
    module_valued = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                module_valued.add(alias.asname or alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.module \
                and node.level == 0:
            for alias in node.names:
                # `from pkg import mod` binds a module iff the name is a
                # submodule; unknowable statically for third-party pkgs —
                # conservatively, names imported from a package whose
                # own name is module-valued machinery are already handled
                # elsewhere; here we track the certain case only.
                pass
    changed = True
    while changed:
        changed = False
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Name) \
                    and node.value.id in module_valued:
                for tgt in node.targets:
                    txt = ast.unparse(tgt)
                    if txt not in module_valued:
                        module_valued.add(txt); changed = True
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".")[0] in MACHINERY_MODULES:
                    bump(rel + f" [REFUSED: import of machinery module "
                               f"{alias.name!r} — can load modules or the "
                               f"raw capability by its own spellings; "
                               f"outside the enumerated forms "
                               f"(round-11)]")
                elif alias.name == "sys" and alias.asname:
                    sys_names.add(alias.asname)
                elif alias.name == "importlib" and alias.asname:
                    importlib_names.add(alias.asname)
                elif alias.name.split(".")[0] == "importlib" \
                        and alias.name != "importlib" \
                        and alias.name != "importlib.metadata":
                    bump(rel + f" [REFUSED: import of importlib machinery "
                               f"submodule {alias.name!r} — outside the "
                               f"enumerated capability-discovery forms "
                               f"(round-11); importlib.metadata is the "
                               f"one exempt leaf]")
        elif isinstance(node, ast.ImportFrom) and node.module:
            if node.module.split(".")[0] in MACHINERY_MODULES:
                bump(rel + f" [REFUSED: from-import of machinery module "
                           f"{node.module!r} — outside the enumerated "
                           f"forms (round-11)]")
            elif node.module == "sys":
                for alias in node.names:
                    if alias.name == "modules":
                        registry_names.add(alias.asname or alias.name)
                        bump(rel + " [REFUSED: from sys import modules — "
                                   "the module registry bound to a local "
                                   "name (round-11: the registry escaping "
                                   "analysis is the capability escaping "
                                   "analysis)]")
            elif node.module == "operator":
                for alias in node.names:
                    if alias.name in ("attrgetter", "methodcaller",
                                      "itemgetter"):
                        getter_names.add(alias.asname or alias.name)
            elif node.module == "importlib":
                for alias in node.names:
                    if alias.name == "import_module":
                        module_returning_fns.add(alias.asname or alias.name)
                    elif alias.name == "metadata":
                        pass          # exempt by what it cannot do
                    else:
                        bump(rel + f" [REFUSED: from importlib import "
                                   f"{alias.name} — machinery beyond "
                                   f"import_module is outside the "
                                   f"enumerated forms (round-11)]")
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module \
                and (node.module.split(".")[0] in PROTECTED_MODULES):
            root = node.module.split(".")[0]
            for alias in node.names:
                protected_aliases[alias.asname or alias.name] = (
                    node.module, alias.name)
            bump(rel + f" [REFUSED: from-import of protected module "
                       f"{node.module!r}]")
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                if root == "_sqlite3":
                    bump(rel + " [REFUSED: import of _sqlite3 — the "
                               "underlying C extension has no legal use "
                               "(round-10: it opens connections without "
                               "the public spelling)]")
                elif alias.name == "sqlite3" and alias.asname:
                    bump(rel + " [REFUSED: aliased sqlite3]")
                elif alias.name.startswith("sqlite3."):
                    bump(rel + " [REFUSED: sqlite3 submodule import — a "
                               "second name for the connection surface]")
        if isinstance(node, ast.Call):
            fn = node.func
            # ROUND-11: a module-returning capability is the capability,
            # whatever its local spelling — __import__ AND import_module
            # from-imported under any name (the eleventh rung's aliased
            # form) get the same argument rules.
            is_modfn = (isinstance(fn, ast.Name)
                        and fn.id in module_returning_fns)
            is_implib = (isinstance(fn, ast.Attribute)
                         and fn.attr == "import_module")
            if is_modfn or is_implib:
                arg = node.args[0] if node.args else None
                if isinstance(arg, ast.Constant) and isinstance(
                        arg.value, str) and (
                        arg.value.split(".")[0] in PROTECTED_MODULES):
                    bump(rel + " [REFUSED: dynamic acquisition of a "
                               "protected module]")
                elif not (isinstance(arg, ast.Constant)
                          and isinstance(arg.value, str)):
                    bump(rel + " [REFUSED: non-literal dynamic import — "
                               "cannot be ruled out as a protected "
                               "module]")
            elif (isinstance(fn, ast.Name)
                    and fn.id in ("eval", "exec", "compile")):
                bump(rel + " [REFUSED: dynamic evaluation — evaluated or "
                           "compiled text can reach any capability-"
                           "discovery form; outside the enumerated claim "
                           "(round-11; compile added round-12: "
                           "FunctionType(code, globals) runs it without "
                           "exec)]")
            elif (isinstance(fn, ast.Name) and fn.id in ("vars", "getattr")
                    and node.args
                    and isinstance(node.args[0], ast.Name)
                    and node.args[0].id in (sys_names | importlib_names)):
                bump(rel + " [REFUSED: introspective access to interpreter "
                           "module machinery — cannot be ruled out as "
                           "registry access (round-11)]")
            elif isinstance(fn, ast.Name) and fn.id == "vars" and node.args:
                # ROUND-13: vars(x) yields x's namespace mapping, and x's
                # runtime type is not statically establishable (a module
                # passed where an instance was expected — the reviewer's
                # unbound-receiver argument, applied to vars). The
                # no-argument form is the namespace-mappings row; the
                # argument form refuses here. src has no use.
                bump(rel + " [REFUSED: vars() with an argument — the "
                           "receiver's namespace mapping, and the receiver's "
                           "type is not statically establishable "
                           "(round-13)]")
            elif (isinstance(fn, ast.Name) and fn.id in NAMESPACE_CALLS
                    and not node.args):
                # ROUND-12 F1 — THE TWELFTH RUNG: the current namespace
                # mapping carries __builtins__; the registry rules apply.
                par = parent.get(node)
                gpar = parent.get(par) if par is not None else None
                keyed, key = False, None
                if isinstance(par, ast.Subscript) and par.value is node:
                    keyed, key = True, par.slice
                elif (isinstance(par, ast.Attribute) and par.value is node
                      and par.attr == "get" and isinstance(gpar, ast.Call)
                      and gpar.func is par):
                    keyed, key = True, (gpar.args[0] if gpar.args else None)
                if keyed:
                    if not _harmless_literal_key(key):
                        bump(rel + f" [REFUSED: {fn.id}() namespace "
                                   f"mapping keyed by a dunder, unsafe, "
                                   f"or non-literal key — the mapping "
                                   f"carries __builtins__ (round-12, the "
                                   f"twelfth rung)]")
                else:
                    bump(rel + f" [REFUSED: {fn.id}() namespace mapping "
                               f"escaping a keyed lookup — aliased, "
                               f"passed, or iterated, the mapping IS the "
                               f"capability escaping analysis "
                               f"(round-12)]")
            elif ((isinstance(fn, ast.Name) and fn.id in getter_names
                   and node.args)
                  or (isinstance(fn, ast.Attribute)
                      and fn.attr in ("attrgetter", "methodcaller",
                                      "itemgetter")
                      and isinstance(fn.value, ast.Name)
                      and fn.value.id == "operator" and node.args)):
                # ROUND-12 ACCESSOR-CONSTRUCTOR RULE (research's red-team,
                # the row's shape theirs): these MINT an accessor from a
                # string — getattr's name rules, with no base to exempt.
                name_arg = node.args[0]
                if not (isinstance(name_arg, ast.Constant)
                        and isinstance(name_arg.value, str)) \
                        or name_arg.value.startswith("__") \
                        or name_arg.value.split(".")[0] in FRAME_ATTRS \
                        or any(part in FRAME_ATTRS or part.startswith("__")
                               for part in name_arg.value.split(".")):
                    bump(rel + " [REFUSED: operator accessor constructor "
                               "(attrgetter/methodcaller/itemgetter) with "
                               "a dunder, frame-attribute, or non-literal "
                               "name — an accessor minted from a string "
                               "(round-12)]")
            elif (isinstance(fn, ast.Name) and fn.id == "getattr"
                    and len(node.args) >= 2):
                name_arg = node.args[1]
                base = node.args[0]
                if isinstance(name_arg, ast.Constant) \
                        and isinstance(name_arg.value, str):
                    # ROUND-15 F1 — THE FIFTEENTH RUNG: the SAME classifier
                    # as dotted access. Refused classes refuse; module-
                    # plain and dataflow pass here exactly as their dotted
                    # twins do (the inventory sweep, not the census,
                    # polices the GETATTR_ALLOWANCES hygiene).
                    ctx = {"sys_names": sys_names,
                           "importlib_names": importlib_names,
                           "protected_aliases": protected_aliases,
                           "module_valued": module_valued}
                    cls = _classify_attribute(base, name_arg.value, ctx)
                    if cls == "refused":
                        bump(rel + f" [REFUSED: getattr with the dunder/"
                                   f"frame name {name_arg.value!r} — a "
                                   f"spelling of attribute-based "
                                   f"discovery (round-12)]")
                    elif cls == "module-protected":
                        bump(rel + " [REFUSED: getattr on a protected "
                                   "module — a string-named lookup is "
                                   "never the blessed direct call "
                                   "(round-15: one classifier, both "
                                   "forms)]")
                    elif cls == "module-machinery":
                        bump(rel + " [REFUSED: introspective access to "
                                   "interpreter module machinery — cannot "
                                   "be ruled out as registry access "
                                   "(round-11)]")
                else:
                    # ROUND-13 F1 — THE THIRTEENTH RUNG: the round-12
                    # self/cls exemption rested on a NAMING CONVENTION —
                    # `self` is an ordinary parameter, an unbound method
                    # can be invoked with a module as its receiver, and
                    # the language enforces none of it. A name-based
                    # exemption is not a checked property. DELETED, not
                    # replaced: the one legitimate src use was rewritten
                    # to literal attribute access (the idiom the same
                    # function already used two lines above), so no
                    # allowance is needed. `cls` adjudicated separately
                    # and refused for the same reason: also just a name.
                    bump(rel + " [REFUSED: getattr with a non-literal "
                               "name — the receiver's runtime type is not "
                               "statically establishable whatever it is "
                               "named (round-13: `self`/`cls` are "
                               "parameter names, not checked properties)]")
        # ROUND-12 CAPTURED-PRIMITIVE RULE (research's red-team; the
        # round-6 captured-opener lesson generalized): a discovery
        # primitive referenced as a bare VALUE — not the func of a call —
        # refuses, whoever the courier is (partial, map, reduce, aliasing,
        # a default argument). A refused name does not become permitted
        # by becoming a value.
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) \
                and node.id in (DISCOVERY_PRIMITIVES | module_returning_fns):
            par = parent.get(node)
            if not (isinstance(par, ast.Call) and par.func is node):
                bump(rel + f" [REFUSED: discovery primitive {node.id!r} "
                           f"referenced as a value without being called "
                           f"— a captured capability; the courier is "
                           f"irrelevant (round-12)]")
        # ROUND-14 (research's red-team, B1/REBIND-2): the round-11
        # bare-protected-name rule EXTENDED to the machinery-bearing tracked
        # modules — a bare `sys` / `importlib` reference that is not the
        # base of an attribute access REFUSES, because the registry-bearing
        # module escaping analysis IS the registry escaping analysis: an
        # assignment alias (`llm = sys`) walked through both the tabled
        # getattr allowance and the import-keyed registry rule. Refusing
        # at the escape kills both upstream of table and registry alike.
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) \
                and node.id in (sys_names | importlib_names):
            par = parent.get(node)
            if not (isinstance(par, ast.Attribute) and par.value is node):
                bump(rel + f" [REFUSED: bare {node.id} reference escaping "
                           f"attribute access — a registry-bearing module "
                           f"escaping analysis is the registry escaping "
                           f"analysis (round-14; the round-11 bare-name "
                           f"rule extended)]")
        # ROUND-11: __builtins__ is the same door with no import at all.
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) \
                and node.id == "__builtins__":
            bump(rel + " [REFUSED: __builtins__ reference — carries "
                       "__import__ with no import statement; outside the "
                       "enumerated forms (round-11)]")
        # ROUND-11: uses of a name bound by `from sys import modules`.
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) \
                and node.id in registry_names:
            bump(rel + f" [REFUSED: use of {node.id!r}, a binding of the "
                       f"module registry (round-11)]")
        # ROUND-12: attributes that carry a namespace/frame/loader refuse
        # on ANY base — the discovery step is the attribute, whatever holds
        # it (a function's __globals__, a traceback's tb_frame, a
        # generator's gi_frame, a module's __dict__/__loader__, a class's
        # __subclasses__).
        if isinstance(node, ast.Attribute) and node.attr in FRAME_ATTRS:
            bump(rel + f" [REFUSED: .{node.attr} — an attribute that "
                       f"carries a namespace, frame, or loader by its "
                       f"documented semantics; reaching it is the "
                       f"capability-discovery step (round-12)]")
        # ROUND-11: the sys.modules REGISTRY and the machinery floor.
        if isinstance(node, ast.Attribute) \
                and isinstance(node.value, ast.Name):
            base = node.value.id
            if base in sys_names:
                if node.attr in ("_getframe", "_current_frames"):
                    bump(rel + f" [REFUSED: sys.{node.attr} — frame "
                               f"access reaches every namespace mapping "
                               f"(round-12)]")
                elif node.attr == "modules":
                    par = parent.get(node)
                    gpar = parent.get(par) if par is not None else None
                    key = None
                    keyed = False
                    if isinstance(par, ast.Subscript) and par.value is node:
                        keyed = True
                        key = par.slice
                    elif (isinstance(par, ast.Attribute)
                          and par.value is node and par.attr == "get"
                          and isinstance(gpar, ast.Call)
                          and gpar.func is par):
                        keyed = True
                        key = gpar.args[0] if gpar.args else None
                    if keyed:
                        if isinstance(key, ast.Constant) and isinstance(
                                key.value, str) and (
                                key.value.split(".")[0]
                                not in PROTECTED_MODULES):
                            pass      # a literal, provably unprotected key
                        else:
                            bump(rel + " [REFUSED: sys.modules access "
                                       "with a protected or non-literal "
                                       "key — the interpreter's registry "
                                       "is a standard module-access form "
                                       "(round-11, the eleventh rung)]")
                    else:
                        bump(rel + " [REFUSED: sys.modules used outside "
                                   "a keyed lookup — the registry "
                                   "escaping analysis is the capability "
                                   "escaping analysis (round-11)]")
                elif node.attr == "__dict__":
                    bump(rel + " [REFUSED: introspective access to "
                               "interpreter module machinery — cannot be "
                               "ruled out as registry access (round-11)]")
            elif base in importlib_names:
                par = parent.get(node)
                if node.attr == "import_module":
                    if not (isinstance(par, ast.Call)
                            and par.func is node):
                        bump(rel + " [REFUSED: importlib.import_module "
                                   "referenced without being called — a "
                                   "captured module-returning capability "
                                   "(round-11)]")
                elif node.attr == "metadata":
                    pass              # exempt by what it cannot do
                elif node.attr == "__dict__":
                    bump(rel + " [REFUSED: introspective access to "
                               "interpreter module machinery — cannot be "
                               "ruled out as registry access (round-11)]")
                else:
                    bump(rel + f" [REFUSED: importlib.{node.attr} — "
                               f"machinery beyond import_module is "
                               f"outside the enumerated module-access "
                               f"forms; rejected conservatively "
                               f"(round-11)]")
        if (isinstance(node, ast.Attribute)
                and isinstance(node.value, ast.Name)
                and node.value.id == "sqlite3"):
            par = parent.get(node)
            if node.attr == "connect":
                if not (isinstance(par, ast.Call) and par.func is node):
                    bump(rel + " [REFUSED: sqlite3.connect referenced "
                               "without being called — captured/passed/"
                               "assigned indirection defeats the inventory]")
            elif node.attr == "Connection":
                # ROUND-8 F1 — the eighth rung, found where attack point #4
                # invited: the round-7 exemption tested syntactic LOCATION
                # (anywhere beneath an annotation root) instead of
                # type-reference STRUCTURE, and annotations are ordinary
                # expressions evaluated at def time — the reviewer's
                # `def f(value: sqlite3.Connection(":memory:")):` opened a
                # REAL connection that lived in f.__annotations__. The
                # reviewer's safer formulation, taken exactly: opening
                # CALLS are processed BEFORE any annotation exemption, and
                # the exemption then admits only non-executing
                # type-reference structure — a Connection that is any part
                # of a Call inside an annotation (its func, OR an argument
                # handed to an evaluating callee: the next mutant over,
                # refused before it is planted) is not a type reference.
                if isinstance(par, ast.Call) and par.func is node:
                    bump(rel + " [REFUSED: sqlite3.Connection constructed "
                               "directly — the constructor is an opener "
                               "(round-7: it makes usable connections; "
                               "round-8: annotation ancestry exempts "
                               "nothing that CALLS) and only the blessed "
                               "opener acquires]")
                elif id(node) in ann_ids:
                    if isinstance(par, ast.Call):
                        bump(rel + " [REFUSED: sqlite3.Connection passed "
                                   "into a call inside an annotation — an "
                                   "evaluating callee can open with it; a "
                                   "type reference is never a call "
                                   "participant]")
                    else:
                        pass                 # a non-executing TYPE reference
                else:
                    fname, why = _factory_subclass(tree, parent, node, rel)
                    if fname is not None and why is None:
                        pass                 # the carve-out: a factory base, acquiring nothing
                    elif fname is not None:
                        bump(rel + f" [REFUSED: sqlite3.Connection as the base "
                                   f"of {fname} outside the factory carve-out: {why}]")
                    else:
                        bump(rel + " [REFUSED: sqlite3.Connection captured "
                                   "outside annotation position]")
            elif node.attr not in ALLOWED_ATTRS:
                bump(rel + f" [REFUSED: unclassified sqlite3 attribute "
                           f"{node.attr!r} — the surface is positive; "
                           f"classify it or it refuses]")
        elif isinstance(node, ast.Name) and node.id == "_sqlite3" \
                and isinstance(node.ctx, ast.Load):
            bump(rel + " [REFUSED: reference to _sqlite3 — the underlying "
                       "C extension has no legal use in any position]")
        elif isinstance(node, ast.Name) and node.id == "sqlite3" \
                and isinstance(node.ctx, ast.Load):
            par = parent.get(node)
            if not (isinstance(par, ast.Attribute) and par.value is node):
                bump(rel + " [REFUSED: bare sqlite3 module reference — the "
                           "module escaping any attribute access cannot be "
                           "classified]")
        if (isinstance(node, ast.Attribute)
                and isinstance(node.value, ast.Name)
                and node.value.id == "sqlite3"
                and node.attr == "connect"
                and isinstance(parent.get(node), ast.Call)
                and parent[node].func is node):
            bump(rel)
    # ROUND-9 F1 — THE NINTH RUNG, found where the round-9 attack point #2
    # pointed: a STRING annotation defers execution past this census
    # (`def f(value: "sqlite3.Connection(':memory:')")` looked inert here
    # and get_type_hints evaluated it into a live connection). The contract
    # says NON-EXECUTING; a string whose structure cannot be established is
    # not provably non-executing, so (the reviewer's option 1 + fail-closed):
    # every string in annotation position that MENTIONS sqlite3 is PARSED
    # as an expression and the same positive-surface rules apply
    # recursively — Connection legal only outside any Call, connect never a
    # type, unknown attributes refused, bare module refused — and a string
    # that cannot be parsed, or is dynamically ASSEMBLED (f-string,
    # concatenation) with any fragment mentioning sqlite3, FAILS CLOSED:
    # safety that cannot be established is not exempted. Strings that never
    # mention sqlite3 are outside this surface and stay untouched.
    def _string_annotation_rules(expr_tree):
        eparent = {}
        for n in ast.walk(expr_tree):
            for c in ast.iter_child_nodes(n):
                eparent[c] = n
        for n in ast.walk(expr_tree):
            if (isinstance(n, ast.Attribute)
                    and isinstance(n.value, ast.Name)
                    and n.value.id in PROTECTED_MODULES):
                mod = n.value.id
                par = eparent.get(n)
                if mod == "_sqlite3":
                    bump(rel + " [REFUSED: string annotation referencing "
                               "_sqlite3 — no legal use in any position]")
                elif n.attr == "Connection":
                    if isinstance(par, ast.Call):
                        bump(rel + " [REFUSED: string annotation whose "
                                   "parsed structure makes sqlite3."
                                   "Connection a call participant — the "
                                   "deferred constructor executes when the "
                                   "annotation is resolved (round-9)]")
                elif n.attr == "connect":
                    bump(rel + " [REFUSED: string annotation referencing "
                               "sqlite3.connect — an opener is never a "
                               "type]")
                elif n.attr not in ALLOWED_ATTRS:
                    bump(rel + f" [REFUSED: string annotation with "
                               f"unclassified sqlite3 attribute "
                               f"{n.attr!r}]")
            elif isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load):
                # ROUND-10 requirement 5: names inside parsed strings
                # resolve against PROTECTED import bindings — an alias
                # such as C retains the identity of _sqlite3.Connection,
                # so its use in a deferred expression refuses by
                # PROVENANCE, whatever it is spelled.
                if n.id in protected_aliases:
                    src_mod, src_name = protected_aliases[n.id]
                    bump(rel + f" [REFUSED: string annotation using "
                               f"{n.id!r}, an alias of "
                               f"{src_mod}.{src_name} — protected "
                               f"provenance, not a type reference]")
                elif n.id in PROTECTED_MODULES and n.id == "_sqlite3":
                    bump(rel + " [REFUSED: string annotation referencing "
                               "_sqlite3 — no legal use in any position]")
                elif n.id == "sqlite3":
                    par = eparent.get(n)
                    if not (isinstance(par, ast.Attribute)
                            and par.value is n):
                        bump(rel + " [REFUSED: string annotation with a "
                                   "bare sqlite3 module reference]")
            if (isinstance(n, ast.Attribute)
                    and isinstance(n.value, ast.Name)
                    and n.value.id in sys_names
                    and n.attr in ("modules", "__dict__")):
                # ROUND-11, one level down (the rungs-9/10 lesson — the
                # surface applies recursively): the registry reached from
                # inside a deferred expression is the registry.
                bump(rel + " [REFUSED: string annotation reaching the "
                           "interpreter module registry (round-11)]")
            elif (isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)
                    and n.id in ("builtins", "__builtins__")):
                bump(rel + " [REFUSED: string annotation reaching "
                           "builtins — carries __import__; deferred use "
                           "of the door (round-11)]")
            elif (isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)
                    and n.id in (module_returning_fns - {"__import__"})
                    | registry_names):
                bump(rel + f" [REFUSED: string annotation using "
                           f"{n.id!r}, a module-returning or registry "
                           f"binding — deferred use of the capability "
                           f"(round-11)]")
            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) \
                    and n.id in (DISCOVERY_PRIMITIVES | module_returning_fns):
                par_ = eparent.get(n)
                if not (isinstance(par_, ast.Call) and par_.func is n):
                    bump(rel + f" [REFUSED: discovery primitive {n.id!r} "
                               f"captured as a value inside a string "
                               f"annotation (round-12)]")
            if isinstance(n, ast.Attribute) and n.attr in FRAME_ATTRS:
                bump(rel + f" [REFUSED: .{n.attr} inside a string "
                           f"annotation — a namespace/frame/loader "
                           f"attribute in a deferred expression "
                           f"(round-12)]")
            if isinstance(n, ast.Call):
                fn = n.func
                is_dunder = isinstance(fn, ast.Name) and fn.id == "__import__"
                is_implib = (isinstance(fn, ast.Attribute)
                             and fn.attr == "import_module")
                if isinstance(fn, ast.Name) \
                        and fn.id in ("eval", "exec", "compile"):
                    bump(rel + " [REFUSED: dynamic evaluation inside a "
                               "string annotation (round-11)]")
                if isinstance(fn, ast.Name) and fn.id in NAMESPACE_CALLS \
                        and not n.args:
                    bump(rel + " [REFUSED: namespace mapping reached "
                               "inside a string annotation — deferred "
                               "use of the mapping (round-12)]")
                if isinstance(fn, ast.Name) and fn.id == "getattr":
                    bump(rel + " [REFUSED: getattr inside a string "
                               "annotation — attribute discovery in a "
                               "deferred expression (round-12)]")
                if (isinstance(fn, ast.Name) and fn.id in getter_names) or (
                        isinstance(fn, ast.Attribute)
                        and fn.attr in ("attrgetter", "methodcaller",
                                        "itemgetter")):
                    bump(rel + " [REFUSED: accessor constructor inside a "
                               "string annotation (round-12)]")
                if is_dunder or is_implib:
                    arg = n.args[0] if n.args else None
                    if isinstance(arg, ast.Constant) \
                            and isinstance(arg.value, str) \
                            and arg.value.split(".")[0] in PROTECTED_MODULES:
                        bump(rel + " [REFUSED: string annotation "
                                   "dynamically importing a protected "
                                   "module]")
                    elif not (isinstance(arg, ast.Constant)
                              and isinstance(arg.value, str)):
                        # ROUND-10 requirement 6: a COMPUTED module name in
                        # a deferred expression ('sql'+'ite3') cannot be
                        # statically ruled out as SQLite — fail closed.
                        bump(rel + " [REFUSED: computed dynamic import "
                                   "inside a string annotation — the "
                                   "module cannot be ruled out as SQLite; "
                                   "failing closed]")

    # ROUND-10 F1: EVERY string in annotation position is parsed —
    # entering the recursion no longer depends on the forbidden capability
    # keeping one spelling (the round-10 lesson; "_sqlite3"-through-alias
    # acquired invisibly under the substring trigger). A string that
    # cannot parse cannot have its inertness established and FAILS
    # CLOSED, whatever it mentions; a parseable string referencing
    # nothing protected is inert and untouched.
    for root in ann_roots:
        for n in ast.walk(root):
            if isinstance(n, ast.Constant) and isinstance(n.value, str):
                try:
                    sub = ast.parse(n.value, mode="eval")
                except SyntaxError:
                    bump(rel + " [REFUSED: unparseable string annotation "
                               "— inertness cannot be established, "
                               "failing closed (round-10: refusal no "
                               "longer requires a spelling)]")
                    continue
                _string_annotation_rules(sub)
            elif isinstance(n, (ast.JoinedStr, ast.BinOp)):
                frags = [c.value for c in ast.walk(n)
                         if isinstance(c, ast.Constant)
                         and isinstance(c.value, str)]
                if frags:
                    bump(rel + " [REFUSED: dynamically assembled string "
                               "annotation — the assembled text cannot be "
                               "statically established as inert, failing "
                               "closed (round-10: no spelling trigger)]")
    return out
