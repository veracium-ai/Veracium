"""specs/0055 §4g E1 at the CLI: a store refusal the operator can act on is ONE closed line, exit 1, never a traceback.

Research's regressions (test harness c44c29a, tests/test_older_stores.py; d4cdadb, tests/test_cli.py): on an older
store every CLI store verb ended in a 26-line traceback ("PackageConsistencyError: its message is withheld"), so the
migrate remedy never reached the upgrading user; an unreadable --db path ended in a 25-line traceback, against the 0055
CHANGELOG's "one line, exit 1"; a file that is not a store did the same. `refusal_lines.closed_refusal_line` renders each
from closed fields (the remedy the raising site built, or SQLite's code name and a fixed remedy), and anything it does
not recognise still fails as a defect (E1's boundary).
"""
import sqlite3
import subprocess
import sys

import pytest

from veracium import refusal_lines as RL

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
    line = RL.closed_refusal_line(ei.value)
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
    assert RL.closed_refusal_line(ei.value) is None
    assert RL.closed_refusal_line(sqlite3.OperationalError("unable to open database file")) is None
    assert RL.closed_refusal_line(ValueError("x")) is None
    assert RL.closed_refusal_line(RuntimeError("boom")) is None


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


# ---- the MCP surfaces (queue item 12, the rest; research's strict xfails, test harness 731b99f) -----------------------

def test_a_served_write_on_a_busy_store_tells_the_agent_to_retry(tmp_path):
    """A served `remember` while another connection holds the write lock reaches the agent as the closed busy line
    (retry), never as "refused (its message is withheld)". The store's path is not in it."""
    pytest.importorskip("mcp")
    import asyncio
    import json as _json
    from veracium import Memory, MemoryConfig
    from veracium import mcp_server as M

    def llm(prompt, *, system=None, role="compile", json_schema=None):
        return _json.dumps({"triples": [{"subject": "user", "relation": "likes", "object": "tea",
                                         "volatility": "durable"}], "episode": "The user likes tea."})
    db = tmp_path / "busy.db"
    m = Memory(llm=llm, config=MemoryConfig(db_path=str(db), require_source_id=False, wiki_recompile_after_writes=0))
    server = M.build_server(m, default_user="u", capability="direct")
    asyncio.run(server.call_tool("remember", {"text": "The user likes tea.", "author": "user"}))
    holder = sqlite3.connect(db, timeout=0)
    holder.execute("BEGIN EXCLUSIVE")
    try:
        try:
            out = asyncio.run(server.call_tool("remember", {"text": "The user likes coffee.", "author": "user"}))
            text = " ".join(getattr(c, "text", "") for c in (out if isinstance(out, list) else [out]))
        except Exception as exc:                      # the SDK may raise the tool error instead of returning it
            text = str(exc)
    finally:
        holder.rollback()
        holder.close()
        m.close()
    assert "withheld" not in text, text
    assert ("busy" in text or "locked" in text) and ("retry" in text or "try again" in text), text
    assert str(tmp_path) not in text and db.name not in text


def test_the_mcp_server_on_a_damaged_store_names_a_remedy_and_not_the_path(tmp_path):
    """`veracium-mcp` started on a file that is not a store exits 1 with the closed line naming `veracium doctor` or a
    backup, never the path. `build_memory` is replaced by the store open alone (in a child process, so the entry's
    display hooks stay out of this one): the real one also builds the provider, whose SDK an extra-free lane lacks,
    and the start path's rendering is what is under test."""
    pytest.importorskip("mcp")
    junk = tmp_path / "junk.db"
    junk.write_bytes(b"this is not a database file, only text " * 8)
    code = ("import sys, veracium.mcp_server as M\n"
            "from veracium.store.sqlite import SqliteStore\n"
            "M.build_memory = lambda: SqliteStore(sys.argv[1])\n"
            "M.main([])")
    r = subprocess.run([sys.executable, "-c", code, str(junk)], capture_output=True, text=True, timeout=120,
                       stdin=subprocess.DEVNULL)
    assert r.returncode == 1, (r.returncode, r.stderr[-600:])
    assert "veracium doctor" in r.stderr or "backup" in r.stderr, r.stderr[-600:]
    assert str(tmp_path) not in r.stderr and junk.name not in r.stderr, r.stderr[-600:]
    assert "Traceback" not in r.stderr


def test_the_cause_chain_is_followed_only_through_sqlite_errors(tmp_path):
    """The store re-raises its lock refusal as a fresh sqlite3 error FROM SQLite's (0029 V-LOCK-REFUSAL-FORM): that
    chain is followed to the code. A defect that is not an sqlite3 error, or an sqlite3 error whose explicit cause is not
    one, gets no line (it re-raises as a defect)."""
    a = sqlite3.connect(tmp_path / "s.db", timeout=0)
    a.execute("CREATE TABLE t(x)")
    a.commit()
    a.execute("BEGIN IMMEDIATE")
    b = sqlite3.connect(tmp_path / "s.db", timeout=0)
    try:
        b.execute("BEGIN IMMEDIATE")
    except sqlite3.OperationalError as e:
        busy = e
    a.rollback()
    store_form = sqlite3.OperationalError("could not take the write lock (database is locked)")
    store_form.__cause__ = busy
    line = RL.closed_refusal_line(store_form)
    assert line is not None and "SQLITE_BUSY" in line and "retry" in line, line
    defect = RuntimeError("boom")
    defect.__cause__ = busy
    assert RL.closed_refusal_line(defect) is None
    odd = sqlite3.OperationalError("no code")
    odd.__cause__ = ValueError("not sqlite")
    assert RL.closed_refusal_line(odd) is None
