"""Independent 0055 R4 checks of accepted behavior, expected to expose gaps at the pin.

Run with REVIEW_PIN=/absolute/extracted/tree <venv>/bin/python -B -m pytest
    -q --assert=plain --tb=short -p no:randomly test_review_obligations.py
Only synthetic, runtime-assembled fixture values are used.
"""
from pathlib import Path
import asyncio
import contextlib
import io
import json
import os
import sqlite3
import sys
import traceback

import pytest

PIN = Path(os.environ['REVIEW_PIN']).resolve()
sys.path[:0] = [str(PIN / 'src'), str(PIN / 'tests')]
import test_0055_invariants as T
from veracium import Memory, MemoryConfig, cli
from veracium import compile as WC
from veracium import credential_finder as CF
from veracium import credentials as C
from veracium.diagnostics import DiagnosticsConfig, Reporter
from veracium.mcp_server import build_server
from veracium.schema import Episode, Provenance, EvidenceAuthor


@pytest.mark.parametrize('field', ['event_type', 'evidence_ref'])
@pytest.mark.parametrize('form', ['str', 'bytes'])
def test_r4_01_identifiers_are_rejected_before_conversion(tmp_path, field, form):
    calls = []
    def llm(*args, **kwargs):
        calls.append(1)
        return 'not structured output'
    m = T._mem(tmp_path, llm=llm)
    before = T._dump(str(tmp_path/'m.db'))
    value = T.V.GH if form == 'str' else T.V.GH.encode()
    refused = False
    try:
        try:
            m.remember('u', 'Ordinary event', **{field: value})
        except C.CredentialRefused:
            refused = True
        except (TypeError, ValueError):
            refused = form == 'bytes'  # invalid-type refusal need not use the shaped-string exception
        after = T._dump(str(tmp_path/'m.db'))
        assert refused and not calls and before == after, 'identifier reached provider or storage'
    finally:
        m.close()


@pytest.mark.parametrize('shaped', [False, True], ids=['ordinary-control', 'legacy-shaped'])
@pytest.mark.parametrize('surface', ['library', 'mcp', 'adapter'])
def test_r4_02_fresh_legacy_wiki_is_masked_on_read(tmp_path, shaped, surface):
    stub = T.Stub()
    m = Memory(llm=stub, config=MemoryConfig(db_path=str(tmp_path/'m.db'), wiki_recompile_after_writes=100))
    try:
        T._seed_edge(m)
        WC.compile_wiki(m.store, stub, 'u', m.config.relations)
        row = m.store.get_wiki('u')
        marker = T.V.GH if shaped else 'ordinary-cache-control'
        old_body = row[0].split('\n', 1)[0]+'\nDenver archive '+marker
        m.store._conn.execute('UPDATE wiki SET text=? WHERE user_id=?', (old_body, 'u'))
        m.store._conn.commit()
        assert not WC.needs_recompile(m.store, 'u', 100, m.config.relations)
        calls_before = len(stub.prompts)
        if surface == 'library':
            out = m.recall('u', 'Denver').context
        elif surface == 'mcp':
            out = str(asyncio.run(build_server(m, default_user='u', capability='direct').call_tool('recall', {'query':'Denver'})))
        else:
            from veracium.adapters._surface import Binding
            out = str(Binding(m, user_id='u', capability='direct').call('recall', {'query':'Denver'}))
        assert len(stub.prompts) == calls_before, 'fixture unexpectedly recompiled'
        assert m.store.get_wiki('u')[0] == old_body, 'read unexpectedly changed storage'
        if shaped:
            assert marker not in out, 'legacy cached body reaches the outward result'
        else:
            assert marker in out, 'control cache was not rendered'
    finally:
        m.close()


@pytest.mark.parametrize('shaped', [False, True], ids=['ordinary-control', 'legacy-shaped'])
def test_r4_03_find_facts_uses_safe_locators(tmp_path, shaped):
    m = T._mem(tmp_path)
    try:
        e = T._seed_edge(m)
        rid = 'e-'+(T.V.GH if shaped else 'ordinary-record-control')
        doc = json.loads(m.store._conn.execute('SELECT json FROM edges WHERE id=?', (e.id,)).fetchone()[0])
        doc['id'] = rid
        m.store._conn.execute('UPDATE edges SET id=?, json=? WHERE id=?', (rid, json.dumps(doc), e.id))
        m.store._conn.execute('UPDATE edge_event SET edge_id=?, state=? WHERE edge_id=?', (rid, json.dumps(doc), e.id))
        m.store._conn.commit()
        out = str(asyncio.run(build_server(m, default_user='u', capability='direct').call_tool('find_facts', {'query':'Denver'})))
        if shaped:
            assert T.V.GH not in out, 'stored shaped identifier reaches the model-facing result'
        else:
            assert rid in out, 'ordinary record id not preserved'
    finally:
        m.close()


@pytest.mark.parametrize('shaped', [False, True], ids=['ordinary-control', 'import-shaped'])
def test_r4_03_early_import_refusal_uses_safe_locators(tmp_path, shaped):
    path, _ = T._export_with(tmp_path)
    docs = [json.loads(line) for line in path.read_text().splitlines()]
    rid = 'e-'+(T.V.GH if shaped else 'ordinary-import-control')
    for d in docs:
        if d.get('record') == 'edge':
            d['id'] = rid
            d['provenance']['record_kind'] = 'procedural'
    path.write_text(''.join(json.dumps(d)+'\n' for d in docs))
    m = T._mem(tmp_path, 'target')
    try:
        r = m.import_memory(str(path))
        assert r['procedural_refused'] == 1 and r['edges'] == 0
        if shaped:
            assert T.V.GH not in json.dumps(r), 'early refusal carries the unscreened record id'
        else:
            assert rid in json.dumps(r), 'ordinary refusal id not preserved'
    finally:
        m.close()


@pytest.mark.parametrize('carrier,field', [
    ('edges','invalidation_reason'), ('edge_event','invalidation_reason'),
    ('episodes','kind'), ('episodes','retired_reason'),
    ('episode_event','kind'), ('episode_event','retired_reason'),
])
def test_r4_04_finder_covers_legacy_text_carriers(tmp_path, carrier, field):
    m = T._mem(tmp_path)
    try:
        T._seed_edge(m)
        ep = Episode(id='ep-review', user_id='u', date='2026-11-24', summary='Ordinary episode',
                     provenance=Provenance(author_of_evidence=EvidenceAuthor.USER, evidence_ref='ev-review'))
        m.store.add_episode(ep)
        if carrier == 'episode_event':
            m.redact('u', episode_id=ep.id, reason='operator_policy')
        assert not CF.scan(m.store, 'u'), 'control unexpectedly contains a match'
        col = 'state' if carrier.endswith('_event') else 'json'
        records = m.store._conn.execute(f'SELECT rowid, {col} FROM {carrier}').fetchall()
        changed = False
        for rowid, text in records:
            try:
                doc = json.loads(text)
            except (TypeError, ValueError):
                continue
            if not isinstance(doc, dict):
                continue
            doc[field] = T.V.GH
            m.store._conn.execute(f'UPDATE {carrier} SET {col}=? WHERE rowid=?', (json.dumps(doc), rowid))
            changed = True
            break
        m.store._conn.commit()
        assert changed, 'fixture did not create the intended historical carrier'
        assert T.V.GH in T._dump(str(tmp_path/'m.db'))
        assert CF.scan(m.store, 'u'), 'finder reports no match in an enumerated legacy text carrier'
    finally:
        m.close()


def test_r4_05_cli_formats_pydantic_errors_without_input(tmp_path):
    path, _ = T._export_with(tmp_path)
    marker = 'REVIEW_CANARY_01'
    docs = [json.loads(line) for line in path.read_text().splitlines()]
    for d in docs:
        if d.get('record') == 'edge':
            d['provenance']['confidence'] = marker
    path.write_text(''.join(json.dumps(d)+'\n' for d in docs))
    captured = io.StringIO()
    shown = ''
    with contextlib.redirect_stdout(captured), contextlib.redirect_stderr(captured):
        try:
            cli.main(['import','--db',str(tmp_path/'target.db'),str(path)])
        except Exception as exc:
            assert type(exc).__name__ == 'ValidationError'
            shown = ''.join(traceback.format_exception(exc))
    assert shown, 'fixture did not reach the expected validation failure'
    assert marker not in shown+captured.getvalue(), 'CLI traceback still renders the caller input'


def test_r4_06_log_tail_is_screened_before_truncation(tmp_path):
    path = tmp_path/'legacy.log'
    path.write_text('old message '+T.V.GH+'\n')
    reporter = Reporter(DiagnosticsConfig(log_path=str(path), redact=False))
    full = reporter.log_tail(1000)
    assert T.V.GH not in full and 'credential withheld' in full
    tail = reporter.log_tail(20)
    assert T.V.GH[-16:] not in tail, 'truncation removed the recognition prefix before screening'
