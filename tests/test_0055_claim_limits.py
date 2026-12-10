"""specs/0055 §8's stated limits, held by behaviour: round 1's R1-08 (queries are not screened, and the release claim
must say so beside itself) and round 2's R2-04 (the host's audit log keeps D3's source digest after `forget_user`); and v0.5.19's, an
undrawn character that Unicode does not class as a format character hides a key or a label.

Each test runs the limit itself, then reads the public statements that must carry it: a limit that stopped being true, or
a statement that stopped saying it, is red. Written for the review ledger (2026-12-10); the statements date from v0.4."""
from __future__ import annotations

import importlib.util
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent


def _helpers(name="veracium_0055_invariants_for_claims"):
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, ROOT / "tests" / "test_0055_invariants.py")
        m = importlib.util.module_from_spec(spec); sys.modules[name] = m; spec.loader.exec_module(m)
    return sys.modules[name]


T = _helpers()


def _statement(rel, start):
    """The one paragraph of a public document that opens with `start`, its line breaks read as spaces."""
    text = (ROOT / rel).read_text(encoding="utf-8")
    found = [" ".join(p.split()) for p in text.split("\n") if p.lstrip("- ").startswith(start)]
    assert len(found) == 1, (rel, start, len(found))
    return found[0]


def test_a_query_reaches_the_provider_unscreened_is_not_stored_and_the_claim_says_so(tmp_path):
    stub = T.Stub()
    mem = T._mem(tmp_path, llm=stub)
    T._seed_edge(mem)
    stub.prompts.clear()
    mem.answer("u", "does the key " + T.V.AWS_ID + " still work?")
    mem.close()
    assert any(T.V.AWS_ID in p for _role, p in stub.prompts)                  # the limit: the query is not screened
    assert T.V.AWS_ID not in T._dump(str(tmp_path / "m.db"))                  # and it is not stored
    claim = _statement("CHANGELOG.md", "**New memory writes no longer store credential-shaped text.**")
    assert "Not covered: a `recall` or `answer` query, which still reaches the answer model and the embedder" in claim
    assert "`export_memory`, which copies a store as it is" in claim          # the export exception, in the same paragraph
    assert "A `recall` or `answer` query (not stored; it still reaches the answer model and the embedder)" \
        in _statement("docs/api.md", "**Not covered.**")


def test_forgetting_a_user_removes_the_rows_and_not_the_audit_logs_digest_and_the_claim_says_so(tmp_path):
    log = tmp_path / "audit.jsonl"
    mem = T._mem(tmp_path, audit=T.AuditLog(log))
    edge = T._seed_edge(mem)
    T._plant(str(tmp_path / "m.db"), edge.id, source_id=T.V.DBURL)            # a legacy shaped source, as D3 allows
    mem.revoke_source("u", None, T.V.DBURL, "policy")
    history = mem.source_revocations("u")["history"]
    assert len(history) == 1
    digest = history[0]["identity_digest"]
    assert digest and digest in log.read_text(encoding="utf-8")
    mem.forget("u")
    assert mem.source_revocations("u")["history"] == []
    mem.close()
    assert digest not in T._dump(str(tmp_path / "m.db"))                      # every row of the user is gone
    after = log.read_text(encoding="utf-8")
    assert digest in after and T.V.DBURL not in after                         # the host's log keeps the digest, never the value
    claim = _statement("CHANGELOG.md", "**New memory writes no longer store credential-shaped text.**")
    assert "Forgetting a user removes the user's rows from the store. It does not remove the host's audit log" in claim


@pytest.mark.parametrize("ch, caught", [("​", True), ("­", True), ("️", False), ("͏", False), ("ㅤ", False)],
                         ids=["U+200B", "U+00AD", "U+FE0F", "U+034F", "U+3164"])
def test_an_undrawn_character_outside_cf_hides_a_key_and_a_label_never_a_value_and_the_claim_says_so(ch, caught):
    """§4a's limit (v0.5.19, research's finding of 2026-12-10). RED when the screen changes its view of these characters
    (then the text must change with it), or when the public list drops the limit."""
    from veracium import credentials
    key = T.V.AWS_ID
    found = lambda text: bool(credentials.mask(text)[1])
    assert found("key " + key[:8] + ch + key[8:]) is caught
    assert found("pass" + ch + "word: hunter2") is caught
    assert found("password: hun" + ch + "ter2")                                # inside the value it is still withheld
    assert "split by an invisible character that Unicode does not class as a format character" \
        in _statement("docs/api.md", "**Not covered.**")
