#!/usr/bin/env python3
# Mutation-Matrix: tests/test_0055_r7_closure.py::test_the_derivation_finds_each_planted_form
"""0055 round 7 (R7-01, R7-02; research's stage-1 read, research a8ace094): the OUTWARD-SINK INDEX, the reviewer's
"machine-readable outward-route/display index covering entry points and actual sinks, not only calls to the shared
formatters". Round 6 censused the calls to `outward_text` and `withheld_defect`; round 7's findings were displays that
never call either (argparse's own refusals, the MCP entry's start and configuration refusals, a migration error printed
inside its verb, the interpreter's display of a `SystemExit` code). So the index is DERIVED from what WRITES, not from
what formats:

  derive(src)   every site in src/veracium that writes toward a process stream or ends the process with a display:
                `print(..., file=...)`, `<x>.stderr.write`/`.stdout.write`, `os.write`, `raise SystemExit(...)` and
                `ProductExit(...)`, `sys.exit`/`exit`/`quit` calls, a parser's construction and its `error`/`exit`
                calls, every logging call, `warnings.warn`, `traceback.print_*`, and an assignment to a display hook
                (`sys.excepthook`, `sys.unraisablehook`, `threading.excepthook`, `warnings.showwarning`,
                `logging.lastResort`). Each is keyed `module:function:kind:n` (n counts that kind in that function),
                so a line move does not churn the index.
  INDEX         one row per derived key: the CARRIER (what the site can print) and how it is held: `literal` (the
                test checks by syntax tree that every printed part is a constant), or a closed renderer with the
                WITNESS nodes that drive real input through it and the mutation-table row that bypasses it.
  ENTRY_POINTS  [project.scripts], asserted against pyproject.toml; each entry's body is the boundary.
  write_calls   round 8 (the reviewer's answer 0; research's stage-1 read d393e765): the derivation is CLOSED BY
                ALLOW-LIST for `.write(` and `.writelines(`. Every such call in src/veracium is a derived row (its
                receiver resolves to a process stream: `sys.stderr`, `sys.stdout`, their dunder originals, or a `BoolOp`
                or `IfExp` with one among its operands, as `(file or sys.stderr).write` in the warning hook), `os.write`,
                or a declared non-sink in NON_SINK_WRITES with its reason. Any other receiver (a subscript, a call's
                result such as `getattr(sys, "stderr")`, a name bound to a stream, a `BoolOp` with no stream operand) is
                UNRESOLVED and fails the index's test until it is classified.

A stdout `print` without `file=` is a verb's RESULT channel, not a row here: a success result or a host's own read may
name the operator's own argument (§4e; §4g's find_facts exclusion has this shape). Which CLI cases may echo an argument
on stdout is pinned as data by the sentinel sweep in tests/test_0055_r7_closure.py, so an error exit that starts
printing one goes red there.

    $PY specs/evidence/0055/outward_sinks.py          # print the derived sites beside their rows
"""
from __future__ import annotations

import ast
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
SRC = ROOT / "src" / "veracium"

ENTRY_POINTS = {"veracium": "veracium.cli:main", "veracium-mcp": "veracium.mcp_server:main"}

_LOG_METHODS = {"debug", "info", "warning", "warn", "error", "exception", "critical", "fatal", "log"}
_HOOKS = {"sys.excepthook", "sys.unraisablehook", "threading.excepthook", "warnings.showwarning", "logging.lastResort",
          "_logging.lastResort"}
_WRITE_METHODS = {"write", "writelines"}
_STREAMS = {"stderr", "stdout", "__stderr__", "__stdout__"}

#: Round 8: every `.write(`/`.writelines(` in src/veracium that is not a process stream, keyed as derive() keys a
#: sink (`module:function:write:n`, n counting such calls in that function), with the reason it is not a sink.
NON_SINK_WRITES = {
    "veracium.audit:AuditLog.record:write:1": (
        "the audit log FILE the host configured (`self.path.open('a')`), not a process stream: a stored carrier, held "
        "by the carrier table's audit rows"),
    **{f"veracium.portability:export_memory:write:{n}": (
        "the export FILE the caller named (`open(path, 'w')`), not a process stream: exports are outside every remedy "
        "by design (the finder's OUTSIDE_REMEDY), and the carrier table records what export writes")
       for n in range(1, 8)},
}


# Each row: (carrier, how it is held). Carriers:
#   literal         every printed part is a constant (checked by syntax tree in the test)
#   int             an int exit status (checked by syntax tree)
#   product-exit    `ProductExit(<literal id>)`: its line is PRODUCT_EXITS[id] (checked: the id is a literal key)
#   closed-fields   validated closed fields only: minted operation ids, closed outcome and state vocabularies,
#                   versions, booleans (the witness drives a real failure with the caller's path through it)
#   closed-renderer a renderer that builds from closed values (`closed_failure_text`, `outward_message`,
#                   `_parser_refusal_label`, `without_values`, `outward_text`, `closed_log_line`)
#   template        a veracium logging call: a literal template; on a process stream its arguments are printed by
#                   `closed_log_line` (a number, a flag, a declared value, else `[withheld]`)
#   runtime         text built from the runtime's own description (SQLite version, platform), no caller value
#   diagnostic-log  the diagnostics file logger (no process stream): every line passes `mask()` (E3)
#   hook            an assignment that installs one of the closed display hooks
#   lock-byte       a fixed byte written to a lock file descriptor, not a stream
# The second element names the witness tests (in tests/test_0055_r7_closure.py unless a path is given) and the
# mutation-table rows that bypass the site; "syntax" means the test's syntax-tree rule alone holds it.
_W = "tests/test_0055_r7_closure.py::"
INDEX = {
    "veracium.cli:<module>:raise-systemexit:1": ("int", "syntax: `raise SystemExit(main())`, main returns an int"),
    "veracium.cli:_ClosedParser.error:raise-systemexit:1": ("int", "syntax"),
    "veracium.cli:_ClosedParser.error:stream-write:1": (
        "closed-renderer", "test_argparse_refusals_print_a_closed_label; R7-01-parser-echo, R7-01-parser-root-plain, "
                           "R7-01-subparsers-plain"),
    "veracium.cli:_ClosedParser.exit:raise-systemexit:1": ("int", "syntax: the status when an int, else 2"),
    "veracium.cli:_ClosedParser.exit:stream-write:1": (
        "literal", "syntax (the program's own name and a literal; argparse calls exit with a message only from error(), "
                   "overridden, and from a version action, of which the CLI declares none)"),
    "veracium.cli:_build_llm:product-exit:1": ("product-exit", "test_the_product_guidance_survives_the_entry"),
    "veracium.cli:_build_llm:product-exit:2": ("product-exit", "test_the_product_guidance_survives_the_entry"),
    "veracium.cli:_no_llm:product-exit:1": ("product-exit", "syntax"),
    "veracium.cli:_main:parser:1": ("closed-renderer", "test_argparse_refusals_print_a_closed_label; R7-01-parser-root-plain"),
    "veracium.cli:_main:subparsers:1": ("closed-renderer", "test_argparse_refusals_print_a_closed_label; R7-01-subparsers-plain"),
    "veracium.cli:_main:subparsers:2": ("closed-renderer", "test_argparse_refusals_print_a_closed_label"),
    "veracium.cli:_main:subparsers:3": ("closed-renderer", "test_argparse_refusals_print_a_closed_label"),
    "veracium.cli:_main:subparsers:4": ("closed-renderer", "test_argparse_refusals_print_a_closed_label"),
    "veracium.cli:_main:print-file:1": (
        "closed-renderer", "tests/test_0055_r6_closure.py::test_the_cli_refusal_prints_the_exact_str_of_a_reason_or_field "
                           "(outward_text, round 6)"),
    "veracium.cli:_main:print-file:2": (
        "closed-fields", "tests/test_0055_cli_store_refusals.py::test_a_store_refusal_is_one_closed_line_exit_1 "
                         "(`_closed_refusal_line`: a closed remedy, or SQLite's code name and a fixed remedy; item 12)"),
    "veracium.cli:_migrate:print-file:1": ("literal", "syntax"),
    "veracium.cli:_migrate:print-file:2": ("literal", "test_the_backup_refusal_names_the_rule_not_the_reference; "
                                                      "R7-01-backup-echo"),
    "veracium.cli:_migrate_last_lines:print-file:1": ("closed-fields", "test_a_migration_write_failure_keeps_recovery_without_the_path"),
    "veracium.cli:_migrate_last_lines:print-file:2": ("closed-fields", "test_a_migration_write_failure_keeps_recovery_without_the_path"),
    "veracium.cli:_migrate_last_lines:print-file:3": ("closed-fields", "test_a_migration_write_failure_keeps_recovery_without_the_path"),
    "veracium.cli:_migrate_last_lines:print-file:4": ("closed-fields", "test_a_migration_write_failure_keeps_recovery_without_the_path"),
    "veracium.cli:_migrate_last_lines:print-file:5": ("closed-fields", "test_a_migration_write_failure_keeps_recovery_without_the_path"),
    "veracium.cli:_migrate_package_escape:print-file:1": (
        "closed-renderer", "test_a_migration_package_escape_prints_no_path; R7-01-package-escape-raw"),
    "veracium.cli:_migrate_package_escape:print-file:2": ("literal", "syntax"),
    "veracium.cli:_migrate_package_escape:print-file:3": ("closed-fields", "test_a_migration_package_escape_prints_no_path"),
    "veracium.cli:_migrate_package_escape:print-file:4": ("closed-fields", "test_a_migration_package_escape_prints_no_path"),
    "veracium.cli:_migrate_package_escape:print-file:5": ("closed-fields", "test_a_migration_package_escape_prints_no_path"),
    "veracium.cli:_migrate_package_escape:print-file:6": ("closed-fields", "test_a_migration_package_escape_prints_no_path"),
    "veracium.cli:_migrate_walk:print-file:1": (
        "closed-renderer", "test_a_migration_write_failure_keeps_recovery_without_the_path; R7-01-write-error-raw"),
    "veracium.cli:_migrate_walk:print-file:2": ("closed-fields", "test_a_migration_write_failure_keeps_recovery_without_the_path"),
    "veracium.cli:_migrate_walk:print-file:3": ("closed-fields", "test_a_migration_write_failure_keeps_recovery_without_the_path"),
    "veracium.cli:_migrate_walk:print-file:4": ("closed-fields", "test_a_migration_write_failure_keeps_recovery_without_the_path"),
    "veracium.cli:_migrate_walk:print-file:5": ("closed-fields", "test_a_migration_write_failure_keeps_recovery_without_the_path"),
    "veracium.cli:_migrate_walk:print-file:6": (
        "closed-renderer", "test_a_migration_read_failure_prints_closed_fields (its constructor reads closed fields only: "
                           "the reviewer's control)"),
    "veracium.cli:_migrate_walk:print-file:7": ("closed-fields", "test_a_migration_read_failure_prints_closed_fields"),
    "veracium.cli:_migrate_walk:print-file:8": ("closed-fields", "test_a_migration_read_failure_prints_closed_fields"),
    "veracium.cli:_migrate_walk:print-file:9": ("closed-fields", "test_a_migration_read_failure_prints_closed_fields"),
    "veracium.compile:compile_wiki:logging:1": ("template", "test_every_veracium_log_template_withholds_its_arguments"),
    "veracium.compile:compile_wiki:logging:2": ("template", "test_every_veracium_log_template_withholds_its_arguments"),
    "veracium.credentials:WithheldStderrHandler.emit:stream-write:1": (
        "closed-renderer", "test_the_stdio_server_echoes_no_protocol_input, test_the_entry_hooks_withhold_each_display, "
                           "test_every_veracium_log_template_withholds_its_arguments; "
                           "R7-01-log-line-raw, R7-01-log-arg-any"),
    "veracium.credentials:_withheld_thread_exception:stream-write:1": (
        "closed-renderer", "test_the_entry_hooks_withhold_each_display (the class name and a literal)"),
    "veracium.credentials:_withheld_showwarning:stream-write:1": (
        "closed-renderer", "test_the_entry_hooks_withhold_each_display (a veracium warning's own literal text, else a "
                           "literal); R8-sink-showwarning-text-raw"),
    "veracium.credentials:_withheld_unraisable:stream-write:1": (
        "closed-renderer", "test_the_entry_hooks_withhold_each_display (the class name and a literal)"),
    "veracium.credentials:install_outward_hooks:hook-assign:1": ("hook", "test_the_entry_hooks_withhold_each_display; R7-01-hook-unraisable-off"),
    "veracium.credentials:install_outward_hooks:hook-assign:2": ("hook", "test_the_entry_hooks_withhold_each_display; R7-01-hook-thread-off"),
    "veracium.credentials:install_outward_hooks:hook-assign:3": ("hook", "test_the_entry_hooks_withhold_each_display; R7-01-hook-showwarning-off"),
    "veracium.credentials:install_outward_hooks:hook-assign:4": ("hook", "test_the_entry_hooks_withhold_each_display; R7-01-hook-lastresort-off"),
    "veracium.diagnostics:Reporter.record_degrade:logging:1": ("diagnostic-log", "the 0055 E3 tests (masked before the write)"),
    "veracium.diagnostics:Reporter.record_error:logging:1": ("diagnostic-log", "the 0055 E3 tests (masked before the write)"),
    "veracium.mcp_server:_main:print-file:1": (
        "closed-renderer", "test_the_mcp_start_failure_prints_no_path; R7-01-mcp-start-raw, R7-01-store-diff-any"),
    "veracium.mcp_server:_main:product-exit:1": ("product-exit", "test_the_mcp_entry_refuses_an_argument_without_it; "
                                                                "R7-01-mcp-unknown-arg-echo"),
    "veracium.mcp_server:_main:product-exit:2": ("product-exit", "syntax (the SDK is a declared dependency of the extra)"),
    "veracium.mcp_server:_main:product-exit:3": ("product-exit", "test_the_mcp_configuration_refusal_names_the_variable_only; "
                                                                "R7-01-mcp-config-echo"),
    "veracium.mcp_server:_main:raise-systemexit:1": ("int", "syntax"),
    "veracium.mcp_server:build_server:logging:1": ("template", "test_the_stdio_server_still_logs_its_capability (a ClosedText "
                                                               "of a declared member's value)"),
    "veracium.store.migration:migrate_store._older:logging:1": ("template", "test_every_veracium_log_template_withholds_its_arguments"),
    "veracium.store.release_migration:_make_sink.sink:logging:1": ("template", "test_every_veracium_log_template_withholds_its_arguments"),
    "veracium.store.schema_version:open_versioned:logging:1": ("template", "test_every_veracium_log_template_withholds_its_arguments"),
    "veracium.store.schema_version:warn_unattested:logging:1": ("runtime", "syntax: the text is built from the runtime status alone"),
    "veracium.store.schema_version:warn_unattested:warning:1": ("runtime", "syntax: the text is built from the runtime status alone"),
    "veracium.telemetry:_acquire_lock:os-write:1": ("lock-byte", "syntax"),
}


def _dotted(n) -> str:
    if isinstance(n, ast.Name):
        return n.id
    if isinstance(n, ast.Attribute):
        return f"{_dotted(n.value)}.{n.attr}"
    return ""


def _loggers(tree) -> set:
    """Names bound at module level to `logging.getLogger(...)` (or `_logging.getLogger`)."""
    out = set()
    for n in tree.body:
        if isinstance(n, ast.Assign) and isinstance(n.value, ast.Call) and \
                _dotted(n.value.func).endswith("getLogger"):
            out |= {t.id for t in n.targets if isinstance(t, ast.Name)}
    return out


def _kind(node, loggers: set) -> str | None:
    if isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call):
        fn = _dotted(node.exc.func)
        if fn.split(".")[-1] == "SystemExit":
            return "raise-systemexit"
        return None
    if isinstance(node, ast.Assign):
        if any(_dotted(t) in _HOOKS for t in node.targets):
            return "hook-assign"
        return None
    if not isinstance(node, ast.Call):
        return None
    if isinstance(node.func, ast.Attribute) and node.func.attr in _WRITE_METHODS and _is_stream(node.func.value):
        return "stream-write"                        # round 8: `(file or sys.stderr).write`, `sys.stderr.writelines`
    fn = _dotted(node.func)
    last = fn.split(".")[-1]
    if fn == "print":
        return "print-file" if any(k.arg == "file" for k in node.keywords) else None
    if fn.endswith("stderr.write") or fn.endswith("stdout.write"):
        return "stream-write"
    if fn == "os.write" or fn.endswith("._os.write"):
        return "os-write"
    if last == "ProductExit":
        return "product-exit"
    if fn in ("sys.exit", "exit", "quit", "_sys.exit"):
        return "sys-exit"
    if last in ("ArgumentParser", "_ClosedParser"):
        return "parser"
    if last == "add_subparsers":
        return "subparsers"
    if fn.startswith("traceback.print"):
        return "traceback-print"
    if fn in ("warnings.warn", "warnings.warn_explicit", "_warnings.warn"):
        return "warning"
    receiver = fn.rsplit(".", 1)[0].split(".")[-1].strip("_").lower() if "." in fn else ""
    if last in _LOG_METHODS and (receiver in ("log", "logger", "logging") or fn.split(".")[0] in loggers):
        return "logging"                             # a logger by its name (log, _log, logger, self._logger) or binding
    if last in ("error", "exit") and isinstance(node.func, ast.Attribute) and \
            _dotted(node.func.value) in ("self", "parser", "p"):
        return "parser-call"
    return None


def _is_stream(recv) -> bool:
    """A receiver that is, or may be, a process stream: a dotted name ending in one, or a `BoolOp`/`IfExp` with one
    among its operands (the operand chosen at run time may be the stream)."""
    if isinstance(recv, ast.BoolOp):
        return any(_is_stream(v) for v in recv.values)
    if isinstance(recv, ast.IfExp):
        return _is_stream(recv.body) or _is_stream(recv.orelse)
    return _dotted(recv).split(".")[-1] in _STREAMS


def write_calls(src: pathlib.Path = SRC) -> dict:
    """Round 8's allow-list: {"sinks": {key: (file, line)}, "declared": {key: (file, line)}, "unresolved": [(file, line,
    receiver source)]} over every `.write(`/`.writelines(` call in `src`. A sink is a derived row (stream-write or
    os-write); a declared one is in NON_SINK_WRITES; anything else is unresolved."""
    out = {"sinks": {}, "declared": {}, "unresolved": []}
    for f in sorted(src.rglob("*.py")):
        rel = f.relative_to(src.parent)
        mod = ".".join(rel.with_suffix("").parts)
        tree = ast.parse(f.read_text(encoding="utf-8"))
        loggers = _loggers(tree)
        counts = {}

        def visit(node, stack):
            for ch in ast.iter_child_nodes(node):
                if isinstance(ch, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    visit(ch, stack + [ch.name])
                    continue
                if isinstance(ch, ast.Call) and isinstance(ch.func, ast.Attribute) and ch.func.attr in _WRITE_METHODS:
                    fn = ".".join(stack) or "<module>"
                    k = _kind(ch, loggers)
                    if k in ("stream-write", "os-write"):
                        out["sinks"][f"{mod}:{fn}:{k}"] = (str(rel), ch.lineno)
                    else:
                        counts[fn] = counts.get(fn, 0) + 1
                        key = f"{mod}:{fn}:write:{counts[fn]}"
                        if key in NON_SINK_WRITES:
                            out["declared"][key] = (str(rel), ch.lineno)
                        else:
                            out["unresolved"].append((str(rel), ch.lineno, ast.unparse(ch.func.value)))
                visit(ch, stack)
        visit(tree, [])
    return out


def derive(src: pathlib.Path = SRC) -> dict:
    """{key: (relative file, line)} for every outward sink in `src` (the module docstring's list)."""
    out = {}
    for f in sorted(src.rglob("*.py")):
        rel = f.relative_to(src.parent)
        mod = ".".join(rel.with_suffix("").parts)
        tree = ast.parse(f.read_text(encoding="utf-8"))
        loggers = _loggers(tree)
        counts = {}

        def visit(node, stack):
            for ch in ast.iter_child_nodes(node):
                if isinstance(ch, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    visit(ch, stack + [ch.name])
                    continue
                k = _kind(ch, loggers)
                if k:
                    fn = ".".join(stack) or "<module>"
                    counts[(fn, k)] = counts.get((fn, k), 0) + 1
                    out[f"{mod}:{fn}:{k}:{counts[(fn, k)]}"] = (str(rel), ch.lineno)
                visit(ch, stack)
        visit(tree, [])
    return out


def main() -> int:
    for key, (rel, line) in sorted(derive().items()):
        print(f"{key:70s} {rel}:{line}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
