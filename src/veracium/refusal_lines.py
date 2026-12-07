"""The closed one-line rendering of a store refusal the operator or the agent can act on (specs/0055 §4g E1; queue
item 12). One vocabulary for every surface that reports one: the CLI's verbs (`cli._main`), the MCP tool boundary
(`mcp_server._served`) and the MCP start failure (`mcp_server.main`).

Kept out of `credentials.py` on purpose: that module's digest binds the I9 label-evidence timing record, and nothing
here touches masking. Every line is built from closed fields only (a remedy the raising site composed from literals and
versions, or SQLite's result-code name and a fixed remedy), never from `str(exc)`, the store's path or SQLite's message.
"""
import re

from . import credentials as _cred


# The SQLite result codes a store's file can refuse with that the OPERATOR can act on, each with its closed remedy
# (specs/0055 §4g E1: the reason and what to do, never the path and never SQLite's message, which can name the file).
# Keyed by the primary code, the low byte, so an extended code (SQLITE_CANTOPEN_ISDIR, SQLITE_BUSY_SNAPSHOT, ...) reads
# as its family; its name is printed as SQLite gives it.
SQLITE_REFUSALS = {
    3: "the store cannot be opened with the access asked for: check the file's permissions",           # SQLITE_PERM
    5: "the store is busy: another process holds its write lock; retry when that process is done",     # SQLITE_BUSY
    6: "the store is locked by another connection; retry when that connection is done",              # SQLITE_LOCKED
    8: "the store cannot be written: check the permissions of the file and its directory",           # SQLITE_READONLY
    10: "reading or writing the store's file failed: check the disk",                                  # SQLITE_IOERR
    11: "the store's file is damaged: run `veracium doctor` on it, or restore a backup",               # SQLITE_CORRUPT
    13: "the disk holding the store is full",                                                         # SQLITE_FULL
    14: "the store's file cannot be opened: check that the path exists and is readable",               # SQLITE_CANTOPEN
    26: "the file is not a store: check the path; if it is the store, run `veracium doctor` on it, or restore a "
        "backup",                                                                                      # SQLITE_NOTADB
}

_SQLITE_NAME = re.compile(r"SQLITE_[A-Z_]+")


def closed_refusal_line(exc: BaseException):
    """ONE line for a refusal the operator can act on (an older or newer store, a store's file that cannot be opened,
    is not a store, is damaged or is busy), or `None` for anything else, which is a defect and must still fail as
    itself (E1's boundary). Built from closed fields only, never from `str(exc)`:
      - a `StoreVersionError` with a closed reason, and a `PackageConsistencyError` carrying `closed_remedy`: their
        `credentials.closed_failure_text`, its lines joined (an older store's remedy names `veracium migrate`);
      - otherwise `sqlite_refusal_line`.
    For the CLI's verbs and the MCP start failure. The MCP tool boundary uses `sqlite_refusal_line` alone: a store-
    version refusal there keeps the outward form "<Class> (<reason>)" 0055's served-route vocabulary pins."""
    from .store.schema_version import StoreVersionError, PackageConsistencyError, REASONS
    if (type(exc) is StoreVersionError and exc.reason in REASONS) or (
            isinstance(exc, PackageConsistencyError) and type(exc.closed_remedy) is str):
        return " ".join(_cred.closed_failure_text(exc).splitlines())
    return sqlite_refusal_line(exc)


def sqlite_refusal_line(exc: BaseException):
    """ONE line for an `sqlite3.Error` whose primary result code is in `SQLITE_REFUSALS`, or `None`: its class,
    SQLite's name for the code and the remedy for it. The code is read off the error or, for the store's own refusals
    that re-raise FROM SQLite's error, off its explicit sqlite3 cause chain."""
    import sqlite3
    # The store's own refusals re-raise a fresh sqlite3 error FROM SQLite's (specs/0029 §4a, V-LOCK-REFUSAL-FORM: "could
    # not take the write lock ... from e"), so the code is read off the explicit cause chain, through sqlite3 errors
    # only and at most three links: a defect that merely happened during an SQLite error is not one of these.
    src, depth = exc, 0
    while isinstance(src, sqlite3.Error) and type(getattr(src, "sqlite_errorcode", None)) is not int and depth < 3:
        src, depth = src.__cause__, depth + 1
    code = getattr(src, "sqlite_errorcode", None)        # absent on an error built by hand, not by SQLite
    if isinstance(exc, sqlite3.Error) and isinstance(src, sqlite3.Error) and type(code) is int:
        remedy = SQLITE_REFUSALS.get(code & 0xFF)
        name = getattr(src, "sqlite_errorname", None)
        if remedy is not None and type(name) is str and _SQLITE_NAME.fullmatch(name):
            return f"{type(exc).__name__} ({name}): {remedy}"
    return None
