"""specs/0055 §4g E1 at the CLI: a store refusal the operator can act on is ONE closed line, exit 1, never a traceback.

Research's regressions (test harness c44c29a, tests/test_older_stores.py; d4cdadb, tests/test_cli.py): on an older
store every CLI store verb ended in a 26-line traceback ("PackageConsistencyError: its message is withheld"), so the
migrate remedy never reached the upgrading user; an unreadable --db path ended in a 25-line traceback, against the 0055
CHANGELOG's "one line, exit 1"; a file that is not a store did the same. `cli._closed_refusal_line` renders each
from closed fields (the remedy the raising site built, or SQLite's code name and a fixed remedy), and anything it does
not recognise still fails as a defect (E1's boundary).
"""
import sqlite3
import subprocess
import sys

import pytest

from veracium import cli as cli_mod

VERBS = {
    "recall": ["--user", "u", "q"],
    "introspect": ["--user", "u"],
    "why": ["--user", "u", "--find", "x"],
    "export": ["--user", "u", "{out}"],
    "forget": ["--user", "u", "--yes"],   # without --yes it asks first; each store here refuses at open
    "import": ["--user", "u", "{inp}"],
    "credentials": ["scan"],
}


def _older_store(path):
    """A current store re-stamped v14: opening reaches the version check, which refuses with the migrate remedy."""
    from veracium.store.sqlite import SqliteStore
    s = SqliteStore(str(path))
    getattr(s, "close", lambda: None)()
    c = sqlite3.connect(str(path))
    c.execute("PRAGMA user_version = 14")
    c.commit()
    c.close()


def _run(verb, db, tmp_path):
    args = [a.format(out=tmp_path / "out.jsonl", inp=tmp_path / "in.jsonl") for a in VERBS[verb]]
    (tmp_path / "in.jsonl").write_text("")
    argv = [verb] + (args[:1] + ["--db", str(db)] + args[1:] if verb == "credentials" else ["--db", str(db)] + args)
    r = subprocess.run([sys.executable, "-c", "import sys; from veracium.cli import main; sys.exit(main(sys.argv[1:]))",
                        *argv], capture_output=True, text=True, timeout=120)
    return r


def _db(case, tmp_path):
    if case == "older":
        p = tmp_path / "older.db"
        _older_store(p)
    elif case == "missing":
        p = tmp_path / "no-such-dir" / "x.db"
    else:
        p = tmp_path / "junk.db"
        p.write_bytes(b"this is not a database file, only text " * 8)
    return p


EXPECT = {"older": "PackageConsistencyError: the store is stamped v14 and this build is v",
          "missing": "OperationalError (SQLITE_CANTOPEN): the store's file cannot be opened",
          "notadb": "DatabaseError (SQLITE_NOTADB): the file is not a store"}


@pytest.mark.parametrize("case", sorted(EXPECT))
@pytest.mark.parametrize("verb", sorted(VERBS))
def test_a_store_refusal_is_one_closed_line_exit_1(tmp_path, verb, case):
    db = _db(case, tmp_path)
    before = db.read_bytes() if db.exists() else None
    r = _run(verb, db, tmp_path)
    err = r.stderr
    assert r.returncode == 1, (r.returncode, err[-800:])
    assert "Traceback" not in err, err[-800:]
    lines = err.splitlines()
    assert len(lines) == 1, lines
    assert lines[0].startswith(f"veracium {verb}: {EXPECT[case]}"), lines[0]
    assert str(tmp_path) not in err and db.name not in err, "the store's path reached the stream"
    if case == "older":
        assert "veracium migrate" in lines[0], "the older store's line lost its remedy"
    if before is not None:
        assert db.read_bytes() == before, "the refused open changed the file"


def test_a_busy_store_names_a_retry(tmp_path):
    a = sqlite3.connect(tmp_path / "s.db", timeout=0)
    a.execute("CREATE TABLE t(x)")
    a.commit()
    a.execute("BEGIN IMMEDIATE")
    b = sqlite3.connect(tmp_path / "s.db", timeout=0)
    with pytest.raises(sqlite3.OperationalError) as ei:
        b.execute("BEGIN IMMEDIATE")
    line = cli_mod._closed_refusal_line(ei.value)
    assert line is not None and line.startswith("OperationalError (SQLITE_BUSY): the store is busy") and "retry" in line
    assert str(tmp_path) not in line
    a.rollback()


def test_what_is_not_a_closed_refusal_still_fails_as_a_defect(tmp_path):
    """The line is for refusals only: an SQLite error outside SQLITE_REFUSALS (a plain SQLITE_ERROR, as a bad statement
    raises), an SQLite error with no code, and any other exception get None, so the CLI re-raises them as defects."""
    c = sqlite3.connect(tmp_path / "s.db")
    with pytest.raises(sqlite3.OperationalError) as ei:
        c.execute("SELECT * FROM no_such_table")
    assert ei.value.sqlite_errorname == "SQLITE_ERROR"
    assert cli_mod._closed_refusal_line(ei.value) is None
    assert cli_mod._closed_refusal_line(sqlite3.OperationalError("unable to open database file")) is None
    assert cli_mod._closed_refusal_line(ValueError("x")) is None
    assert cli_mod._closed_refusal_line(RuntimeError("boom")) is None


def test_a_defect_inside_a_store_verb_still_raises_with_its_traceback(tmp_path, monkeypatch):
    """E1's boundary is unchanged: a defect inside a verb still ends the process as a crash (its message withheld)."""
    r = subprocess.run([sys.executable, "-c",
                        "import sys, veracium.cli as c\n"
                        "def boom(args): raise RuntimeError('secret-' + 'value-123')\n"
                        "c._memory_verbs = boom\n"
                        "sys.exit(c.main(sys.argv[1:]))",
                        "recall", "--user", "u", "--db", str(tmp_path / "s.db"), "q"],
                       capture_output=True, text=True, timeout=120)
    assert r.returncode != 0 and "Traceback" in r.stderr and "RuntimeError" in r.stderr, r.stderr[-600:]
    assert "secret-value-123" not in r.stderr
