"""`veracium` command line — manage opt-in anonymous telemetry and run the
behavioral self-check.

    veracium recall --user X                 # proactive session-start briefing (store-only)
    veracium recall --user X "the query"     # query-matched recall (store-only, cached wiki)
    veracium remember --user X "event text"  # ingest one event ('-' reads stdin; needs provider)
    veracium remember --user X "text" --dry-run   # what WOULD be written, against a snapshot copy; nothing written
    veracium introspect --user X             # transparency view: what is stored + where it came from
    veracium why --user X <edge-id>          # one fact's biography: provenance, journal, lineage (store-only)
    veracium why --user X --find "text"      # find edge ids by subject/relation/object text
    veracium doctor [--db X] [--user U]      # read-only store linter: version, objects, rows, refs, journal, revocation

    veracium export / import / forget        # portability + compliance erasure
    veracium mcp                             # the MCP stdio server, exactly `veracium-mcp` (env-configured)

    veracium telemetry status        # show current setting
    veracium telemetry prompt        # run the consent question (first-run)
    veracium telemetry enable [--endpoint URL]
    veracium telemetry disable
    veracium telemetry preview       # show the (content-free) payload schema

    veracium selfcheck               # run the load-bearing guarantees, print a scorecard
    veracium selfcheck --json        # machine-readable result
    veracium selfcheck --push        # also record + flush the content-free scores (if opted in)

    veracium diagnostics status      # show error-reporting setting + log path
    veracium diagnostics prompt      # advance-permission consent for auto-send
    veracium diagnostics enable [--endpoint URL]   # grant advance permission to send logs
    veracium diagnostics disable
    veracium diagnostics preview     # show exactly what a report would send (redacted)
    veracium diagnostics report      # send the current log now (asks first)
    veracium diagnostics path        # print the local log file location
"""

from __future__ import annotations

import argparse
import json
import os
import re as _re

from . import credentials as _cred
from . import diagnostics, telemetry



def _status(cfg) -> None:
    print(json.dumps({"enabled": cfg.enabled, "install_id": cfg.install_id or None,
                      "endpoint": cfg.endpoint, "interval_days": cfg.interval_days,
                      "last_sent": cfg.last_sent}, indent=2))


# specs/0055 §4g E1, round 7's R7-02: a line that ends the process is a `ProductExit`, chosen here by its closed id in
# `credentials.PRODUCT_EXITS` (the provider help for each verb that needs a model), so an entry boundary passes it by
# its type and id and never by its text.
_PROVIDER_HELP = "cli:provider-help:selfcheck"


def _build_llm(help_id: str = _PROVIDER_HELP):
    """The reference provider for CLI-driven checks, preflighted so a missing
    SDK or key exits with one clear line instead of a traceback — or worse,
    a garbage FAIL scorecard that looks like the guarantees failing (the
    2026-07-20 launch-prep finding). A host embedding veracium with its own
    model runs `Memory.self_check()` directly instead."""
    try:
        from .llm.anthropic import AnthropicComplete
        llm = AnthropicComplete()   # constructor may lazily import the SDK
    except SystemExit:
        raise
    except Exception:
        raise _cred.ProductExit(help_id) from None
    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise _cred.ProductExit(help_id)
    return llm


def _no_llm(prompt, *, system=None, role="compile", json_schema=None):
    """Stub provider for store-only verbs. `_veracium_no_llm` marks it so ensure_wiki
    serves the deterministic stale-cache notice instead of recompiling when the cache is
    identity-stale (specs/0012 I10l) — this stub can then never fire; raising loudly
    beats silently degrading if a future path regresses that."""
    raise _cred.ProductExit("cli:no-llm")


_no_llm._veracium_no_llm = True


def _selfcheck(args) -> int:
    from . import selfcheck
    result = selfcheck.run(_build_llm())
    if args.push:
        # record the content-free scores and push them (own ephemeral collector, so
        # a weekly `veracium selfcheck --push` cron folds self-check into telemetry).
        cfg = telemetry.TelemetryConfig.load()
        if cfg.enabled:
            coll = telemetry.Collector()
            coll.record("selfcheck", result)  # non-scalar keys dropped by the collector
            telemetry.flush_if_due(cfg, coll)
    if args.json:
        print(json.dumps({k: v for k, v in result.items()}, indent=2))
    else:
        print(selfcheck.format_scorecard(result))
    if not result.get("ran", True):
        return 2   # environment problem — neither PASS nor FAIL
    return 0 if result["passed"] else 1


def _diagnostics(args, parser) -> int:
    cfg = diagnostics.DiagnosticsConfig.load()
    if args.dcmd == "status":
        print(json.dumps({"log_enabled": cfg.log_enabled,
                          "report_enabled (auto-send)": cfg.report_enabled,
                          "prompt_on_error": cfg.prompt_on_error,
                          "redact": cfg.redact, "endpoint": cfg.endpoint,
                          "install_id": cfg.install_id or None,
                          "log_path": str(cfg.resolved_log_path()),
                          "last_report": cfg.last_report}, indent=2))
    elif args.dcmd == "prompt":
        cfg = diagnostics.prompt_consent(interactive=True)
        print("\nAuto-send enabled." if cfg.report_enabled else "\nAuto-send left disabled.")
    elif args.dcmd == "enable":
        cfg = diagnostics.set_report_enabled(True, endpoint=args.endpoint)
        note = "" if cfg.endpoint else "  (no --endpoint set → nothing sends until one is configured)"
        print("Error-log auto-send enabled." + note)
    elif args.dcmd == "disable":
        diagnostics.set_report_enabled(False)
        print("Error-log auto-send disabled. (Local logging is unaffected.)")
    elif args.dcmd == "preview":
        print(json.dumps(diagnostics.Reporter(cfg).preview(), indent=2))
        print("\n(This is the actual log content that would be sent. Redaction is "
              f"{'on' if cfg.redact else 'OFF'}. Nothing is sent by `preview`.)")
    elif args.dcmd == "report":
        if not cfg.endpoint:
            print("No endpoint configured — set one with `veracium diagnostics enable --endpoint URL`.")
            return 1
        sent = diagnostics.Reporter(cfg).send(interactive=True, reason="manual")
        print("Sent." if sent else "Not sent.")
        return 0 if sent else 1
    elif args.dcmd == "path":
        print(cfg.resolved_log_path())
    else:
        parser.print_help()
    return 0


def _portability(args) -> int:
    from .portability import export_memory, import_memory
    from .store.sqlite import SqliteStore
    store = SqliteStore(args.db)
    try:
        if args.cmd == "export":
            r = export_memory(store, args.user, args.path)
            # specs/0008 §6d (T11b, build note D17): the acts, named only when the file carries any (the line is
            # otherwise unchanged)
            acts = (f" + {r['confirmations']} confirmations + {r['replies']} replies"
                    if r.get("confirmations") or r.get("replies") else "")
            print(f"exported {r['edges']} edges + {r['episodes']} episodes{acts} -> {r['path']}")
            if r.get("acts_orphaned"):
                print(f"{r['acts_orphaned']} confirmation(s) or reply(ies) name a fact this store no longer holds — the "
                      f"store is damaged (run `veracium doctor`); the file carries them, and an import of it is refused")
        else:
            r = import_memory(store, args.path, user_id=args.user,
                              restore=args.restore, withhold_credentials=args.withhold_credentials)
            # specs/0005 §7a — the default-path line carries the capped count
            # (the one surface built for the operator); the restore-path line
            # says nothing about capping (capped is 0 by construction there).
            tail = "" if args.restore else f"; {r['capped']} capped to third-party trust"
            acts = (f" + {r['confirmations']} confirmations + {r['replies']} replies"
                    if r.get("confirmations") or r.get("replies") else "")
            print(f"imported {r['edges']} edges + {r['episodes']} episodes{acts} into "
                  f"'{r['user_id']}' ({r['skipped']} already present, skipped{tail})")
            # specs/0055 §4h: what the credential screen withheld or refused, by locator and class, never a value
            for rec in r.get("credentials_withheld_records", []):
                print(f"  credential withheld in {rec['locator']}: "
                      + ", ".join(f"{c} {n}" for c, n in rec["classes"].items()))
            for rec in r.get("credential_refused_records", []):
                print(f"  refused {rec['locator']}: {rec['field']} ({rec['class']})")
            # specs/0041 §11.6.6 (T4): a notice left PENDING is the only signal that a source's redaction did not reach a
            # record held here, so it is printed, never only returned. No CLI verb confirms one (the owner's ruling, D9):
            # the host does, through `Memory.confirm_notice` with an id from `Memory.pending_notices`
            not_applied = r.get("notices_not_applied", [])
            if not_applied:
                print(f"{len(not_applied)} redaction notice(s) PENDING your confirmation, NOT applied — an import never "
                      f"changes a record you hold on a file's word ({', '.join(f'{k} {i}: {why}' for k, i, why in not_applied)}); "
                      f"a host confirms one with Memory.confirm_notice(user_id, notice_id), or restore your own export "
                      f"with --restore")
        return 0
    finally:
        store.close()


def _memory_verbs(args) -> int:
    """recall / remember / introspect — the working verbs that make hook and
    script integrations one-liners (see examples/claude_code_hooks/).

    `recall` and `introspect` are store-only: no provider, no network. Recall
    with no QUERY is the proactive session-start briefing (LLM-free by
    design); with a QUERY it serves the *cached* wiki plus the entity-matched
    subgraph — it never recompiles the wiki (that happens on the write path).
    `remember` runs extraction, so it needs the provider."""
    from . import Memory, MemoryConfig
    if args.cmd == "remember":
        text = args.text
        if text == "-":
            import sys
            text = sys.stdin.read()
        if not text.strip():
            print("nothing to remember (empty input)")
            return 1
        from .schema import EvidenceAuthor
        llm = _build_llm("cli:provider-help:remember")
        if args.dry_run:
            from . import dryrun as _dr
            dr = _dr.run(args.db, llm, args.user, text, author=EvidenceAuthor(args.author),
                         event_type=args.event_type, date=args.date,
                         derived_from=(EvidenceAuthor(args.derived_from) if args.derived_from else None),
                         source_id=args.source_id)
            if args.json:
                print(json.dumps(_dr.to_json(dr), indent=2, default=str))
            else:
                print(_dr.render(dr), end="")
            return 0 if dr.usable else 1
        # specs/0039 §2d: the CLI attaches a reporter as the MCP entry point does —
        # a Reporter iff log_enabled, so a degrade during `remember` leaves a record
        mem = Memory(llm=llm, config=MemoryConfig(db_path=args.db),
                     diagnostics=diagnostics.load_reporter())
        try:
            r = mem.remember(args.user, text, author=EvidenceAuthor(args.author),
                             event_type=args.event_type, date=args.date,
                             derived_from=(EvidenceAuthor(args.derived_from)
                                           if args.derived_from else None),
                             source_id=args.source_id)
            print(f"remembered: {r['facts']} facts, {r['quarantined']} quarantined "
                  f"claims for '{args.user}'")
            return 0
        finally:
            mem.close()

    # store-only verbs: serve the cached wiki if one was ever compiled (the
    # huge threshold keeps a model body from going stale by count; a stale
    # identity, or a cached empty body after any write, is served a notice
    # without the body), disable the layer otherwise — either way the stub
    # provider can never fire
    from .store.sqlite import SqliteStore
    store = SqliteStore(args.db)
    has_wiki = store.get_wiki(args.user) is not None
    mem = Memory(llm=_no_llm, store=store,
                 config=MemoryConfig(db_path=args.db,
                                     wiki_recompile_after_writes=10**9 if has_wiki else 0),
                 # specs/0039 §2d: one rule for both constructions (this one can
                 # emit no degrade record — its provider never extracts — but
                 # its errors reach the same log)
                 diagnostics=diagnostics.load_reporter())
    try:
        if args.cmd == "recall":
            r = mem.recall(args.user, args.query, token_budget=args.budget)
            print(r.context)
            return 0
        out = mem.introspect(args.user,
                             mode="categories" if args.categories else "summary")
        if args.json:
            print(json.dumps(out, indent=2))
        else:
            print(f"memory for '{out['user_id']}': {out['facts']} facts, "
                  f"{out['unverified_claims']} unverified claims, "
                  f"{out['episodes']['interaction']} episodes "
                  f"(facts valid from {out['first_known'] or 'n/a'}; last observed {out['last_observed'] or 'n/a'})")
            rec = out.get("wiki_compile_record") or {}
            if rec.get("status") == "ok":
                print(f"wiki compile: +{rec['facts_dropped']} facts / "
                      f"+{rec['episodes_dropped']} episodes not compiled")
            else:
                print(f"wiki compile: no compile record "
                      f"({rec.get('status', 'absent')} cache)")
            for section in ("by_relation", "by_author", "by_disclosure", "retired"):
                if out[section]:
                    print(f"  {section.replace('_', ' ')}: "
                          + ", ".join(f"{k}={v}" for k, v in out[section].items()))
            if out["needs_confirmation"]:
                print(f"  needs confirmation: {out['needs_confirmation']}")
            for rel, lines in out.get("categories", {}).items():
                print(f"\n[{rel}]")
                for line in lines:
                    print(f"  {line}")
        return 0
    finally:
        mem.close()


def _why(args) -> int:
    """`why` — a fact's biography (src/veracium/why.py). Store-only and read-only:
    no provider, no Memory, no write. Exit 0 when the edge (or a --find hit) is
    found, 1 when not, 2 on a usage error."""
    from .store.sqlite import SqliteStore
    from . import why as _w
    if bool(args.edge) == bool(args.find):
        print("usage: veracium why --user X <edge-id>  |  veracium why --user X --find TEXT")
        return 2
    store = SqliteStore(args.db)
    try:
        if args.find:
            hits = _w.find(store, args.user, args.find)
            if args.json:
                print(json.dumps(hits, indent=2))
            else:
                print(_w.render_find(args.user, args.find, hits), end="")
            return 0 if hits else 1
        bio = _w.gather(store, args.user, args.edge)
        if args.json:
            doc = _w.to_json(bio)
            if not bio.found:                        # specs/0055 §4g E1 (round 7): a miss keeps its keys, not the
                doc["edge_id"] = doc["user_id"] = None   # id and user the operator passed
            print(json.dumps(doc, indent=2, default=str))
        else:
            print(_w.render(bio), end="")
        return 0 if bio.found else 1
    finally:
        store.close()


def _doctor(args) -> int:
    """`doctor` — the read-only store linter (src/veracium/doctor.py). Opens the
    file with a mode=ro connection, never the store class, so a below-head or
    foreign file is reported rather than refused. Exit 0 clean, 1 findings,
    2 unreadable. Changes nothing."""
    from . import doctor as _d
    rep = _d.diagnose(args.db, user=args.user, audit_log=args.audit_log)
    if args.json:
        print(json.dumps(_d.to_json(rep), indent=2, default=str))
    else:
        print(_d.render(rep), end="")
    return rep.exit_code


def _credentials(args) -> int:
    """`credentials scan|redact` (specs/0055 §4f): the finder over a store file, and the field-level remedy. `scan`
    reports by carrier class, never a value (exit 0 clean, 1 findings). `redact` prints what it will act on, acts only
    with `--yes`, then SCANS AGAIN and prints what was removed and what remains: a 0041 receipt is not proof of
    removal, the second scan is (I18). It exits nonzero while anything remains (a residual or a failed target)."""
    from . import Memory
    from . import credential_finder as cf
    from .store.sqlite import SqliteStore
    store = SqliteStore(args.db)
    try:
        hits = cf.scan(store, args.user)
        rep = cf.report(hits)
        if args.ccmd == "scan":
            print(json.dumps(rep, indent=2) if args.json else cf.render(rep), end="" if not args.json else "\n")
            return 1 if hits else 0
        print(cf.render(rep, title="the plan: what redact will act on"), end="")
        redact_targets, wiki = cf.targets(hits)
        if not redact_targets and not wiki:
            print("nothing removable" + ("; the residual above needs forget_user" if hits else ""))
            return 1 if hits else 0
        if not args.yes:
            print("nothing changed: pass --yes to redact (IRREVERSIBLE, 0041)")
            return 2

        def _no_model(*a, **k):
            raise RuntimeError("the credentials remedy calls no model")
        mem = Memory(llm=_no_model, store=store, diagnostics=diagnostics.load_reporter())
        for line in cf.act(mem, hits):
            print(f"  {line['action']}: {line['target']}: {line['outcome']}")
        after = cf.scan(store, args.user)
        print(cf.render(cf.report(after), title="after: the second scan"), end="")
        def _key(h):
            return (h.user_id, h.carrier, h.record_kind, h.record_id)
        still = {_key(h) for h in after}
        removed = sum(1 for h in hits if _key(h) not in still)
        print(f"removed {removed} of {len(hits)} carrier record(s); {len(after)} remain"
              + (" (residual: forget_user removes the user's rows)" if after else ""))
        return 1 if after else 0
    finally:
        store.close()


def _forget(args) -> int:
    from .store.sqlite import SqliteStore
    if not args.yes:
        reply = input(f"Irreversibly erase ALL memory for '{args.user}' in {args.db}? "
                      f"There is no undo (export first if unsure). [y/N] ")
        if reply.strip().lower() not in ("y", "yes"):
            print("aborted")
            return 1
    store = SqliteStore(args.db)
    try:
        r = store.forget_user(args.user)
        print(f"erased {r['edges']} edges + {r['episodes']} episodes for '{args.user}'")
        return 0
    finally:
        store.close()


def _migrate(args) -> int:
    """The operator-facing release-migration verb (specs/0018 §4g) —
    re-dispositioned from the direct-`migrate_store` contract to the
    orchestrator. Flags, never prompts: `--i-have-quiesced` and `--backup REF`
    are the operator's explicit assertions, both required on the migration
    path. It walks one rung at a time (specs/0018 §4j). Exit codes: 0 = the
    store is current at head · 1 = a refusal, or an unexpected-base stop ·
    2 = usage / invalid attestation · 3 = a named loud escape
    (MigrationAuditWriteError / MigrationAuditReadError /
    PackageConsistencyError). Reporting stays on the STRUCTURED result fields
    (facts are never inferred from the label, 0013 r8-f3), and every printed
    state on the escape paths is labeled recorded, derived, or unavailable."""
    import sys
    from .store import release_migration as rm
    if not args.i_have_quiesced or args.backup is None:
        print("usage: veracium migrate --db X --i-have-quiesced --backup REF\n"
              "the migration path requires BOTH flags: --i-have-quiesced (the "
              "host's explicit\nassertion that all other access to the store "
              "is stopped) and --backup REF\n(the pre-migration backup token "
              "this operation made)", file=sys.stderr)
        return 2
    if not rm.backup_token_ok(args.backup):
        # specs/0055 §4g E1 (round 7's R7-01): the rule, never the reference the caller passed
        print("invalid --backup token: must match [A-Za-z0-9][A-Za-z0-9._+:/-]{0,127} (1-128 ASCII, no whitespace); "
              "the value is withheld from this stream (specs/0055 §4g E1)", file=sys.stderr)
        return 2
    attestation = rm.MigrationAttestation(quiesced=True, backup_ref=args.backup)
    return _migrate_walk(args.db, attestation)


def _facts_of(r):
    return (r.store_changed, r.transaction_committed, r.resulting_state, r.resulting_version)


# E1's disclosure, by what the failed terminal write established (external R4-01): `audit_committed` is tri-state and the
# sentence is never stronger than it. The escape and its store-side actions are the same in all three cases.
_E1_PUBLICATION = {
    False: "the terminal record was not published; this tool does not repair it",       # §4j.9.7c's sentence, both clauses
    True: "the terminal record was published; its write reported a failure",
    None: "the terminal record may not have been published; this tool does not repair it",
}


def _migrate_last_lines(committed, decision, version, *, err=False, audit_committed=False) -> None:
    """0018 §4g's last lines: the rungs THIS walk committed, counted by facts and never by printed lines; the stopping row's
    action id and its prose; whether a rerun is safe; and the store's version, or `unknown`."""
    import sys
    from .store import release_migration as rm
    stream = sys.stderr if err else None
    ids = ", ".join(committed) if committed else "none"
    print(f"rungs committed by this walk: {len(committed)} ({ids})", file=stream)
    for action in decision.actions:
        if action == "audit-record-not-published":
            print(f"action: audit-record-not-published: {_E1_PUBLICATION[audit_committed]}", file=stream)
            continue
        rerun, prose = rm.RECOVERY_PROSE[action]
        print(f"action: {action}: {prose}", file=stream)
        print(f"rerun: {rerun}", file=stream)
    print(f"store version: {version}", file=stream)


def _version_of(state, version) -> str:
    return f"v{version}" if state in ("source", "destination") and version is not None else "unknown"


def _migrate_walk(path, attestation) -> int:
    """The walk (0018 §4j.6.4g): one rung per call, under the ONE attestation. The bound holds by construction: `expect` rises by
    one per continued rung, and at HEAD the next call can only report `current` or stop. An id is counted when its validated facts
    are `(True, True)`, before the decision to continue, so a committed error is counted once and still stops the walk."""
    import sys
    from .store import release_migration as rm
    from .store.schema_version import PackageConsistencyError
    expect, committed = None, []
    while True:
        try:
            rep = rm.run_release_rung(path, host_attestation=attestation, expect_base=expect)
        except rm.MigrationAuditWriteError as e:
            op, frm, to = e.rung_context
            f = e.facts
            d = rm.classify_recovery("write-error", f.outcome, (f.store_changed, f.transaction_committed, f.resulting_state,
                                                                f.resulting_version), to)
            if d.counted:
                committed.append(op)
            # specs/0055 §4g E1 (round 7's R7-01): the closed rendering, the store path withheld
            print(f"MigrationAuditWriteError: {e.outward_message()}", file=sys.stderr)
            print(f"rung v{frm} -> v{to} (operation {op}): its {_E1_PUBLICATION[e.audit_committed][4:]}", file=sys.stderr)
            print(f"operation_id: {op}", file=sys.stderr)
            print(f"resulting_state: {e.resulting_state} (recorded)", file=sys.stderr)
            print(f"store_changed: {e.store_changed}  transaction_committed: {e.committed}  resulting_version: "
                  f"{e.resulting_version}  audit_committed: {e.audit_committed}", file=sys.stderr)
            _migrate_last_lines(committed, d, _version_of(e.resulting_state, e.resulting_version), err=True,
                                audit_committed=e.audit_committed)
            return 3
        except rm.MigrationAuditReadError as e:
            op, frm, to = e.rung_context
            d = rm.classify_recovery("read-error")
            print(f"MigrationAuditReadError: {e.outward_message()}", file=sys.stderr)
            print(f"rung v{frm} -> v{to} (operation {op}): not counted, and the store may be at v{to} regardless", file=sys.stderr)
            print(f"operation_id: {op}", file=sys.stderr)
            print(f"resulting_state: {e.derived_resulting_state} (derived-from-outcome)", file=sys.stderr)
            _migrate_last_lines(committed, d, "unknown", err=True)
            return 3
        except PackageConsistencyError as e:
            return _migrate_package_escape(e, committed)
        if rep.kind == "unexpected-base":
            d = rm.classify_recovery("unexpected-base")
            print(f"outcome: unexpected-base: observed v{rep.preflight_base} where v{rep.expected_base} was expected")
            _migrate_last_lines(committed, d, "unknown")
            return 1
        r = rep.result
        if rep.kind == "preflight":
            d = rm.classify_recovery("preflight", r.outcome, _facts_of(r))
            _migrate_report(r, (path, attestation.backup_ref))
            _migrate_last_lines(committed, d, _version_of(r.resulting_state, r.resulting_version))
            return 0 if d.row == "P0" else 1
        d = rm.classify_recovery("delegated", r.outcome, _facts_of(r), rep.to_version)
        if d.counted:
            committed.append(rep.operation_id)
        if d.row in ("C1", "U0"):
            print(f"rung v{rep.from_version} -> v{rep.to_version}: {r.outcome} (operation {rep.operation_id})")
            expect = rep.to_version
            continue
        _migrate_report(r, (path, attestation.backup_ref))
        if "query-id-first" in d.actions:            # external R4-01: the inquiry N2 prescribes needs the id it names
            print(f"operation_id: {rep.operation_id}")
        version = _version_of(r.resulting_state, r.resulting_version)
        if d.row == "C2":
            version = f"v{r.resulting_version}, recorded: committed with {r.outcome}"
        elif d.row in ("K", "U2", "U3", "U4", "U6") or d.row.startswith("N"):
            version = "unknown"
        _migrate_last_lines(committed, d, version)
        return 1


def _migrate_report(r, caller_values=()) -> None:
    """The stopping result's structured fields: facts are never inferred from the label (0013 r8-f3). The free-text
    diagnostic is 0018's (it can name the store's path, quote a store refusal or a defect's repr): specs/0055 §4g E1
    (round 7) prints it with every value the caller passed (`--db`, as given and resolved, and `--backup`) replaced by
    a fixed label, and the rest masked like any store read (`credentials.without_values`)."""
    print(f"outcome: {r.outcome}")
    print(f"store_changed: {r.store_changed}  transaction_committed: {r.transaction_committed}")
    print(f"resulting_state: {r.resulting_state}  resulting_version: {r.resulting_version}")
    if r.diagnostic:
        print(_cred.without_values(r.diagnostic, caller_values))


def _migrate_package_escape(e, committed) -> int:
    """§7 E3 and E4. The accepted package exception carries no facts of its own and the CLI never invents them (0018 §4g, external
    R2-6/R3-5). A readback counts only when it is a valid record bound to this escape, at the minted endpoints."""
    import sys
    from .store import release_migration as rm
    context = e.rung_context
    route = getattr(e, "readback_route", "pre-mint")
    print(_cred.closed_failure_text(e), file=sys.stderr)     # specs/0055 §4g E1 (round 7): its message may name the store
    if context is None:
        print("resulting_state: unavailable (pre-mint: no operation minted)", file=sys.stderr)
        _migrate_last_lines(committed, rm.classify_recovery("package-pre-mint"), "unavailable (pre-mint: no operation minted)", err=True)
        return 3
    op, frm, to = context
    print(f"rung v{frm} -> v{to} (operation {op})", file=sys.stderr)
    f = e.recorded_facts if route == "recorded" else None
    d = rm.classify_recovery("package-post-mint", minted=(frm, to), readback_facts=f)
    if d.counted:
        committed.append(op)
    if rm._readback_is_bound(f, (frm, to)):
        print(f"resulting_state: {f.resulting_state} (recorded)", file=sys.stderr)
        print(f"store_changed: {f.store_changed}  transaction_committed: {f.transaction_committed}  resulting_version: "
              f"{f.resulting_version}", file=sys.stderr)
        _migrate_last_lines(committed, d, f"{_version_of(f.resulting_state, f.resulting_version)}, recorded", err=True)
    else:
        shown = "mismatched" if route == "recorded" else route      # recorded at other endpoints: not bound to this escape
        print(f"resulting_state: unavailable (readback: {shown})", file=sys.stderr)
        _migrate_last_lines(committed, d, f"unavailable (readback: {shown})", err=True)
    return 3


#: specs/0055 §4g E1 (round 7's R7-01, research's stage-1 addition 1): argparse's own refusals, by the message
#: template each starts with, mapped to a CLOSED label. The label is chosen from this table and the message itself is
#: never printed (argparse's messages quote the token: an unknown command, an unrecognized argument, a bad value).
_PARSER_REFUSALS = (
    ("argument ", "invalid choice", "invalid choice"),
    ("unrecognized arguments", None, "unrecognized arguments"),
    ("the following arguments are required", None, "a required argument is missing"),
    ("one of the arguments", None, "a required argument is missing"),
    ("ambiguous option", None, "ambiguous option"),
    ("argument ", "expected", "an option is missing its value"),
    ("argument ", "not allowed with argument", "two arguments that exclude each other"),
    ("argument ", "invalid", "invalid value"),
)


def _parser_refusal_label(message) -> str:
    if type(message) is str:
        for start, contains, label in _PARSER_REFUSALS:
            if message.startswith(start) and (contains is None or contains in message):
                return label
    return "invalid arguments"


class _ClosedParser(argparse.ArgumentParser):
    """The CLI's parser (round 7's R7-01): every refusal argparse makes prints the program's usage and a CLOSED label,
    never argparse's message, which quotes the caller's token. `add_subparsers` builds each subparser as
    `type(self)` (argparse's default `parser_class`), so every parser the CLI builds is one of these."""

    def error(self, message):
        import sys
        self.print_usage(sys.stderr)
        sys.stderr.write(f"{self.prog}: error: {_parser_refusal_label(message)} (the arguments are withheld from this "
                         f"stream: they may carry the input; specs/0055 §4g E1; see --help)\n")
        raise SystemExit(2)

    def exit(self, status=0, message=None):
        import sys
        if message:
            sys.stderr.write(f"{self.prog}: exiting (its message is withheld from this stream; specs/0055 §4g E1)\n")
        raise SystemExit(status if type(status) is int else 2)


def main(argv=None) -> int:
    """The `veracium` entry point (and `veracium mcp`). specs/0055 §4g E1 (round 7's R7-01 and R7-02): ONE boundary
    around everything the command does, the parse and `veracium mcp` included. A refusal of the caller's input prints
    one content-free line (exit 1); a `SystemExit` passes only with no code, an int code or as a `ProductExit`; anything
    else leaves as `credentials.withheld_defect` rebuilds it, `from None` (`credentials.entry_exit`). The process's
    display hooks are the closed ones (`credentials.install_outward_hooks`)."""
    return _cred.run_entry(_main, argv)


def _main(argv) -> int:
    import sys
    argv = sys.argv[1:] if argv is None else list(argv)
    if argv[:1] == ["mcp"]:
        # `veracium mcp` IS `veracium-mcp`: the MCP registry launches a PyPI package by the distribution's own name
        # (`uvx --from "veracium[mcp]==X" veracium mcp`), so the server needs a route under `veracium`. Dispatched
        # before argparse: every remaining argument reaches the server's own handling unchanged (--help, --version,
        # and its refusal of anything else), and nothing is written to stdout, the protocol channel, before it runs.
        from .mcp_server import main as mcp_main
        mcp_main(argv[1:])
        return 0
    p = _ClosedParser(prog="veracium")
    sub = p.add_subparsers(dest="cmd")
    sub.add_parser("mcp", add_help=False,
                   help="run the MCP stdio server, the same as veracium-mcp (configured by environment variables; "
                        "see `veracium mcp --help`)")
    t = sub.add_parser("telemetry", help="manage anonymous, content-free usage statistics (opt-in, default off)")
    ts = t.add_subparsers(dest="tcmd")
    ts.add_parser("status", help="show the current telemetry setting")
    ts.add_parser("prompt", help="run the first-run consent question")
    en = ts.add_parser("enable", help="opt in")
    en.add_argument("--endpoint", help="where aggregates are sent (required for sending)")
    ts.add_parser("disable", help="opt out")
    ts.add_parser("preview", help="show exactly what would be sent")

    sc = sub.add_parser("selfcheck", help="run veracium's load-bearing guarantees and score them")
    sc.add_argument("--json", action="store_true", help="print the machine-readable result")
    sc.add_argument("--push", action="store_true",
                    help="record the content-free scores and flush if telemetry is enabled and due")

    d = sub.add_parser("diagnostics", help="opt-in error reporting: local error log + consented send")
    dsub = d.add_subparsers(dest="dcmd")
    dsub.add_parser("status", help="show the current error-reporting setting")
    dsub.add_parser("prompt", help="advance-permission consent for auto-send")
    de = dsub.add_parser("enable", help="grant advance permission to auto-send logs on error")
    de.add_argument("--endpoint", help="where logs are sent (required for sending)")
    dsub.add_parser("disable", help="revoke advance permission to send")
    dsub.add_parser("preview", help="show exactly what a report would send (redacted)")
    dsub.add_parser("report", help="send the current local log now (asks first)")
    dsub.add_parser("path", help="print the local log file location")

    ex = sub.add_parser("export", help="export a user's memory to portable JSONL (full provenance)")
    ex.add_argument("path", help="output .jsonl file")
    ex.add_argument("--user", required=True, help="user id to export")
    ex.add_argument("--db", default="veracium.db", help="SQLite store path (default: veracium.db)")

    im = sub.add_parser("import", help="import a Veracium JSONL export (idempotent; never overwrites; "
                                       "DEFAULT imports cap trust — specs/0005)")
    im.add_argument("path", help="input .jsonl file")
    im_mode = im.add_mutually_exclusive_group()
    im_mode.add_argument("--user", help="remap the records into this user id (records import capped)")
    im_mode.add_argument("--restore", action="store_true",
                         help="trust the file's provenance exactly as written — ONLY for a file "
                              "you exported yourself or have independently verified; a restore "
                              "is this store's own history and never remaps (specs/0005 §4a)")
    im.add_argument("--withhold-credentials", action="store_true",
                    help="with --restore: restore a backup whose free text carries credential shapes, withholding "
                         "that text (the listed records then differ from the backup; an identifier with a shape still "
                         "refuses the restore) — specs/0055 §4h")
    im.add_argument("--db", default="veracium.db", help="SQLite store path (default: veracium.db)")

    mg = sub.add_parser(
        "migrate",
        help="run this release's migration on a store (OFFLINE — quiesce all "
             "other access first; safe on a current store, which is a no-op). "
             "Requires --i-have-quiesced and --backup REF. Exits 0 "
             "migrated/current, 1 refused, 2 usage, 3 audit failure (loud)")
    mg.add_argument("--db", default="veracium.db",
                    help="SQLite store path (default: veracium.db)")
    mg.add_argument("--i-have-quiesced", action="store_true",
                    help="the operator's explicit assertion that every other "
                         "process/connection using the store is stopped "
                         "(specs/0013 §5b; asserted, never prompted for)")
    mg.add_argument("--backup", metavar="REF", default=None,
                    help="reference token of the pre-migration backup this "
                         "operation made (1-128 ASCII, no whitespace)")

    fg = sub.add_parser("forget", help="irreversibly erase EVERYTHING stored for a user (compliance erasure)")
    fg.add_argument("--user", required=True, help="user id to erase")
    fg.add_argument("--db", default="veracium.db", help="SQLite store path (default: veracium.db)")
    fg.add_argument("--yes", action="store_true", help="skip the confirmation prompt")

    rc = sub.add_parser("recall", help="print memory context: session-start briefing (no QUERY) "
                                       "or query-matched recall — store-only, no provider needed")
    rc.add_argument("query", nargs="?", default=None,
                    help="what to recall; omit for the proactive briefing")
    rc.add_argument("--user", required=True, help="user id to recall for")
    rc.add_argument("--budget", type=int, default=None, help="approximate token budget for the context")
    rc.add_argument("--db", default="veracium.db", help="SQLite store path (default: veracium.db)")

    rm = sub.add_parser("remember", help="ingest one event into a user's memory (needs the provider)")
    rm.add_argument("text", help="the event text, or '-' to read stdin")
    rm.add_argument("--user", required=True, help="user id to remember for")
    rm.add_argument("--author", default="user", choices=["user", "third_party", "system", "assistant"],
                    help="who authored the evidence (third_party quarantines its claims)")
    rm.add_argument("--event-type", default="chat", help="event type (chat, email, document, ...)")
    rm.add_argument("--date", default=None, help="ISO date the event occurred (default: today)")
    rm.add_argument("--derived-from", default=None, choices=["user", "third_party", "system", "assistant"],
                    help="lowest-trust party whose content the event embeds (caps trust)")
    rm.add_argument("--source-id", default=None,
                    help="the host's opaque id for the source this event came from (specs/0006: "
                         "a mailbox, a connector, a device); required for third-party content "
                         "when the store's require_source_id is on")
    rm.add_argument("--dry-run", action="store_true",
                    help="run the ingest against a snapshot copy of the store and report what would be "
                         "written — facts, tiers, quarantine, supersession, degrade records; the store is "
                         "not touched (the provider is still called)")
    rm.add_argument("--json", action="store_true", help="with --dry-run: machine-readable report")
    rm.add_argument("--db", default="veracium.db", help="SQLite store path (default: veracium.db)")

    it = sub.add_parser("introspect", help="the transparency view: what is stored for a user "
                                           "and where it came from — store-only")
    it.add_argument("--user", required=True, help="user id to report on")
    it.add_argument("--categories", action="store_true",
                    help="include the facts themselves, grouped by relation")
    it.add_argument("--json", action="store_true", help="machine-readable report")
    it.add_argument("--db", default="veracium.db", help="SQLite store path (default: veracium.db)")
    wy = sub.add_parser("why", help="one fact's biography: where it came from, every recorded "
                                    "change with its reason, what superseded or absorbed it, its "
                                    "confirmations and outcomes — store-only, read-only")
    wy.add_argument("--user", required=True, help="user id the edge belongs to")
    wy.add_argument("edge", nargs="?", help="edge id (as printed by `why --find` or `export`)")
    wy.add_argument("--find", metavar="TEXT",
                    help="instead of an id: list edges whose subject, relation or object contains TEXT")
    wy.add_argument("--json", action="store_true", help="machine-readable biography")
    wy.add_argument("--db", default="veracium.db", help="SQLite store path (default: veracium.db)")
    dr = sub.add_parser("doctor", help="read-only static linter for a store file: schema version, "
                                        "required/rebuildable objects, row consistency, dangling "
                                        "references and supersession chains, unjournaled edges, "
                                        "revocation completeness — no provider, nothing changed")
    dr.add_argument("--user", help="restrict the row-level checks to one user id")
    dr.add_argument("--json", action="store_true", help="machine-readable report")
    dr.add_argument("--audit-log", help="an AuditLog file: also print the credential screen's counts from it "
                                        "(specs/0055; default: VERACIUM_AUDIT_LOG when set)")
    dr.add_argument("--db", default="veracium.db", help="SQLite store path (default: veracium.db)")

    cr = sub.add_parser("credentials", help="find credential-shaped text an earlier version stored, and remove what "
                                            "0041 redaction can (specs/0055 §4f)")
    crs = cr.add_subparsers(dest="ccmd", required=True)
    for name, helptext in (("scan", "report credential-shaped text at rest, by carrier class (never a value)"),
                           ("redact", "redact what the scan found that 0041 can remove, then scan again")):
        c = crs.add_parser(name, help=helptext)
        c.add_argument("--db", default="veracium.db", help="SQLite store path (default: veracium.db)")
        c.add_argument("--user", help="restrict to one user id")
        if name == "scan":
            c.add_argument("--json", action="store_true", help="machine-readable report")
        else:
            c.add_argument("--yes", action="store_true", help="act (IRREVERSIBLE); without it, print the plan only")

    args = p.parse_args(argv)
    if args.cmd in _VERBS:
        # specs/0055 §4g E1: an error leaving a verb toward this CLI stream carries the outward formatter's text (the
        # field and the reason, never the supplied value), not a traceback quoting the exception's message
        try:
            return _VERBS[args.cmd](args, d)
        except (_cred.CredentialRefused, _cred.ArgumentRefused, OSError) as exc:
            # a refusal of the caller's input or environment: one content-free line, exit 1
            print(f"veracium {args.cmd}: {_cred.outward_text(exc)}", file=sys.stderr)
            return 1
        except Exception as exc:
            # a refusal by the store or its file that the operator can act on (an older store's migrate remedy, a path
            # that cannot be opened, a file that is not a store, a busy store): one closed line, exit 1
            # (`_closed_refusal_line`); anything else is not recognised there and re-raises as a defect
            line = _closed_refusal_line(exc)
            if line is None:
                raise
            print(f"veracium {args.cmd}: {line}", file=sys.stderr)
            return 1
        # anything else is a defect, and still fails loudly AS ITSELF (its type, attributes and traceback), so a crash
        # never reads as a clean refusal; only its message, which may quote the input, is withheld, and the chain it was
        # raised during is suppressed for the same reason: `main`'s boundary (`_cred.entry_exit`), for every kind
        # (round 4's R4-05, round 6's R6-01; round 7's R7-02: a SystemExit's text code, GeneratorExit, a direct
        # BaseException and any user subclass are withheld too, by an allow-list, not a list of kinds)
    if args.cmd != "telemetry":
        p.print_help()
        return 0
    return _telemetry_verb(args, t)


# The SQLite result codes a store's file can refuse with that the OPERATOR can act on, each with its closed remedy
# (specs/0055 §4g E1: the reason and what to do, never the path and never SQLite's message, which can name the file).
# Keyed by the primary code, the low byte, so an extended code (SQLITE_CANTOPEN_ISDIR, SQLITE_BUSY_SNAPSHOT, ...) reads
# as its family; its name is printed as SQLite gives it.
_SQLITE_REFUSALS = {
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

_SQLITE_NAME = _re.compile(r"SQLITE_[A-Z_]+")


def _closed_refusal_line(exc: BaseException):
    """ONE line for a refusal the operator can act on (an older or newer store, a store's file that cannot be opened,
    is not a store, is damaged or is busy), or `None` for anything else, which is a defect and must still fail as
    itself (E1's boundary). Built from closed fields only, never from `str(exc)`:
      - a `StoreVersionError` with a closed reason, and a `PackageConsistencyError` carrying `closed_remedy`: their
        `credentials.closed_failure_text`, its lines joined (an older store's remedy names `veracium migrate`);
      - a `sqlite3.Error` whose primary result code is in `_SQLITE_REFUSALS`: its class, SQLite's name for the code and
        the remedy for it."""
    import sqlite3
    from .store.schema_version import StoreVersionError, PackageConsistencyError, REASONS
    if (type(exc) is StoreVersionError and exc.reason in REASONS) or (
            isinstance(exc, PackageConsistencyError) and type(exc.closed_remedy) is str):
        return " ".join(_cred.closed_failure_text(exc).splitlines())
    code = getattr(exc, "sqlite_errorcode", None)        # absent on an error built by hand, not by SQLite
    if isinstance(exc, sqlite3.Error) and type(code) is int:
        remedy = _SQLITE_REFUSALS.get(code & 0xFF)
        name = getattr(exc, "sqlite_errorname", None)
        if remedy is not None and type(name) is str and _SQLITE_NAME.fullmatch(name):
            return (f"{type(exc).__name__} ({name}): {remedy}; its message is withheld from this stream "
                    f"(specs/0055 §4g E1)")
    return None


def _verb_dispatch(args, d) -> int:
    if args.cmd == "selfcheck":
        return _selfcheck(args)
    if args.cmd == "diagnostics":
        return _diagnostics(args, d)
    if args.cmd in ("export", "import"):
        return _portability(args)
    if args.cmd == "forget":
        return _forget(args)
    if args.cmd == "migrate":
        return _migrate(args)
    if args.cmd == "why":
        return _why(args)
    if args.cmd == "doctor":
        return _doctor(args)
    if args.cmd in ("recall", "remember", "introspect"):
        return _memory_verbs(args)
    if args.cmd == "credentials":
        return _credentials(args)
    raise AssertionError(f"no dispatch for {args.cmd}")    # unreachable while _VERBS and the branches agree


_VERBS = {name: _verb_dispatch for name in ("selfcheck", "diagnostics", "export", "import", "forget", "migrate", "why",
                                            "doctor", "recall", "remember", "introspect", "credentials")}


def _telemetry_verb(args, t) -> int:
    cfg = telemetry.TelemetryConfig.load()
    if args.tcmd == "status":
        _status(cfg)
    elif args.tcmd == "prompt":
        cfg = telemetry.prompt_consent(interactive=True)
        print("\nEnabled." if cfg.enabled else "\nLeft disabled.")
        _status(cfg)
    elif args.tcmd == "enable":
        # specs/0015 I13: the CLI enable IS a display flow — the text is shown
        # and acceptance stamps the current consent version.
        print(telemetry.CONSENT_TEXT.rsplit("\n\n", 1)[0])
        cfg = telemetry.accept_current_consent(endpoint=args.endpoint)
        note = "" if cfg.endpoint else "  (no --endpoint set → nothing sends until one is configured)"
        print("Telemetry enabled." + note)
    elif args.tcmd == "disable":
        telemetry.set_enabled(False)
        print("Telemetry disabled.")
    elif args.tcmd == "preview":
        print(json.dumps(telemetry.preview(cfg, telemetry.Collector()), indent=2))
        print("\n(Live counters accumulate inside the running app; this shows the "
              "envelope + content-free schema. Nothing here is your memory content.)")
    else:
        t.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
