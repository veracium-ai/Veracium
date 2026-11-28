"""Independent regression obligations for 0055 round 5.

Run with REVIEW_PIN pointing at the supplied whole source. Synthetic values are
assembled by the package's vectors; no real credentials or external services.
Failures assert the required behavior, so the supplied pin is expected to fail.
"""
from __future__ import annotations

import asyncio
from enum import Enum
import importlib.util
import json
import os
from pathlib import Path
import sys
import traceback

import pytest

ROOT = Path(os.environ["REVIEW_PIN"]).resolve()
sys.path.insert(0, str(ROOT / "src"))
SPEC = importlib.util.spec_from_file_location("round5_invariants", ROOT / "tests/test_0055_invariants.py")
T = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = T
SPEC.loader.exec_module(T)
from veracium import EvidenceContext, credentials as C, cli
from veracium.adapters._surface import Binding
from veracium.audit import AuditLog
from veracium import mcp_server as MCP
from veracium.diagnostics import DiagnosticsConfig, Reporter


def _has_canary(value):
    return T.V.GH in json.dumps(value, default=lambda x: x.model_dump() if hasattr(x, "model_dump") else str(x))


def _export_key(tmp_path, key, *, unknown=False):
    path, eid = T._export_with(tmp_path)
    docs = [json.loads(line) for line in path.read_text().splitlines()]
    for doc in docs:
        if doc.get("id") == eid:
            if unknown:
                doc[key] = T.V.GH
            else:
                doc["outcome_counts"] = {key: 1}
    path.write_text("".join(json.dumps(doc) + "\n" for doc in docs))
    return path, eid


@pytest.mark.parametrize("mode", ["plain", "restore", "restore_withhold"])
def test_r5_01_import_mapping_key_is_screened(tmp_path, mode):
    path, _ = _export_key(tmp_path, T.V.GH)
    m = T._mem(tmp_path, "dst")
    opts = {"user_id": "v"} if mode == "plain" else {"restore": True, "withhold_credentials": mode == "restore_withhold"}
    try:
        try:
            m.import_memory(str(path), **opts)
        except C.CredentialRefused:
            pass
        except Exception as exc:
            # Import's own refusal is a ValueError, not CredentialRefused.
            from veracium.portability import CredentialImportRefused
            if not isinstance(exc, CredentialImportRefused):
                raise
        clean = T.V.GH not in T._dump(str(tmp_path / "dst.db"))
        assert clean, "new import mapping key survived admission"
    finally:
        m.close()


def test_r5_01_store_guard_checks_new_mapping_keys(tmp_path):
    m = T._mem(tmp_path)
    try:
        edge = T._seed_edge(m)
        incoming = edge.model_copy(update={"outcome_counts": {T.V.GH: 1}})
        try:
            m.store.add_edge(incoming)
        except C.CredentialRefused:
            pass
        clean = T.V.GH not in T._dump(str(tmp_path / "m.db"))
        assert clean, "new key passed the store guard"
    finally:
        m.close()


@pytest.mark.parametrize("surface", ["adapter", "mcp"])
def test_r5_03_dispute_masks_stored_relation(tmp_path, surface):
    m = T._mem(tmp_path)
    try:
        edge = T._seed_edge(m)
        con = m.store._conn
        doc = json.loads(con.execute("SELECT json FROM edges WHERE id=?", (edge.id,)).fetchone()[0])
        doc["relation"] = T.V.GH
        con.execute("UPDATE edges SET relation=?,json=? WHERE id=?", (T.V.GH, json.dumps(doc), edge.id))
        con.execute("UPDATE edge_event SET state=? WHERE edge_id=?", (json.dumps(doc), edge.id))
        con.commit()
        if surface == "adapter":
            result = Binding(m, user_id="u", capability="direct").call("dispute_fact", {"edge_id": edge.id})
            assert "disputed" in result, "must exercise the successful operation"
        else:
            result = asyncio.run(MCP.build_server(m, default_user="u", capability="direct").call_tool("dispute_fact", {"edge_id": edge.id}))
            assert "disputed" in json.dumps(result, default=str), "must exercise the successful operation"
        safe = not _has_canary(result)
        assert safe, "successful dispute returned stored relation text unmasked"
    finally:
        m.close()


def test_r5_02_refusal_field_path_cannot_echo_mapping_key(tmp_path):
    path, _ = _export_key(tmp_path, T.V.GH, unknown=True)
    audit = tmp_path / "audit.jsonl"
    m = T._mem(tmp_path, "dst", audit=AuditLog(audit))
    try:
        report = m.import_memory(str(path), user_id="v")
        assert report.get("credential_refused") == 1
        assert T.V.GH not in T._dump(str(tmp_path / "dst.db"))
        safe_report = not _has_canary(report)
        safe_audit = T.V.GH not in audit.read_text()
        assert safe_report and safe_audit, "refusal field path reached the report or AuditLog"
    finally:
        m.close()


def _legacy_id(m, tmp_path):
    edge = T._seed_edge(m)
    rid = "e-" + T.V.GH
    con = m.store._conn
    doc = json.loads(con.execute("SELECT json FROM edges WHERE id=?", (edge.id,)).fetchone()[0])
    doc["id"] = rid
    con.execute("UPDATE edges SET id=?,json=? WHERE id=?", (rid, json.dumps(doc), edge.id))
    con.execute("UPDATE edge_event SET edge_id=?,state=? WHERE edge_id=?", (rid, json.dumps(doc), edge.id))
    con.commit()
    return rid


@pytest.mark.parametrize("surface", ["adapter", "mcp"])
@pytest.mark.parametrize("operation,field", [("confirm_fact", "confirmed"), ("dispute_fact", "disputed")])
def test_r5_03_successful_action_uses_a_safe_locator(tmp_path, surface, operation, field):
    m = T._mem(tmp_path)
    try:
        rid = _legacy_id(m, tmp_path)
        if surface == "adapter":
            result = Binding(m, user_id="u", capability="direct").call(operation, {"edge_id": rid})
            assert field in result, "must exercise the successful operation"
        else:
            result = asyncio.run(MCP.build_server(m, default_user="u", capability="direct").call_tool(operation, {"edge_id": rid}))
            assert field in json.dumps(result, default=str), "must exercise the successful operation"
        safe = not _has_canary(result)
        assert safe, "successful served action returned the legacy id"
    finally:
        m.close()


def test_r5_04_log_window_preserves_multiline_recognition(tmp_path):
    body = "R" * 63 + "Z"
    full = "-" * 5 + "BEGIN PRIVATE KEY" + "-" * 5 + "\n" + (body + "\n") * 17000
    full += "-" * 5 + "END PRIVATE KEY" + "-" * 5 + "\nordinary last line\n"
    assert any(f.cls == "private_key_block" for f in C.scan(full))
    assert body not in C.mask_text(full)
    path = tmp_path / "older.log"
    path.write_text(full)
    reporter = Reporter(DiagnosticsConfig(log_path=str(path), redact=False, max_report_bytes=1024))
    tail = reporter.build_payload()["log_tail"]
    assert len(tail.encode()) <= 1024
    safe = body not in tail
    assert safe, "the read window lost the multiline recognition prefix"


def test_r5_05_cli_replacement_cannot_reintroduce_exception_notes(monkeypatch):
    class NoteError(Exception):
        def __init__(self, message):
            super().__init__(message)
            self.display = message
            self.add_note(T.V.GH)

        def __str__(self):
            return self.display

    def defect(args, parser):
        raise NoteError(T.V.GH)

    monkeypatch.setitem(cli._VERBS, "selfcheck", defect)
    with pytest.raises(Exception) as caught:
        cli.main(["selfcheck"])
    assert caught.value.__suppress_context__
    safe = T.V.GH not in "".join(traceback.format_exception(caught.value))
    assert safe, "fresh exception constructor reintroduced an outward note"


def test_r5_06_standard_str_enum_cannot_change_text_after_screen(tmp_path):
    event_tags = Enum("EventTag", {T.V.GH: "chat"}, type=str)
    value = next(iter(event_tags))
    assert str.__str__(value) == "chat" and not C.scan(value)
    m = T._mem(tmp_path, llm=lambda *args, **kwargs: "not JSON")
    try:
        result = m.remember("u", "ordinary", event_type=value, context=EvidenceContext.direct())
        clean = T.V.GH not in T._dump(str(tmp_path / "m.db")) and not _has_canary(result)
        assert clean, "str Enum formatting introduced text after admission"
    finally:
        m.close()


@pytest.mark.parametrize("mode", ["plain", "restore", "restore_withhold"])
def test_control_ordinary_mapping_key_remains_importable(tmp_path, mode):
    path, _ = _export_key(tmp_path, "ordinary_counter")
    m = T._mem(tmp_path, "dst")
    opts = {"user_id": "v"} if mode == "plain" else {"restore": True, "withhold_credentials": mode == "restore_withhold"}
    try:
        result = m.import_memory(str(path), **opts)
        assert not result.get("credential_refused")
        assert "ordinary_counter" in T._dump(str(tmp_path / "dst.db"))
    finally:
        m.close()


@pytest.mark.parametrize("operation,field", [("confirm_fact", "confirmed"), ("dispute_fact", "disputed")])
def test_control_ordinary_successful_action(tmp_path, operation, field):
    m = T._mem(tmp_path)
    try:
        edge = T._seed_edge(m)
        result = Binding(m, user_id="u", capability="direct").call(operation, {"edge_id": edge.id})
        assert result.get(field) == edge.id
    finally:
        m.close()


def test_control_ordinary_log_tail_retained(tmp_path):
    path = tmp_path / "ordinary.log"
    path.write_text("earlier line\nordinary last line\n")
    assert Reporter(DiagnosticsConfig(log_path=str(path), redact=False)).log_tail(1024) == path.read_text()


def test_control_plain_exception_identity_and_notes():
    plain = TypeError(T.V.GH)
    plain.add_note(T.V.GH)
    plain.marker = "kept"
    replaced = C.withheld_defect(plain)
    assert replaced is plain and replaced.marker == "kept"
    assert T.V.GH not in "".join(traceback.format_exception(replaced))


def test_control_ordinary_event_type(tmp_path):
    m = T._mem(tmp_path, llm=lambda *args, **kwargs: "not JSON")
    try:
        m.remember("u", "ordinary", event_type="chat", context=EvidenceContext.direct())
        assert "chat" in T._dump(str(tmp_path / "m.db"))
        assert T.V.GH not in T._dump(str(tmp_path / "m.db"))
    finally:
        m.close()


def test_control_ordinary_str_enum_remains_accepted(tmp_path):
    tags = Enum("OrdinaryEventTag", {"CHAT": "chat"}, type=str)
    m = T._mem(tmp_path, llm=lambda *args, **kwargs: "not JSON")
    try:
        m.remember("u", "ordinary", event_type=tags.CHAT, context=EvidenceContext.direct())
        dumped = T._dump(str(tmp_path / "m.db"))
        assert "chat" in dumped.lower() and T.V.GH not in dumped
    finally:
        m.close()
