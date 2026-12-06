"""specs/0031 v23.13, V-NO-DATE-ARG (amendment `0031/served-date-removed`; the owner's ruling R362, 2026-12-06): no MCP
tool schema and no 0053 adapter's presented tool has a `date` parameter, and a served `remember` or `record_procedure`
call that passes an extra `date` stores exactly what the same call without it stores (the server's date).

The finding: research's free-roam lane, 13 of 13 runs, a served agent passing the date the text MENTIONS, with a guessed
year (`date="2024-12-16"` on 2026-12-06), as the EVENT date. The episode, the edge's observed_at and valid_from, and
extraction's DATE CONTEXT were all two years back, and the agent then told the user the wrong year. Red at 2a3a498a.

Mutants the invariant names, each killed by a cell here: `date` re-added to either tool's schema (the schema cell); an
adapter forwarding a model-passed `date` (the adapter cells); a served handler reading `date` from the call's extra
arguments (the MCP cells)."""
import asyncio
import json
from datetime import datetime, timezone

import pytest

from veracium import EvidenceAuthor, EvidenceContext, Memory, MemoryConfig
from veracium import mcp_server as M

U = "alice"
PAST = "2024-12-16"
SERVED_DATED = ("remember", "record_procedure")      # the two served tools that carried `date` at 2a3a498a
CALLS = {"remember": {"text": "The user has a dentist appointment on December 16.", "author": "user"},
         "record_procedure": {"summary": "The user stretches before every run.", "basis": "stated"}}


@pytest.fixture(autouse=True)
def _needs_the_mcp_sdk():
    pytest.importorskip("mcp")


def _fake_llm(prompts):
    def llm(prompt, *, system=None, role="compile", json_schema=None):
        prompts.append(prompt)
        return json.dumps({"triples": [{"subject": "user", "relation": "has_appointment",
                                        "object": "dentist on December 16", "volatility": "transient"}],
                           "episode": "The user has a dentist appointment on December 16."})
    return llm


def _mem(path, prompts):
    path.mkdir(parents=True, exist_ok=True)
    return Memory(llm=_fake_llm(prompts),
                  config=MemoryConfig(db_path=str(path / "v.db"), require_source_id=False,
                                      wiki_recompile_after_writes=0))


def _over_mcp(m, tool, args):
    out = asyncio.run(M.build_server(m, default_user=U, capability="direct").call_tool(tool, args))
    return json.loads(out[0].text)


def _through_adapter(m, tool, args):
    from veracium.adapters._surface import Binding
    return Binding(m, user_id=U, capability="direct").call(tool, args)


def _stored(m, prompts):
    """What a write left: every episode's date, every edge's observed_at and valid_from (the dates V-NO-DATE-ARG names),
    and the DATE CONTEXT line extraction was given."""
    eps = sorted(e.date for e in m.store.episodes(U))
    # the DATE each record carries (an undated write also records the time of day, which differs run to run)
    edges = sorted((str(e.provenance.observed_at)[:10], str(e.valid_from)[:10])
                   for e in m.store.edges(U, active_only=False))
    ctx = [p.split("DATE CONTEXT", 1)[1].splitlines()[0] for p in prompts if "DATE CONTEXT" in p]
    return {"episodes": eps, "edges": edges, "date_context": ctx}


def test_no_served_or_adapter_schema_has_a_date(tmp_path):
    """V-NO-DATE-ARG, by schema: the built server's `list_tools` and the adapters' presented tools (one reflection,
    `served_tools`, which every 0053 adapter presents) have no `date` anywhere. Mutant: `date` re-added to a schema."""
    from veracium.adapters._surface import served_tools
    m = _mem(tmp_path, [])
    mcp_tools = {t.name: t.inputSchema.get("properties", {}) for t in
                 asyncio.run(M.build_server(m, capability="direct").list_tools())}
    adapter_tools = {t.name: t.parameters.get("properties", {}) for t in served_tools(m, capability="direct")}
    for surface in (mcp_tools, adapter_tools):
        assert set(SERVED_DATED) <= set(surface)
        assert not [name for name, props in surface.items() if "date" in props], surface.keys()


@pytest.mark.parametrize("surface", [_over_mcp, _through_adapter], ids=["mcp", "adapter"])
@pytest.mark.parametrize("tool", SERVED_DATED)
def test_an_extra_date_stores_what_the_call_without_it_stores(tmp_path, surface, tool):
    """V-NO-DATE-ARG, by behaviour, the finding's own call: with `date=2024-12-16` the stored dates and the DATE CONTEXT
    equal those of the same call without it, and nothing stored is 2024-12-16. Mutants: a served handler or an adapter
    forwarding the model's `date`."""
    got = {}
    for label, extra in (("without", {}), ("with", {"date": PAST})):
        prompts = []
        m = _mem(tmp_path / label, prompts)
        out = surface(m, tool, {**CALLS[tool], **extra})
        assert out.get("ok", True) is not False, out
        got[label] = _stored(m, prompts)
        m.close()
    assert got["with"]["edges"], got              # the call wrote: the comparison is not vacuous
    assert got["with"] == got["without"], got
    assert PAST not in json.dumps(got["with"]), got


def test_the_library_keeps_date_for_host_backfill(tmp_path):
    """The control: a HOST's dated write through the library still stores its date (R362 keeps the backfill path),
    for both write verbs."""
    m = _mem(tmp_path, [])
    m.remember(U, "The user moved to Denver.", date=PAST)
    m.record_procedure(U, "The user stretches before every run.", author=EvidenceAuthor.USER,
                       context=EvidenceContext.direct(basis="stated"),
                       when=datetime(2024, 12, 16, tzinfo=timezone.utc))
    assert [e.date for e in m.store.episodes(U)] == [PAST]
    dates = [str(e.provenance.observed_at)[:10] for e in m.store.edges(U, active_only=False)]
    assert dates and set(dates) == {PAST}, dates
    m.close()


def test_the_host_side_helper_keeps_its_date_keyword(tmp_path):
    """The amendment keeps `remember_impl`'s `date` for a host calling it directly; only the served tool lost it."""
    m = _mem(tmp_path, [])
    M.remember_impl(m, U, "The user moved to Denver.", author="user", date=PAST, capability="direct")
    assert [e.date for e in m.store.episodes(U)] == [PAST]
    m.close()
