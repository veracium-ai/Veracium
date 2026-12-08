"""R390 (Quentin 2026-12-07, "Do --direct for veracium remember"): `veracium remember --direct` declares that the event
came straight from the user (specs/0011 §4d, EvidenceContext.direct()); without it the CLI declares nothing and the
write floors to derived(third_party). Cells, each through the CLI's own main():
- the floor: no option -> derived_from third_party, absent from the briefing, listed as an unverified claim on a query;
- --direct -> derived_from None, in the briefing, a plain fact on a query (the user's own);
- --direct with --derived-from -> refused by the parser (two declarations of one fact), exit 2, nothing written;
- --dry-run --direct -> the reported new edge carries derived_from None (the declaration reaches the dry run's ingest).
Mutants: `context` not passed to Memory.remember (the --direct cell); not passed to the dry run (the dry-run cell); the
mutually exclusive group removed (the refusal cell); --direct defaulting on (the floor cell).
"""
import json
import os

import pytest

import veracium.cli as cli
from veracium import Memory, MemoryConfig
from veracium.cli import main as cli_main


class Fake:
    def __init__(self, payload):
        self.payload = payload

    def __call__(self, prompt, **kw):
        return json.dumps(self.payload)


PORTO = {"triples": [{"subject": "user", "relation": "lives_in", "object": "Porto", "volatility": "durable"}],
         "episode": "The user moved to Porto."}


@pytest.fixture
def fake_llm(monkeypatch):
    monkeypatch.setattr(cli, "_build_llm", lambda *a, **k: Fake(PORTO))


def _edges(db):
    m = Memory(llm=Fake(PORTO), config=MemoryConfig(db_path=db))
    try:
        return [e.model_dump(mode="json") for e in m.store.edges("ida", active_only=False)]
    finally:
        m.close()


def _recall(capsys, db, *query):
    assert cli_main(["recall", "--user", "ida", "--db", db, *query]) == 0
    return capsys.readouterr().out


def test_without_an_option_a_cli_write_is_the_floor(tmp_path, capsys, fake_llm):
    db = str(tmp_path / "s.db")
    assert cli_main(["remember", "--user", "ida", "--db", db, "I moved to Porto"]) == 0
    capsys.readouterr()
    edges = _edges(db)
    assert edges and all(e["provenance"]["derived_from"] == "third_party" for e in edges)
    assert "Porto" not in _recall(capsys, db)
    out = _recall(capsys, db, "where does the user live")
    assert "UNVERIFIED THIRD-PARTY CLAIMS" in out and "Porto" in out


def test_direct_stores_the_users_own_words(tmp_path, capsys, fake_llm):
    db = str(tmp_path / "s.db")
    assert cli_main(["remember", "--user", "ida", "--db", db, "--direct", "I moved to Porto"]) == 0
    capsys.readouterr()
    edges = _edges(db)
    assert edges and all(e["provenance"]["derived_from"] is None for e in edges)
    assert "Porto" in _recall(capsys, db)
    out = _recall(capsys, db, "where does the user live")
    assert "Porto" in out and "UNVERIFIED THIRD-PARTY CLAIMS" not in out


def test_direct_with_derived_from_is_refused_and_writes_nothing(tmp_path, capsys, fake_llm):
    db = str(tmp_path / "s.db")
    with pytest.raises(SystemExit) as ex:
        cli_main(["remember", "--user", "ida", "--db", db, "--direct", "--derived-from", "third_party", "x"])
    assert ex.value.code == 2
    assert "two arguments that exclude each other" in capsys.readouterr().err      # 0055's closed parser wording
    assert not os.path.exists(db)


def test_a_dry_run_carries_the_declaration(tmp_path, capsys, fake_llm):
    db = str(tmp_path / "s.db")
    for flags, want in (([], "third_party"), (["--direct"], None)):
        assert cli_main(["remember", "--user", "ida", "--db", db, "--dry-run", "--json", *flags, "I moved to Porto"]) == 0
        rep = json.loads(capsys.readouterr().out)
        assert rep["new_edges"], rep
        assert all(e["provenance.derived_from"] == want for e in rep["new_edges"]), (flags, rep["new_edges"])
    assert _edges(db) == [] if os.path.exists(db) else True       # a dry run writes nothing
