"""Every `Provenance` field of a consolidation output has its own rule (0002's retrospective, the class close).

The 0.4.4 hotfix (`ea2e1ab`) and the three fixes after it each repaired fields of one construction: *copy the first
input's provenance, then override some fields*. Nine fields were found that way across four fixes. Research's
retrospective probe (2026-12-05) measured a tenth, `call_path`: a summary no agent wrote carried `mcp_direct` whenever
its first input was an agent-written dispute audit episode, and that kept the store's export at format 15. Reading the
derivation for this change found three more fields still taken from the first input (`record_kind`, `basis`,
`producer`) and one override whose else-branch still was (`derived_from`, when no input is third-party).

The close is structural, not per field: the store builds the output, never copying `inputs[0]`. Every `Provenance`
field is COMPUTED by its rule or ABSENT (left at its None default), and the store refuses to build an output otherwise.
`record_kind` and `basis` are ABSENT: the output is an episode, and specs/0037 says an episode's procedural stamp is
always absent (only the two producers of V-TWO-PRODUCERS stamp `procedural`). A first version of this fix carried an
input's stamp forward, making consolidation a third producer; 0037's producer sweep refused it. So:
  * the table and the absent set together name exactly the model's fields, disjointly (a field added later fails here
    until it is classified), and an absent field defaults to None;
  * the output is a function of the input SET: every rotation of the inputs gives the same provenance;
  * each field's value is the rule's, on input sets where the first input's value differs from the rule's for
    every field (so a rule replaced by "inherit from the first input" is caught for each field);
  * end to end, through `consolidate()`, an agent-written first input no longer reaches the output's `call_path`,
    and the export after consolidation is no longer stamped format 15.
"""

import json
import tempfile
from datetime import datetime, timedelta, timezone

import pytest

from veracium import Memory, MemoryConfig
from veracium.authority import effective
from veracium.lifecycle import consolidate
from veracium.schema import (ConfirmationCallPath, Disclosure, Episode, EvidenceAuthor,
                             Provenance)
from veracium.store import sqlite as _sqlite

T0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
OP = "op-fields"


def _ep(i, **prov):
    prov.setdefault("evidence_ref", f"ref{i}")
    return Episode(id=f"ep{i}", user_id="u", date=f"2025-0{i + 1}-01", summary=f"s{i}",
                   provenance=Provenance(**prov))


def _set_declarative_first():
    """The first input differs from the whole-set rule on every field except `producer` (which the validator lets
    a non-procedural record hold only as None); `_set_procedural_first` covers `producer`."""
    return [
        _ep(0, author_of_evidence=EvidenceAuthor.USER, derived_from=EvidenceAuthor.USER,
            observed_at=T0, disclosure=Disclosure.MENTIONABLE, confidence=0.95,
            source_id="sA", origin="oA", call_path=ConfirmationCallPath.MCP_DIRECT),
        _ep(1, author_of_evidence=EvidenceAuthor.ASSISTANT, observed_at=T0 + timedelta(days=3),
            disclosure=Disclosure.USE_ONLY, confidence=0.5, source_id="sB"),
        _ep(2, author_of_evidence=EvidenceAuthor.SYSTEM, observed_at=T0 + timedelta(days=1),
            disclosure=Disclosure.QUARANTINED, confidence=0.7,
            record_kind="procedural", basis="observed", producer="extractor"),
    ]


def _set_procedural_first():
    return [
        _ep(0, author_of_evidence=EvidenceAuthor.USER, observed_at=T0, confidence=0.9,
            record_kind="procedural", basis="stated", producer="host",
            call_path=ConfirmationCallPath.ADAPTER_DIRECT),
        _ep(1, author_of_evidence=EvidenceAuthor.THIRD_PARTY, observed_at=T0 + timedelta(days=2),
            disclosure=Disclosure.USE_ONLY, confidence=0.6, basis="observed"),
        _ep(2, author_of_evidence=EvidenceAuthor.USER, observed_at=T0 + timedelta(days=1), confidence=0.8),
    ]


def _derive(inputs):
    # the store method reads nothing from `self`; it is called unbound so the rule is tested without a database
    prov, _start, _end = _sqlite.SqliteStore._derive_output_metadata(None, inputs, OP)
    return prov


EXPECTED = {
    "declarative-first": {
        "author_of_evidence": EvidenceAuthor.SYSTEM, "evidence_ref": OP,
        "observed_at": T0 + timedelta(days=3), "disclosure": Disclosure.QUARANTINED, "confidence": 0.5,
        "derived_from": EvidenceAuthor.ASSISTANT, "source_id": None, "origin": None,
        "record_kind": None, "basis": None, "producer": None, "call_path": None},
    "procedural-first": {
        "author_of_evidence": EvidenceAuthor.SYSTEM, "evidence_ref": OP,
        "observed_at": T0 + timedelta(days=2), "disclosure": Disclosure.USE_ONLY, "confidence": 0.6,
        "derived_from": EvidenceAuthor.THIRD_PARTY, "source_id": None, "origin": None,
        "record_kind": None, "basis": None, "producer": None, "call_path": None},
}
SETS = {"declarative-first": _set_declarative_first, "procedural-first": _set_procedural_first}


def test_every_field_is_classified_computed_or_absent():
    """The enumeration: a `Provenance` field that is neither computed nor absent fails here, and the derivation refuses
    to build an output, rather than the field travelling by default."""
    rules, absent = set(_sqlite._OUTPUT_PROVENANCE_RULES), set(_sqlite._OUTPUT_PROVENANCE_ABSENT)
    assert rules | absent == set(Provenance.model_fields) and not rules & absent
    assert absent == {"record_kind", "basis", "producer", "call_path"}
    assert all(Provenance.model_fields[f].default is None for f in absent)
    assert set(EXPECTED["declarative-first"]) == set(Provenance.model_fields), "this test's table is stale"


def test_an_unclassified_field_refuses_construction(monkeypatch):
    rules = dict(_sqlite._OUTPUT_PROVENANCE_RULES)
    rules.pop("confidence")
    monkeypatch.setattr(_sqlite, "_OUTPUT_PROVENANCE_RULES", rules)
    with pytest.raises(RuntimeError, match="unclassified field.*confidence"):
        _derive(_set_declarative_first())


def test_a_procedural_stamp_put_back_in_the_table_refuses_construction(monkeypatch):
    """The third-producer guard: a rule for an ABSENT field (here record_kind, carrying an input's stamp forward, the
    first version of this fix) is refused at construction, not only by 0037's syntactic sweep."""
    rules = dict(_sqlite._OUTPUT_PROVENANCE_RULES)
    rules["record_kind"] = lambda inputs, op: ("procedural" if any(e.provenance.procedural for e in inputs) else None)
    monkeypatch.setattr(_sqlite, "_OUTPUT_PROVENANCE_RULES", rules)
    with pytest.raises(RuntimeError, match="both computed and absent.*record_kind"):
        _derive(_set_procedural_first())


def test_an_absent_field_with_a_non_none_default_refuses_construction(monkeypatch):
    monkeypatch.setattr(_sqlite, "_OUTPUT_PROVENANCE_ABSENT", _sqlite._OUTPUT_PROVENANCE_ABSENT | {"confidence"})
    rules = dict(_sqlite._OUTPUT_PROVENANCE_RULES)
    rules.pop("confidence")
    monkeypatch.setattr(_sqlite, "_OUTPUT_PROVENANCE_RULES", rules)
    with pytest.raises(RuntimeError, match="default is not None.*confidence"):
        _derive(_set_declarative_first())


@pytest.mark.parametrize("name", sorted(SETS))
def test_every_field_is_its_rule_not_the_first_inputs(name):
    inputs = SETS[name]()
    got = _derive(inputs)
    first = inputs[0].provenance
    for field, want in EXPECTED[name].items():
        assert getattr(got, field) == want, f"{name}: {field}={getattr(got, field)!r}, rule says {want!r}"


def test_the_data_covers_every_field():
    """The precondition that gives the test above its power: for EVERY field, some set's first input disagrees with
    the rule, so a rule replaced by "inherit from inputs[0]" changes an asserted value."""
    covered = {f for name, make in SETS.items() for f in EXPECTED[name]
               if getattr(make()[0].provenance, f) != EXPECTED[name][f]}
    assert covered == set(Provenance.model_fields), sorted(set(Provenance.model_fields) - covered)


@pytest.mark.parametrize("name", sorted(SETS))
def test_the_output_is_a_function_of_the_set_not_its_order(name):
    inputs = SETS[name]()
    outs = {_derive(inputs[k:] + inputs[:k]).model_dump_json() for k in range(len(inputs))}
    outs |= {_derive(list(reversed(inputs))).model_dump_json()}
    assert len(outs) == 1, outs


@pytest.mark.parametrize("name", sorted(SETS))
def test_the_outputs_effective_trust_is_the_whole_set_minimum(name):
    """`derived_from` is chosen so that the output's capped authority (authority.effective) is the minimum over the
    inputs, never above SYSTEM's own rung: the N9b floor stated on the rung order, not only on THIRD_PARTY."""
    inputs = SETS[name]()
    got = _derive(inputs)
    floor = min([effective(EvidenceAuthor.SYSTEM, None)]
                + [effective(e.provenance.author_of_evidence, e.provenance.derived_from) for e in inputs])
    assert effective(got.author_of_evidence, got.derived_from) == floor


def test_no_inputs_gives_the_store_authored_defaults():
    got = _derive([])
    assert (got.author_of_evidence, got.evidence_ref, got.derived_from, got.call_path, got.record_kind) == (
        EvidenceAuthor.SYSTEM, OP, None, None, None)


# ---- end to end: research's probe, as a regression ------------------------------------------------------------

class _Compactor:
    def __call__(self, prompt, *, system=None, role="compile", json_schema=None):
        return json.dumps({"records": [{"date": "2020-01-01", "summary": "a consolidated summary"}]})


def _consolidated_store(first_call_path):
    d = tempfile.mkdtemp()
    cfg = MemoryConfig(db_path=f"{d}/x.db", wiki_recompile_after_writes=0)
    mem = Memory(llm=_Compactor(), config=cfg)
    old = (datetime.now(timezone.utc) - timedelta(days=400)).date().isoformat()
    for i in range(8):
        mem.store.add_episode(Episode(
            id=f"ep{i}", user_id="u", date=old, summary=f"episode {i}",
            provenance=Provenance(author_of_evidence=EvidenceAuthor.USER, evidence_ref=f"ref{i}",
                                  call_path=first_call_path if i == 0 else None)))
    result = consolidate(mem.store, _Compactor(), "u", cfg)
    assert result["consolidated"] > 0, f"consolidation did not run: {result}"
    return mem


def test_an_agent_written_first_input_does_not_reach_the_summary():
    mem = _consolidated_store(ConfirmationCallPath.MCP_DIRECT)
    eps = mem.store.episodes("u")
    outputs = [e for e in eps if e.lineage]
    assert outputs, "precondition: a consolidation output exists"
    assert all(e.provenance.call_path is None for e in outputs), [e.provenance for e in outputs]
    # the observable effect: no episode left carries a call path, so the export is not held at the call-path era
    assert not any(e.provenance.call_path is not None for e in eps), "precondition: the input was consolidated away"
    from veracium import portability
    path = f"{tempfile.mkdtemp()}/export.jsonl"
    portability.export_memory(mem.store, "u", path)
    with open(path) as f:
        header = json.loads(f.readline())
    assert header["kind"] == "veracium-export"
    assert header["version"] < portability._CALL_PATH_VERSION, header


def test_the_export_control_an_unconsolidated_agent_episode_still_stamps_15():
    """The control for the test above: the version check can fire. A store still holding the agent-written episode
    exports at the call-path era."""
    d = tempfile.mkdtemp()
    mem = Memory(llm=_Compactor(), config=MemoryConfig(db_path=f"{d}/x.db", wiki_recompile_after_writes=0))
    mem.store.add_episode(Episode(id="ep0", user_id="u", date="2025-01-01", summary="s", provenance=Provenance(
        author_of_evidence=EvidenceAuthor.USER, evidence_ref="r", call_path=ConfirmationCallPath.MCP_DIRECT)))
    from veracium import portability
    path = f"{d}/export.jsonl"
    portability.export_memory(mem.store, "u", path)
    with open(path) as f:
        assert json.loads(f.readline())["version"] == portability._CALL_PATH_VERSION
