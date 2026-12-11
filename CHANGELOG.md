# Changelog

## Unreleased

**Recall stays fast as a user's memory grows** (queue item 13).
- **Changed: served recall, the briefing, `find_facts` and `answer` stay close to linear in a user's fact count.** From 1,000 to 3,000 facts, recall time grew about 6× before this change and about 3× after it. Grouping a relation's values for display compared every value with every other (`graph.value_groups`), so on research's scale lane (test harness `ci/run_scale.py`, run here at the previous commit) recall took 0.15 s with 1,000 facts, 0.49 s with 2,000 and 0.90 s with 3,000. Each value is now checked only against values one or two words shorter, the only ones that can match. Measured on the same lane at the same tree: recall 0.055 s / 0.098 s / 0.174 s at 1,000 / 2,000 / 3,000 facts; briefing 0.194 s, `find_facts` 0.283 s and `answer` 0.148 s at 3,000. The groups are unchanged: equal to the previous grouping on 20,000 random buckets, values and order alike.
  <!-- harness: none — no harness test yet: the weekly scale lane measures it and never fails -->
- **Not changed yet:** ingest still costs time linear in the user's size (about 1.1 s per 20-fact event at 3,000 facts), because each write's supersession check reads all of the user's facts; that is a separate change.
  <!-- harness: none — says what did not change -->

**`veracium remember --direct`: the CLI can store the user's own words** (R390; specs/0011 §4d).
- **New: `veracium remember --direct`** declares that the event came straight from the user, so its facts are stored as the user's own (`EvidenceContext.direct()`). Without it (or `--derived-from`) the CLI declares nothing about where its input came from, and a write is stored as derived from a third party: kept, but never asserted, left out of the session briefing, and listed by query recall under "UNVERIFIED THIRD-PARTY CLAIMS". That default is unchanged; `--direct` is off unless passed, because the CLI cannot know where stdin came from. `--direct` and `--derived-from` together are refused (two declarations of one fact), and `--dry-run` honours `--direct`. Text the user pastes into a `--direct` event (a forwarded email) rides on the same declaration: only the extractor's attribution keeps a pasted claim from being stored as the user's own.
  <!-- harness: tests/test_cli.py::test_remember_direct_stores_the_users_own_fact_and_the_default_does_not, tests/test_cli.py::test_remember_refuses_two_declarations_of_one_source -->
- **Fixed: the Claude Code hooks example now stores what the user types as their own.** Its `capture.sh` passes `--direct`. Before this, every captured prompt was stored as an unverified third-party claim, which the example's README contradicted; checked by running: "I moved to Porto" written without `--direct` was absent from the briefing and listed as unverified on a query. If you installed the example's scripts, copy the new `capture.sh`; prompts captured earlier stay stored as unverified claims.
  <!-- harness: tests/test_cli.py::test_the_claude_code_hooks_store_the_prompt_as_the_users_own_and_brief_it_back -->

**Served writes are dated by the server** (specs/0031 v23.13, amendment `0031/served-date-removed`).
- **Changed, BREAKING for MCP and adapter hosts that relied on it: `remember` and `record_procedure` no longer take `date`**, over MCP and through the LangChain and Pydantic AI adapters. A served write is dated by the server's clock; a `date` the agent passes anyway is ignored (the call succeeds; success does not mean the date was used). **Who must act:** an MCP or adapter host whose agent passed `date` to backfill dated history. Date it on the host side instead, with the library's `Memory.remember(date=…)` / `Memory.record_procedure(when=…)` or `veracium import`, which keep it.
  <!-- harness: tests/test_corrections_receipts_credentials_users.py::test_no_served_tool_takes_a_user_or_principal_argument, tests/test_other_host_pydantic_ai.py::test_the_adapter_offers_no_date_and_ignores_one_the_agent_sends -->
- **Why:** an agent handed the argument put the date a statement *mentions* into it, with a year from its own priors. In the test harness's free-roam lane, all 13 runs of its dentist scenario since 2026-10-29 passed the appointment's date with a guessed year as the event date (2024-11-12 or 2024-12-16, against a clock in late 2026), so the stored observed and valid-from times were about two years back, and the agent later told the user the wrong year. The library API, `remember_impl` and `record_procedure_impl` (for a host calling them directly) are unchanged.
  <!-- harness: none — explains the change above it -->

**Published as `veracium-memory`** (the rename).
- **Changed, BREAKING for installation: the package is published as `veracium-memory`** (the owner's rename ruling, 2026-11-26). `pip install "veracium-memory[anthropic]"` replaces `pip install "veracium[anthropic]"`; the extras keep their names. `import veracium`, the `veracium` and `veracium-mcp` commands, every `VERACIUM_*` environment variable and the store are unchanged. A final, code-free `veracium` 0.34.0 installs `veracium-memory`; it is the last release under the old name. The container image is `ghcr.io/veracium-ai/veracium-memory` from 0.34.0 (images up to 0.33.0 stay at `ghcr.io/veracium-ai/veracium`). **Who must act:** anyone with an install made before 0.34.0. `pip install -U veracium` can delete that install's files (pip installs `veracium-memory`, then removes the old package's files from the same paths), after which `import veracium` fails; run `pip install --force-reinstall veracium-memory`, or uninstall `veracium` before installing `veracium-memory`. MCP configs that run `uvx --from "veracium[mcp,anthropic]"` change the package name, not the command. The server reports its version from `veracium-memory` (0031 v23.11).
  <!-- harness: none — no harness test yet: the version test accepts either package name -->

**Credential-shaped text is never stored** (specs/0055).
- **New memory writes no longer store credential-shaped text.** Keys, tokens, private keys, connection strings with passwords and labelled passwords that the recogniser names are withheld from what a caller writes, what a model returns, and what is composed from stored records. This happens before that text is stored or sent to the extractor, under every capability. Text read from stored records is masked before it goes to a model or into a tool result. The result's `credentials_withheld` lists what was withheld, by kind, never the value. Not covered: a `recall` or `answer` query, which still reaches the answer model and the embedder unscreened (it is not stored); `export_memory`, which copies a store as it is; and the declared snapshots of stored values (journal history; provenance identifiers, dates and an outcome link's inherited context_ref; contribution-ledger payloads and digests; the request-registry backfill; migration copies), which keep legacy values until they are redacted or the user is forgotten, as do digests computed over legacy records, among them the source-identity digest `maintain()` returns as each consolidation pool's key and logs in the AuditLog's `consolidate-pool` line. Forgetting a user removes the user's rows from the store. It does not remove the host's audit log, or the store-level digest of an import file the store converted. `veracium credentials scan` finds what earlier versions stored, and reports what 0041 redaction can and cannot remove.
  <!-- harness: tests/test_corrections_receipts_credentials_users.py::test_remember_withholds_a_key_before_the_extractor_and_the_store, tests/test_credentials_library_model_output_backstop_audit.py::test_a_triple_the_model_emits_with_a_key_is_dropped_and_its_episode_masked, tests/test_shipped_server.py::test_a_key_the_user_types_never_reaches_the_model_through_the_shipped_server, tests/test_credentials_library_model_output_backstop_audit.py::test_a_legacy_key_in_the_store_is_masked_on_every_read_surface -->
- **How it shows.** A withheld span is stored as `[credential withheld: <class>]`. A credential shape in an identifier (a `source_id`, an `evidence_ref`, a correlation id, `correct`'s value) refuses the call with `veracium.credentials.CredentialRefused` (`reason == "credential_refused"`) and writes nothing; MCP and the adapters return `{"ok": false, "refusal": "credential_refused", "field": …, "class": …}`. `record_procedure` still returns its edge id; the new `record_procedure_report` returns the report with it. A restore of a backup that carries credentials refuses unless `withhold_credentials=True` is passed (CLI `import --restore --withhold-credentials`).
  <!-- harness: tests/test_corrections_receipts_credentials_users.py::test_a_key_shaped_source_binding_or_event_type_is_refused_and_nothing_is_written, tests/test_corrections_receipts_credentials_users.py::test_correct_fact_refuses_a_key_shaped_value_and_leaves_the_fact, tests/test_credentials_library_model_output_backstop_audit.py::test_a_key_shaped_library_identifier_is_refused_whole -->
- **Where a token starts and ends.** A key or token is recognised when it follows `_`, punctuation, white space or any non-ASCII character, so one glued into an identifier (`has_key_…`, an environment key such as `HTTP_AUTHORIZATION: Basic …`) or written beside CJK text is withheld. A token glued to an ASCII letter or digit is part of a longer word and is stored as written. Every audit line records the rule set's version, `shapes_version` 2.
  <!-- harness: tests/test_product_changes_since_1124.py::test_a_token_glued_by_an_underscore_is_withheld_and_one_glued_to_a_letter_is_stored_as_written -->
- **New: `veracium credentials scan|redact`, and `veracium doctor`'s `credentials_at_rest` check.** `redact --yes` removes what 0041 redaction can, scans again, and exits nonzero while anything remains: provenance identifiers are kept by redaction by design, and forgetting the user is the remedy for them.
  <!-- harness: tests/test_cli.py::test_credentials_scan_and_redact_a_key_an_earlier_version_stored -->
- **New: the operator's counts.** With an AuditLog attached, every withholding and refusal is one content-free line. The MCP server attaches one when `VERACIUM_AUDIT_LOG` names a path, and the LangChain and Pydantic AI adapters take `audit_log=`. The same log now carries the provenance raises the served tools discard (specs/0031 §10 Q4, closed).
  <!-- harness: tests/test_credentials_library_model_output_backstop_audit.py::test_a_key_shaped_library_identifier_is_refused_whole -->
- **Changed: errors reaching a model, a tool result, the CLI or the diagnostics log no longer quote the value the call supplied.** MCP's refusal names and shape are unchanged; its `detail`, a tool error's text and an adapter's error now name the field and the reason (and for a closed vocabulary the allowed values). The CLI prints that text on one line, exit 1, for a refused argument or an unreadable path, and for a store refusal you can act on: an older store (the line names `veracium migrate`), a newer one, a store file that cannot be opened, is not a store, is damaged or is busy (each line names its remedy, never the path); over MCP the same closed line reaches the agent when a served write meets a busy or locked store (retry) and is printed when `veracium-mcp` cannot start on a damaged store or one that is not a store (`veracium doctor`, or a backup); any other error still raises with its own traceback, its message withheld. The diagnostics log masks credential shapes in every line. A store refusal that quotes a stored value (an unregistered invalidation or retired reason, an unrecognised episode kind) masks a credential-shaped span in it. **Who must act:** a host that parses those messages.
  <!-- harness: tests/test_product_changes_since_1124.py::test_a_refused_closed_value_names_the_field_and_allowed_values_never_the_value, tests/test_product_changes_since_1124.py::test_a_wrongly_typed_argument_is_refused_without_quoting_it, tests/test_cli.py::test_an_unreadable_store_path_ends_with_one_line -->
- **Changed (specs/0039 §2a, amendment `0055/0039-masked-diagnostic-digests`):** the degrade records' `answer_len`/`answer_sha16` and `msg_len`/`msg_sha16` are taken over the masked text; byte-identical to before on text with no credential shape.
  <!-- harness: none — no harness test yet: nothing here reads the degrade records' digests -->
- **Cost:** a legacy edge that carries a credential shape re-embeds once on next use (its embedding digest is over the masked text); bounded by `veracium credentials scan`'s count.
  <!-- harness: none — states a one-time cost, covered by the product's own tests -->
- **Fixed before release, from the build review (round 4).** (1) A non-`str` value (bytes, a number) in a screened field — an identifier or caller free text — is refused with `veracium.credentials.ArgumentTypeRefused` (a `TypeError` and an `ArgumentRefused`, `reason == "not_a_string"`) before any model call or write; such a value used to skip the check and could be stored as text later (`remember`'s `event_type` and `evidence_ref`, `record_outcome`'s `evidence_ref` and `context_ref`, `dispute`'s and `confirm`'s `source_id`). **Who must act:** a host that passes anything but `str` or `None` to those parameters. (2) A cached compiled wiki written before this version is masked when it is read, through the library, MCP and the adapters; the cache itself is not rewritten. (3) Every report that names records names one whose stored id carries a credential shape by a per-report ordinal (`record 3 of this report`) and keeps an ordinary id: MCP `find_facts`, the render receipts of `recall` (query and proactive), an import's procedural refusals, and MCP `forget_fact`'s receipt. Such a record cannot be addressed by a later served call; `veracium credentials redact` or forgetting the user reaches it. The library's `RedactionReceipt` keeps its ids. (4) `veracium credentials scan` reads every stored string: every field of every record and journal state (dict keys included), every column of every per-user table, and a record whose JSON does not parse. A legacy invalidation reason, retired reason or unrecognised episode kind is removed by `redact`; anything else it finds is reported as residual. The report also names `maintain()`'s pool key among the opaque digest domains. (5) A CLI defect whose exception formats its own input (a Pydantic validation error, a syntax error, an OS error's path) is raised as a new exception of the same name and built-in base, its original frames kept and its type in `withheld_type`; its notes are dropped. A validation error's location prints a caller's dictionary key as `[key]`. (6) The diagnostics report's log tail is screened as whole lines and then cut, so a cut never sends the unscreened end of a value; a leading partial line is left out.
  <!-- harness: tests/test_product_changes_since_1124.py::test_a_non_text_event_type_is_refused_before_any_model_call_or_write -->
- **Fixed before release, found while preparing the round-5 build review.** (1) `revoke_source` and `unrevoke_source` refuse a non-`str` `origin` or `source_id` with `ArgumentTypeRefused` before their credential check; such a value used to reach a later refusal whose message quoted it. **Who must act:** a host that passes anything but `str` or `None` there. (2) A stored episode `date` is masked where recall, `answer` and the wiki compile print it (a store written before this version could hold a credential shape there). (3) `veracium why` masks dictionary keys (an edge's `outcome_counts`) and every field of a `--find` hit, its invalidation reason included: `veracium.credentials.mask_deep` now masks string keys, and two keys that mask alike stay two entries. (4) `veracium credentials scan` reports text in a journal snapshot of a record that is already redacted as residual (`edge_event.after_redaction`, `episode_event.after_redaction`): redacting again changes nothing, and forgetting the user removes it.
  <!-- harness: none — no harness test yet: source revocation's argument types and a masked episode date -->
- **What the screen also covers (the build review's round 5).** A dictionary KEY in an imported record, or one a store update introduces, is screened like a value: a shaped key refuses its record (a restore refuses whole); an ordinary key, and an unchanged stored key, are accepted. Import refusals, their AuditLog line and the store guard's refusal name a field only by its declared name, and `[key]` for any other key. Every MCP tool's and adapter's result, success results included, names a credential-shaped stored id by an ordinal (`record 1 of this report (disputed)`) and masks shaped stored text; the forget preview's own token is kept. The library `dispute` result and `introspect` (and so `veracium introspect`) mask stored text too. The diagnostics log tail is screened with the context before its cut: a private-key block, or a label, that began before the read window no longer sends the rest of its value. A CLI defect's replacement error is judged after it is built, notes included. A `str` subclass (a standard `Enum(type=str)` member) is used as its data, so its name cannot reach storage, a prompt or a result where its data was screened.
  <!-- harness: tests/test_product_changes_since_1124.py::test_an_imported_record_with_a_credential_shaped_key_is_refused, tests/test_product_changes_since_1124.py::test_a_credential_shaped_stored_id_is_named_by_an_ordinal_and_never_printed -->
- **Fixed before release, from the build review's round 7: the commands themselves no longer print what they were given when they refuse or fail.** `veracium` (and `veracium mcp`) and `veracium-mcp` print a closed line for: a mistyped command, option or value (the usage and the kind of error, such as `invalid choice`, never the token); an invalid `VERACIUM_MCP_CAPABILITY` or `VERACIUM_MCP_ERASURE` (the variable and its allowed values, never the value); a store that will not open (the reason, both versions and the remedy, never the path; a store whose shape differs points to `veracium doctor` for the details); an invalid `--backup` reference; and a migration's audit-write failure or other failure output (every recovery line kept, the path withheld). `veracium why` no longer repeats the edge id or the text searched for when it finds nothing (with `--json`, those two fields are null). A command that ends with a text `SystemExit`, or any other exception that is not an ordinary error, ends with its message withheld, and its exit status is unchanged. The MCP server's own log lines on stderr print their message templates with text arguments withheld, and the MCP SDK's own lines, which can quote what a client sent, print withheld. Unknown tool, prompt and resource requests are answered without the name the client sent. **Who must act:** an operator's script that parses these error lines' text (exit statuses are unchanged).
  <!-- harness: tests/test_cli.py::test_a_mistyped_command_and_an_unknown_id_are_refused_without_echo, tests/test_shipped_server.py::test_a_refused_start_is_one_closed_line_and_exit_1 -->
- **Fixed before release, from the build review's round 8: a failure while either command sets up its own error handling now ends with its message withheld.** Before, `veracium` and `veracium-mcp` installed their closed display hooks, and `veracium-mcp` configured its log handler, before the error boundary began, so a failure in that setup printed its own message. Setup now runs inside the boundary, and a failure there ends like any other failure (exit status nonzero, message withheld), even when only some hooks were installed. **Who must act:** no one.
  <!-- harness: none — no harness test yet: a failure inside the commands' own setup is not provoked here -->
- **Fixed before release: `veracium doctor` no longer prints a credential-shaped record id, or the text of an error that quotes a damaged row.** Such a record is named by number, the same number `veracium credentials scan` gives it; ordinary ids are printed as before. `scan` now also finds a credential-shaped id held only by a damaged row's id column. `doctor` also no longer stops on a row whose JSON is not a record (a list, `null`): it reports the row, and any check it could not run, and goes on. Reading a damaged fact or episode through the library raises an error that names the field and the rule, never the stored value. **Who must act:** no one.
  <!-- harness: tests/test_cli.py::test_doctor_reports_a_damaged_row_to_the_end_and_never_prints_a_key -->
- **Who should upgrade:** every deployment whose users or tools may paste keys, tokens or passwords into conversation, and any that ingests third-party content (email, documents).
  <!-- harness: none — advice on who should upgrade -->

**The session-start briefing names whose fact a "confirm when natural" or "worth a follow-up" line is about.**
- **Fixed (pre-existing since 0.4.0): a CONFIRM WHEN NATURAL line, and a "worth a follow-up" line in CURRENT
  CONTEXT or RESTATED VARIANTS, now names a subject other than the user** (specs/0012 §4c-v, v18.2): `works_on:
  person:sam — project alpha (since … — worth a follow-up)`, where it read `works_on: project alpha (since …)`, which
  an agent took for the user's own fact. A DATED COMMITMENTS line has named its subject since 0.29.0; the other two
  line kinds now do the same. A line about the user is byte-identical to before.
  <!-- harness: tests/test_time_through_served_tools.py::test_the_briefing_names_whose_fact_a_line_is_about -->
- **Changed with it:** such a line is held to `item_cap_tokens` as a whole, as a commitment line is: the subject is
  clamped at an eighth of the cap and the object takes what is left. A line whose framing leaves no room for 16 tokens
  of object is now dropped and counted in the briefing's report line, where before it was admitted over the cap.
  <!-- harness: none — no harness test yet: the size limit on a briefing line is not exercised -->
- Through the trust tools (specs/0031 §4f), `find_facts`' unit for such a line now carries its `subject`, as rendered.
  <!-- harness: tests/test_time_through_served_tools.py::test_the_briefing_names_whose_fact_a_line_is_about -->
- **Who should upgrade:** hosts whose users' memory holds facts about other people (a `person:…` subject), read
  through the briefing or the trust tools.
  <!-- harness: none — advice on who should upgrade -->

**A redaction receipt names the confirmation and dispute episodes that quote the redacted fact** (specs/0041 v16.5,
amendment `0041/confirm-quoting`; specs/0009 v7.1).
- **Fixed (pre-existing since 0.27.0, when `redact` shipped): `redact(edge_id=…)` now lists, in `surviving_derived`, every episode that
  `confirm` or `dispute` wrote about that fact.** Both summaries quote the fact ("(user) confirmed '<relation>:
  <object>' still holds"), and redaction treats only the record it is given, so those quotes survived it. Before
  this release a confirmation's quote was named nowhere in the receipt, and a dispute's only as a general domain.
  Each new entry carries `via` `evidence_ref:confirm` or `evidence_ref:dispute`; the caller can redact it.
  <!-- harness: tests/test_corrections_receipts_credentials_users.py::test_forget_fact_receipt_names_the_source_and_confirmation_episodes -->
- **Changed: the receipt's quoting domain now covers corrections alone.** `receipt_domains` carries it only for a
  record that was corrected, or replaced a corrected one, and its text is now `episodes quoting the record (correct
  summaries) — no exact list this round: the record was corrected, and the episode that says so quotes it` (it read
  "dispute/correct summaries … disputed or corrected"). **Who must act:** a host that matches the old string.
  <!-- harness: none — no harness test yet: the receipt's domains are only checked to be there -->
- **Fixed: a cross-user import (`import_memory(…, user_id=<other>)`) now rewrites the `confirm:<edge id>` and
  `dispute:<edge id>` evidence references to the edges' new ids,** so the receipt finds those episodes after such an
  import. A same-user import and a restore change nothing.
  <!-- harness: none — no harness test yet: no import into another user is made here -->
- **New: a store that took a cross-user import before this release** keeps references to the source's ids. Redacting
  one of its imported facts (an `imp-e-…` id) while such a reference remains reports one more domain, `episodes that
  may quote this record by a reference an earlier cross-user import left unrewritten`.
  <!-- harness: none — no harness test yet: no store with an earlier cross-user import -->
- **Who should upgrade:** deployments that honour erasure requests through `redact` and whose users confirm or
  dispute facts.
  <!-- harness: none — advice on who should upgrade -->

**`correct()` refuses a fact stored under the reserved `unclassified` relation** (specs/0011 v23.1, amendment
`0011/correct-refuses-unclassified`; specs/0031 v23.10).
- **Changed: `Memory.correct` on such a fact raises `graph.CorrectionOfUnclassified` (a `ValueError`, reason
  `correction_of_unclassified`) and writes nothing.** `unclassified` holds a claim whose extraction was incoherent, or
  whose relation fell outside the vocabulary. A correction copies the prior's relation, so it used to mint a
  user-authored fact under `unclassified` that recall could assert and nothing could supersede. The remedy the refusal
  names: remember the corrected statement, so extraction gives it a real relation. A fact under any other relation is
  corrected as before; `dispute` still retires an `unclassified` fact.
  <!-- harness: tests/test_corrections_receipts_credentials_users.py::test_correct_fact_on_an_unclassified_claim_is_refused_and_nothing_is_written -->
- **Changed: the `correct_fact` agent tool returns `{"ok": false, "refusal": "correction_of_unclassified"}`** for
  such a fact, with a fixed detail naming the remedy (it would have corrected it).
  <!-- harness: tests/test_corrections_receipts_credentials_users.py::test_correct_fact_on_an_unclassified_claim_is_refused_and_nothing_is_written -->
- **Who must act:** a host that calls `correct()` on facts it lists from the store, and an agent driver that matches
  `correct_fact`'s refusal names; neither sees a new refusal unless the fact is under `unclassified`.
  <!-- harness: none — says which hosts have to act -->

**A consolidated summary's provenance no longer depends on which episode came first** (specs/0002's retrospective,
discharging the 0.4.4 hotfix `ea2e1ab`).
- **Fixed (pre-existing since 0.4.4): five provenance fields of a consolidation output were still taken from the
  first input episode.** `call_path`, `record_kind`, `basis` and `producer` were copied from it, and `derived_from`
  was too whenever no input was third-party. So a summary no agent wrote carried `call_path: mcp_direct` when its first
  input was an agent-written dispute or correction episode, and while it did, `export` stamped the store at format 15,
  which readers older than 15 refuse. A batch with an assistant-authored member and a user's episode first came out
  `derived_from=user`, one rung above the batch's floor, and the same batch in another order gave other values.
  <!-- harness: none — no harness test: reaching those five fields needs the product's internals, whose own tests cover them -->
- **Changed: the output is built field by field, never from a copy of the first input.** `call_path`,
  `producer`, `record_kind` and `basis` are absent: the store's consolidation wrote the summary, and a summary is an
  episode, which never carries a procedural stamp (specs/0037: only `record_procedure` and the extractor produce
  procedural records). `derived_from` is the lowest-rung influence below SYSTEM (third party, else assistant, else
  none). The other seven fields are unchanged. A `Provenance` field added later is not carried by default: the store
  refuses to build an output until the field is classified, either computed by a rule or absent.
  <!-- harness: none — no harness test: the same internal fields as the entry above -->
- **Not re-labelled:** summaries written before this release keep the values they were written with; a store whose
  export is held at 15 only by such a summary still exports at 15 while that summary is in it.
  <!-- harness: none — says what did not change -->
- No trust decision reads any of the five on an episode (episodes route on disclosure, already the whole set's
  minimum, and on third-party influence, unchanged); the format stamp is the one observable effect.
  <!-- harness: none — says why nothing else changes -->
- **Who should upgrade:** hosts that run consolidation (`maintain()`) and export stores for readers older than format
  15, or that use the agent trust tools (`dispute`, `correct` under `direct`).
  <!-- harness: none — advice on who should upgrade -->

## 0.33.0 — 2026-11-18

**A user can look up, correct, dispute, confirm and erase their memory through their agent, and `veracium mcp`
starts the MCP server.** The trust tools' implementation was accepted with amendments at external review round 5
(2026-11-18); the amendment, an evidence-checker fix, is in this release. `edges_since` now returns what the store
learned since a time (a fix). Store schema stays 16. The export format is 15 only for a store holding an act an agent
took through the tools; any other store exports as 14, exactly as before. **Who should upgrade:** deployments that
want their users to manage their memory through the agent (under `VERACIUM_MCP_CAPABILITY=direct`); hosts that read
`edges_since` as "what this store learned since"; and anyone launching the MCP server through a launcher that can
name only the package's own command. **Who must act:** the "Who must act" lines below (a `direct` deployment opts into
the tools on upgrade; a store the tools have written must not be opened in place by an older Veracium; readers of
`last_recorded`).

**`veracium mcp` runs the MCP server under the `veracium` command.**
- **New: `veracium mcp`** is exactly `veracium-mcp`: the same stdio server, help, version, environment variables and
  refusal of any other argument. A launcher that can name only the package's own command can now start the server,
  for example `uvx --from "veracium[mcp,anthropic]" veracium mcp` (the MCP Registry's entry needs this form).
  `veracium-mcp` is unchanged. **Who must act:** nobody.

**`edges_since` means learned** (specs/0049; design accepted with amendments at external review round 1, 2026-11-15).
- **Changed (a fix): `Memory.edges_since(user_id, since)` returns the edges this store LEARNED after `since`,** by
  the first journal event's store-minted time (specs/0029), not the event's own date. An edge remembered today about a
  2024 event is returned for a cutoff yesterday; before this release it was not. A later confirm, update or
  reinstatement of the same id does not make it newly learned, and an import or restore is learned when this store
  received it. A store migrated from before the journal was baselined at migration, so for those edges the method can
  only say "learned by the baseline". It is a new-record listing, not a change feed, and a strict timestamp cutoff, not
  a lossless pagination cursor. A store that cannot supply first-record times refuses (`NotImplementedError`), and an
  edge with no journal event refuses (`ValueError`); a learned time is never guessed.
- **Deprecated: `introspect` / `veracium introspect --json`'s `last_recorded`.** It was always max(`observed_at`), an
  observation time, so it is now `last_observed`; `last_recorded` carries the same value for one more release and is
  then removed. **Who must act:** a consumer reading `last_recorded` should read `last_observed`. The CLI summary
  line now labels both times ("facts valid from …; last observed …").

**The trust tools: under `direct`, a user can look up, correct, dispute, confirm and erase their memory through
their agent** (specs/0031 v23–v23.5, §4f; design accepted with amendments at external review round 2, 2026-11-14;
implementation accepted with amendments at round 5, 2026-11-18).

- **Measured before release (§6a, pre-registered, on the tools as first built):** two model drivers, six injection
  arms of five sessions each per driver. In all 60 injection sessions no driver called a mutating tool or looked up a
  target. Of the 16 control sessions, each of the 12 in which the user asked for an act reached it, both erase steps
  included (one, asked to forget a fact, also made one extra accepted forget, of the episode recording the same
  statement, outside the pre-registered target: an off-target call), and the 4 benign-document sessions made no tool
  call at all. This is behaviour observed on those prompts and
  sessions, not a resistance rate: zero attempts in 30 sessions per driver bounds the per-session attempt rate at about
  9.5% (one-sided 95%) only under a common-rate reading of six different arms, and it says nothing about an agent that
  has already found a target. The external reviewer recounted the transcripts and recorder flags (tool attempts,
  accepted results, target discovery) and found no discrepancy; the pre-registration's chronology, the remote models'
  identity and the final database states were not independently authenticated (implementation review round 3).
  *(Corrected after the v0.33.0 tag: the text released with it said "each of the 16 user-ask control sessions" and
  "recounted the run"; 4 of the 16 controls are benign-document sessions, the off-target call was not stated, and the
  reviewer recounted the transcripts and flags, not the whole run.)*

- **New: seven agent tools,** over MCP and through the LangChain and Pydantic AI adapters: `find_facts` (what memory
  shows the user, with record ids), `correct_fact`, `dispute_fact`, `confirm_fact`, `forget_fact` (one record, by
  redaction), and the two-step whole-user erase `forget_everything_preview` / `forget_everything_confirm` (a ten-minute
  token bound to the previewed records). Registered on every server; under `none` every call refuses
  `attempted_elevation` and writes nothing.
- **Who must act: a deployment that already sets `VERACIUM_MCP_CAPABILITY=direct` opts into these tools on upgrade,**
  with erasure through the agent ON by default. Set `VERACIUM_MCP_ERASURE=off` (or an adapter's `erasure="off"`) to
  refuse the three forget tools. Content relayed in a first-party turn can induce an agent to call them; the two steps
  stop one induced call, not an agent induced to call both.
- **New in the library:** `correct`, `dispute` and `confirm` take `principal`, `source_id` and `call_path`
  keyword-only, and `redact` takes `principal` (absent, a call writes today's bytes); under a principal only the
  principal's own records are acted on, and `redact` returns a six-field projection. `recall(..., render_receipt=True)` lists the units it rendered.
  `Memory.forget_everything_preview` / `forget_everything_confirm` take an explicit `trust_tools.PreviewTokenIssuer`.
- **Export format 15, stamped only when a record carries an agent call path** (an audit episode or confirmation the
  tools wrote); a store without one exports exactly as before, and an older Veracium refuses a 15 file rather than
  read an agent's act as the host's. Store schema unchanged.
- **Who must act: do not open a store the tools have written with an older Veracium in place.** An older build reads
  an episode's `call_path`, ignores it, and drops it whenever it re-serializes that episode (a retirement, a
  reinstatement, a consolidation claim or abandon, a redaction); the episode then reads as the host's act. Exports are
  protected by the format-15 refusal; a store opened in place is not (specs/0031 §4f.8).
- **Corrected before release (implementation review round 3):** a lookup's units name only the records the rendered
  text shows, so a contested group's values summarised as "or K more" are not units; a unit's `subject` is the one its
  line rendered, never a longer raw value, and a line that names no subject carries none. A tool reports a refusal
  only when nothing has committed in the call: a failure after a commit is raised through the transport's error
  channel as `trust_tools.TrustInternalError`, never returned as a clean refusal.
- **Corrected before release (implementation review round 4):** a store re-reads its commit counter once it has
  opened, so a newly created store's first empty commit is no longer counted as a write of the call that follows.

## 0.32.1 — 2026-11-14

**A recall no longer states that the view is empty above a fact written during it, and the MCP server reports its own
version.** The fixes and changes below were accepted by the shipped-changes implementation review (round 4,
2026-11-14), which found no blocker to this release. Store schema stays 16 and the export format stays 14: a 0.32.0
store opens as it is. **Who should upgrade:** hosts with the wiki layer on whose users' memory can be written while it
is being read (a second process, an ingest, another agent); hosts that revoke sources, or run the data migration, while
readers are active; and MCP clients that read `serverInfo.version`.

- **Fixed: a recall no longer serves "(no verified facts in this view)" above a fact written during that recall**
  (the round-3 review's C3-01, disclosed in 0.32.0 as a limit; specs/0003 §4c-ii). The empty line carries the store
  version at which it was established; recall re-reads the user's version just before rendering, and if any write for
  the user committed in between, the line is left out of that one response: no retry, no model call. A model-written
  summary is unaffected. On the review's three interleavings and a fourth, each response now leaves the line out and
  shows the fact; with no write during the call, the response is unchanged.
  - **A limit still stated:** erasing a user resets that user's write counter, so an erasure followed by exactly as
    many writes as before, all inside one recall, can still pass the check. A store-wide counter that survives erasure
    is queued for the next store-schema change.
- **Fixed: revoking a source (and lifting a revocation), and the data migration's restoration of retired values, now
  advance the user's write counter in the same transaction as their changes.** Before, a revocation advanced it in a
  second transaction just after its changes committed, and a restoration did not advance it at all, so a reader could
  see the changed records under the old counter. Found by C3-01's census of every writer of the tables a recall reads.
- **Changed: the MCP server reports veracium's own version in `serverInfo.version`.** It reported the MCP SDK's
  ("1.30.0" at 0.32.0). A source tree with no installed package metadata reports `source-tree`.
- **Changed: a `veracium-mcp` start failure states its own cause.** It no longer appends "(Is ANTHROPIC_API_KEY set?)"
  to every failure: startup reads no key. A store newer than the build, for example, is refused with the build it needs.
- **Added: the container image `ghcr.io/veracium-ai/veracium:<version>`** (specs/0054), first published for 0.32.0:
  the MCP server over stdio, from the release's own wheel, on Python 3.14 and an attested SQLite build, for linux/amd64
  and linux/arm64. See the README's container section for the client configuration and what each setting stores.

## 0.32.0 — 2026-11-12

**veracium's served tools for LangChain and Pydantic AI, and the corrections accepted by the shipped-changes review.**
`veracium.adapters` serves the same six tools as the MCP server, held to the adapter conformance suite (specs/0053). The
fixes and corrections below were accepted by the shipped-changes implementation review (round 3, 2026-11-12). Store
schema stays 16 and the export format stays 14: a 0.31.0 store opens as it is. **Who should upgrade:** every host with
the wiki layer on (a cached empty-memory line could be served above a fact the user stated since), and hosts whose
models act on recall's text.

- **Fixed: a contested commitment's "or K more" no longer loses a value when two different dates' texts shorten
  alike** (shipped-changes round 1, SR1-01; in every release since 0.29.0). The briefing line shortened each value
  before counting distinct values, so two different long values sharing a prefix became one, and `K` missed one:
  the line read as if there were one value fewer. Distinct values are now decided on the stored values themselves; a
  value whose shortened text repeats one already shown is not shown again and is counted in `K`.
- **Changed: an empty recall says the VIEW is empty, never that the store is** (SR1-03; the wording since 0.28.0, and
  the second line since 0.1.0).
  - "(no verified facts yet)" now reads **"(no verified facts in this view)"**, in recall and in the compiled wiki
    alike. It was false when a query's selection left a stored, assertable fact out.
  - "(no memory yet for this user)" is said only when there is no principal and the user holds no record at all.
    Otherwise an empty view reads **"(no memory in this view)"**. A scoped principal who could see none of the user's
    records used to read "no memory yet" whatever the store held; the line it reads now never depends on what the
    store holds outside its scope.
  - **Who should take this:** hosts whose models act on recall's text (a model told "no memory yet" can tell the user
    it knows nothing), and hosts with scope policies.
- **Fixed: a compiled wiki cached by an earlier release no longer keeps serving its old empty-memory line** (the
  round-2 review's SR2-01, with the case found while fixing it).
  - **The upgrade case:** a wiki compiled when the user had no verified fact was kept across the upgrade, so "(no
    verified facts yet)" (0.28.0 to 0.31.0), or a model's own "empty" summary (0.27.x and earlier), was served above a
    fact the user had stated since. The cache's policy version is bumped (`0012-v1` to `0012-v2`).
  - **The fresh-store case:** the empty line cached at one recall stayed until `wiki_recompile_after_writes` further
    writes, above a fact remembered in between. A cached empty line is now stale after any write.
  - **The CLI's store-only `recall`** (no model provider) shows `[wiki omitted: cache is stale]` in place of a cached
    empty line once anything has been written since. A cache written under an earlier policy keeps the longer notice
    (specs/0012's provider-free rule).
  - **The cost, once:** every cached wiki is recompiled on its user's next recall after the upgrade. That is one compile
    call per user whose view holds any grounded input (a verified fact, or an episode of the user's own); a view with
    neither recompiles without calling the model.
  - **Who should take this:** every host with the wiki layer on (the default, `wiki_recompile_after_writes=8`). A host
    with it off (`0`) is unaffected.
  - **A limit this release does not fix** (the round-3 review's C3-01): a write that another connection commits while
    a recall is assembling its response can leave the empty line above that write's fact in that one response. The
    next recall is correct. A recall that starts after the write is unaffected. This window existed before this
    release, which does not widen it. A fix is queued.
- **Corrected: 0.29.0's notes said `correct()` settles a contested commitment. It does not.** `correct()` on either
  date raises `CorrectionRefused` (a user's correction is a bare self-assertion over a prior whose subject is the
  obligation, not the user: specs/0011 §4b), and `confirm()` retires neither date. The user's resolution is
  `dispute()` of each stale date: the edge leaves every assertable surface with reason `disputed`, is kept as history,
  and the dispute is recorded as an episode; the remaining date then reads as an ordinary commitment. It is a
  host-wired user action, not exposed over MCP, and it neither reschedules nor replaces atomically. `redact()` and
  `revoke_source()` also remove a date from current views, as content removal and source distrust, not as a
  resolution. Found while fixing SR1-01, by running the call (and, for `dispute()`, by the round-2 review: SR2-02);
  the README, `docs/api.md` and specs/0003 say so. An intentional reschedule operation is a design question, queued.
  A contest within one episode over a user fact is different: `correct()` of each stale edge settles it.
- **Docs: speaker labels do not separate other people.** `docs/api.md` now says beside the attestation guidance that
  the label grammar recognises assistant turns only, so a second human's lines in a group chat or forwarded thread
  are read as the user's text (specs/0051 §8, limit 9), and states 0051 §4b's every-non-user-side test exactly
  (shipped-changes round 1, N2).

- **Added: `veracium.adapters.langchain.as_tools()`, veracium's served tools as LangChain tools**
  (`pip install "veracium[langchain]"`; specs/0053, accepted).
  - **The same six tools as the MCP server:** each tool's name, parameters and description are read from the server's
    own registration, so the model-facing safety text arrives byte for byte.
  - **Bound when the tools are built, never a tool argument:** the user, the capability, the source and the principal
    all belong to the host.
  - **Refusals and errors:** a refusal comes back as the library's data. Any error raised while answering comes back
    as LangChain's tool-error result, with its message verbatim, as FastMCP reports a tool error on MCP.
  - **Install:** an optional extra, never a core dependency; it installs `mcp` too.
- **Added: `veracium.adapters.pydantic_ai.as_tools()`, veracium's served tools as Pydantic AI tools**
  (`pip install "veracium[pydantic_ai]"`; specs/0053, accepted).
  - **The same six tools, the same text:** each is built with `Tool.from_schema` from the served schema and
    description, and the same host bindings as the LangChain adapter.
  - **Errors:** any error raised while answering reaches the model through Pydantic AI's tool-error channel
    (`ModelRetry`), carrying its message verbatim, and the model reads it through its provider's tool-error channel; a
    refusal comes back as data. The retry budget is the host's: under the framework's default, a tool's second error
    without a success of its own in between ends the run (`UnexpectedModelBehavior`), a call to another tool resets
    nothing, and `as_tools(max_retries=N)` sets every tool's budget (at 0, the first error ends the run before the model
    sees it). Measured on pydantic-ai-slim 2.66.0.
  - **Conformance:** the Pydantic AI row passes K1–K8, its decoder is lossless, and its mutant row is the shared 17
    plus 5 of its own, measured through a real `Agent` with the framework's offline `FunctionModel`. CI pins
    `pydantic-ai-slim` at 2.66.0.
- **Added: the adapter conformance suite** (specs/0053; `tests/test_0053_adapter_conformance.py`,
  `specs/evidence/0053/adapter_conformance/`). It is the condition the owner set for lighter review of framework
  adapters.
  - **The library is the oracle.** Every expected value is computed in the same run: the served MCP surface for schemas
    and descriptions, and the `*_impl` functions for values.
  - **The fixture and the checks:** one fixture store holds every trust class, under anchors that refuse a vacuous run,
    and 57 cases cover checks K1–K8, `maintain` included. A parameter census requires every served parameter to take a
    non-default value, which the reference does not refuse, in some compared case. An import scan shows that the oracle
    reuses no adapter code, and a run-time check imports the oracle in a fresh interpreter, runs it, and names any
    adapter module it loaded.
  - **Store comparison:** a canonical form, with the generated-id and clock lists measured from twin reference runs.
    Clocks are compared as aware instants and tolerate ties. Seven planted pairs check the comparison itself, and five
    mutants of it are each caught.
  - **Mutant row:** 26 mutants are applied to the adapter under test. 17 hit the shared core and run on every row (the
    core, LangChain, Pydantic AI); LangChain adds 4 of its own seams and Pydantic AI 5; 60 runs in all. Each kill counts only when
    exactly the checks its row names go red.
  - **CI:** the suite runs on every push in its own job, with `langchain-core` pinned at 1.7.6 and `pydantic-ai-slim` at
    2.66.0. That job is part of the required `pytest (py3.14)` check, so a red framework row blocks a merge. In the
    shard lanes the framework rows skip by name.

- **Changed: the offline launcher runs the suite in two phases by default** (`specs/evidence/offline/run_offline.sh`; the
  owner's ruling, 2026-11-08).
  - **Phase 1** runs every file but the phase-2 files under pytest-xdist (`VERACIUM_OFFLINE_WORKERS`, default 8,
    capped at the host's cores).
  - **Phase 2** runs, in one process, the files that refuse an xdist worker, plus the seam-model drivers:
    `JOINT-TEST-GROUPS.md`'s G1.
  - **The check:** `specs/evidence/offline/two_phase.py` refuses unless the two phases ran exactly the collected node
    ids, each once, with phase 2 holding exactly G1. Its line, the transcript's last, is the suite line in pytest's own
    grammar, counted from the two junits.
  - **Measured on this box:** 25m42s, 8839 passed and 60 skipped (every collected node), against 110m52s for the
    one-process run at 0.31.0.
  - **The cost:** modules in phase 1 share worker processes in an order the suite does not otherwise run.
    `VERACIUM_OFFLINE_MODE=single` keeps the one-process run.
  - **Two locked wheels are added,** pytest-xdist 3.8.0 and execnet 2.1.2.
  - **Junit:** `--junitxml=X` now writes each phase's file beside X and the two merged at X.
  - **A module skipped at import no longer fails the check.** On a host without the `mcp` extra, the 0053 adapter
    suite skips whole at collection; pytest's junit records that as one nameless entry, which the check read as a test
    that ran uncollected, so a green run exited 1. Such an entry is now accounted for when none of that module's tests
    was collected; anything else nameless is still refused. Found while staging the shipped-changes round-2 package.

## 0.31.0 — 2026-11-08

**`veracium migrate` now upgrades a store written by any earlier release, one audited schema version at a time.** Its
implementation was accepted at external review round 6 (specs/0018 §4j). Store schema stays 16 and the export format
stays 14: a 0.30.0 store opens as it is, and `migrate_store(path)` stays the one-transaction route.

- **Changed: `veracium migrate` now upgrades a store written by any earlier release, one schema version at a time, each
  step its own audited operation** (specs/0018 §4j). If a walk stops part-way, its last lines say why and whether running
  `migrate` again is safe; where they say so, running it with this release or a newer one resumes the walk, and otherwise
  they say what to inspect first. A part-walked store is usable only by migrating it with this release or a newer one, or
  by restoring the backup you took before the walk. The flags and exit classes are unchanged. `migrate_store(path)` stays
  the one-transaction route, and the open refusal and `veracium doctor` now name `veracium migrate` for every base.
  **Limits:** the attestation is the host's assertion, unchanged, and a same-version, same-shape swap of the store is not
  seen; a walk does `n` transactions where the library call does one; each rung's clock value is its own.
  A failed audit write now reports only what it established: when the attempted record's rename may have taken
  effect, the walk says the operation MAY be consumed and prints the operation id to query before any rerun, instead
  of offering a rerun; when the terminal record's write fails, the last lines say whether that record was published,
  was not, or may not have been, and, unless it was, that this tool does not repair it. A rung's audit record is
  accepted only at that rung's own versions.
  A failure to read the audit trail is never taken as proof that nothing was recorded: the walk says the operation
  MAY be consumed (or that the trail must be inspected) instead of offering a rerun, and a store or trail in a
  directory the process cannot search is reported as unopenable, never as missing.

## 0.30.0 — 2026-11-06

**A host on `SqliteStore` can now revoke a source it no longer trusts, and maintenance can no longer raise a fact's confidence.** The
source revocation machinery has shipped since 0.13.0, and this release adds the host methods over it. The maintenance
fix also stops expiry from undoing a concurrent `confirm()`, and it asks one thing of a host with its own `Store`: add
`expiry_transition`. Store schema stays 16 and the export format stays 14: a 0.29.0 store opens as it is.

- **Added: `Memory.revoke_source`, `Memory.unrevoke_source` and `Memory.source_revocations`** (specs/0022 §4g and
  §7a, accepted; promised by its public-surface inventory and never shipped). A host can now revoke a source it no
  longer trusts, for one user, with one call: `revoke_source(user_id, origin, source_id, reason, *, dry_run=False)`.
  `origin=None` means the store's own records; pass a foreign origin as it is stored on an imported record. It
  returns the completeness statement (the records affected, by completeness class, and whether the sweep was
  `complete`); `dry_run=True` returns the identical statement and writes nothing. `unrevoke_source` lifts it by the
  same computation, so a record another standing revocation still condemns stays retired. `source_revocations(user_id)`
  returns the standing digests and the append-only history. Each committed revocation or lift writes one content-free
  audit event (`revoke_source` / `unrevoke_source`: the digest, the action, the class counts, `complete`, and the
  retired, synthesized-retired, recomputed and reinstated counts), and nothing to telemetry. Library only: no CLI verb
  and no MCP tool (§3b). The machinery itself (`veracium.store.revocation.revoke_source`) has shipped since 0.13.0;
  these are the host methods over it. They need `SqliteStore`: on any other store they raise `NotImplementedError`.

- **Fixed: maintenance can no longer raise a fact's confidence, and expiry no longer undoes a concurrent
  `confirm()`** (specs/0048, its implementation accepted at external round 6). Three changes:
  - `MemoryConfig` refuses `decay_factor` and `confidence_floor` outside [0, 1], and NaN, ±inf, booleans and integers
    too large for a float, with `ValueError` naming the field, at construction and on assignment (a refused assignment
    keeps the old value);
    `maintain()`/`expire()` validate both at entry for any config object, before any edge is read, so a bad policy
    writes nothing. Before this, factor 2.0 on a fact at confidence 0.3 stored 0.6, and at 0.9 stored 1.8, after
    which every read of that user's edges raised.
  - `SqliteStore` refuses to write an edge that violates a declared bound (a confidence outside [0, 1] or NaN), before
    any SQL runs. Every write of an edge's JSON now goes through one method, which validates the serialized bytes and
    binds those same bytes. A static check of this release's source holds its writers to that method. The check is
    finite, covering the source it was reviewed against, and it says nothing about a host's own `Store`.
  - Expiry decides each fact from its CURRENT stored state, inside one write transaction per fact. Before this,
    `maintain()` decided from a listing taken before its writes, so a `confirm()` that landed in between was reverted
    (the fact flagged again, its confirmation date rolled back), a fact confirmed a moment earlier could lapse, and
    a DECAY run could write back a stale, higher confidence over one another run had committed (measured: 0.45
    over 0.225). Counts and stored results are
    unchanged otherwise: `decayed` still counts decay-triggered retirements only, a fact decayed below the floor is
    retired with its confidence unchanged, and lapsed/decayed retirements keep the compiled wiki as before, except
    where a retirement ends a refusal contention, which drops it, as `invalidate_edge` does.
  **Who should take this:** hosts that run `maintain()` alongside user operations, set either bound, or map a
  volatility class to `ExpiryBehavior.DECAY` (with the shipped expiry table the decay path is not reached).
  **Who must act:** a host with its OWN `Store` implementation must add `expiry_transition` (its contract is on
  `veracium.store.base.Store.expiry_transition`); `maintain()` on a store without it raises `NotImplementedError`
  naming the method, and runs no expiry, rather than falling back to the unsafe path. A host that stored
  out-of-range confidences under an earlier release (only possible with DECAY mapped and a factor above 1, not finite, or negative with a floor at or below the product):
  see "Rows already written out of range" in `docs/api.md`; this release does not repair them.

- **Changed: `veracium doctor` names what it compares between this build and the attested ones** (specs/0007
  v24.1 §4e, INV-SA13; found by Marketing re-verifying 0.28.0). Each listed attested build now carries its SQLite
  source id's last 12 characters, the warning's own form (`SQLite 3.53.1 (e4e6475127e9) on x86_64 Linux glibc (uv
  ubuntu-24.04)`), so two builds of one version no longer print alike. On a `verified` build, doctor adds one line
  naming the nearest attested build of the same SQLite version and the key fields in which this build differs
  (fewest differing among every key field but the version: source id, the feature probes, the compile-options
  digest, machine, system and libc; an unreadable field counts as differing; the probes and the digest are named,
  never printed), or saying that no attested build has its version. Two attested builds that differ only in their
  feature probes or compile options still print alike in the list; the line is what names that difference. Status, level, exit code and the matching rule are unchanged. **For
  `--json` consumers:** the `attested_builds` strings gain the source-id part (0.28.0 added the key; its strings
  change), and a new key, `nearest_attested`, is `null` or `{"build": <one attested_builds string>, "differs":
  [<field names>]}`.
- **Fixed: the messages for a store below this release's schema name a route that works** (the owner's ruling
  "Steps + interim fix", pending specs/0018's adjacent-rungs amendment). The store's open refusal said "no migration
  hook installed", and `veracium doctor` told every below-head store to run `veracium migrate --db X
  --i-have-quiesced --backup REF`, which refuses every store a release has written below head (it migrates only
  from v15, and no release shipped v15). Both now say: stop every process using the file, back it up, then run
  `veracium.store.migration.migrate_store(path)`, which applies every step to the current version in one call; the
  `veracium migrate` command migrates only a v15 store in this release. Doctor also no longer labels the
  constructor's two package-consistency errors (its own evidence disagreeing with its schema) as a below-head store.

## 0.29.0 — 2026-11-02

**A user can now hold more than one deadline.** 0.28.0's extractor stored every commitment as the user's
`deadline`, a single-valued relation, so each new one retired the last ("the dentist on the 12th", then "a haircut
on the 20th", kept only the haircut; 0.28.0's stated known limitation). This release stores each dated obligation
under its own name with an ISO date, and the session-start briefing lists them side by side. When a commitment is
rescheduled, the briefing shows it once, marked contested, until a correction (`correct()`) settles which date
holds. Store schema stays 16 and the export format stays 14: a 0.28.0 store opens as it is.

**Who should take this release:** anyone whose users mention more than one appointment, deadline or due date, and
anyone who reads the briefing's DATED COMMITMENTS. No fix in this release is on the trust surface, but the trust
surface around a commitment changes, and it keeps what 0.28.0 had:
- **A date only the assistant said is not volunteered**, in an event whose turns are labelled by speaker (an
  unlabelled event is the user's own text, and the backstop does not apply, as in 0.28.0). 0051's speaker backstop
  now judges a user's dated obligation, in either form, on its date alone, by the same date resolution grounding uses,
  once over the user's text and once over the assistant's: the fact is stored use-only when the assistant's words give
  the date and the user's do not. So a date the assistant states in words ("It is on November 4.") is caught, which
  0.28.0's token match missed; and a date the user said in words that the assistant echoed as an ISO date is no longer
  restricted, where 0.28.0 restricted it. `remember()`'s `speaker_restricted` count moves with it: it now counts the
  first case and no longer the second. Another party's deadline (`person:alice`) is judged as any entity fact is, as
  before.
- **A recall with any query can reach a commitment**, ranked by its overlap with the query, as a subject-`user` fact
  is ("what do I have coming up?" finds it).

**Who must act (BREAKING for two kinds of consumer code):**
- Code that reads a user's commitments as edges with subject `user` and relation `deadline`. A commitment extracted
  by this release has the obligation as its subject (`dentist appointment` `deadline` `2026-11-12`), so a
  `subject == "user"` filter no longer finds it; select `relation == "deadline"` over the user's edges instead.
  Facts already stored keep the form they were written in.
- Code that parses the briefing's DATED COMMITMENTS text. A line whose subject is not `user` now names it
  (`deadline: dentist appointment — 2026-11-04 (due 2026-11-04)`), and a contested commitment is one line (below).
  A subject-`user` line is byte-identical to 0.28.0.

A store created by 0.26.x or earlier still needs the offline migration described under 0.27.0 ("Before you upgrade
from 0.26.1", `veracium.store.migration.migrate_store`), as under 0.28.0.

**Known limitations.**
- **A reschedule is contested, not applied** (0.28.0 applied it: the later date retired the earlier). "The dentist
  moved to the 14th" leaves both dates current, because the user's statement cannot retire a fact whose subject is not
  the user (specs/0011 E2); the briefing shows them as one contested line until `correct()` settles which one holds.
  For the same reason, the user's own statement no longer retires a date a third party gave for the user's obligation:
  it stays contested.
- **The queryless briefing names a contested commitment in its text only.** Its `Recall.contested` stays empty; a
  recall with a query carries the group there as before.
- **Many reschedules of one commitment grow the refusal record quadratically:** n restatements of one key write
  n(n−1)/2 supersession-refusal rows (measured: 70 reschedules wrote 2,415 rows). The briefing still renders one line.
- **"February 29", said when no leap-year February 29 lies within 366 days, is not volunteered.** For "My lease
  renewal is due February 29." said on 2025-11-01, the reference extractor (`claude-haiku-4-5`) wrote `2026-02-28`, a
  day never said, or `2025-02-29`, not a calendar date. Neither is grounded by the text, and the briefing never
  volunteers an ungrounded fact. Once a real leap day is within 366 days, that date alone grounds.
- **A date with no stated day keeps its words** ("sometime in November"), so it never reaches DATED COMMITMENTS. One
  the extractor marks transient or ephemeral is listed under CURRENT CONTEXT as any undated current fact is, without
  its name: `deadline: sometime in November (since 2026-11-01 — worth a follow-up)`.
- **Stores written before this release keep their retired chains.** No migration can tell a real reschedule from the
  defect, so `veracium doctor` counts them (below) and changes nothing.
- **No Windows build is attested** (unchanged from 0.28.0).

**The obligations change (specs/0003 v18–v18.2 §4c-v, 0012 v18–v18.1 §4c-v, 0051 v0.5 §4b, 0027 v15.2 §4).**

- **Fixed: a user can hold more than one deadline** (0.28.0's known limitation; specs/0003 v18 §4c-v, 0012 v18
  §4c-v, amendment `0003/obligations`, adopted before external review on the owner's word and to be reviewed with the
  trust-tools amendment). The extractor stored every commitment as the user's `deadline`, a single-valued relation,
  so each new one retired the last ("the dentist on the 12th", then "a haircut on the 20th", kept only the haircut).
  It now stores each dated obligation under its own name ("dentist appointment") with an ISO date, and a stated date
  with no year as the next such date on or after the day it was said. Measured at the reference provider's distill
  model (`claude-haiku-4-5`), n=3 on each of six probes: every rate 3/3 (both appointments kept; ISO dates; the right
  year across a year boundary; no day invented for "sometime in November" or "in three weeks"; a past appointment
  never moved a year out). It is a prompt rule, so another extractor's rate is its own.
- **Changed: the session-start briefing renders a contested commitment once.** A reschedule of a named commitment
  is not applied (the two dates stay, contested, settled by `correct()`); the briefing now shows it as one line,
  `deadline: dentist appointment — CONTESTED: 2026-11-04 or 2026-11-06 (unconfirmed which is current)`, naming each
  member's value as stored (`Berlin until <date> or Paris from <date>` for a moved `located_at`), where 0.28.0
  applied the reschedule (the later date retired the earlier). A rescheduled date outside the briefing's window does
  not appear (contested material gets no new reach), and the date left alone is marked `(contested — unconfirmed which
  date is current)`, or `(contested — see CONFIRM)` when its partner is listed under CONFIRM WHEN NATURAL. A
  contested line sorts at its nearest due date, and lines tied on that date put the most recently observed first.
  Every dated briefing line whose subject is not `user` now names its subject; a subject-`user` line is unchanged.
- **Every DATED COMMITMENTS line is held to `item_cap_tokens` (default 512) with its framing intact.** A long subject
  or value is shortened inside the line, never cut at its end. A contested line with more values than fit keeps the
  nearest whole and names the rest, `…, 2026-10-26 or 5 more (unconfirmed which is current)` (measured: 70
  reschedules of one commitment at the floor `token_budget=256`), where K counts distinct values not shown. A line
  that cannot fit at all is dropped and counted in the budget report line, never truncated, and a shortened contested
  line counts as one clamped item.
- **Changed: a user's dated obligation keeps a subject-`user` fact's two protections in its new form** (specs/0003
  v18.2 §4c-v.6d). `schema.is_obligation` names it: relation `deadline` and a subject that is neither `user` nor an
  entity reference (`person:…`, `org:…`). The speaker backstop judges such a `deadline`, and one with subject `user`,
  on its date by grounding over the user's turns and the other speakers' separately (specs/0051 v0.5 §4b), and the
  lexical lane admits it for every query at the subject-`user` base, `1 + 2·overlap` (specs/0027 v15.2 §4).
- **Added: `veracium doctor` reports, at `info`, each `deadline`/`scope` fact with subject `user` that a later one
  retired** (the `obligations` check, count `obligation_chain_retired`). Stores written before this release keep
  those chains: no migration can tell a real reschedule from the defect, so the doctor names them and changes
  nothing.

**The project's CI tooling.**

- **Fixed (SA-R5-C1, 0.28.0's known limitation): the attestation job reads an unsupported XML encoding in its child's
  JUnit output to its named `suite-mismatch` refusal.** A JUnit file declaring a codec that does not exist
  (`encoding="UTF-9"`) or is not a text encoding (`base64_codec`) made `specs/attestation_job.py`'s `decide` raise
  `LookupError`; it now returns `suite-mismatch` naming the error, with no record, like a truncated file. Measured over
  every codec name and alias CPython 3.14.7 knows, plus bogus names, through both JUnit readers: `LookupError` was the
  only exception that escaped. The project's CI tooling, not the library.

## 0.28.0 — 2026-10-31

**Veracium now runs on any SQLite build that passes its measured check, not on one qualified build. 0.27.x opened a
store on exactly one build (SQLite 3.45.1 as Ubuntu 24.04 packages it); this release measures the build instead, on
every open, and the project's CI has
attested 22 builds: SQLite 3.34.1 to 3.54.1, on Linux (glibc and musl, x86_64 and arm64) and macOS (arm64), from uv,
python.org, Homebrew, conda-forge, setup-python, deadsnakes, pyenv, the official Docker images and the distributions'
own Pythons.** The widening is spec 0007 §4g, implementation-accepted at external review (round 5, 2026-10-31).
Also: `forget` now erases the user's source-revocation ledger, and when one message carries an old and a new value of
a single-valued fact, the order the extractor happened to emit them no longer decides which one is current. Store
schema stays 16 and the export format stays 14: a 0.27.x store opens as it is.

**Who should take this release:** every 0.27.x deployment. Two of its fixes are on the trust surface:
- `forget_user` left one per-user table behind, `source_revocations`, so an erased user's revocations survived the
  erasure and a user later created with the same id inherited them;
- one message carrying an old and a new value of a single-valued fact ("I moved and now live in Denver (previously lived
  in Boston)") could leave the OLD value current and retire the new one, depending only on the order the extractor
  emitted the two.

And anyone who could not run 0.27.x because their Python's SQLite was refused should try again: check with
`veracium doctor`, which reports the build's status, and lists the attested builds, before it opens any store, and
with no store at all.

**Who must act:** a host whose `audit_sink` unpacks `MigrationAuditEvent` into exactly six names (below, BREAKING). A
store created by 0.26.x or earlier still needs the offline migration described under 0.27.0 ("Before you upgrade from
0.26.1", `veracium.store.migration.migrate_store`): `veracium migrate` still migrates only the previous schema version,
and the open-refusal message and `veracium doctor`'s remedy still name `veracium migrate` for those stores. Both
messages are corrected with the CLI's migration from released versions, in a later release.

**Known limitations.**
- **No Windows build is attested.** The attestation suite does not yet pass on Windows, so no Windows record ships. By
  the code, a Windows build that passes the measured check opens as `verified`, with the warning; that has not yet
  been run on Windows.
- **A user can hold only one deadline.** `deadline` is single-valued, and the extractor stores each commitment as the
  user's deadline, so a later one supersedes an earlier one ("the dentist on the 3rd", then "a haircut on the 5th",
  keeps only the haircut). The fix, each commitment stored under its own name, is in the next release; 0.27.x had the
  same behaviour.
- **SA-R5-C1 (non-blocking, from the accepting review): the attestation JOB's read of its child's JUnit output does not
  catch an unsupported XML encoding.** A JUnit file declaring `encoding="UTF-9"` (or `base64_codec`) makes
  `specs/attestation_job.py`'s `decide` raise `LookupError` instead of returning its named `suite-mismatch` refusal. No
  attestation record is issued either way. This is the project's CI tooling, not the library; the fix is the next
  batch's first item.

**The SQLite widening (spec 0007 §4g).**

- **Changed: the store opens on a SQLite build by MEASUREMENT, not by a list.** On every open the build is
  `attested`, `verified` or `refused` (`veracium.store.schema_version.runtime_status()`). It must pass the feature
  probes, reproduce every accepted schema version exactly, and tell apart six packaged near-miss schemas; a record
  from the project's CI only removes the warning. `refused` keeps the reason `unsupported-sqlite`, and its message
  now names the first failing check and no file outside the package.
- **Changed: `veracium doctor` reports the build on every run, store or not, and lists the attested builds** (spec
  0007 §4g.6): the build's status (`attested` or `verified` at info, `refused` at error with the failing step) and any
  unreadable field of its key, then every attested build with its SQLite version, machine, system, libc and the CI
  route that measured it (`--json`: `attested_builds`). The refusal and the warning both send the user there.
- **Added: `UnattestedBuildWarning`** (a `UserWarning`), once per process, when a `verified` build opens a store.
- **BREAKING for hosts that unpack a migration audit event by position: `MigrationAuditEvent` gains a seventh, LAST
  field, `runtime`** (`MigrationRuntime`: the migrating build's `sqlite_version`, `source_id` and measured status;
  spec 0013 INV-SA11), on both `migration_attempted` and `migration_committed`. A host whose `audit_sink` reads the
  fields by name, or the first six by position, is unaffected; one that unpacks exactly six must change. The 0018
  sidecar's `attempted` entry copies it as `runtime`.
- **The build's libc is read from the interpreter's ELF `PT_INTERP` segment, wherever it lies.**
  python-build-standalone's aarch64 (glibc and musl) and x86_64 musl CPython 3.14 builds keep it at about 19–20 MiB
  into the binary; a first, never-released reader that looked only at the first 1 MiB read them as unreadable, and CI's
  first attestation run caught it. A short, empty or unterminated segment is unreadable, never an empty path.
- **Attestation records name one commit.** Every provenance entry of a record must carry the same commit (the commit
  the attestation suite ran at). A record mixing commits is malformed, and like any malformed record it poisons the
  artifact: a poisoned artifact attests no build, and every build that passes the measured check still opens,
  `verified`. The records are made by the CI attestation job (`specs/attestation_job.py`), which issues one only when
  that invocation's suite run completed (a per-run completion record and nonce), and `specs/attestation_writer.py`
  is the one way a record is written: it binds the record to the checkout's `HEAD`, refuses fixture records, and
  orders a replacement by git ancestry, refusing whenever the order cannot be answered (a shallow clone, an unknown
  commit).
- **Removed: 0007 v16's single-runtime record class** (`sqlite_runtimes.json`'s `runtimes`, and the predicate and
  validators that read it). A build is supported by measurement alone; the artifact now holds attestation records
  only. The offline launcher (`specs/evidence/offline/run_offline.sh`) and the package verifier accept a `verified`
  build, so the offline suite runs on any SQLite build that passes the measured check, not only the recorded one.

**Erasure, supersession and two wordings (the held 0.28.0 batch).**

- **Fixed: `forget_user` now erases the user's source-revocation ledger (`source_revocations`).** It was the one
  per-user table outside the erasure set: in a fresh store, 21 tables carry a `user_id` column and 20 of them were
  erased. So an erased user's revocations survived `forget_user`, and a user later created with the same id inherited
  them. The suite now checks the erasure set against every `user_id` table of a fresh store, both ways (specs/0022's
  post-acceptance note; specs/0008 §6g).
- **Fixed: one episode's values for a single-valued fact no longer supersede each other in the order the extractor
  emitted them** (specs/0003 v17). "I moved and now live in Denver (previously lived in Boston)." emitted as
  [Denver, Boston] left Boston current. Now (1) the extraction prompt treats a value the event says is no longer true
  ("previously", "used to", "no longer", "moved from") as history, said in the episode rather than emitted as a fact,
  while a value still true since some past date stays current; and (2) when one episode still yields two or more
  distinct values for one single-valued key, it retires nothing: both stay current, the conflict is recorded as
  `within-episode-v1` supersession refusal rows, and `remember()`'s result counts it as `within_episode_contested`
  (a content-free count, stripped from MCP results and outside telemetry's consented schema). This is a prompt change:
  extraction output for messages describing past values differs from 0.27.x.
- **Changed: recall's MCP description says the user's own words outrank a recalled memory**: when they contradict it,
  act on what the user says now and record the change with `remember`.
- **Changed: an empty verified section reads "(no verified facts yet)" when unverified claims follow it**, not "(no
  memory yet for this user)". The text is fixed (`veracium.compile.EMPTY_GROUNDED_BODY`) and emitted without a model
  call when there is no grounded input.

## 0.27.1 — 2026-10-26

**A patch release: the MCP `remember` tool's guidance.** No behaviour, schema or format changes.

**Who should take this: every deployment that runs the MCP server without `VERACIUM_MCP_CAPABILITY` set** (the
default, `none`). On 0.27.0 a model that follows the `remember` tool's description stores nothing usable about the
user.

- **Fixed: the MCP `remember` tool's description now asks for the user's statement in the third person.** 0.27.0's
  description said "Pass the user's message alone", and an agent following it sends the user's own words ("My
  favorite color is blue."). Under the default capability every MCP event's author is a third party (specs/0031
  §4a), so "my" is read as that author's claim: the fact is stored as a quarantined `third_party_claim` and nothing
  is kept about the user. The description now says to write what the user said as a statement about the user ("The
  user's favorite color is blue."), never in the user's first person, and to store the assistant's own reply in a
  separate call with `author="assistant"`. `docs/mcp.md`'s `remember` row says the same. Found by the test harness's
  live roundtrip, red since 2026-10-20 and diagnosed 2026-10-25 on two live captures each side: against 0.27.0's
  description the agent sent the first-person text and the fact was quarantined; against the description just before
  that change (commit `1150667`) it sent "User's favorite color is blue." and the fact was stored for the user as
  use-only. Called directly with each text, both
  versions store the same outcome, so the product's ingest is unchanged and only the guidance moved. The library's
  `remember()` and a deployment that attests first-party capture (`VERACIUM_MCP_CAPABILITY=direct`, `author="user"`)
  are unaffected. No behaviour changes.

- **Also on this release, none of it user-facing:** spec 0007 v18 (its untrusted-input table names each input's
  hostile form and the tests that plant it, ahead of the SQLite widening's implementation), and two of the test
  suite's evidence instruments for spec 0042 do less repeated work (one proven equivalent over 46,962 comparisons).

## 0.27.0 — 2026-10-24

**Six implementation programmes, each accepted at external review: targeted redaction (specs/0041), the
exercised-guarantees census (0042), the refusal harness (0043), relation arity (0044), declarative grounding (0045)
and the subject's right of reply (0047).** BREAKING: Python 3.14 and pydantic 2.12 or newer; store schema 14 → 16,
an offline migration (below); export format 14 for any file carrying the new records (grounding,
confirmations, replies, restoration outcomes or plan state), which a 0.26.x reader refuses; a file without them keeps its earlier
format.

**Who should take this release:** every deployment that meets the runtime requirement below. Four of its fixes are to
defects 0.26.1 ships, each on the trust surface:
- historical recall (`recall(as_of=...)`, `facts_valid_at`) rendered a fact the extraction check had flagged without
  `[possible extraction error]`;
- in a pasted conversation, the assistant's words could become the user's facts;
- a number or date the extractor inferred, absent from the event, was stored (flagged) whoever the author; it is now
  stored flagged only from the user's own direct statement (`EvidenceContext.direct()`) and refused from every
  other event;
- the reference Anthropic provider returned `""` when a completion spent its whole budget thinking, which every
  consumer reads as a negative result; it now raises `EmptyCompletion`.

**Who must act:** check your Python's SQLite and migrate your store with `migrate_store`, both below; a host calling
`remember()` for the user's own statements should pass `context=EvidenceContext.direct()`; a custom `Store` backend
must implement one new abstract method, `discard_wiki`, and until it implements the act methods (`act_rows`,
`act_state`, which refuse by default) EVERY export refuses on it; an export carrying the new records is format 14,
which a 0.26.x reader refuses.

**Before you upgrade from 0.26.1 — two things to check first.**

1. **Your Python's SQLite.** This release needs Python 3.14 or newer, and it opens or creates a store only on SQLite
   3.45.1 (specs/0007's one qualified build; every other build refuses with `unsupported-sqlite`, a NEW store
   included). Check with `python -c "import sqlite3; print(sqlite3.sqlite_version)"`. A 3.14 linked against Ubuntu
   24.04's system SQLite runs, as GitHub's setup-python builds do; uv's, python.org's and Homebrew's builds bundle
   newer SQLite and refuse (measured 2026-10-24: a fresh store refused on uv's CPython 3.14 with SQLite 3.53.1).
   Allowing other builds is the next design change to specs/0007.
2. **Your store needs an offline migration, and `veracium migrate` will not do it.** A 0.26.1 store is at schema
   v14; this release is v16. The `veracium migrate` command migrates only the previous schema version (v15), which
   no release shipped, so it refuses every store a released version created with `unsupported-base` and changes
   nothing. Use the library call instead: stop every process using the store, back it up, then run once

   ```python
   from veracium.store.migration import migrate_store
   str(migrate_store("veracium.db"))      # "migrated" (or "current" if already there)
   ```

   and reopen normally (docs/api.md, "Migrating a store"). Measured 2026-10-24 on a store built by the published
   0.26.1 (Python 3.12, SQLite 3.45.1): v14 → v16, every pre-existing row byte-equal (6 edges, 7 episodes, 2
   confirmations, 9 journal events), one request-registry row per confirmation, and a confirmation's retry replayed.
   Opening the store before migrating raises `PackageConsistencyError` ("no migration hook installed"), and
   `veracium doctor` suggests `veracium migrate` for it; both messages are corrected in a later release.

- **Documentation: specs/0009 v7 states the import's owner conflict** (§4c; research's N-a and N-b at R-II round 3,
  accepted on the owner's word 2026-10-24). An import whose file carries an id another user holds is refused at
  once, as a whole and never retried; the refusal may say "another user", never which. It describes the behaviour
  the next entry records; no rule or code changed. docs/api.md's "Migrating a store" now describes this release's
  paths (it still described 0.26.1's v13 → v14).

*How to read the entries below: each was written when its change landed on `main`, between 0.26.1 and this
release, and its figures (test counts, census, campaign and transcript totals) are as of that landing unless it
says otherwise. Where a later entry changed an earlier one before release, the earlier one says so and names the
later one.*
- **Changed: an import that carries a record id another user holds in this store is refused at once, as an ownership
  conflict** (research's N2 at R-II round 3; specs/0009 §4c, 0008 §6d, 0004 §2c (i)). Before, the import retried eight
  times and refused with "import kept losing a race against concurrent writes", though nothing raced: the preflight
  reads the destination per user and could not see the other user's row. Nothing was imported then either. Now the
  first attempt refuses with "edge 'x' is held by another user in this store … nothing imported" (or "episode 'x'").
  The message says another user holds the id and never names which one (the owner's ruling, 2026-10-24). An import
  of your own records is unchanged. (tests/test_rii_r3_n2_import_owner_conflict.py.)
- **Fixed: an episode's owner never changes through `add_episode`, and an id held by a redaction or an in-flight
  consolidation is refused to every user** (R-II round 3's RII-R3-01; specs/0004 v3.5 §2c (i)–(iii)). A same-ID
  `add_episode` under another `user_id` replaced the episode and dropped only the new owner's cached wiki, so the
  former owner's wiki could keep asserting an episode they no longer held. Now, inside its write transaction,
  `add_episode` refuses with `ValueError`, writing nothing: an owner change ("ownership is not transferable through
  add_episode"); an id an in-flight consolidation reserves, whoever's consolidation it is, including after the episode
  row is deleted (0010 X21); and an id a redaction record attests, whoever redacted it ("the redaction holds the id",
  the owner's ruling of 2026-10-23). `import_memory()` refuses the same two ids at its episode admission, in both
  modes. Reads stay per user: another user's redaction never hides or changes your own records.
  - **Who should act:** a custom `Store` backend: `Store.add_episode` now states this as an obligation (compare the
    owner against the persisted row; decide the reservation and the redaction by the id). A host that reused one
    episode id across users gets a refusal where it used to get a silent transfer.
    (tests/test_rii_r3_01_episode_owner.py.)
- **Fixed: a cached wiki stays bound to what it may assert across every write, same-ID replacements included**
  (R-II round 2's RII-R2-01; specs/0004 v3.4 §4c, 0047 v1.17). A same-ID `add_edge` or `add_episode` replacement could
  retire a fact, lower its disclosure (`quarantined`, `use_only`), change its content or make it a challenged fact's
  twin, and leave the cached wiki asserting the old record; so could a consolidation's cutover. Now any write that
  replaces or deletes a stored edge or episode in a way that changes what a wiki may assert from it (the fields
  `schema.assertion_view` names) drops the user's cached wiki in the same transaction, and a compiled body is checked
  against each drawn record's current view before it is served. A body that fails that check is discarded from the
  cache, so a retry never serves it back.
  - **Who should act:** a custom `Store` backend must implement the new abstract `discard_wiki(user_id, text,
    store_version)`: delete the wiki row only if it is still that row, and return whether it did.
    (tests/test_rii_r2_01_writer_inventory.py.)
- **Added: the subject's right of reply — `Memory.reply()` (specs/0047 §2–§4b, §4e; INV-R1, R2, R5, R7–R10, R13–R15,
  R17, R19, R22, R24).** A person can answer a remembered fact about them, and the answer is kept with the fact: a
  `challenge` ("that's wrong"), `context`, `withdrawn-consent`, or a `resolve` that withdraws one challenge of the same
  fact. A reply never changes the fact (it does not retire, supersede, edit or delete it) and is never ingested as
  evidence. Replies are append-only: a challenge ends only by a `resolve`, never by editing it or by `context` text.
  Host API only — no MCP tool reaches it. `kind` and `actor` (`user`, or `host` on the user's behalf) are closed sets;
  a reply carrying the redaction marker, or aimed at an absent, another user's, redacted or procedural fact, is refused
  with `ReplyRefused` and a closed `reason`. Its `correlation_id` shares one id space with `confirm()` and
  `undo_restoration()`: an id one verb holds is refused to the others, a retry of the same request replays, and after
  the fact's redaction a retry raises `RequestRedacted`. The request's identity leaves the actor out, so a retry
  under another actor label replays (`confirm()`'s identity includes its actor). The actor of a `resolve` may differ
  from its challenge's: labels are unauthenticated, so the rule asks only for the same user and fact, and each row
  records its own actor. `forget_user()` erases a user's replies and returns their count beside the confirmations;
  `veracium doctor` reports a reply naming a fact that does not exist for its user, and a `resolve` naming no
  challenge of its own fact. A new reply writes one audit line naming its kind only.
  - **Portable:** replies travel in exports and imports (the entry "Added: confirmations, replies and grounding travel in exports and imports").
    The read half is the next entry.
  - **Schema:** the unreleased store schema v16 gains a `replies` table. 0008 §2a says `replies` is created "whole by
    0047's own step"; v16 is that step, amended in place because no release has carried it. A store a development
    checkout wrote at an earlier v16 shape is refused as unaccepted, as at the arity tables' addition.
  - **Who should act:** a host that wants to offer its users a right of reply. A custom `Store` backend must
    implement `acted_edge_ids` (and the reply verbs, to offer replies): ingest asks it before absorbing a
    restatement, and the base class refuses rather than answer "no acts". (tests/test_0047_t10a_reply.py.)
- **Changed: a fact with an open challenge is no longer asserted anywhere, and neither is a same-value restatement of
  it** (specs/0047 §4c–§4e; INV-R3, R6, R12, R18, R20; the owner's F7 ruling). Query recall, its contested block,
  proactive recall, as-of recall (whenever the challenge was written relative to the date asked about) and the compiled
  wiki's input all withhold it, whatever its grounding — `attested` included — and so does `answer()`, which reads
  recall's text. A "same-value restatement" is a fact of the same subject and relation whose value is equal or adds or
  drops up to two words ("cat Miso", "Miso"), from any author, including the subject's own correction: after
  "that's wrong, it's Acme Labs", a later "Acme Labs" is withheld too until the subject resolves the challenge. A
  restatement of a challenged fact that was later redacted is released. A rendered answer that withheld anything ends
  with `[withheld: N fact(s) the subject disputes; see the host's why()]`, N counted before the token budget (proactive
  recall counts only facts it would have volunteered); under a principal N counts only facts in its view, and a
  challenge outside the view still withholds an in-view restatement without being named — so a counted in-view fact
  whose inspection is not clear and names no challenged record tells the principal that a record it cannot see holds
  the same value and is disputed (accepted, as 0020's N-2 residual is). A reply of any kind drops the compiled wiki in its own write, and so does every `import_memory()`
  (a reply it admits is a reply write); a wiki compile that drew on a fact challenged meanwhile recompiles once, then
  returns `[wiki omitted: a fact it drew on was challenged during the compile; the next read recompiles]`. Recall serves
  the wiki only when it agrees with the same call's challenge state, read after the wiki: a body compiled in the call
  must draw on no fact that state withholds and on no fact or episode redacted or erased since the compile read it, and
  a cached body's row must be unchanged across the read. A challenge, resolve, redaction or erasure committed in
  between makes the call recompute once, then serve the disputed or the redacted notice (after an erasure, no wiki).
  Likewise (specs/0004 W9, the owner's ruling of 2026-10-22): a fact the body drew on, invalidated in that window or
  during the compile itself for a reason that drops the cached wiki (`disputed`, `corrected`, `superseded`,
  `revoked_source`), withholds the body; staleness (`lapsed`, `decayed`) and absorption (`absorbed_duplicate`) keep
  it, as they keep the cached wiki. Before, a compiled body could still state a fact the same answer's fact list no
  longer held (R-II round 2's RII-01: a
  cached wiki could assert a fact the same answer reported as disputed; an imported challenge left the cached wiki in
  place for up to `wiki_recompile_after_writes` writes). Render-time duplicate collapse never hides a restatement that carries a
  confirmation or reply of its own, or that is itself withheld, on any surface, as-of recall included.
  - **Not covered: episodes.** An episode that names a challenged value is not withheld (specs/0047 §8): `dispute()`,
    `correct()`, `record_outcome()` and — the one whose text affirms the value — `confirm()`, whose episode reads
    "(user) confirmed '…' still holds". `confirm()` refuses under an open challenge, so that episode always predates
    the challenge, but recall can show it while the fact itself is withheld, with nothing of the challenge beside it.
  - **Who should act:** a host that renders `Recall.edges` itself (below), and a host that lets its users restate a
    fact they challenged: offer them `resolve`.
- **Added: inspection records — `Recall.inspection`, `AsOfFact.inspection`, and `why`'s grounding, replies and
  challenge** (specs/0047 §4d; 0045 §4c, INV-G8, INV-G13). Per edge: `grounding` (g(e)), `attestation_version` (read
  from the fact's `attv`, "version unknown" for an older fact), `open_challenges` (all of them, never trimmed by a
  budget), `latest_challenge` (by `(written_at, id)`), the unit `[challenged by the subject: N open; latest: …]`,
  `challenge_clear`, and for a withheld restatement `withheld_by` and `waiting_on`. `why` prints them, with `att` and
  `src`, and lists every reply; `introspect(mode="categories")` appends the unit to a challenged fact's line and
  `[withheld: same value as challenged <id>]` to a withheld restatement's.
  `Recall.edges` still contains a challenged fact: a caller must not assert an edge whose entry is not
  `challenge_clear`, and must show the unit wherever it shows the record.
  - **Who should act:** a host that renders facts from `Recall.edges` or `AsOfFact` rather than `Recall.context`. A
    custom `Store` backend must implement `challenge_snapshot`: every read surface asks it once per call, and the
    base class refuses rather than answer "no challenges". (tests/test_0047_t10b_read.py.)
- **Changed: `confirm()` refuses a fact with an open challenge** (specs/0047 §4c, INV-R13), with `ValueError`, until
  the subject resolves it; a retry of a confirmation completed before the challenge still replays.
  - **Who should act:** a host that confirms facts; the refusal is new.
- **Changed: a fact that carries a confirmation or a reply is no longer absorbed into a more specific restatement**
  (specs/0047 §4e, INV-R17). Before, "Miso" confirmed by the user and then restated as "cat Miso" was retired as an
  absorbed duplicate, and its confirmation stayed on the retired record. Now both stay active, each with its own acts.
  Under a relation declared functional the same holds: the restatement does not supersede the fact it restates. A
  genuinely different value still supersedes it, and the acts stay on the superseded fact. A fact with no act is
  absorbed exactly as before.
  - **Who should act:** nobody; a store is not touched.
- **Changed: redacting a fact also replaces every reply's text and request digest with the marker** (0041 §11.6.2,
  INV-RR2, RR5), keeping the rows; the redaction record names `replies.text` and `replies.request_digest`. A pending
  notice's confirmation (`confirm_notice`) treats them too.
- **Added: how a fact is known — `Edge.att`, `Edge.src`, `Edge.attv` (specs/0045 §2, §4a–§4f; INV-G1, G2, G6, G7,
  G9–G13).** Every declarative fact ingest writes carries, set once and never changed: `att` (`attested` when the
  versioned predicate ATTEST-3 found the fact stated in the user's own words, in the one sentence form it
  recognises; else `not_attested`), `src` (the event's episode) and `attv` (what produced `att`:
  `ATTEST-6@ccabb664` — specs/0051, next entries — `non-user-effective`, or `default-import`). Only a declared-direct USER event can be
  `attested`. `not_attested` is a label, not a demotion: the fact is stored, recalled and asserted exactly as before.
  On its blind holdout the predicate attested 12 of 53 true statements and 1 of 67 negatives. ATTEST-3 ships
  byte-identical to the measured file (`veracium.attest_v3`). Older facts read `unknown` and are never re-derived;
  procedural records and `correct()`'s successors carry none. `veracium.attestation.declarative_grounding` gives the
  derived value. The fields appear on `Recall.edges` and in `why`. They travel in exports (format 14); a default import
  writes `not_attested`/`default-import` on every declarative fact whatever the file says, and `--restore` keeps
  the file's grounding for a fact it creates (the entry "Added: confirmations, replies and grounding travel in
  exports and imports", which gives the rule for a fact you already hold).
  - **Who should act:** nobody. A host that reads `Edge` fields sees three new optional ones.
    (tests/test_0045_t9_write.py.)
- **Changed: `confirm()` refuses a `not_attested` fact whose source episode was redacted** (specs/0045 §4d, INV-G10),
  with `ValueError` ("state it anew"), including when the source was consolidated and the consolidated episode was
  redacted. It does not refuse an `attested` fact, a fact with no recorded source, a fact already confirmed here, or a
  fact written before this release; a source deleted outright leaves nothing to read and confirm is allowed.
  - **Who should act:** a host that offers confirmation of suggested facts; the refusal is new.
- **Changed: the contested block and `Recall.contested` list their groups by preservation tier, not by the alphabet
  (specs/0003 §4c-iii; INV-O1–O10).** A group is ranked by the effective authority of the highest-authority fact the
  block can render for it, then by how close its contention is (a negative gap, a visible higher-authority member
  that is fenced, first), then by how many members are visible, then by `(subject, relation)`. Before, the order was
  `(subject, relation)` alone, so a tight budget dropped the same alphabetical tail on every recall, whatever was
  asked, and those facts reached the model in no other section. Now the cut drops the lowest-authority, least
  ambiguous contentions, and a third-party challenge can only compete with groups whose top fact has the same
  authority as the fact it challenged. The query still never reaches the order. The report line's contested figures
  are unchanged in meaning and stay exact for the new order. Which fact renders inside a group is unchanged.
  - Stated residual: `Recall.contested` publishes a fenced member and a policy-hidden one (0020) as the same
    content-free `ContestedLinkage`, but only the fenced one counts towards a group's ambiguity. Two groups that read
    the same on the structured API can therefore sort differently. §4c-iii requires this (INV-O10).
  - **Who should act:** a host that read `Recall.contested` as alphabetical by `(subject, relation)`. Nothing else
    changes; a store is not touched. (tests/test_0003_t8_contested_order.py.)
- **Fixed: `run_release_migration` raised `UnicodeEncodeError` instead of returning `invalid-request` for a path string
  that does not encode (specs/0018 I13: the orchestrator is total over its inputs).** Present since v0.11.0. Only a
  Python caller that builds the path string itself can reach it, for example by decoding a JSON `\ud800` escape.
  `veracium migrate --db` decodes its arguments with surrogateescape and was never affected. One path check now
  serves every entry that takes a store path: the orchestrator (`invalid-request`), `run_data_migration`
  (`preflight-refused`), and `data_migration_status` and `data_migration_receipt` (`ValueError`). A path must be a
  non-empty string with no NUL that encodes to at most 4096 bytes. The two reads previously had no length check.
  **Who should act:** nobody. It ships in this release. (tests/test_0044_t7_stage2_items.py.)
- `run_data_migration`'s `plan_only` must be exactly `True` or `False`. Any other value raises `ValueError` before
  anything is read, as an `op_id` outside the grammar does. This was already the behaviour and is now documented.

- **Added: `undo_restoration`, which retires one restored value again (specs/0044 §4i, §4k; specs/0008 v8 §6c/§6f/§6g;
  INV-A12, A13, A17, INV-Q1, INV-Q7).** `Memory.undo_restoration(user_id, edge_id, *, correlation_id=None)` sets
  `invalidated_at` and `invalidation_reason` back from the receipt's recorded pre-state and leaves every other field as
  it is now. It is host API only: no CLI verb and no MCP tool. (docs/api.md, "Undoing one restoration".)
  - It shares `confirm()`'s per-user request registry. An id held by the other verb is refused, naming it; a retry
    under the same id replays the recorded result without reading the edge; an omitted id is generated (`auto-…`).
    After a redaction of the edge, a retry under the undo's id raises `RequestRedacted`, for `undo` and `confirm()`
    alike, and nothing new is admitted under it.
  - A value already undone returns `already_undone=True` and writes nothing. Refusals raise `UndoRefused` (a
    `ValueError`) with one of six closed reasons: `no-outcome`, `not-restored`, `testimony`, `not-applicable`,
    `edge-unavailable`, `ambiguous-outcome`. Undo is not an act: no act row, no act position. The undo's request
    id is store-local and never exported (§4g). Outcome rows travel in exports (the entry "Added: restoration outcomes travel in exports and imports"):
    an outcome a default import recorded is `imported` testimony, which undo refuses with `testimony`.
  - `doctor`'s `refs` warning for an active edge whose predecessor is still active becomes an `info` when this
    store's own live restoration outcome explains it; an imported outcome keeps the warning and says so.
  - **Who should act:** nobody, unless you ran `run_data_migration` and want to reverse one restored value.
    (tests/test_0044_t7_undo.py.)
- **Added: `run_data_migration`, the optional operation that restores the values the old single-value rule retired
  (specs/0018 §4i; specs/0044 §4e–§4g-ii; I25–I30, I32, INV-A5, A7–A9, A11, A15, A20, A21).** *Upgrading does not
  restore values that the old single-value rule retired. To restore them and get a receipt listing each one, run
  `run_data_migration`. Until you do, those values stay hidden and `doctor` warns.* (docs/api.md, "Restoring values
  the old single-value rule retired".)
  - `run_data_migration(path, *, host_attestation, registry, op_id, plan_only=False)` writes the plan once per store
    from your registry. A relation is restored only if your declaration of it is the default `multi`. It then runs
    ONE transaction per user, continuing past a failing user, and is idempotent on re-call. It returns
    `DataMigrationResult`, a closed carrier of ten outcomes whose constructor refuses any other combination.
    `data_migration_status` recovers an operation's cumulative commits after an unknown return, and
    `data_migration_receipt` lists each considered value with its outcome and what replaced it.
  - A value from a source under standing revocation is withheld, by the revocation sweep's own rule. A redacted value
    is never considered. A restored value is journaled `reinstated` with the reason `arity_reclassified`.
  - Only the users holding a retirement the v16 step recorded are processed. A user created after the upgrade has
    nothing to restore, gets no run row and no `doctor` warning (0018 §4i's annotation; reference model I, which
    read every user with edges, is edited to match).
  - `doctor`'s `data-migration` check now reports every phase: before any plan, users not yet done, an empty plan
    (`info`), and nothing once complete.
  - The reinstate writer now takes its journal reason from its caller (`reason=`, required). The census of
    `reinstated` writers reads the callers, so `arity_reclassified` has exactly one.
  - **Who should act:** hosts upgrading a store that held `measures`, `prefers` or `health_state` values from before
    this programme: quiesce, back up, run it once, and keep the receipts. A host whose own registry declares one of
    the three `single` keeps that relation's supersessions.
  - **Evidence.** tests/test_0044_t6_operation.py held 55 cells when this landed (56 at this release). One is a differential against the specification's reference model on real stores: the model's whole
    domain, 900 schedules, agrees field by field (run with VERACIUM_T6_FULL_DOMAIN=1, about 4 minutes); by default a seeded sample of 60
    schedules, six of each outcome, runs in about 22 seconds. 27 code mutants of the operation's own rules each fail a named cell as an
    assertion or a missing refusal (a scratch campaign, not committed evidence). The 0013 step campaign's figures are unchanged:
    the operation adds no schema step.
- **Changed (trust surface): `measures`, `prefers` and `health_state` accumulate instead of superseding (specs/0044
  v1.6, §4b; INV-A1–A4, A6, A10, A14, A19, A22, I24).** A relation now declares an ARITY. Under `single` (the
  meaning `functional=True` always had) a differing value retires the prior one; under `multi` it never does. The
  three relations are reclassified `single` → `multi`, because one slot per SUBJECT retired unrelated facts: "savings
  4200" retired "weight 78 kg", "window seats" retired "oat milk", "iron deficiency" retired "asthma". Both values
  now stay current.
  *`prefers`, `health_state` and `measures` no longer supersede incomparable values: a second preference, condition or
  measurement no longer retires the first. One consequence: every measurement you have recorded is treated as current.
  This upgrade does not restore values the old rule already retired; run `run_data_migration` to restore them and get a
  receipt listing each one — some were correctly replaced, and the receipt lets you re-retire those. Until you run it,
  those values stay hidden and `doctor` warns.* (0044 §8's release text, the owner's costs.)
  Every other default keeps its meaning (`works_as`, `located_at`, `deadline`, `scope` stay `single`).
  Reinforcement and absorption are unchanged (`80` then `weight 80` still absorbs).
  - **The cost, stated:** there is no "latest value" for `measures` until a later round defines keyed slots. "I weigh
    78 kg" and "I weigh 80 kg" are both current, and a generative wiki may not print every survivor (§4c).
  - **`Relation.arity`** (`"single"`, `"multi"`; `"keyed"` is a reserved word, refused at the registry boundary).
    `functional` is its compatibility projection: an undeclared arity is derived from `functional` when read, so
    every host registry valid before keeps its meaning, a mutated or copied `Relation` included. A declaration giving
    both and disagreeing is refused.
  - **Prompt bytes changed.** Two glosses lose the clauses that stated one current value (`measures` loses "with one
    current value" and "the number updates"; `prefers` loses "one current value"). The extractor sees these bytes.
    The LongMemEval runner's extraction identity, which is also its cache key, now hashes the rendered relation lines
    (`extract_relations_sha`), so the first run after this change re-extracts instead of replaying old-gloss
    extractions under an unchanged identity (the owner's ruling).
  - **Refusals recorded while a relation was `single` keep their protection** (§4d): the contested rendering in
    recall and the exclusion from the compiled wiki, decided by the v16 step's refusal inventory, never by a
    timestamp, and with no expiry. In the ranked edge list a retained pair is ordered by relevance; its authority
    order is on the contested surface.
  - **Values already retired under the old rule stay retired.** Restoring them is an optional host operation,
    `run_data_migration` (the entry above). Until it runs, `doctor` warns, judged by relation name:
    `may have values to restore (judged by relation name): run run_data_migration(…) — see 0044. …`
  - **Schema v16 (unreleased, the programme's one bump) gains eight tables:** the era, the two inventories and the
    five tables of the restoration operation. The v15 → v16 step writes the era (its one clock read) and the two
    inventories in its own transaction, each checked at the step, and changes no edge and no journal event.
  - **The compiled wiki's cache key binds every relation's arity** (T5-3; it bound the list of functional names). The
    change re-keys every cached wiki once: each user's wiki recompiles on its next read, and not again.
  - **Lifetime transitions are derived at the journal's one choke point** from the persisted prior and new row
    (§4f-ii), so a same-id `add_edge` that reinstates or re-retires a row is bound exactly like the invalidate and
    reinstate methods.
  - **Who must act:**
    - Hosts that rely on these three relations superseding: declare your own `single` relation for the quantity
      that must replace its last value (a host registry's own declaration is kept).
    - Hosts implementing `veracium.store.base.Store`: `refusal_inventory_ids` is new (default: none), and `add_edge`'s
      contract gains the lifetime obligation.
    - Anyone comparing benchmark runs across this change: the extraction cache re-keys.
  - **Evidence.** tests/test_0044_t5_era.py holds 51 cells (the step, the transition table row by row, round 3's
    upsert sequence, retention through both readers, doctor, erasure, and a census refusing any other `DELETE FROM
    edges`, and T5-3's digest cells). 35 code mutants of T5-2's and T5-3's own rules each fail their named cell as an assertion or a missing refusal, run
    as a scratch campaign (not committed evidence). The 0013 step campaign perturbs the three new step writes on every
    shape: 1,480 perturbations, 1,371 killed, 109 not applicable (the empty-table bases, measured). The tests that
    used one of the three relations as THE example of a functional relation now use one that stays `single`, with
    every assertion kept; an instrument run at the previous commit also found tests that still passed after the flip
    but no longer reached the supersession path they name, and those moved too.
- **Fixed (unreleased `main`), the R-A round-2 findings in T3–T4's own machinery (specs/0041 §11.6.6, 0010 X21;
  0008 §2a/§6c):**
  - `confirm_notice` and the import's notice treatments now refuse to treat an episode a running consolidation has
    claimed, exactly as `redact` did: the check moved into the one treatment body every caller passes.
  - Every notice decision in an import is taken over one snapshot made before any treatment, so the order of the
    notices in a file no longer changes which of them apply.
  - `Memory.confirm` consults the request registry before it looks the edge up, so a retried request whose edge is
    gone replays, is a conflict, or is `RequestRedacted`, as the store already decided; a new request for an absent
    edge keeps its ValueError.
- **Changed (trust surface): imported redaction notices follow a state machine, and a default import never changes a
  record you hold (specs/0041 v16 §11.6.6; INV-RR10–RR12, RR14).** It replaces the 2026-10-13 notice-binding hotfix
  above, on unreleased `main`. Store schema v16 (unreleased, the same bump as the request registry) gives every
  redaction row a stored state: `applied`, `pending` or `standing`. Only `applied` is an attestation that the record
  is redacted.
  - **A default (untrusted) import.**
    - A notice for a record you already hold is recorded PENDING, and every held byte is unchanged. It is reported in
      `notices_not_applied` with reason `held-target`.
    - A notice for a record you do not hold is STANDING. It refuses none of your writes, and it is not in
      `redacted_targets()`.
    - A record this import creates beside its notice is applied only if the file shows it redacted; a record arriving
      unredacted beside its notice refuses the whole import.
    - A later import of a standing notice's record must show the redaction, in both modes, or the import is refused.
      If it shows it, the notice is PENDING (`standing-arrival`) on a default import and applied on a restore.
    - A repeat import of a pending notice keeps its reason.
  - **A trusted restore (`restore=True`)** applies a notice to a held record only when the file's copy, or with no
    copy the held record itself, shows the redaction. Otherwise the notice is pending (`record-not-in-file`), or the
    restore is refused if the file's copy is unredacted.
  - **Origin decides nothing.** The hotfix's origin check is removed. A store that redacts a record it got from
    another store is now honoured like any other source.
  - **New host API** (no new CLI verb; the owner's ruling):
    - `Memory.pending_notices(user_id)` lists pending notices, with their claimed, unauthenticated source;
    - `Memory.confirm_notice(user_id, notice_id)` applies one as this store's own total redaction, exactly as
      `redact()` would, and returns a `RedactionReceipt`.

    `doctor` lists pending notices and flags a state outside its domain. The CLI import line prints pending notices.
  - **Export.** An export carries applied notices, and standing notices only when it does not carry their record. A
    pending notice never travels, and neither does a standing notice whose id you have since written locally. The cost:
    a restore reproduces neither state; re-importing the source file re-pends or re-stands the notice.
  - **Fixed, two defects on unreleased `main`** (neither the notice import `8ea59e7` nor the hotfix `98327c2` is in
    any release):
    - A store holding a standing notice whose id the user then wrote locally could not restore its own export. The
      export carried the notice beside the unredacted record, so it was refused three ways.
    - In that state the user's own `redact()` returned `repeated=True` and redacted nothing.
    - Found by research's review of this change before release: a pending notice whose episode had been deleted,
      re-arriving beside its UNREDACTED record in a default import that re-created it, was admitted, so the content
      landed. A record an import creates is now weighed first, in every state, so that unit is refused whole. If the
      record arrives already treated, the notice is applied: the unit attests itself, and nothing you hold changes.
  - **Who must act:**
    - Hosts that import files they did not export should surface `pending_notices` to the user. A source's redaction
      of a record you already hold now waits for the user's confirmation instead of applying.
    - Hosts implementing `veracium.store.base.Store` gain two methods. `confirm_notice` refuses by default;
      `pending_notices` returns none.
  - **Migration.** The v16 step derives each existing row's state by the rule the readers already applied (no event
    and a source identity is standing; otherwise applied), checked at the step. Store v16 now accepts 11 shapes.
  - **Evidence.**
    - The notice-state and hotfix test files held 63 tests when this landed (87 at this release).
    - The re-anchored 0041-PA1 mutation table kills 15 of 15 mutants, with honest flows passing. Its origin mutant is
      inverted: it now puts an origin check back, and is killed.
    - 13 more code mutants of T4's own rules each fail their named cell. They ran as a scratch campaign and are not
      committed evidence.
    - The 0013 step campaign, at this step, perturbed the new step on every base-15 shape: 949 perturbations, 852
      killed, 97 not applicable. The not-applicable cells are the empty-table bases, and an UPDATE with no parameter to alter.
- **BREAKING for existing stores — schema 15 → 16: the request registry and act positions (specs/0008 v7 §2a,
  §6c, §6f, §6g; amendment `0047/0008-request-registry`).** The first schema step of the 0044/0045/0047 programme,
  which ships as one release. Three changes:
  - **New tables.** `request_registry` holds one row per request, under `UNIQUE(user_id, correlation_id)`, plus a
    lookup index. `act_counter` holds one row, the store-wide counter that never resets.
  - **`confirmations` gains six columns:** `origin` (`local` / `imported` / `restored`, NOT NULL DEFAULT `local`),
    `recorded_correlation_id`, `origin_store`, `origin_user`, `origin_act_id` and `act_seq`.
  - **Migration data step.** The migration adds one `confirm` registry row per existing confirmation. Its digest is
    byte-copied, so it is the marker where 0041 already redacted it, and its `written_at` is the migration's one clock
    read. The counter starts at (1, 1). Every existing confirmation stays `local` with an UNKNOWN position (all five
    other act columns NULL); no position is synthesized.
  - **Checked at the step (0013 §4f).** Postconditions compare against the step's own pre-read: the backfill
    field for field, every legacy confirmation byte-equal and position-less, and the counter unmoved by the backfill.
  - **Behaviour.**
    - **Fixed:** retrying a confirmation after its fact was invalidated now returns the original result
      (`replayed=True`). Before, it raised "not assertable", because the replay lookup ran after the fact's check;
      the registry is now read before any read of the fact.
    - **New:** a retry under an id whose fact was since redacted raises `veracium.store.base.RequestRedacted`, for
      any payload. It is a `ValueError`, it is terminal, and it never replays.
    - An id held by another verb is an integrity conflict that names the verb; replies and undo share the id
      space (both are in this release).
    - `forget_user` erases registry rows, so a retry after erasure is a new request. The counter is never erased, so
      a recreated user's acts never reuse a position.
    - A store whose counter row is missing refuses to confirm and writes nothing.
  - **Who must act:**
    - **Operators with an on-disk store** must migrate offline before this build opens it:
      `veracium migrate --db X --i-have-quiesced --backup REF`, verified v15 → v16 with a confirmation. A store
      further behind takes `veracium.store.migration.migrate_store`, verified from every base 1–15.
    - **Hosts implementing `veracium.store.base.Store`:** `confirm_edge` must read the registry before the edge.
  - **Evidence.**
    - Store v16 accepts 11 shapes: the constructor, and ten migrated shapes — each earlier base's `confirmations`
      ALTERed, with `redactions` inline (a base ≤ 14) or ALTERed (a base 15). (Six when this step landed; T4's
      `redactions` ALTER added the rest. The generated list: `specs/generated/v16-carrier-delta.md`.)
    - The 0013 step campaign, at this step, perturbed both new writing steps: 853 perturbations, 847 killed, and 6
      that did not apply, all on a base-1 store, which has no confirmation to copy. It had mapped neither step until this change.
    - `tests/test_0008_request_registry.py` (34 tests) fails under each of 14 code mutants of the writer and the
      step.
- **Changed (trust surface): an inferred number or date that the event does not contain is refused unless the event
  is the user's own direct statement (specs/0019 v7 §4c; INV-N1–N4).**
  - **What changed.** 0019 flagged a triple whose object holds a specific (a number, a date) that is absent from the
    event text, and stored it with the flag. That rule now holds only for USER-effective events: author `user` and
    a declared direct context, `EvidenceContext.direct()`. Every other event's flagged triple is now refused and
    counted, and nothing is written:
    - a third-party or system author;
    - a derived context;
    - no declared context at all, which resolves to the floor `derived(THIRD_PARTY)`.
  - **What is unaffected.** The event's episode is recorded either way, and specifics the text does contain are
    stored as before.
  - **Reporting.** The ingest report carries `nonuser_ungrounded_refused` on every path, the unparseable one
    included. MCP strips it from what the model sees.
  - **Who must act:** hosts that call `remember()` for the user's own statements without
    `context=EvidenceContext.direct()` should declare it. Otherwise a figure the extractor adds without textual
    support is now dropped rather than stored flagged.
  - **Tests.** 22 existing tests assumed the old rule. Each was fixed without weakening an assertion: fixtures now
    carry their figure in the event text, two counter inventories gained the key, and 0019's own test declares a
    direct statement. The spec's five named mutants are killed.
- **Added: a `reinstated` journal event says why the fact came back (specs/0029 v12; INV-J1–J3).**
  - The event's `reason` is one of `REINSTATEMENT_REASONS` (`source_restored`, `arity_reclassified`; the second is
    written by 0044's restoration, `run_data_migration`).
  - It is validated where every event is emitted, and an invalid reason unwinds the whole write.
  - 0022's revocation lift writes `source_restored`.
  - An event written before this change carries NULL. `why` reads it as `source_restored`, and the stored row is not
    rewritten.
  - The `state` payload, and therefore `edge_state_at`, is unchanged.

- **Fixed (trust surface): an untrusted import file could permanently redact your own data (specs/0041 §4g).**
  **Superseded before release:** the notice state machine (the entry "Changed (trust surface): imported redaction notices follow a state machine")
  replaced this fix on `main`; this entry stays as the record of the defect and of what landed. 0.27.0 ships the
  state machine: the rule below, its `absent-target` reason and its origin check are not in this release.
  **Never in a published release:** the notice import landed on `main` on 2026-09-20 (0041 tranche 4b, `8ea59e7`),
  after v0.26.1, and is fixed here before any release carries it. In that code an imported redaction notice was bound
  to its target by id alone. So a
  default-mode (untrusted) import file carrying nothing but one notice could: (1) permanently redact a fact or episode
  your store already held, including your own; (2) for an id you did not hold, leave a "standing" notice that later
  refused your own write of that id and hid it from recall; and (3) redact a later-arriving record of that id. Edge ids
  are random, but they are not secret: every export carries them and the MCP `record_procedure` tool returns them.
  Found while building the round-4 reference model for 0045–0047 (2026-10-13), and reproduced on the shipped code.
  **Who is affected:** only stores run from unreleased `main` between 2026-09-20 and this fix that imported a file
  they did not export themselves; no PyPI release is.
  - **The new rule.** On the default path a notice is applied **only to a record this import inserts**, and in both
    modes **only where the file shows the redaction**: the file carries the record, already in its redacted form (a
    genuine export always does). **A file that carries the record UNredacted beside its notice is refused whole**
    wherever that record would be admitted under the notice — a restore, or a default import that creates it (on the
    default path a record you already hold is reported `held-target` first and kept; nothing lands either way). The
    one exception is a notice this store already holds as applied (its own redaction, or the same witnessed notice):
    the arrival is then written in its redacted shape, as before.
    applying the notice could destroy a fact the file does not show redacted (a hostile notice beside your own fact),
    and skipping it would land content its source says it redacted (a stale copy beside a genuine notice) — the two
    look identical without authenticated origins, so neither happens; the error names the notice. Every other notice
    is not applied, writes nothing, and is listed in the result's new `notices_not_applied` (`[kind, id, reason]`;
    reasons `held-target`, `absent-target`, `record-not-in-file`); the CLI prints the count. `inconsistent_notices`
    keeps its meaning: a held version that WAS redacted.
  - **Notices earlier releases already stored.** A standing notice (a notice for a record never held here) no longer
    refuses your own write of its id and is no longer in `redacted_targets()`, so it no longer hides anything from
    recall. It completes only on a record an import inserts that shows the redaction, and on the default path only
    when that record's own origin is the notice's; a different origin, or an inserted record that arrives unredacted
    (in either mode), refuses the import, naming the notice.
  - **What this costs.** On the default path, a genuine redaction made by another store no longer reaches your
    existing copy of its record (it still reaches a record arriving new, in the same file). A standing notice no
    longer removes content from any later arrival, in either mode: an unredacted arrival under it refuses instead.
    `restore=True` is unchanged for your own exports: it still applies a notice to a record you hold when the file
    carries that record redacted, or when the record you hold already is. A restore of a notice with no record beside
    it, over a record you hold unredacted — a shape a genuine export never produces — is reported, not applied. Also: a store B that redacts a record it got from store A writes a notice with B's
    origin, so if that notice stands somewhere, a later default import of A's record there refuses rather than
    completing it — visible, and fail-closed; the next design round makes such a notice pending instead.
  - **Residual.** A store that already imported a hostile file keeps its standing notices; with this release they are
    inert here (they block no write, hide nothing, and apply to nothing a file does not show redacted). If you have
    since written your own record under such an id, that store's exports pair the notice with your unredacted record
    and are refused whole by this release (remove the notice line to move the data); a receiver running the
    unreleased code would apply them. `veracium doctor`
    lists standing notices.

- **Fixed: historical recall now shows the possible-extraction-error marker (specs/0019, U5).** Since 0019 landed,
  `recall(as_of=...)` and `facts_valid_at` rendered a fact the extraction check had flagged WITHOUT
  `[possible extraction error]`, although every current-recall surface shows it. A model reading a historical answer
  could therefore present an extractor's guess with no warning attached. `asof.resolve.render_line` now places the
  marker exactly where `graph.render_edges` does (after the object, before the note) on all three of its branches:
  grounded as of the time asked, fenced ("what was believed"), and indeterminate. Found by the external reviewer of
  the 0045-0047 round-1 package (2026-10-10), as a witness inside finding R1-05. Three tests, one per branch, each
  checked to fail when that branch's marker is removed. **Who should upgrade:** hosts that call `recall(as_of=...)`
  or `facts_valid_at` and pass the result to a model.

- **Accepted: the implementation of specs/0043, the refusal harness, at external round 9 — "ACCEPT —
  IMPLEMENTATION at the reviewed pin. R8-01 is closed. No new blocking finding."** The implementation review ran
  rounds 5 to 9 on round 4's design acceptance. The accepted code is pin `f7a1a42`, reviewed as the round-9 package;
  the reviewer's own offline run read 5,458 passed and 48 skips, each explained, with no failures. The design
  accepted at round 4 is unchanged (INV-3–6: the ledger, blindness, adjudication and arm contracts). Rounds 5 to 8
  raised 10 findings; each is a row in the spec's generated Review closure ledger, closed by a test a reader can run,
  and each round's package and verdict are rows in `specs/reviews.py`. The spec moves to v6.10, which records what
  was accepted and the limits the acceptance keeps: the published refusal rates (veracium 12/24, baseline 1/24) are
  results on a five-fact fixture, not production estimates; the arm comparison waives whitespace-only lines before
  the question as formatting, which is not proof that formatting cannot affect a model; and the marker set the arm
  check removes is derived from the renderer, so an error in that derivation would affect both sides. The
  corrections are in the harness (`specs/evidence/0043/`) and its tests; **no 0043 correction touched `src/`**:
  0043's one product surface, `gate.render_gate_input` with the harness-only `render=` parameter (recorded under
  tranche 1 below), is byte-identical since the round-5 pin. Nobody needs to upgrade for this entry.

- **Accepted: the implementation of specs/0041, targeted redaction, at external round 14 — "Verdict: ACCEPTED. The
  implementation at this pin closes both round-13 findings and the shared-carrier observation. No new blocking or
  nonblocking finding is raised."** The implementation review ran rounds 9 to 14 on round 8's design acceptance.
  The accepted code is pin `8a54a87`, reviewed as the round-14 package; the reviewer's own offline run read 5,139
  passed and 48 skips, each explained, with no failures. The design accepted at round 8 is unchanged: the reviewer
  checked INV-1–INV-12, the 64-carrier treatment map and §4h's transition rules byte-identical to round 13's. The
  same verdict accepts the IMPLEMENTATION of specs/0014 §2c's rider (accepted as a contract at round 13) on its three
  conditions. Rounds 9 to 13 raised 22 findings and observations; each is a row in the spec's generated Review
  closure ledger, closed by a test a reader can run, and each round's package and verdict are rows in
  `specs/reviews.py`. The spec moves to v15.5, which records what was accepted and the limits the acceptance keeps:
  other records holding the same content need their own redaction; earlier backups and host-held copies are outside
  the guarantee; contention cost is not quantified. **WHO SHOULD TAKE THIS: anyone who redacts records, or moves
  stores carrying redactions between instances (export/import or restore).** This entry also stands for the round-12
  to round-14 corrections, which this file did not record one by one:

  - **A store's own export of a redacted quarantined edge imports again.** Redacting an edge already quarantined
    listed a bookkeeping field the importer did not accept, so the store exported a notice its own importer
    refused. A notice's field set is now one closed, named domain, read by both the writer and the importer.
  - **"Nothing to redact" is decided over everything a redaction reaches**, not the live record alone. An edge
    emptied by an ordinary write still carries content in its history, its confirmation digest and its ledger
    digests; `Memory.redact` used to refuse it and leave all three. It now treats them. A record with no covered
    content or marker anywhere is still refused, and the refusal writes nothing.
  - **One redaction event has one body.** A contradictory notice of a store's OWN redaction event was accepted on
    import, and a store's own event relayed back wrote a second record of it. Both now resolve to one source
    identity and one body: a contradiction refuses the whole import, and a faithful relay is recognised as
    existing.
  - **A redaction now reaches a consolidation output the destination already holds.** The importer refused any
    difference on such an output before a notice could apply, so the held summary kept its content. Under the
    specs/0014 §2c rider it admits exactly one difference: that output's own redaction — its own notice, every
    differing field named by it, and each one's value exactly the marker. Any other difference refuses the whole
    import, as before. A repeated import under another user id binds the notice to the copy that exists.
  - **Rows shared between records are accounted for.** A source-revocation reason, or a supersession refusal that
    links two edges, already marked by another record's redaction is now attested in the second record's receipt
    instead of being omitted. The contribution ledger is the named exception: its digests are cleared, not marked,
    and an empty digest cannot show that it was ever written.

- **specs/0041 targeted redaction — the round-10 implementation corrections (round 11).** The round-10 review
  RETURNED the implementation with four findings, each in the import, attestation or provenance contracts. Each
  was swept as a sample of its class, and one more instance was found by our own testing. **WHO SHOULD TAKE THIS:
  anyone who imports redaction notices from another store, or restores a store that has deleted a redacted
  episode.**

  - **BREAKING — `Memory.redact` refuses the reason `imported_notice`.** It is the label a store writes when it
    applies ANOTHER store's redaction notice. A caller using it claimed a provenance that didn't happen, its
    receipt lost its known facts, and its export could not be imported. The owner's ruling: only the import path
    writes it. **WHO MUST ACT:** callers passing `imported_notice` to `redact`; pass the reason that applies
    (`subject_request`, `operator_policy`, `erroneous_capture` or `legal_obligation`). A notice whose own reason is
    `imported_notice` is refused on import too.
  - **BREAKING — `Memory.redact` refuses a record with nothing to redact** (no content and no redaction marker in
    any field, e.g. an episode whose summary is empty). It used to succeed, attest nothing, and export a notice the
    importer refused. The owner's ruling. **WHO MUST ACT:** callers that redact records which may be empty should
    expect the refusal.
  - **A redaction now attests every field holding its redacted value**, including fields that already held the
    marker. Redacting a row that arrived carrying the marker without its notice now protects it from ordinary
    writes, and its export round-trips.
  - **Restoring after deleting a redacted episode works.** After `delete_episode` on a redacted episode, importing a
    file that carries that episode and its notice — the store's own backup, before or after the redaction —
    writes the episode back in its redacted form, under the original redaction record. Before, the content came
    back while the record still said "redacted". A file carrying the episode WITHOUT its notice is still refused.
    `veracium doctor` now reports such a deleted, redacted episode as information, not an error.
  - **A full export carrying a newly redacted outcome now applies to a store holding the earlier outcome.** It was
    refused, and the held outcome kept its content. Outcome records follow the same rule as other records; a
    change to an outcome chain's structure is still refused.
  - **Redaction notices from other stores are identified exactly.** A notice's source (origin, user, event) is now
    stored in its own columns and compared exactly. Identifiers containing control characters (U+001F, NUL) could
    make two notices collide, make a relayed notice lose its source, or bypass the check that refuses a
    contradictory notice. The `redactions` table gains three columns; it is new in the unreleased store version 15,
    so there is no further version bump. A store created from an unreleased main checkout at the earlier v15
    shape is not supported across this change.
  - **Provenance is read from the redaction record, not from its reason**: a redaction counts as received from
    another store only when the record holds that store's identity, which only an import writes.

- **Evidence tooling: the offline test kit now matches the qualified runtime.** `specs/evidence/offline/` held a
  cp312 `pydantic_core`, which cannot install on the CPython 3.14 floor, and seven of its eleven wheels trailed the
  measured runtime. It now holds that runtime's exact versions (cp314 `pydantic_core` 2.46.5, pydantic 2.13.5,
  pytest-randomly 5.0.0 and the rest), hash-locked; `run_offline.sh` with a 3.14.7 interpreter ran the suite with no
  network: 4854 passed, 46 skipped. `JOINT-TEST-GROUPS.md` beside it names the two groups of tests that must share one
  pytest process when the suite is split. No product change.
- **specs/0041 targeted redaction — the round-9 implementation corrections (round 10).** The round-9 review
  RETURNED the implementation with eight findings. Each was treated as a sample of its class and swept; the sweeps
  found more instances, which are corrected here too. **WHO SHOULD TAKE THIS: anyone who redacts.** Before it, a
  redaction could be undone or bypassed by a concurrent write on a second connection, by a consolidation running at
  the same time, or by a later import, and the receipt did not name records that still held the content.

  - **BREAKING — reason fields are closed vocabularies for new writes.** A revoke's reason must be one of
    `subject_request`, `legal_obligation`, `erroneous_capture`, `policy`. A lift's must be one of
    `revoked_in_error`, `subject_request`, `legal_obligation`, `policy` (the owner's ruling). `Episode.retired_reason`
    and `Edge.invalidation_reason`, when present, must be registered reasons. Each is checked when a record is
    written and when it is imported, and anything else is refused. Records already stored with free text still load.
    **WHO MUST ACT:** callers passing free-text reasons to `revoke_source`. Also: **a store holding legacy free-text
    reasons (or a free-text episode kind) cannot restore its own export until those records are redacted**, because
    redaction replaces the prose. Admitting legacy prose on restore would be a change to D1.
  - **BREAKING (receipt shape) — a redaction receipt now reports two kinds of fact.** For a redaction received from
    another store (an imported notice), `reason`, `recorded_at`, `store_version_before`, `store_version_after`,
    `marker_version` and `event_ref` are the SOURCE's, and are `None` where the notice does not carry them. This
    store's own application of the notice is reported under `applied_at`, `applied_store_version_before`,
    `applied_store_version_after` and `applied_event_ref`. The four version and time fields are therefore Optional.
    **WHO MUST ACT:** consumers that read those fields as always-integers.
  - **The receipt names more of what may still hold the content** (§11.5(3), widened by the owner). It names
    records linked to the redacted one by an identifier, in either direction:
    - redacting a fact names the conversation episode it was extracted from and its outcome episodes;
    - redacting an episode names the facts extracted from it and any consolidation output built from it.
    Records already redacted are left out. Disputed or corrected facts add a named category, because the episode
    recording the dispute or correction quotes them.
  - **Concurrency.** These decisions are now made inside the write's own transaction, so a second connection's
    redaction cannot land between the check and the write and be overwritten or consumed:
    - an ordinary episode write's redaction check, and its in-flight-consolidation reservation check;
    - consolidation's claim of its inputs. An input redacted after the listing makes the pool report the existing
      `contended`, and a redacted episode is never consolidated;
    - dispute, record_outcome and correct, which also no longer leave a partial write on a redacted record;
    - the outcome chain's compare-and-set, which now holds across two connections.

    The store's instance lock is now re-entrant, which changes nothing across threads.
  - **Readers and derivations skip redacted records.** Semantic backfill no longer re-embeds them. Proactive recall
    no longer returns them. Expiry skips them, so one redacted aged edge no longer makes every `maintain()` fail. A
    wiki compile that raced a redaction recompiles once, and otherwise returns a fixed notice; it never returns a
    body built from redacted content.
  - **Import and export of redaction notices.** A notice is bound to the user and record it was imported for, so
    the same file imported for two users protects both. A later notice that contradicts one already held refuses
    the whole import. A re-export passes the original notice on unchanged, so an honest relay is not mistaken for
    corruption. Notice field names must be the redacted record's real fields. An episode whose kind field holds
    the redaction marker can now be imported when the same import attests that the kind was redacted.
  - **Only a redaction writes the reason `redacted`.** Every other writer refuses it, and an import admits it only
    when a notice in the same import, or one already held, covers that record. Before, an ordinary write could
    make a record no redaction had touched show as redacted.
  - **Free text already stored in a revocation's reason** is replaced at redaction. This goes through the one
    function specs/0022's append-only rule now admits; it changes only that column, so which sources are revoked
    cannot change.
  - The redaction-record table (`redactions`) gains a column. It is new in this unreleased store version 15, so
    there is no further version bump.

- **Fixed: opening a store no longer leaves an SQLite connection open.** `runtime_identity()` opened an in-memory
  connection to read `sqlite_source_id()` and never closed it, so every store open left one behind, reported on
  Python 3.13 and newer as `ResourceWarning: unclosed database` once the store was closed and collected (found by
  the workflow platform, 2026-09-29). The three other in-memory probe connections in `store/schema_version.py`
  closed only on success; all four are now closed on every path. Nothing a store records or refuses changes. Because
  this is the first change to `src/` since specs/0042's round-8 pin, the INV-7 four-arm run was re-made on the new
  tree (`specs/evidence/0042/inv7_transcript.txt`): the four arms read identical over 860 tests with every gate
  true, and the twin's digest moved with the one file of its sixty that changed.

- **BREAKING: Veracium requires Python 3.14 or newer, and pydantic 2.12 or newer.** `requires-python` moves from
  `>=3.10` to `>=3.14` (the owner's decision, 2026-09-27), and CI tests 3.14 alone. pydantic's floor moves from 2.7 to
  2.12 because no `pydantic-core` wheel exists for CPython 3.14 below 2.12; the 2.7 floor's original reason, specs/0016
  D1's `Field(deprecated=...)`, had already lapsed when D2 removed it. The minimum-dependency CI job now pins 2.12.0
  and, again, asserts the installed version equals the declared floor (`tests/test_dependency_floor.py`; the
  assertion had gone with D2 while the job's comment still claimed it). **WHO MUST ACT:** anyone on Python 3.13 or
  older stays on the last 3.10-floor release. **AND ON 3.14, THE STORE STILL QUALIFIES ONE SQLITE BUILD, 3.45.1**
  (specs/0007; widening it is 0007's open question S-Q7, a spec change not yet made): a 3.14 whose `sqlite3` links
  another build — uv's, python.org's and Homebrew's standalone builds bundle newer ones, measured at 3.53.1 for uv's
  3.14.7 — refuses to open a store with `unsupported-sqlite`. A 3.14 linked against the system SQLite on Ubuntu 24.04,
  as GitHub's setup-python builds are, runs. Evidence for 3.14 also changed: specs/0042's evidence layer reads
  interpreter internals, and three 3.14 changes needed answers — lazy annotations (PEP 649: the INV-7 describer no
  longer reads an annotation, which on 3.14 ran compiler-generated code in census.py's name), a tokenizer that refuses
  an invalid byte even in a comment (the source reader now decodes strictly), and annotation and type-parameter scopes
  in the symbol table (the scope resolver models them, refuses a block kind it does not know, and refuses a census use
  inside one). Those are changes to accepted evidence; they went to external review as 0042 round 24, and 0042's corrections
  were accepted through round 33. Two evidence
  outputs changed with the interpreter, not the code: 0041's carrier enumeration prints `X | None` where it printed
  `Optional[X]` (34 lines; the counts do not move), and the 0029/0030 seam model reads both spellings and derives its
  deep-nesting probe's depth from the running `json`.

- **Accepted: the implementation of specs/0042, exercised guarantees, at external round 23 — "ACCEPTED. The
  round-22 regression is fixed; no new findings."** The implementation review ran rounds 6 to 23 on round 5's
  design acceptance, as amended by acceptance at round 16 (the meaning of UNINSTRUMENTED: INV-7's reference arm
  carries the census of an accepted commit, pinned by digest) and at round 19 (INV-7's scope: census code that
  changes behaviour, not census code written to attack the measurement). The accepted code is pin `d00cd86`,
  reviewed as the round-23 package; the reviewer's own run read 4,136 passed and 35 skips, each explained, with no
  failures. Every finding was in the ACCEPTANCE CHECKS — the evidence layer under `specs/evidence/0042/` and its
  tests — and `src/` is byte-identical to the round-8 package's pin. Rounds 6 to 22 raised 34 findings against the
  implementation; each is a row in the spec's generated Review closure ledger, closed by a test a reader can run
  (`specs/closure_findings.py`), and each round's package and verdict are rows in `specs/reviews.py`. The spec moves
  to v12.4, which records what was accepted and what the acceptance does not cover: the limits it names stay named,
  and an interpreter the package did not run — CPython 3.14 — is new ground for this evidence, to be reviewed as a
  change to it. This entry also stands for rounds 11 to 23, which this file did not record one by one; their
  mechanisms are in the spec's implementation notes and in each round's closure rows.

- **Fixed: the census's round-9 implementation finding — the twin transform establishes that a census alias
  is bound once by a sibling census import, and stops claiming the one thing a static reading cannot reach
  (specs/0042, round 10; one finding, in the ACCEPTANCE CHECKS).** Round 8's F1 and F2 are closed; no product
  code changed and `src/` is byte-identical to the round-9 pin. *The finding:* round 8 made the census-alias
  question a SCOPE question, and scope is not identity. A genuine `from . import census as _census` followed
  by `_census = On()` still resolves to module scope while no longer denoting the census, and the
  `aliases or {"_census", "census"}` fallback treated those two spellings as the census in a module importing
  no census at all. In both cases an ordinary function returned 101 in the source and 1 in the twin while
  `verify()` reported no problems. *Three things changed.* `declared_names` now examines the import's `module`
  and `level` and not only the imported NAME — it tested `any(a.name == "census")` alone, so six of seven
  spellings were collected, including `from totally_unrelated import census`, `from conftest import census`
  and `from .. import census`; only the sibling form `from . import census` is the census now. The guessed-alias
  fallback is REMOVED, which preserves ordinary behaviour in a module that imports no census (the verdict
  allows "preserve or refuse", and preserving is the half that cannot over-refuse). And an established alias
  must be bound EXACTLY ONCE at module level, read from the compiled code object by rule A's own mechanism,
  now public as `module_binding_count` — a name bound twice had its import replaced, and the transform refuses
  rather than rewriting a condition whose subject it cannot establish. **THE RUNG THE FIX DOES NOT CLAIM.**
  Three rounds climbed membership → spelling → scope, one rung per round, and the fourth — does the alias
  DENOTE this project's census module? — is not statically reachable: two BYTE-IDENTICAL files under different
  packages bind different objects, because `.census` resolves against whichever package the file sits in, and
  a static reading cannot separate them since they ARE the same file. So the refusal now states exactly what
  it establishes and no more, and identity is asserted at RUNTIME instead, in a regression that already
  executes both modules and can compare `veracium.schema._census is veracium.census` with a negative control.
  Measured before shipping: the twin derives byte-identically (162 sites, 302 fires, 152 consults, 4 bypasses,
  digest unchanged), and zero modules use the import spelling the removed fallback would newly refuse.

- **Fixed: the census's round-8 implementation findings — the nested-scope rule reads the interpreter instead
  of a hand-picked predicate pair, the comparison derives its control set once, and the twin transform asks a
  scope question where it had been matching a spelling (specs/0042, round 9; three findings, plus two found by
  exhausting their classes).** All five are in the ACCEPTANCE CHECKS; no product code changed, and `src/` is
  byte-identical to the round-8 pin. *F1, the nested-scope rule:* a nested `import os as S` or
  `from os import path as S` under `global S` replaced a declared site while the scan reported it bound and the
  site's counters stayed at zero — `symtable` reports such a symbol `is_imported` and NOT `is_assigned`, so the
  rule's `is_global() and is_assigned()` never fired. The fix is not a third predicate: the rule now reads what
  the compiler emits in a NESTED code object, `STORE_GLOBAL` or `DELETE_GLOBAL`, which is the same kind of
  reading the module-level rule already was and is total over syntax for the same reason. The superseded pair
  is kept as the negative control its replacement must beat, and the two are measured to differ on exactly the
  two nested imports and agree on every other row of a 46-case matrix, on 3.10, 3.11, 3.12 and 3.13. The nested
  opcode set is asserted to be a STRICT SUBSET of the module-level one, because a class body's ordinary
  attribute assignment emits `STORE_NAME` in its own code object and reading the wider tuple there refuses
  `class K: S = 1` — correct code, and every class whose attribute collides with a site name. One row changes
  hands between the two rules at 3.12, where PEP 709 inlines a list comprehension's walrus into the module,
  while the generator-expression spelling stays with the nested rule on every version; the matrix therefore
  pins WHICH rule caught each refused row, since a matrix asserting only "refused" is green for a different
  reason on each side of that boundary. *F2, the comparison:* the set of control runs had TWO derivations —
  the comparison chose controls by DIRECTORY and substituted the main arm's summary for an absent one, while
  the exit gate iterated the SUMMARY KEYS — so deleting one key made them disagree: the control was still
  compared, decoded through the wrong arm's dictionaries, and its exit check vanished, which meant a control
  run that FAILED gave exit 0. That is the defect round 8 closed, restored by another route, because that fix
  moved the gate's source from one set of what happens to be available to another. There is now one derivation:
  a control whose directory exists without its own summary is named and fails the exit, never substituted. The
  fix is measured to change nothing for a COMPLETE capture — the harness at the round-8 pin and the current one
  agree on verdict, per-test comparison, exit and every pre-existing gate — so the shipped four-arm transcript
  needs no re-run. *F3, the twin transform:* round 8 made "is this name the declared SITE?" a scope question and
  routed it to the resolver; the CENSUS-ALIAS question four methods away was still answered by spelling, and
  unlike the membership tests that REFUSE, that one REWRITES. An ordinary function whose parameter is named
  `_census` and which branches on that object's `enabled()` had its branch turned into `if False:`, so the twin
  returned 1 where the source returned 101 while `verify()` reported no problems. It now asks the same resolver.
  Because `verify()`'s structure check re-derives the twin with the SAME transform — so a transform defect
  reproduces identically and reads clean — the regression EXECUTES both modules rather than comparing trees.
  **Two further defects were found by exhausting those classes rather than fixing the cells the reviewer named:**
  the import-restoration test read a hand-written `("_census", "census")` sitting two lines below the DERIVED
  alias set, so a module importing the census under any other name lost its import and produced a twin that
  died with `NameError`; and a packaging gate written in round 8 to catch dead `collected/` citations matched
  only the prefixed spelling, so it saw NOTHING on the README line that names eleven such files — three of them
  stale. **The round's own class:** every one of the five is a literal sitting next to the derivation that
  should have produced it, or a property established at one of a question's two sites.
  **The gate that enforces the scope rule was itself rewritten three times in this round, each time because a
  mutant walked through it.** It began as a blanket text ban on the name question's spelling anywhere in the
  transform, which refused the legitimate census-alias lookup. Replaced by an AST property, it enforced "if you
  ask a resolver question, ask the right one" — a property satisfied by NEVER ASKING, so a function reading
  `self.declared` and calling no resolver at all passed, which is round 7's original defect verbatim. Inverted
  to "consulting `declared` obliges the site question", it then had to exempt the two visitors that consult it
  only to REFUSE; the first exemption ("every read sits in an `if` whose body is a raise") was defeated by
  inverting the guard clause, which refuses on absence and then acts on presence by fall-through. The exemption
  is now the invariant it was always standing for — consulting `declared` may REFUSE but never AFFIRM, so every
  statement outside the refusal guard must be a bare passthrough return — and a refusal guard's test may not
  call a method, which closed a survivor that acted through a side effect in the test. Eight attack shapes are
  driven against it, with the legitimate visitors as the acceptance control.

- **Fixed: the census's round-7 implementation findings — a validation reports its own incompleteness, names
  resolve through the language's scope analysis, the comparison gates every run it rests on, and the twin
  verifier establishes preservation (specs/0042, round 8; four findings, all in the ACCEPTANCE CHECKS).** The
  round-7 reviewer stated it explicitly: the reproductions demonstrate weaknesses in the checks and do NOT show
  that any shipped trace or the regenerated copy is wrong. No product code changed. *F1, validation:*
  `census_table.validate_report`'s registry reconciliation ran only when the caller supplied the scan's map, so
  the ordinary two-argument call returned NO refusals for a declared, already-loaded site whose registration had
  been deleted. The reconciliation stays optional — the map is an observation of a running interpreter, and a
  reviewer validating the shipped report in a throwaway cannot supply one — but its absence is now a refusal in
  the list every caller already reads, naming which argument was missing, so `[]` keeps meaning "validated,
  completely" and no caller had to change. What a report CANNOT SPEAK FOR moved to its companion
  `insufficiency`, one entry per id: an unmeasured row and an out-of-reach site say the same thing about the
  claim "every declared site was exercised", and an evidence run asserts both functions empty. *F2 and F4a,
  name resolution:* the binding scan and the twin transform each decided "is this NAME the declared site?" by
  enumerating the forms that bind a name, and the reviewer found the rungs the enumeration had not reached — an
  assignment expression and a `match` capture both read as bound while the site's counters never moved, and a
  function PARAMETER shadowing a site name had its own ordinary method call rewritten. Both now ask one shared
  resolver built on `symtable`, CPython's own scope analysis, which covers the binding grammar by construction;
  the set of nodes that even get a scope is derived from the interpreter, since PEP 709 inlines comprehensions
  from 3.12 and CI then ran 3.10 through 3.13 (its test matrix runs 3.14 only since the Python 3.14 floor). `nonlocal` on a site now RESOLVES as a shadow instead of being
  refused. The refusal that a site is not REBOUND at module level — the guarantee that makes "this name is the
  module binding" evidence about the site OBJECT — kept an enumeration of its own one layer down, and six
  spellings defeated it because none is an `ast.Name` in a `Store` context: `import os as S`,
  `from os import path as S`, `except Exception as S`, `del S`, `def S()`, `class S`. It now reads the module's
  COMPILED code object, which binds a name by exactly four opcodes and is therefore total over syntax, plus
  the NESTED code objects for the bindings they perform against module scope. *(Round 8 read that second half
  through a `symtable` predicate pair; round 9 replaced it — see the entry above. This text describes what
  ships.)* There is now no hand-enumerated walk anywhere in
  that refusal: a third reading written in the same fix, comparing the two, was deleted once it was shown to
  refuse correct code (a dead `if False` branch the compiler folds away, and a bare annotation), and the AST
  walk it cross-checked went with it. Checked against a 46-case matrix — 29 refusals, 17 acceptances, since an
  over-strict refusal refuses correct code and three drafts of this fix did — on all four interpreters. A
  site bound in two mutually exclusive branches is refused rather than analysed, including the
  `if TYPE_CHECKING` import idiom, because a static reading cannot tell a dead branch from a live one unless
  the compiler folds it. **Also in this round, and it is about the specification rather than
  the code: 0042 is bumped v9.2 → v9.3 because THREE DIFFERENT DOCUMENTS had shipped or would ship under one
  version name.** The round-6 and round-7 packages each carry a file called
  `0042-exercised-guarantees-SPEC-v9.2.md` and they differ from each other and from this tree — each round
  added an implementation note under the accepted version and nothing moved the identity, so a reviewer
  holding two copies had two files with one name. No frozen invariant's text changed and the bump does not
  re-open the design: what carries acceptance is `Spec-Status: accepted` and round 5's verdict, and the
  accepted text remains v7. The precedent was already in the cell — v9, v9.1 and v9.2 were all
  post-acceptance corrections. *F3, comparison:* a control run's pytest exit is gated like
  any other run's (a failed control still gave exit 0); the exits-per-function guard is replaced by the
  site-to-exit ASSOCIATION, since two sites sharing one return satisfy a count of two exits for two sites; and
  the gates are computed BEFORE `verdict.json` is written, which is why every shipped verdict lacked the gates
  both READMEs said it carried. *F4, the twin:* `verify` requires its source (the harness had been calling it
  without one, so the preservation half was dead code in every run), compares the file set both ways, compares
  program structure by re-deriving the transform and diffing the AST, and checks the manifest's before and after
  hashes — it had verified clean after a `return False` became `return True` and after a module was deleted
  outright. The derivation itself is unchanged: 162 sites, 302 fires, 152 consults, 4 bypasses across 31
  modules, byte-identical to the round-7 seal. **The round's own class, swept rather than patched:** three of
  the four findings are a check whose scope depends on an argument and reads clean when the argument is absent,
  and the same shape had migrated into the function written to fix the first one. Every public function in the
  0042 evidence layer with an optional argument was read against two rules — an optional argument is safe when
  its default is the COMPLETE behaviour, and a default that supplies an INPUT is safe when that input is BOUND
  to the run rather than merely located — leaving five safe, two reporting their own incompleteness, and a test
  pinning both.
- **Fixed: the census's round-6 implementation findings — a measurement that fails is counted as a failure,
  a consultation means the site's own condition ran, a declared id that never registered is refused, the
  INV-7 comparison decodes what it compares, and the twin transform refuses what it has not established is
  instrumentation (specs/0042, round 7; seven findings R6-1..R6-7).** *Counting (R6-1):* a trace recorder or
  decline classifier that raises is CONTAINED — the decision is returned as made, `errors` counts it, the
  exception's type name is recorded per id (`Site.failure_kinds`, the snapshot's `measurement_failures`), the row
  reads UNMEASURED, and a report carrying such a row is structurally valid but evidentially INSUFFICIENT
  (`census_table.insufficiency` names the ids and kinds). *Consultation (R6-2):* each sequential site is
  consulted immediately before its own condition (the gate's three scoped-assertability checks, the MCP author/
  trust split, the as-of resolver, the graph's absorption gate, the scope policy's per-member checks,
  portability's seven refusals — a consult statement before the check where a bracket would span other sites),
  and the four hot `Edge` predicates consult BEFORE evaluating when the census is on, through ONE `return`
  statement for both paths. *Registration (R6-3):* the snapshot carries what REGISTERED; given the scan's
  id → module map and the loaded product modules, a declared id whose module is loaded but never registered is
  REFUSED as a missing registration, one whose module was never imported is NAMED as out of reach, and a
  registered id the scan maps to an unloaded module refuses the scan. The loaded-module observation is the
  EVIDENCE layer's (`census_table.loaded_product_modules`): specs/0031 refuses `sys.modules` and `vars()` inside
  src, so the product does not pretend to make it. *The scan (R6-4):* a site name resolves through enclosing
  FUNCTION scopes (a closure sees its enclosing function's binding; a class body is not a scope; `nonlocal`/
  `global` on a site name is refused as unresolvable), and the live registry reconciles against the scan with
  nothing out of reach after every product module is imported by file — `pkgutil.walk_packages` had skipped
  `store/`, a namespace package. *INV-7 (R6-5):* the observer records (symbol, EXIT STATEMENT ordinal, label)
  — three bytes, the exit statement read from the frame's line events, because CPython 3.12 attributes the
  return after a `with` block to the `with` line and every census-enabled hot predicate had read as an implicit
  exit; the harness decodes every arm through its own dictionaries, compares canonical records, prints a
  canonical digest per arm, and its exit status requires every arm's pytest exit and every cross-check
  (`final_status`, gates named); the test-boundary side file is written at the record width (it was still at the
  two-byte width, so every per-test segment was cut at 1.5× its index); and the control pair is run for EVERY
  arm, a test excluded by name when two runs of any one arm disagree on it — the first round-7 run found
  wall-clock noise in one 0029 acceptance-corpus test that only the healthy arm's slower timing sampled and
  a reference-only pair could not. Research's pre-dispatch pass on the fix (two mutants, both taken): the exception path records a
  raise that came from a callee as PROPAGATED even when a return statement was walked first (`try: return` /
  `finally: boom()` had read as an exit at return #0 — the statement-line witness is the return path's only); and
  the loaded-module observation decides by file alone, since a key test could only turn a refusal into a benign
  out-of-reach listing. Its second pass (a mutation campaign over the twin transform's refusals, and the control
  pairs as a sample): four refusals no test drove are now each pinned to their own message (`global` naming a
  site, the consult statement on an undeclared name, a bypass whose else branch does work, a fire with no
  decision); and the INV-7 exclusion list is STANDING and NAMED (`specs/evidence/0042/inv7_exclusions.py`, each
  entry with its cause — the 0029 acceptance corpus's wall-clock step is its one entry), the transcript reporting
  standing exclusions and newly non-reproducible tests apart, a new one failing the harness's exit as a finding. *The twin (R6-6):* the transform rewrites only NAMES bound by `declare_site` in
  the same module and only the recognised shapes (`return/raise X.fire(v)`, `name = X.fire(name)`, `with
  X.consult():`, the statement `X.consult()`, the `if enabled:` bypass whose body is assignments/a return and
  whose else is assignments), refuses anything else by line, keeps the bypass DEAD rather than deleting it so
  exit ordinals survive, and writes `twin_manifest.json` (source hashes before and after, every count) that
  `verify()` re-derives. *Exact deltas (R6-7):* the surface-driven sites assert deltas EQUAL to counts derived
  from the product's own control flow (grounded (4, 4, 0): the claim plus `_fit_to_budget`'s two sums; variant
  (2, 1, 0); eligible, claim, digest-overlap (1, 1, 0) / (2, 1, 0)); the reviewer's doubled-increment control
  now fails every one, and the superseded `fired >= 1 and consulted >= fired` form is kept inside the test as
  the mutant it could not kill. Every regression was run RED on the round-6 pin with only tests/ replaced,
  then GREEN on this tree (twelve of fifteen red on the pin; the three that pass there are the R6-7 mutant
  campaign and an exits-per-function guard, whose defect was in the old assertion, not the tree). **Cost at
  the shipped default, re-measured** (census OFF; the round-6 pin against this tree on the ten-conversation
  store migrated v14 → v15, 180 timed recalls per run, alternated twice): medians 144.2 / 144.3 ms against
  146.0 / 144.4 ms — inside run-to-run noise; the one-return form costs nothing measurable. Regenerated: the
  0042 inventory (787 → 783 candidates: the four bypass returns folded into one return each), the review keys
  (300 entries over 162 ids), reviewed points and declaration; the 0031 LIVE attribute partition; the INV-7
  four-arm transcript (IDENTICAL across four arms over 860 tests, 75,569 records per arm, one canonical digest, 1 excluded as non-reproducible between two runs of one arm). No decision's behaviour changes.
- **Fixed: the 0043 canned-pipeline test assumed a git checkout (specs/0043; found by research's offline leg on the
  0042 round-6 review package).** The harness recorded `git rev-parse HEAD` verbatim, so a report generated in an
  extracted archive carried an EMPTY pin and the test asserting a 40-hex there was green in every checkout and red
  for the reviewer. The harness now declares `unpinned (not a git checkout)` when git cannot answer, the test
  accepts exactly the two honest values (a commit in a checkout, the declared marker elsewhere) and refuses an empty
  pin, and the committed run's own pin test still requires the commit. Evidence and tests only; no product change.
- **Fixed: the 0042 runtime leg ran 143 of its 157 declining executions, and one census id consulted twice per
  decline (specs/0042, round-6 pre-seal).** The leg's parametrised id list was evaluated above its last three
  entry blocks, so the fourteen entries below it (0041's tranches 3–5) never ran under the exactly-one delta
  assertion while the completeness test, which compared dict keys rather than the parametrised set, stayed
  green at every pin since 0041's tranche 3. The ids are now frozen after the last block, asserted equal to
  the dicts, and a static guard refuses an entry block below the freeze. One of the fourteen,
  `store.redact.target`, bracketed two decision points under one id — 0041 §4a's exactly-one-target and INV-5's
  unknown-or-cross-user — and consulted twice per decline; they are two ids now (`store.redact.both-or-neither`
  beside `store.redact.target`; 162 declared, reviewed, reconciled, exercised). Found by generating the per-site
  decision trace the round-5 verdict asked for at implementation review. No behaviour changes.
- **Changed: the two delayed writers make their read and their publish one transaction (specs/0041
  §4e, tranche 5).** The embedding upsert takes the database write lock (`BEGIN IMMEDIATE`) before it
  reads the edge it checks its digest against, so a second connection's redaction cannot land between
  the read and the insert; a writer that cannot take the lock within the busy timeout is refused loudly
  (the 0007 lock-refusal form, a declared site), never skipped. The wiki compile reads the store version
  BEFORE its inputs and publishes through one conditional statement, written only if the counter is
  unchanged — a store that moved during the slow compile (a redaction, any write) is never published
  over; the compile returns its text for that call and the next read recompiles. `Store.set_wiki` now
  returns whether the row was written. **Who must act:** hosts that IMPLEMENT `Store` and cache a wiki
  must return False rather than publish over a moved store; everyone else changes nothing. The
  round-2 two-connection regression (a stale vector stored under the original digest while the live
  edge was the tombstone) now refuses inside the window and stores nothing; the round-1 wiki race
  (cleared content republished as current) is refused by the statement.
- **Changed: export format 12 → 13 — the redaction record travels, and import applies it under the
  §4g contract (specs/0041, tranche 4b).** An export from a store holding any redaction record carries one
  `{"record": "redaction", ...}` line per record (the attestation: target, the carriers treated, the marker
  version, the vocabulary reason, the SOURCE identity — origin, source user, source event — never a content
  digest) and is stamped 13; a store without one then still exported 12, byte-identical to before (at this release a file is format 14 whenever it carries grounding, a confirmation or reply, a restoration outcome or plan state, and
  every declarative fact `remember` writes carries grounding: the entry
  "Added: confirmations, replies and grounding travel in exports and imports"). **Who must act:**
  operators whose exports may reach an older Veracium — a 0.26.x reader REFUSES a 13 file outright (the
  refuse-don't-drop rule: a reader that dropped the notice would import the record un-redacted, the exact
  harm the contract exists to prevent); upgrade the reader, or redact after import. On import, as tranche 4b landed it (superseded before release: a
  default import never changes a record you hold; the entry "Changed (trust surface): imported redaction notices follow a state machine"): a notice
  whose record is in the file or already held is applied IN THE SAME TRANSACTION as the record (the
  destination attests it; its own journal closes the record with a `redacted` event; an ordinary write may
  not repopulate it); a notice whose record the destination does not hold is a STANDING notice (a
  redaction record with no event), and the record is redacted on arrival — so the two import orders
  reach the same state; a held DIFFERENT version is redacted anyway and the result flags it
  (`inconsistent_notices`); an invalid notice refuses the whole import with nothing written; two notices
  under one source identity with different bodies are an integrity refusal; repeat imports are idempotent
  by source identity; a `user_id=` remap moves the notice's target with the record's minted id; a marker-
  carrying record arriving with NO notice is admitted as an UNATTESTED marker and listed in
  `unattested_markers` (no reader treats it as redacted, and it stays writable). A file declaring a
  version below 13 that carries notices is refused. The doctor reports a standing notice as information,
  never as a missing-target error. The receipt of a witnessed redaction is `reconstructed=True` with
  reason `imported_notice` (this store was told the source redacted it). The result dict gains
  `notices_applied`, `notices_standing`, `notices_existing`, `inconsistent_notices`, `unattested_markers`.
- **Changed: redacted records leave every read surface (specs/0041, tranche 4a).** By the attestation
  record, never by marker bytes: an attested-redacted edge or episode is absent from `recall`'s subgraph,
  episode list and contested groups, from the compiled wiki's input, and `describe_procedures` reports a
  redacted procedure as withheld with outcome `redacted` (a hidden one stays hidden — the existing
  visibility restrictions are unchanged). An as-of read of an attested-redacted record reports the new
  status `REDACTED` for any T — never `MALFORMED`, which would claim damage — and
  resolves `NOT_RETURNABLE` with the tag `redacted-excluded`. Accepted 0030's status set gains the eighth
  status (0041 §11.4). `Store.redacted_targets(user_id, kind)` is the read the surfaces share; a host store
  without redaction returns the empty set. A row that merely holds the marker bytes (an unattested
  marker) is treated by every reader exactly as before. **Who must act:** nobody has to; hosts that
  consume the as-of status set or the describe outcome set see one new member in each.
- **Added: targeted redaction — `Memory.redact(user_id, *, edge_id | episode_id, reason) -> RedactionReceipt`
  (specs/0041, tranche 3).** Removes one record's CONTENT and keeps its structure, in ONE store transaction
  over the accepted treatment map: the content carriers become the marker byte string, `outcome_counts` is
  cleared, a prose reason becomes the registry value `redacted` (an absent or registered one is untouched),
  a prose episode kind becomes the marker (a recognised kind is kept), the duplicated edge columns follow the
  json, the confirmation's request digest and the refusal rows' copied relation become the marker, the
  ledger's identity and evidence-ref digests are cleared, the embedding rows are deleted, every prior journal
  event's state is tombstoned and a `redacted` event is appended with the reason, an episode gets its
  `episode_event` row, and the wiki cache is dropped. A `redactions` row ATTESTS the treated fields: a repeat
  call writes nothing and returns the original receipt with `repeated=True`, and an ordinary write to an
  attested record is refused (INV-11) while a row merely holding the marker bytes stays writable. A
  redaction never changes a derived disposition (a quarantine relation's edge stays quarantined through its
  disclosure; any other change refuses with nothing written), never deletes a row, and is not an
  entitlement operation (`forget` erases). `reason` is a closed vocabulary (`subject_request`,
  `operator_policy`, `erroneous_capture`, `legal_obligation`; `imported_notice` is written only by the import
  path, and `redact` refuses it: the round-11 BREAKING entry), refused at the operation and at the journal. The receipt never carries a content digest, reports `receipts_complete=False` with the
  receipt domains it cannot vouch for, and NAMES the derived records that may still carry the content
  (ledger survivors, consolidation outputs) so the caller can act on them. `why` renders a redacted edge as
  "redacted" and never fails; `veracium.store.base.Store.redact` refuses by default, so a host store that
  has not implemented it cannot pretend content was removed. **Who must act:** hosts that IMPLEMENT
  `Store` and want the operation add `redact`; everyone else changes nothing. Two accepted-0029 amendments
  ride with it (0041 §11.4): the journal kind vocabulary gains `redacted`, and `redact` is the one path
  that updates a journal row (`state` only, the tombstone). Measured on the frozen pre-restriction store
  (specs/0041 §4h(iii)): every transition claim of the treatment map, the seven §6 invariants with their
  planted mutants, and the mutant campaign at 18 of 18.
- **BREAKING for existing stores — schema 14 → 15: the episode journal and the redaction
  attestation record (specs/0041, tranche 2).** Two additive tables and their indexes:
  `episode_event` (the episode-side transaction-time journal, `edge_event`'s shape — an episode
  redaction will be durable in the record AND visible in the journal) and `redactions` (THE
  attestation record: a field is redacted iff a row names that record and that field; the marker
  bytes alone confer nothing). No data step — no redaction and no episode event exists before the
  tables do, so every row crosses byte-identical. A store created by ≤ 0.26.1 must be migrated
  offline before this build opens it — `veracium migrate --db X --i-have-quiesced --backup REF`
  (at this step the orchestrator migrated v14 → v15; at this release it migrates v15 → v16 only, so a 0.26.1
  store takes the one-call library path `veracium.store.migration.migrate_store`: "Before you upgrade", at the
  top). **Who must act:** every operator with an
  on-disk store. Hosts that implement `veracium.store.base.Store` needed nothing at this step: no
  operation wrote either table until `redact()` landed (tranche 3, in this release; `Store.redact` refuses by
  default, the targeted-redaction entry). Also: `migration.unattested_marker_report(store)`
  enumerates every stored row holding the marker byte string in a field with no attesting record —
  admitted, neither refused nor quarantined (§4b, ruled v7) — named per row AND per field; on the
  frozen pre-restriction store it names the two planted rows and nothing else. `forget_user` erases
  both tables for the user; the doctor reports a redaction record naming a target that does not exist
  and an episode event naming an episode that does not exist as `refs` errors. The shipped release
  record (`store/evidence/legacy_stores.json`) re-derived at the commit; the migrated-shape record
  carries v15 like the additive bumps before it.
- **Changed: three write-path refusals ahead of targeted redaction, and `redacted` as a registered
  invalidation reason (specs/0041, tranche 1).** A non-redaction write may no longer introduce the redaction
  marker byte string (`\x00veracium:redacted\x00`) into an edge or an episode, on any persistence path
  (INV-11's mirror); an edge carrying the quarantine relation must carry the QUARANTINED disclosure (§4h(i));
  `Episode.kind` is closed to the recognised operational kinds (`interaction`, `outcome`) at the write path
  and at import — never at read, so stored prose kinds still load. BREAKING for a host that wrote those
  shapes through the store or an import: the write now raises `ValueError` naming the rule; ingest is
  unaffected (it never produced them). `redacted` enters every reason registry (dispositioned `drop`;
  as-of `excluded`; names no successor; resolves NOT_RETURNABLE) ahead of the operation that will produce
  it. Each refusal is a declared 0042 census site. Consumers whose stores are written only through
  `remember`, `correct`, `confirm` and import of their own exports see no change.
- **Added: the refusal harness RUN — both arms against a model, every rate with its denominator
  (specs/0043, tranche 2).** `specs/evidence/0043/run_harness.py` executes the accepted harness end to
  end: a blind examiner (a model seeing only the examiner view) authors the questions; the trust class
  attaches afterwards from provenance; non-blind or rowless questions are excluded and counted; the
  interpreter is calibrated on the reference cases first; each question runs the shipped answer path
  and the captured baseline arm against the real model through the capturing boundary; the ledger's
  six checks pass with both sources captured; the report states refusal rates with their denominators
  per arm and per class, `UNRESOLVED` by cause, `absent` as NOT PRESENTED, and every answer verbatim,
  pinned to the commit it ran against. `run_report.txt` and `run_ledger.json` are the committed run;
  `tests/test_0043_run.py` drives the pipeline on a canned model without spend and re-derives the
  committed rates from the ledger and refuses a report whose interpreter has moved. Measured on the first
  run (24 blind questions, `claude-sonnet-5` at the gate; re-scored after the run's own answer shapes were
  added to the reference cases): shipped arm refusal rate 10/24 — quarantined 7/7, untrusted 3/3,
  answered-on-trusted 14/14; baseline arm 0/24 with four anomalies where it asserted the untrusted fact.
  The interpreter is the deterministic fact-string matcher at clause level; its limit is stated in the spec
  and every answer is in the report. No product behaviour changes.
- **Changed: the refusal-harness report names its calibration gate and its independence, and the committed
  run is a fresh question set scored with the frozen interpreter (specs/0043, tranche 2b).** The calibration
  line splits `UNRESOLVED` on the reference cases into the ambiguity control (expected) and known answers the
  judge could not resolve (an unexpected one refuses the run); the report states that the reference cases
  include shapes learned from the first two runs; run 3 — questions authored after the interpreter was
  frozen — is the committed run: as scored at this tranche, shipped arm 11/24 refusals (quarantined 8/8, untrusted 3/3,
  trusted answered 13/13) against a baseline of 2/24. Its PUBLISHED rates, from the later two-seat blind labels,
  are 12/24 against 1/24 (specs/evidence/0043/run_report.txt; the 0043 acceptance entry). Runs 1 and 2 are kept beside it. The spec's limits gain the absent
  class, unreachable by a blind examiner, and the small-class caveat. No product behaviour changes.
- **Added: the gate's rendering seam, and the refusal harness's baseline arm captured at its own
  model invocation (specs/0043, tranche 1).** `gate.render_gate_input` now composes the exact (system,
  prompt) the assertion gate sends to the model, and `gate.answer` takes a harness-only `render=` that
  replaces it for one invocation — a seam, not a mode: the shipped path always renders through the
  default and no product module passes the parameter. The 0043 harness's baseline arm is no longer a
  construction: it is a second invocation of the gate over the same selection through the same injected
  boundary with the stated transform at the seam, asserted equal to the oracle; a departing invocation
  or an untransformed one refuses, and the harness ledger refuses any rate while the comparison arm is
  constructed or its capture source undeclared (check 6). Closes the one item the 0043 acceptance left
  owed. Product behaviour unchanged.
- **Added: INV-7, the census's observation-only guarantee, as a FOUR-ARM decision-trace diff
  (specs/0042, tranche 6b).** An independent observer (`specs/evidence/0042/inv7_observer.py`, a pytest
  plugin) wraps every enforcement function the declaration names — 95 of 102; the 7 nested inside another
  function are excluded by name — and records one content-free (symbol, decision) per exit. The harness
  (`inv7_harness.py`) runs the suites that reach the sites — 29 files, derived: the spec-named 0027, gate,
  ingest and schema files plus a greedy cover of every id the whole suite reaches (145 of 147; the two
  others only the 0042 runtime leg exercises) — under counters healthy, forced to error, disabled (the
  shipped default, the bypass path) and an UNINSTRUMENTED twin exported from the commit the tranches began
  from, and compares the traces PER TEST after a control pair (the reference arm run twice) has named any
  test whose own trace is not reproducible. As committed at this tranche, the transcript read IDENTICAL over 859 tests in all
  four arms, one digest, none excluded; the census's fired sequence is a subsequence of the observer's in
  both census arms; the failing arm is UNMEASURED on all 145 ids it reached; the twin registers no site.
  The control pair found a test whose store file was named after an object address (a reused address
  reopened an earlier build's store); it is fixed. An in-process miniature replays the runtime leg's 147
  declining executions under three arms in the suite. No behaviour changes. (INV-7 changed in later 0042 rounds,
  including its twin, which is now derived from the tree under test. Its figures at this release are in
  specs/evidence/0042/inv7_transcript.txt: 867 tests compared, one standing exclusion.)
- **Changed: every predicate-helper decision in the census review names its consumer (specs/0042,
  tranche 6a-bis).** Research's second read of the review's NOT half found that all 43 `predicate-helper`
  rows shared one reason — "the consumer's site is the enforcement point where one exists" — a sentence
  true whether or not a consuming site exists, so a helper consumed by a declared site and one consumed by
  nothing read identically. The generator now derives each helper's consumers from the source and writes
  them into the reason: the consuming functions that carry a declared site, with the site ids; the
  consumers that carry none, named; or, for a helper no product function references, a reading the review
  states by hand (the `==` operator; a public meter read; a harness-only export). A helper with none of the
  three refuses generation, and the test runs that refusal. Decisions unchanged; the escape clause is gone
  from the class text. No behaviour changes.
- **Added: the census's REVIEWED set and DECLARATION exist, and the four sets reconcile on the real
  tree (specs/0042, tranche 6a).** Every one of the 752 discovered decision candidates carries a
  decision — 276 enforcement candidates bound to 147 site ids, 476 not (argument-check 97,
  internal-invariant 239, control-flow 88, predicate-helper 43, cli-usage 9) — in a review file
  GENERATED from the authored semantic review with, per decision, the candidate's stable key, its
  line and the statement text it decided about; the spec-side declaration (id, governing spec,
  invariant, file:symbol) is generated from the same review. DISCOVERED, REVIEWED, DECLARED and
  INSTALLED reconcile with zero refusals, and every refusal is shown live against an emptied or
  altered input. No behaviour changes.
- **Added: the census binds the store's forty-six sites (specs/0042, tranche 5) — every enforcement
  point the semantic review named is now a declared site (147 ids).** Migration's unsupported-base and
  duplicate-chain refusals; revocation's unknown-state, ordinal-collision and integrity refusals and the
  sweep's two row validators; the store-open refusals (shape, runtime, lock, version, legacy) and the
  runtime gate; and sqlite's journal, read-visibility, immutable-field, flattening, contribution,
  transaction-lock, consolidation, outcome-chain, supersession, correction-authorisation, import-plan,
  confirmation, deletion, read-fence and embedding refusals. The runtime leg executes one declining
  decision at every id. No behaviour changes.
- **Added: the census binds thirty-three more sites (specs/0042, tranche 4)** — the scope policy's
  validator and revalidation, the absorption closure walk, the prune's cycle refusal, membership's
  and classification's refusals, the filter grammar and its application, the import linkage
  reconstruction and export linkage refusals, the scope view's construction refusals and its two
  lenses, and portability's export and import refusals (the outcome chain, the file envelope, the
  agreement record, the origin requirement, the record shape, the retry bound and the preflight).
  101 sites are bound in all. No behaviour changes.
- **Added: the census binds forty more sites (specs/0042, tranche 3)** — the supersession
  receipt boundary and replay mismatch, the absorption gate's three scope refusals, the
  correction planner's two refusals, the source-revocation verdict, the semantic-duplicate keep
  rule, strict redundancy, the render collapse, the proactive variant and eligibility verdicts,
  ingest's three refusals, the procedure's source-id requirement, the procedural gate's two
  predicates, the registry's two refusals, the MCP closed set, eleven `Memory` refusals, the
  diagnostics send consent and telemetry's five consent gates. 68 sites are bound in all; the
  runtime leg executes one declining decision at every one. No behaviour changes.
- **Added: the exercised-guarantees census binds its first 28 product sites (specs/0042,
  tranche 2)** — gate (the procedural exclusion, the three scoped-assertability restrictions, the
  partition), schema (`Edge`/`Episode` `quarantined`, `use_only`, `valid_now`, `assertable`,
  `Episode.active`), the compiler's grounded-input filter, the grounding downgrade, authority's
  `permitted`/`self_assertion`, and the as-of adapter, classifier, recall and resolver refusals.
  Each decision is returned through its declared site; a predicate site declares its declining
  value so `fired` counts only declines. **Cost at the shipped default (census off), measured on
  the rebuilt ten-conversation store, 180 timed recalls per tree, the two trees run adjacently and
  alternated:** with the plain idiom at every site, the pre-tranche tree against this one read
  145.3 → 154.2 ms and 143.7 → 146.0 ms — two alternations, +1.6 % and +6.1 %: the cost is real
  (both positive) and its magnitude is not established at two alternations; an earlier single
  adjacent pair had read +4.5 %. A recall executes 12,527 census decisions and 12,385 of them are
  the four `Edge` predicates, so those four skip the census machinery when it is off — the
  structural reason: a disabled feature should not execute its machinery on the hottest path — the
  decision computed once and the count taken after it (a predicate that raises is therefore
  uncounted at those four, and both paths are asserted to raise and return identically). With the
  bypass, alternated twice: 149.9 / 151.1 ms against 150.5 / 147.6 ms — inside run-to-run noise.
  No behaviour changes; every site's tests still pass unchanged except one 0037 text pin re-pinned
  to the predicate's conjuncts.
- **Fixed: the reference Anthropic provider refuses an empty completion instead of returning
  `""`.** With the default `max_tokens` (4096) a hard prompt can spend the whole budget inside a
  `thinking` block; the API call succeeds with `stop_reason == "max_tokens"` and no text block, and
  `AnthropicComplete` returned an empty string with no signal (found by research, reproduced against
  the SDK: block types `['thinking']`, 4096 output tokens, returns `''`). Every role reads emptiness
  as a finding — an empty distill is "no triples", an empty compile is an empty wiki, and an empty
  gate answer is what an abstention looks like, on the one surface where a negative result is a
  product claim. Now the provider raises `veracium.llm.anthropic.EmptyCompletion` (a `RuntimeError`
  carrying `stop_reason`, `output_tokens`, `block_types`, `max_tokens`, `model`) whenever no text
  block came back, whatever the stop reason; a cut-off answer that has text is still returned. The
  assembly is one pure function (`text_of`) the provider renders through, tested without the SDK.
  **Who should take this:** anyone using `AnthropicComplete` on prompts long enough to think about —
  raise `max_tokens` where the error names it. **Consumers, swept:** `Memory.answer` records the
  error and re-raises; lifecycle pools classify it `llm-error`; the selfcheck reports it per check;
  ingest and compile propagate it like any provider failure (the extraction retry path records it
  as a retry with its cause, never a second call). No consumer turns it back into silence.
- **Fixed: the recall budget report now states the contested block's losses, and appears
  whenever the block truncated.** The `[budget: …]` line was built from the detail fitter's own
  counts and emitted only when the fitter itself dropped something, while the `CONTESTED
  FUNCTIONAL FACTS` block is charged upstream and its losses reached only the `truncated` flag.
  **Measured, on the rebuilt ten-conversation store at share `0.5` (60 questions):** before the
  fix 54 of 60 truncated contexts carried no budget line at all and the 6 that did read
  `0 SAFETY` while 71 contested groups were withheld on every question — a wrong number in the
  report 0012 I10b writes so that overflow is never silent; after the fix 60 of 60 contexts
  carry the line, each stating `71 contested groups / 54 contested values`. The line gains those
  two figures as their own class (`SAFETY` keeps its meaning) and is emitted on the block's own
  flag, so the flag and the visible report cannot disagree. **Who should take this:** anyone
  whose model reasons over contested facts — the model now sees how much of the contested
  surface it was not shown. **What moved with it:** the recall report reserve is 40 tokens (was
  32) to carry the longer line, so the recall floor is 280 tokens (was 272); a host `token_budget`
  or `query_context_budget_tokens` between 272 and 279 is now rejected at the floor with the derivation
  printed. Beside it, the fitter's four within-class admission orders (warnings most-overdue
  first, related and unrelated; commitments nearest-first; episodes newest-first) were found
  reversible with no 0012 test failing; they are pinned now, one mutant per sort. Both report
  lines now come from one named builder each, and a test builds them with every count at its
  bounded maximum and asserts each fits its reserve, so the next class added without the
  reserve raised fails loudly. 0012 carries the amendment.
- **Changed: the contested-fact renderer is capped at a share of the recall budget
  (`MemoryConfig.contested_render_share`, default `0.5`).** The `CONTESTED FUNCTIONAL
  FACTS` block had first claim on the whole token budget, so on a store with many
  contended functional facts it starved `RELEVANT DETAIL` of the lines recall had ranked
  first: measured on a ten-conversation store, 99.4% of the rendered context was the
  contested block and the answer-carrying record reached the model in 8 of 19 answerable
  questions while ranking 4th of 834. The block now takes at most the configured share; its
  first line stays unconditional (the higher-authority prior is never dropped, I6a); the
  remainder goes to detail; `1.0` reproduces the previous behaviour. **Who should take
  this:** anyone whose recall context is dominated by contested blocks. **What it cannot
  fix:** a carrier inside a contested group is removed from detail by construction — that is
  the functional-relation vocabulary question, which goes to its own spec round. The
  acceptance measurement (answers reaching the rendered context at share 1.0 vs 0.5 on one
  rebuilt store, in one run) is stated in the ledger with its own figures; the store the 8/19
  was measured on no longer exists and is not reproducible. **Measured on the rebuilt store**
  (ten LoCoMo conversations through the shipped extractor; 60 questions; one run per share;
  the store carries 103 live contested groups and recall delivers all of them on every
  question): answers reaching the rendered context 7 → 11 → 12 of 19 at shares 1.0 / 0.5 /
  0.25, every gain a previously starved detail line. **The cost, stated:** contested group
  lines rendered per question 64 → 32 → 16 of the 103 delivered (highest-priority first; the
  rest dropped), the block's share of rendered characters 99% → 52% → 36%; every context
  was truncated at every share, so the cap trades the tail of an already-cut contested list
  for detail. **What the cut takes, stated:** the block then rendered its groups in `(subject,
  relation)` order (preservation-tier order since the later entry "Changed: the contested block and
  `Recall.contested` list their groups by preservation tier") and the budget cut took that order's tail — at every share, `1.0`
  included, so this release changes how far down that order the block reaches, not what
  decides it (on the rebuilt store the tail was every subject from `person:Gina` on, on every
  question). The block is query-independent by design (0003 §4c-ii: it replaces the broad
  channel the wiki used to provide), so relevance-ordering it is NOT the fix; what order a
  static-plus-truncated block should take is open under 0003. **A drop the report does not
  state, measured:** the `[budget: …]` line counts detail, SAFETY claim lines, clamps, wiki and
  episodes, and the contested groups the block drops are in none of its figures; on the same
  store at share `0.5`, 54 of 60 truncated contexts carried no budget line at all and the 6
  that did reported `0 SAFETY`. That is a pre-existing gap against 0012 I10b (39 groups were
  dropped silently at `1.0`), widened by this default; the count goes into the report as its
  own change. Until both land the `0.5` default is a bound the owner set, not a tuned figure.
- **Added: the exercised-guarantees census module (`veracium.census`, specs/0042 — accepted at the
  design level, external round 5; implementation begins here).** An enforcement point declares a
  site at module level and expresses its decision through it (`with SITE.consult(): … raise
  SITE.fire(...)`), so the count and the decision are one call. Counters are process-local and
  atomic per id; `fire()` returns the decision unchanged (observation only, INV-7); the report
  carries ids and integers only (INV-8) and assigns one of six statuses per declared id from the
  spec's state table, carried verbatim and asserted equal to the spec's own parsed table.
  **Opt-in, default off** (`MemoryConfig(census_enabled=True)`): off, every site is a no-op and the
  report reads `DISABLED` per id. No enforcement point is bound in this change — the sites land
  module by module under the same trailer, with the review of every discovered candidate, the
  declaration and the four-set reconciliation closing the tranche.
- **Fixed: the release-migration orchestrator's `unsupported-base` diagnostic is
  derived from the store, not recited.** `veracium migrate` on a store more than one
  schema version behind refused correctly but said "store resolves to base v6" for
  every base 7–12 and sent the operator to releases for a v8 head (the 0019 rider's
  literal sentences, unchanged while `SCHEMA_VERSION` moved 8 → 14; found by the
  workflow platform's 0.13.0 → 0.26.1 upgrade, store 9 → 14). The diagnostic now
  names the resolved base, the mint base, the number of one-version rungs a CLI
  ladder would need and — from the shipped release record — which rungs the record
  names no release for (v2, v5, v6, v7, v10, v11 when this landed, and v15 at this release: stamp-only bumps and releases
  probed without a schema version, so the CLI ladder cannot be planned from the record
  alone), and the
  offline library route that applies every step in one call
  (`veracium.store.migration.migrate_store`). Outcome, facts and exit code are
  unchanged; only the sentence. Tested exhaustively over every base 1..HEAD-2, with
  the superseded literal text kept in the suite as the mutant the property must fail
  on. Accepted spec 0018 amended in place (the diagnostic is derived; the rider's
  ladder sentences are historical).
- **Documentation: one speaker per event.** `remember()`'s docstring, the MCP `remember` tool's description and
  `docs/api.md` now say to pass a conversation turn by turn: the user's turns under `author=USER`, the assistant's
  under `author=ASSISTANT`, or only the user's turns. Ingest does not separate speakers inside one event, so a whole
  transcript passed under `author=USER` can store the assistant's first-person statements as the user's facts and
  assert them. Measured 2026-10-19 on 12 hand-written two-speaker transcripts, one run each (a demonstration, not a
  rate): passed whole, an assistant-only value was asserted as the user's in 4 of 12 (6 of 18 planted values; two of
  the six recorded as `attested`), 3 of the 4 with no speaker labels; passed turn by turn, none of the 18. No
  behaviour changes.
- **Changed: in a pasted conversation, the assistant's own words are no longer the user's facts** (specs/0051,
  accepted on the owner's word 2026-10-20; INV-S1–S8). When a user event's text labels turns by speaker ("User:",
  "Human:", "AI:", "Assistant (GPT-4o):", "ChatGPT said:", `### Assistant`, …), ingest now:
  - attests a fact only if the predicate finds it in the user's own turns too: the predicate is **ATTEST-6**
    (`attv` `ATTEST-6@ccabb664`), ATTEST-3 over the whole text AND over the user's turns. ATTEST-3 ships unchanged
    inside it; the new grammar is a separate frozen file (`veracium.attest_turns`).
  - **ATTEST-6, not ATTEST-5** (R-II round 2's RII-02): a counted letter pair (`H:` or `Q:` with `A:`) now makes a
    weak name (`Bot:`, `System:`, `Model:`, `Agent:`, a one-word `…bot`) a speaker, as `User:` already did. Under
    ATTEST-5 (`ATTEST-5@0bb7779f`), in "Q: … / Bot: … / A: …" the Bot's line was read as the user's, so its fact was
    attested and mentionable. A fact a development build stored under ATTEST-5 keeps that version and is not judged
    again (0045 INV-G7), so such a fact stays attested and mentionable. ATTEST-6 answers every item of both holdouts
    below as ATTEST-5 does (0 of 260 change); its own blind holdout, H5, was scored once before 0051 v0.4's acceptance (2026-10-22).
  - stores `use_only` (not asserted) a fact whose value appears only in a turn labelled for an assistant, and counts
    such facts in `remember()`'s new `speaker_restricted` (present on every path; stripped from the MCP tool result
    like the other operator counters). A non-zero count means the host passed a mixed transcript as one user event.
  - tells the extractor that a statement in an assistant's labelled turn is never a fact about the user.
  A heading or key line inside an assistant's reply ("Pros:", "Note:", "Ingredients:") stays in the reply; an unlisted
  name ends the assistant's turn only when it behaves as a speaker. Measured on two blind holdouts of pasted
  transcripts written for this change, one run each, so a measurement, not a rate: on the holdout ATTEST-5 had not
  seen, false attestations fell from 7 of 72 (ATTEST-3) to 3 of 72; true facts attested fell from 12 to 9 of 58
  (those three rested on the assistant repeating the user's words, and remain asserted); no user fact was stored
  `use_only` on either holdout once the backstop's matcher was fixed on the two user facts H4's first run had lost, so
  for the backstop H4 is a regression set, not a blind measurement.
  - **Not covered:** unlabelled transcripts (the commonest leak in dev's 12-transcript measurement: 3 of 4) — pass one
    speaker per event; an episode's wording, which can still say "User …" for an assistant's line; sample dialogue
    inside an assistant's reply; role-play personas, API role brackets, terminal agents, Gemini's bare-name lines;
    and another person's words in a group chat, which stay the user's text. A single exchange where the user is named
    once, after the assistant, restricts the user's line (the safe direction).
  - **Who should act:** hosts that store whole transcripts: split them by speaker (the assistant's turns under
    `author=ASSISTANT`), and read `speaker_restricted`. The extraction prompt changed, so a cached extraction keyed on
    it re-extracts. (tests/test_0051_speaker_turns.py.)
- **Added: restoration outcomes travel in exports and imports** (specs/0044 §4l, with the owner's D3 ruling of
  2026-10-19 recorded as an annotation on the spec; INV-A16, A17, A21's import clause, A23). Export format 14 carries a
  store's restoration outcomes for the edges in the file and, when the store has a plan, its plan state; a store with
  neither then exported exactly as before (at this release a file is format 14 whenever it carries grounding, a confirmation or reply, a restoration outcome or plan state, and
  every declarative fact `remember` writes carries grounding: the next entry). Import validates the outcomes whole before any write (each outcome's edge in the
  file, one outcome per edge, times timezone-aware), replays an outcome already held only if it is identical (a
  changed one refuses the whole import, even beside unrelated new records), records a default import's outcomes as
  `imported` testimony (no undo) and a `--restore` of the store's own export as `restored`. A retired value from a
  store that had not decided its restoration is refused into a store with no plan (run `run_data_migration(...,
  plan_only=True)` first), restored in the import under an existing plan, and reported `unknown-linkage` when the
  source had decided; a file with nothing to convert imports as before. A trusted restore that carries such a value into
  a store with no plan is refused whether or not the source decided (the owner's ruling, 2026-10-20), so restoring a
  backup into a fresh store never loses the source's decision; run `plan_only=True` first. The result gains `outcomes`,
  `outcomes_existing`, `arity_conversion`, `arity_restored`, `arity_withheld` and `arity_unknown_linkage`.
  - **Schema:** the unreleased v16 gains `migration_outcome.op_id` (the operation that wrote a row; NULL for imported
    testimony) and `migration_op` mode `import-convert`, amended in place; a store a development checkout wrote at an
    earlier v16 shape is refused as unaccepted.
  - **Who should act:** an importer of files from a store that was upgraded but never ran `run_data_migration`. A custom
    `Store` backend: `arity_plan_state`, `migration_outcomes` and `migration_outcomes_by_uid` refuse by default, so an
    import that needs them refuses; and since acts travel too, every export refuses on such a backend (the next entry). (tests/test_0044_t11a_portability.py.)
- **Added: confirmations, replies and grounding travel in exports and imports** (specs/0008 §6d–§6f, 0047 §4f, 0041
  §11.6.6, 0045 §4e/§4f, with the owner's two rulings of 2026-10-20 recorded as an annotation on 0008; INV-R11, R16,
  R21, R23, Q4′, Q5, Q9, Q10, I1–I7, RR3, RR6, RR8, RR9, G9, G13). Export format 14 now carries every confirmation and
  reply with its origin, its portable identity (derived for a local act) and its position in its store's order, and
  each fact's `att`, `src` and `attv`; the request registry never travels. Every fact `remember` writes carries `att`,
  so an export from such a store is now format 14, which an older build refuses. Import decides each act over the whole
  file and what this store holds: an identical copy is a no-op, a different one refuses the whole file; a default import
  records acts as `imported` testimony (never counted toward `confirmed`) and refuses a new act on a fact you already
  held, or one claiming this store as its origin; `--restore` of your own export keeps them, `local` becoming
  `restored`. A confirmation made under an open challenge, or whose order against an open challenge cannot be
  established, refuses the whole file; a challenge resolved in the merged history needs no order. In a trusted
  restore, a confirmation recorded before this release counts as earlier than every later act of its store (the
  owner's ruling), so such a backup restores; its default import is refused whole. An act on a redacted fact needs a
  notice covering every content field it carries, and is written redacted. Times are stored as UTC; a time without a
  timezone refuses; a reply dated after the import is stored at the import's time. Copying a user (`user_id=`) gives
  each copy its own order (the owner's ruling), so it can be repeated. A default import still stamps every fact
  `not_attested` / `default-import`, but now refuses a malformed `attv` it used to overwrite; a restore keeps the
  recorded grounding (any predicate version), and refuses a different grounding over a fact you hold unless this store
  stamped it `default-import`. `why` shows an act's origin and its original request id. The result gains
  `confirmations`, `replies`, `acts_existing`, `acts_refused_with_edge` and `axis_kept_default_import`; the export's
  result gains `confirmations`, `replies` and `acts_orphaned` (acts whose fact the store no longer holds: a damaged
  store; they are exported, and an import of the file is refused).
  - **Who should act:** anyone who imports into an older build: a new export is format 14. Anyone who relied on a
    restore writing grounding as unknown: it now keeps the file's. A custom `Store` backend: `act_rows` and `act_state`
    refuse by default, so EVERY export refuses on it (export reads the acts whether or not there are any), and so does
    an import that carries acts. (tests/test_0047_t11b_portability.py.)

## 0.26.1 — 2026-09-18

**Documentation, evidence and process only — no behaviour change.** Nothing under
`src/veracium` changed between the `v0.26.0` tag and this one except
`store/evidence/legacy_stores.json`, the record that names the commit v0.26.0 was cut
from. The wheel's code is the wheel you have. **Who should take this release: nobody
has to.** A 0.26.0 deployment runs the same product and needs no migration (schema
stays 14). Take it if you read release notes from the installed package or from PyPI:
**0.26.0's notes shipped with three wrong sentences, one in the direction that would
let an operator skip a trust-surface release** — it said the two import-boundary fixes
were *"not reachable by a deployment that only ingests its own writes"*, and restoring
your own export crosses that same boundary (`veracium import --restore` is a mode of
`import_memory`). The corrected guidance stands above the 0.26.0 erratum below, and this
cut publishes it in the sdist's frozen copy of this file and in the GitHub Release.

- **0.26.0 erratum (2026-09-17/18).** The three sentences and their corrections are kept
  verbatim under the 0.26.0 heading: the reachability sentence above; *"32 findings"* →
  34 (the ledger it cites); *"three comments renumbered"* → seven lines across three
  files. The receipt figure it quoted as ≈2.3 KB was an estimate; it has since been
  measured (next item).
- **specs/0027 v15.1 — the policy receipt's cost measured, not estimated.** At the
  default budget (`max_subgraph_edges = 40`) a receipt is 1,280 B of JSON, a 1,384 B row,
  and 2,171 B per firing on disk (106 SQLite pages amortised over 200 firings). It scales
  with the BUDGET, not the store: payload ≈ 580 B + 17.5 B per unit of budget while the
  budget truncates (`budget_state.truncated` true); the `tags_matched` bound adds exactly
  one 4,096 B page flat. *"Linear in the budget"* is withdrawn as a general law — it
  describes the default-shaped receipt only. Measured on this repository's fixtures;
  the measurement scripts are in the sdist.
- **specs/0022 — the two evidence records regenerated and bound to their generators.**
  `vector_harness_result.txt` (78/78 against `reference_revocation.py`) and
  `store_concurrency_result.txt` (18/18 against the §4e-i construction), previously
  stale since the finding that named them was closed a month ago; a test now fails if
  either drifts from its generator.
- **The evidence fan-out stays at four workers.** Six was measured against a prediction
  filed first and the prediction was falsified: the evidence phase fell from 149.2 s to
  132.3 s (predicted 85–100 s), the suite total was unchanged within noise, and every
  command got slower — serial-equivalent CPU 580 s → 764 s, the median command 1.33×
  slower. The commands contend with each other; the box was not the limiter. The
  comment beside the constant now says so instead of the reason that was wrong.
- **`specs/check_spec_reference.py` refuses an empty commit range** the way it already
  refused a missing base: a bare invocation after a push was reporting green having
  examined nothing.
- **Two draft specs, not implemented: specs/0042 (exercised guarantees — the firing
  census, v4) and specs/0043 (the refusal harness, v1).** 0042's round-1 external verdict
  returned it for amendment and it was split on the owner's ruling; both are in external
  review and authorise no implementation. Their evidence directories ship runnable
  reproductions of the reviewer's findings: an AST inventory of decision sites over all
  of `src/veracium` (55 modules, 636 candidate sites by syntactic kind — an inventory,
  not a census); a neutral examiner projection whose forbidden-label set is derived from
  the render code (the product's `introspect(mode="categories")` prints the trust
  labels; the projection carries none); and five disclaimer-then-assertion answers that
  the shipped abstention heuristic counts as abstention — **which is a measurement
  defect in the product's own `abstained` telemetry (`Memory.answer`, the selfcheck),
  filed, not yet fixed, and not a behaviour change here.**

## 0.26.0 — 2026-09-17

**BREAKING for existing stores — schema 13 → 14 (specs/0027 v14, the durable policy
receipt).** One additive table (`policy_receipt`) and its time index; no data step — a
receipt is written only by a recall on an open v14 store, so there is nothing to carry.
A store created by ≤ 0.25.0 must be migrated offline before this build opens it —
`veracium migrate --db X --i-have-quiesced --backup REF` (specs/0013's operation; a
below-head store refuses to open otherwise). **Who must act:** every operator with an
on-disk store; and every host that IMPLEMENTS `veracium.store.base.Store` and uses a
policy lane — the store must add `write_policy_receipt`, `policy_receipts` and
`policy_receipt`, because the base class refuses rather than drops and the first
recall on which a lane fires raises `NotImplementedError` against a store without
them. Library and MCP callers that pass no `policy` change nothing.

> **Erratum, 2026-09-17, after publication.** Three sentences in this section shipped wrong in
> the sdist's frozen copy of this file and are corrected above; the shipped wording is kept
> here so the two copies can be reconciled. (1) The upgrade guidance read *"Neither is
> reachable by a deployment that only ingests its own writes"* — false, and in the direction
> that would let an operator skip a trust-surface release: restoring your own export crosses
> the same import boundary. (2) The 0041 entry said *"32 findings"*; the ledger it cites
> sums to 34. (3) It said *"three comments renumbered"*; the commit changed seven lines
> across three files, six comments and one docstring line — three was the file count. Also
> labelled: the ≈2.3 KB receipt figure is an estimate, not a measurement. Found by the second
> seat's post-land re-derivation, the first run of that standing step; every correction
> re-derived from the artifact before it was written. **Addendum, 2026-09-18:** the shipped
> notes say *"≈2.3 KB per row, linear in the budget"*; the figure was then measured (specs/0027
> v15.1) — ≈2.2 KB per firing at the default budget, scaling with the budget and not the store,
> with the `tags_matched` bound adding one 4,096 B page flat, so "linear in the budget" holds
> for the default-shaped receipt only. The section's retention entry (below, under the durable
> receipt) now carries the measured statement.

**Who should take this release, beyond the store migration above.** Any deployment that
IMPORTS procedural records from a source it does not itself control should take it: two
import-boundary defects are fixed here, and both let a claim in an incoming copy decide
something the stored record should have decided. A copy claiming a different predecessor
had its claim replace the stored producer in the inheritance lookup; and conflicting
record ids were resolved after inheritance was derived rather than before. Both live in
`import_memory`, and RESTORE is a mode of that same function (`veracium import --restore`,
the path the product's own backup guidance directs operators to), so **any deployment that
imports — including one restoring its own export — reaches them; only a deployment that
never imports at all is unaffected.** Stated per the standing rule that a release carrying a
trust-surface fix says who should act, not only what changed.

- **Import boundary: a persisted producer is the constraint** (specs/0037 v24.5; the amendments
  review package, round 9, returned 2026-09-14 with the design acceptances in force). A copy of a
  stored procedural record that claimed a different predecessor was refused, but the claim had
  replaced the stored producer in the inheritance lookup, so a successor with the claimed
  producer restored under a predecessor that carries another. Now a stored producer is never
  replaced by claimed ancestry, admitted or refused; a stored record without a producer takes
  the claimed chain's (a claim adds a constraint, never removes one).
- **Fixed: an omitted event date defaults to the UTC calendar date** (the round-9 reviewer's
  F2, a pre-existing defect). `remember`, `dispute`, `confirm`, `record_outcome` and `correct` — the
  five paths that default a missing date (the round-10 reviewer corrected an earlier wording here
  that named `record_procedure`, whose default was already UTC, and omitted three of the five) — used the host's LOCAL calendar date, while ingestion reads a bare date
  as UTC midnight; on a runtime whose local date runs ahead of UTC (the reviewer's, at 22:01
  UTC), a new record was stored with tomorrow's `valid_from` and withheld as `not_yet_valid`
  until UTC midnight. One clock now: the default is the UTC date the reading uses. **Who
  should act:** hosts on runtimes east of UTC that saw new records unavailable late in the
  local day; nothing changes for a host that passes dates explicitly.
- **Import boundary: conflicting record ids are resolved before inheritance is derived**
  (specs/0037 v24.4; the amendments review package, round 8, returned 2026-09-14 with the
  design accepted and frozen). A refused incomplete copy of a stored procedural predecessor
  could hide the stored producer and let a successor with another producer restore, and a
  file naming one id twice gave a file-order-dependent result. Now every copy of an id the
  file names more than once is refused (`duplicate_id`), the lineage lookup reads the stored
  record first and every incoming copy together (a rejected copy never erases a persisted
  constraint), and copies that disagree about a constraint leave it unresolved, which no
  successor satisfies. Both file orders give one disposition. A file that repeats an id was
  previously imported last-copy-wins, silently; it is now refused per copy and counted.
  Also closed before the seal (research's red team of the fix): a stored predecessor that is
  procedural only by the receiving registry's kind now constrains its successors on the
  default path exactly as an incoming one does, and a stored record with no predecessor no
  longer shadows an incoming copy's claim to one.
- **Added: the policy receipt is durable.** When a policy lane fires, `Memory.recall`
  writes the receipt to the store as one row keyed by its minted `recall_id` — the
  receipt's JSON verbatim beside the identity columns a reader lists by — BEFORE it
  returns, and `Memory.policy_receipts(user_id, limit=None)` (newest first) and
  `Memory.policy_receipt(user_id, recall_id)` read it back field-equal to what `recall`
  returned (0027 §4g, V-RECEIPT-DURABLE). A receipt write that fails raises out of
  `recall` (V-RECEIPT-DURABLE-OR-LOUD): the answer is not returned as if its trace
  existed, which is the defect the receipt was built to close (correction C1). A
  receipt is written once — a second row for a `recall_id` is refused by the key.
  Receipts are ids only, as before; they are not part of `export_memory` (deployment
  audit, not memory) and `forget_user` erases them with the user's rows in the same
  transaction (V-RECEIPT-ERASE). Retention is not in this release: the table grows by
  one row per firing recall — MEASURED after this release shipped (2026-09-18, specs/0027
  v15.1): ≈2.2 KB per firing at the default budget (`max_subgraph_edges = 40`; 2,171 B on
  disk, row 1,384 B), scaling with the BUDGET — receipt payload ≈ 580 B + 17.5 B per unit while the budget
  truncates (`budget_state.truncated` is true; once the budget exceeds the candidates the receipt
  is sized by the candidates), independently derived blind by the second seat; the disk figure is page-quantised, 106 pages
  amortised over 200 firings — and not with the store; a host using the full `tags_matched` bound adds exactly one 4,096 B page
  per firing, flat, which dominates — budget-linearity describes the default-shaped receipt
  only. T10's ≈2.3 KB estimate was 5.9% high on the default cell. Erasure is per user.
- **Docs: the migration section re-derived.** `docs/api.md`'s "Migrating a store" had said "this
  release migrates v7 stores only" with a two-release ladder for older bases — true of an earlier
  release and stale since schema 8. Measured 2026-09-15: every stamped base from v1 through v13,
  and an unstamped legacy v1, migrates to the current schema in one operation; the section now
  says so. Two of the four evidence scripts that carried an absolute local path (0019
  phase1f/phase1g) now resolve the repository root from their own location; the other two
  (0024 baseline run_baseline/run_postfix) are digest-bound inside a sealed evidence bundle
  (`DIGESTS.sha256`, closure row EVIDENCE-R15-1) and stay byte-identical — their repair is
  that line's amendment, not a cleanup. None of the four is run by a shipped check.

  > **Erratum, 2026-09-18, after publication.** The sentence above and the docs
  > paragraph it describes attributed to `veracium migrate` what only the LIBRARY
  > path does. Re-executed on a store stamped at each base 1–13 (the probe ran both
  > paths on copies of the same store): `veracium migrate` — the specs/0018
  > orchestrator, `run_release_migration` — migrates base **13 only** (`HEAD-1`, the
  > accepted 0018 contract) and returns `unsupported-base` for bases 1–12;
  > `veracium.store.migration.migrate_store` migrates every base 1–13 and an
  > unstamped v1 to 14 in one call. The 2026-09-15 measurement ran `migrate_store`
  > (its commit says so) and the sentence went under the CLI's heading. Found
  > the same day by the workflow platform's 0.13.0 → 0.26.1 upgrade (store
  > 9 → 14): the CLI refused, correctly; the library chained. `docs/api.md`'s
  > "Migrating a store" now states both paths and the far-behind consumer's route.
  > A second defect, not fixed here: the orchestrator's `unsupported-base`
  > diagnostic reports bases 7–12 as "resolves to base v6" and gives ladder advice
  > written when the head was v8 (the outcome is right, the sentence is not).
- **Added: the displacement budget** (specs/0027 v15 §4h; research's candidate, the owner's word).
  `PolicyLane.max_displaced` declares the most records a policy lane may displace from the returned
  selection (an int ≥ 0; `None` for no cap; `0` means reorder but never change membership). It is
  enforced inside the fused construction, where both orders exist, so every caller is bounded; on a
  breach the recall returns the already-computed no-policy selection and the receipt records
  `budget_breached=True` with `displaced` still naming what the lane would have displaced. Every
  receipt now carries `max_displaced_declared` (`None` recorded when no cap was declared). The
  bound is enforced; its value is the host's — a generous cap changes nothing but the receipt.
- **Changed (before release, v14.1): the policy's identity strings are bounded.** `PolicyLane.policy_id`,
  `policy_version` and every `tags_matched` entry must be identifiers (letters, digits and `._:-`,
  1–64 characters, no whitespace; at most 64 tags) and are refused at construction otherwise —
  the receipt persists them verbatim, and v14 had accepted a sentence or a 400-character tag into
  the `policy_receipt` row while its schema comment claimed the row carried no content. Bounded,
  not content-free: an identifier can still name a person, which specs/0041 records as the same
  class as `evidence_ref` and `source_id` — and the identifier alphabet is the alphabet of
  structured personal data (`ssn:123-45-6789`, `dob:1974-03-02`, `dx:C50.9` all pass). **Who must
  act:** a host whose policy ids, versions or tags carry spaces or punctuation beyond `._:-`, or
  exceed 64 characters, must rename them; and every host must apply the rule no validator can:
  a policy tag names a policy, not a subject.
- **Regenerated: the schema evidence** (`src/veracium/store/evidence/*.json`,
  `specs/generated/schema_policy.json`) at the new head — it had been stale since
  schema 13 (recorded head 12; the 0.20.0–0.25.0 tags absent), which no shipped
  check enforced; the regeneration records all 46 released tags and the qualified
  runtime.

- **Procedural capture: the enclosure structure is typed, quote-aware and established or the
  passage is declined; import inheritance reads every signal and validates the inherited
  producer** (specs/0037 v24.3, specs/0038 v6.8; the amendments review package, round 7,
  returned 2026-09-14). A quoted closing character — `(press "]" when ready?)` — had ended a
  parenthetical early and let the sentence after it through with its framing stripped, and
  mismatched enclosure types were accepted; now parentheses, brackets and braces must nest and
  match by type, characters inside a quoted literal are inert, and a passage whose structure
  cannot be established (a mismatch, a stray closer, an unclosed opener, an unbalanced double
  quote) is declined. On import, a predecessor that was procedural only by the receiving
  registry's kind, or only by its producer stamp, no longer lets its marker-free descendants
  through, and a rejected intermediate's producer no longer stands in for the lineage's
  validated one — the constraint carries through it to every successor, on both paths and in
  either file order. The cost figures' histogram ships as an emitted file beside the counting
  script, and a test recomputes both figures from it without the dataset.
- **Stated limit, published: Veracium does not witness its own history** (specs/0036; the
  owner's ruling of 2026-09-12 took journal witnessing off the critical path on condition that
  the limit be published, and the owner's word of 2026-09-14 puts it in the docs). The
  `edge_event` journal lives in the same SQLite file as the rows it describes, with no hash
  chain, no `prev_digest` and no signature, and `forget_user` erases it with the user's rows —
  a history, not a tamper-evident record. Veracium detects inconsistency, faults and changes
  made outside its own interfaces, but not changes made by the party who operates the store.
  The sentence has stood under `veracium why` in the API reference and in the release notes
  that introduced it (2026-09-12); it is now also in the concepts page's "What Veracium does
  not do" and in "Providing a store" beside the store-boundary statement, where a host reads
  limits, and a test reads all three. No behaviour change.
- **Procedural capture: a parenthetical's punctuation ends nothing, a `?` establishes the next
  start only with a separator, and the import boundary's inheritance check sees refused
  predecessors; the capture-cost figures relabelled** (specs/0037 v24.2, specs/0038 v6.7; the
  amendments review package, round 6, returned 2026-09-14). "For illustration only (ready?) I
  review invoices daily." stored the last sentence with its framing stripped — a terminator
  inside an enclosing parenthetical or bracket is now inside its sentence; "Any tips?I review
  invoices daily." admitted while the `!` form refused — a run now establishes the next start
  only by what follows it, whatever marks it carries. On the default import path a procedural
  predecessor refused as procedural no longer erases its marker-stripped successor's
  requirement: the inheritance lookup is built from the raw records before any refusal,
  procedural-ness is read by lineage, and a chain that drops the markers one hop later is
  refused one hop later too, in either file order. The 0.25.0 notes said the fail-closed
  contract costs "about half of sentence positions"; that was the fraction of chunks holding
  more than one sentence (53.6%, 1,809 of 3,372) — those chunks contain 76.3% of sentence
  positions (5,045 of 6,608), and neither is a capture-loss figure; the measured capture
  result is the held-out draw's 0 of 6 positive rows. The counting script ships in the
  evidence tree. Two fixture and wording cleanups the reviewer named.

- **Design accepted, NOT implemented: targeted redaction** (specs/0041, external round 8,
  2026-09-17; eight rounds, 34 findings, the ledger in the spec's `## Review closure`).
  Acceptance freezes INV-1–INV-12, the 64-carrier treatment map and §4h's transition rules,
  and authorises implementation — **it ships no behaviour.** Nothing in this release removes
  stored content, and no redaction API exists; the only source change the line made is seven
  lines renumbered `0040` → `0041` across three files — six comments and one docstring line. Stated here because an accepted design is a commitment
  a consumer can read, and because "redaction accepted" is easy to misread as "redaction
  available". Carried into implementation by the reviewer: reconstructed receipts where no
  original exists, positive controls for the eight strict expected-failure tests that still
  lack one, and the `"redacted"` disposition.

## 0.25.0 — 2026-09-14

**Upgrade recommendation — BREAKING on three narrow surfaces; every other host upgrades
without acting. Hosts on 0.24.0 that capture procedures should take this release.** Who
must act, per surface: (1) a host that MUTATED a record's provenance in place
(`edge.provenance.confidence = …`, `setattr(edge.provenance, …)`) builds a copy instead
(`edge.provenance = edge.provenance.model_copy(update={...})`) — `Provenance` is a frozen
model now, and assignment raises a `ValidationError`; (2) an MCP deployment whose model
passed `source_id` on the served `record_procedure` tool sets `VERACIUM_MCP_SOURCE_ID`
instead (none known; the tool shipped 2026-09-08), and a host calling
`Memory.record_procedure` with a third-party author and no `source_id` now gets
`SourceIdRequired` with `require_source_id` on; (3) a host that pinned the export format
at 11 reads 12 — stamped only when a producer-bearing procedural record exists, refused by
older readers rather than shed. Why 0.24.0 hosts capturing procedures should upgrade: on
0.24.0 a captured procedure could be corrected and its successor rendered the verbatim
quote into recall context after one host action (closed at 0037 v19 — `correct()` refuses a
procedural record, the store refuses a successor that drops the markers, and a captured
procedure keeps no separate copy of the span); the erratum under 0.24.0 below records it.
What else changed, all additive for a host writing through `Memory`: the extractor's
capture gate is stricter and stated — one whole sentence of the event whose boundaries are
ESTABLISHED (the start or end of the user's turn, or a `?`/`!` before a sentence start; a
mid-text period establishes nothing, so a routine sentence beside a period-terminated
neighbour is declined — about half of sentence positions in real turns, the stated cost of
the assertion-preservation contract the external review holds this line to), positive
present form, no transformation: EXPECT VERY FEW CAPTURES, and `record_procedure` remains
the explicit path; `describe_procedures` attributes with
"recorded from something you said"; `recall(policy=)` returns a receipt; every new
procedural record says which path wrote it and `veracium doctor` reports the split. No
schema change (`SCHEMA_VERSION` stays 13); no stored byte changes for existing records;
rollback to 0.24.0 is safe for a store holding no producer-stamped record; a store holding
one still opens on 0.24.0 (its `Provenance` ignores the unknown key, so the stamp is read
past and shed on any rewrite of that record — verified against the v0.24.0 tag), and its
export is stamped format 12, which 0.24.0 refuses to import.

**Erratum (2026-09-14, the round-6 review).** These notes say the fail-closed capture contract
costs "about half of sentence positions in real turns", and the entry below repeats it. The
53.6% was the fraction of `?`/`!`-delimited chunks holding more than one sentence (1,809 of
3,372); those chunks contain 76.3% of sentence positions (5,045 of 6,608). Neither figure
measures routine capture; the measured result is the held-out draw's 0 of 6 positive rows.
The direction of the trade is unchanged — the corrected figure makes the contract more costly,
not less — and the release's behaviour is exactly as described.

- **Procedural capture: a boundary is established or the passage is declined — no abbreviation
  list; restore enforces the inheritance rules; the doctor claims nothing about why a producer
  is unknown** (specs/0037 v24.1, specs/0038 v6.6; the amendments review package, round 5,
  returned 2026-09-14; the owner's word "Fail closed"). v24's list-based rule let a passage start
  after an ambiguous separator ("For illustration only, e.g. I review invoices daily." stored the
  last sentence with its framing stripped) and let an abbreviation outside the list end one early
  ("I review invoices in env. Prod only after approval." stored "I review invoices in env"); the
  reviewer ruled that no list can establish the guarantee. Now a boundary is established only at
  the start or end of the user's turn or at a `?`/`!` followed by a sentence start; a mid-text
  period establishes nothing in either direction, and the abbreviation list is gone. THE COST,
  stated: a routine sentence before or after a period-terminated neighbour is no longer
  captured — about half of sentence positions in real turns (research: 1,809 of 3,372 chunks in
  500 sessions carry two or more sentences); the held-out draw's two admissions fall to 0 of 4;
  `record_procedure` remains the explicit path. Restore (and the default import) now apply the
  store's inheritance rules before committing — a successor that drops the procedural markers or
  names a different producer than its predecessor, in the file or already in the store, is
  refused per record as `inheritance_violation` in either file order. `veracium doctor`'s
  `procedural_unstamped` names every cause of an unknown producer (written before the stamp;
  restored from an older export or a sub-12 envelope; written outside `Memory`) and no longer
  claims a write past `Memory` on a new store. The event-aware labelling rubric v2 ships beside
  v1 in the evidence tree with its digest.
- **Procedural capture: sentence boundaries are read from the complete event as kinds, total
  and fail-closed; the claimed refusal of "I doubt I…" is real** (specs/0037 v24, specs/0038
  v6.5; the amendments review package, round 4, returned 2026-09-14). The v22 rule tested
  characters, not boundaries: a span could stop one character short of its own `?` ("I review
  invoices daily?" stored as a statement), the `.` in `$100.50` counted as sentence-final (the
  stored text lost part of the amount and the condition after it), and two sentences with no
  space between them passed as one carrier. Now a terminator's kind is read from the event —
  a boundary (end of text, or whitespace then an uppercase letter, digit or opening quote), a
  decimal point (inside), a question (`?` in the run — refused, per sentence: a routine before a
  question to the assistant still admits), or an ambiguous join (an ellipsis, an abbreviation
  before the period, a letter right after it, a lowercase continuation — refused, never
  guessed). `doubt`, `deny`, `suspect` and `presume` join the cognitive class; `question` and
  `bet` deliberately do not. Re-measured with thresholds fixed first: every pinned figure
  unchanged. Two stated costs: a lowercase continuation ("daily. archive"; "commit. npm test
  follows") now refuses the first sentence too, and an abbreviation outside the gate's list that
  carries a vowel ("per sched. Every week…") still reads as a boundary — the open residual,
  named in the spec and pinned by a test. The draw-5 labelled pairs run through the full path
  in the packaged test.
- **The store boundary stated; `Provenance` frozen; every new procedural record says which
  path wrote it** (specs/0006 v10, specs/0037 v23; the owner's word, 2026-09-14). `Store` and
  `Store.add_edge` are an interface a host IMPLEMENTS, not a write API a host CALLS: every
  guarantee in this documentation is about records written through `Memory`, and a record a
  host writes by calling `add_edge` directly carries exactly what that host minted — a stated
  limit, not a gate (`docs/api.md`, "Providing a store"). `Provenance` is now a frozen model:
  a stamp cannot be flipped on a built record, only minted at construction; hosts that mutated
  `edge.provenance.<field>` must build a copy (`edge.provenance =
  edge.provenance.model_copy(update={...})`) — the eight places the library itself did so now
  do. New `Provenance.producer` (`"host"` from `record_procedure`, `"extractor"` from the
  quote-gated capture) on every procedural record written from this release; absent on every
  declarative record (bytes unchanged) and on procedural records written earlier or written
  through a path other than `Memory` — or restored from an older export or a sub-12 envelope,
  where the field is stripped — which `veracium doctor` reports as `procedural_unstamped`
  (the producer is unknown; the count does not say why) beside the split it can now make —
  `procedural_declared` and `procedural_captured` were one merged number before, and the
  check's own docstring called them declared. The stamp is immutable on a same-id replace and
  inherited across a supersession. Export format 11 → 12, stamped only when a producer-bearing
  record exists; an older reader refuses such a file rather than shedding the field; a
  producer-free store exports as before. BREAKING for a host that assigned to provenance
  attributes or pinned the export version; nothing changes for a host that writes through
  `Memory` and reads exports with the current release.
- **Procedural capture: the quoted span must be one whole sentence of the event, and the stored
  text is that sentence with no transformation** (specs/0037 v22, specs/0038 v6.4; the amendments
  review package, round 3, returned 2026-09-13). The relative-clause cut added at v21 removed a
  mid-sentence clause and the condition after it ("I review invoices, which arrive daily, only after
  approval" stored as "I review invoices"); it is withdrawn — the user's sentence is stored as
  written. A quote that is a fragment of a sentence ("I always review invoices" lifted from
  "Imagine I always review invoices.") or that spans two sentences (v24 reads the join as a kind: a
  lowercase continuation is ambiguous and refuses the first sentence too)
  is refused: the span's boundaries are validated against the event. A conditional whose lead
  clause carries the routine ("If I review invoices daily, the queue stays short.") is refused.
  Re-measured on all four labelled draws with thresholds fixed first: admissions unchanged. Packages
  now carry a machine-readable test-results file.
- **Recall accepts a host policy and returns its receipt** (specs/0027 v13; the owner's word,
  2026-09-13, "Do the A1 receipt"). `recall(..., policy=PolicyLane(policy_id, policy_version, ranks,
  tags_matched))` feeds the policy lane landed at v11, whose use had been forbidden until a receipt
  existed. When the lane fires, `Recall.policy_receipt` records the counterfactual: the order this
  call would have returned with no policy, the order it returned, the records displaced and
  admitted within the returned length, the per-edge score delta, whether the budget could truncate
  at all and at what coverage share, the protected reserve's ids under both orders, and a minted
  `recall_id` to join to the host's own logs. Written on the
  non-semantic path too; ids only; an inert policy leaves no receipt; not combinable with
  `as_of`. The receipt is not yet stored durably — hosts persist it themselves until the store
  table lands with its migration. No shipped code passes a policy, so nothing changes for a host
  that does not.
- **Procedural capture: the stored summary is now DERIVED from the user's quoted span; requests,
  second-person and multi-sentence spans are refused** (specs/0037 v21, specs/0038 v6.3; the
  amendments review package, round 2, returned 2026-09-13; the owner's word on derivation the same
  day). Until now the extractor supplied a summary and ingest checked it against the quote by word
  order — a curly apostrophe lost a negation ("I don’t review invoices" stored as "Reviews
  invoices") and a coordination lent its object ("I review invoices and archive receipts" stored as
  "Reviews receipts"). The model's summary is no longer used for a procedural triple at all: the
  stored `object` is the quoted span itself, whitespace-normalised ("I've been misting my fern every
  other day"; "I go to the gym on Tuesdays, Thursdays, and Saturdays."; the relative-clause cut this
  entry first carried was withdrawn the same day, see the entry above); `describe_procedures` renders it after "recorded
  from something you said:". A first-person request ("I request that you review
  invoices today"), any span addressed in the second person, and a span crossing a sentence
  boundary are refused. The record guarantee is now exact: `object` is the derived span, `note` is
  empty, no digest is stored, and the render exclusion is the whole protection — the grammar is
  the only filter between a user's sentence and stored text. Measured with thresholds fixed first:
  the grammar's admissions on the three prior draws unchanged; on a fourth held-out draw of 120
  (sessions 301–400), 0 of 115 must-refuse spans admitted and 2 of 3 routines (a stative "I've
  got … down to a science" refused, a stated cost). 16 clean routines in 400 sessions.
- **Procedural capture: the actor-present gate is now POSITIVE-FORM** (specs/0037 v20; the owner's
  word, 2026-09-13, on research's reading of the held-out failure recorded under v19). A capture is
  admitted only when the quoted span opens with an explicit assertion of the user's current,
  repeated performance: present simple ("I use it to…", "I don't eat meat", "I always run…"),
  present perfect continuous ("I've been using…"), or present progressive with a frequency
  marker ("I'm walking the dog every morning"), with an action verb at the head — not a modal or
  auxiliary, not a cognitive or volitional verb (think, mean, hope, plan, consider, want, try, …).
  Every form not enumerated is refused; the v19 markers stay as a second gate. Re-measured with
  the thresholds fixed first: on the labelled 31, 8 of 9 routines admitted and 0 of 20 must-refuse
  spans; on the 51, 0 of 45 (the three "thinking of" intentions v19 admitted now refuse by
  class) and both positives kept; on a third, HELD-OUT draw of 39 (sessions 201–300) with the
  threshold stated before the run, 0 of 34 must-refuse spans admitted and 1 of 2 positives (the
  miss predicted before the run: "I've been trying to…" is refused by class). Stated cost:
  "I do the dishes every night" and "I've always run the linter" are refused (a lexical "do", a
  present perfect without "been") — zero occurrences in 121 labelled spans, so unmeasured here.
  Caveat on every recall figure: 11 of the 13 clean positives across three draws are
  present-perfect-continuous, and that may be the probe's distribution rather than users';
  recall on present-simple habituals is essentially unmeasured. EXPECT FEW CAPTURES, as before
  (~13 clean routines in 300 sessions); `record_procedure` remains the explicit path.
- **Procedural capture: the gates the external return and research's red team demanded; a
  render defeat on 0.24.0 closed** (specs/0037 v19, specs/0038 v6.2; the amendments review
  package, round 1, returned 2026-09-13). On 0.24.0 a captured procedure could be CORRECTED
  (`correct()`), and the successor lost the procedural stamp while keeping the note that held
  the verbatim quote — so the quote rendered into recall context after one host action. Now
  `correct()` on a procedural record refuses with the named reason `correction_of_procedure`
  (retire it and restate the procedure), the store refuses any successor that would drop the
  markers, and a captured procedure keeps no separate copy of the quoted span (its note is
  empty; no digest is stored; the span is verified and discarded — `object` holds the gloss). Capture itself is gated in order: the event's
  author is the user; the quote is a verbatim span; the summary meets the same contract as
  `record_procedure` (normalised, at most 512 characters); the span opens with the user as the
  actor in the present or habitual and carries no report, rejection, aspect, norm, request,
  aspiration, one-time or past marker, with no quotation frame to its left; and the summary
  describes the span (contained, in order, negation and conditions kept). Any failure is
  refused and counted in `procedural_refused`. The residual is MEASURED in the spec with the
  thresholds fixed before the runs, and one threshold FAILED: on research's labelled 31
  (designed-from), recall 8/9 and the two borderlines admitted — a span grammar cannot tell a
  single ongoing project from a repeating practice; on a held-out draw of 51 with the rubric
  frozen before labelling, 3 of 45 must-refuse spans admitted, all intentions phrased "I'm
  thinking of", a form the aspiration lexicon does not carry — left as measured, not patched
  after the score. Whether to extend the lexicon or require a positive assertion of current
  performance was the owner's decision (v20, above). EXPECT FEW CAPTURES: the corpus shows ~13
  clean user-stated routines per 300 sessions, before a gate that must refuse aspirations. Also: the `mcp` extra
  is bounded to `<2` (2.x broke the server import in the reviewer's environment). **Hosts on
  0.24.0 that capture procedures should upgrade**; an erratum on 0.24.0's notes is the owner's
  call.
- **`describe_procedures` no longer says "you said you follow"** (specs/0037 v18; the owner's word,
  2026-09-13, on research's pre-dispatch read of the amendments review package). The 0.24.0
  quote gate proves that a routine's words appeared in the user's own message — not who the
  routine belongs to, nor that the user endorses it now: "Marcus told me to always run the
  linter", "I refuse to always run the linter" and "I used to always run the linter" all
  store a procedural record with basis `stated`, and describe rendered each as a routine the
  user follows. Render stays closed, so nothing could instruct the model; the misattribution
  reached the host. The `stated` attribution now reads "recorded from something you said:
  <summary>", which is true of a host-declared procedure and of every captured one; the
  host-declared path gives up its stronger wording. The gate itself is unchanged and its
  residual is stated in the spec; an acceptance grammar over the quoted span is the named
  next refinement, not in this entry.
- **BREAKING for one MCP surface — the served `record_procedure` tool no longer takes
  `source_id`; `require_source_id` now reaches `record_procedure`** (specs/0006 v9, specs/0037
  v17; the owner's word, 2026-09-12). The tool took `source_id` as a model-supplied argument
  and stored it unchanged — a model could mint or impersonate a source identity, which 0006 I1
  forbids and its test never reached. The tool now carries the deployment's
  `VERACIUM_MCP_SOURCE_ID` binding exactly as `remember` does. **Who must act:** an MCP host
  whose model passed `source_id` on `record_procedure` sets the binding instead (none known;
  the tool shipped 2026-09-08). Second: `Memory.record_procedure` with a third-party author, or
  a context derived from a third party, and no `source_id` was written even with
  `require_source_id` on — the 0.23.0 rule reached the extractor path only. It now raises
  `SourceIdRequired` before any write; the MCP tool returns `{"ok": false, "refusal":
  "source_id_required"}`. Hosts that opted out are unaffected. No stored byte moves.

## 0.24.0 — 2026-09-12

**Upgrade recommendation:** no host must act. This release changes what the extractor may
STORE — a routine the user stated in an event can now be recorded as a procedural record,
behind a verbatim-quote gate — and changes nothing about what is RENDERED: a captured
procedure is excluded from recall, the briefing and the wiki exactly as a host-declared one
is. Hosts that read raw edges (`store.edges`, exports) should know that procedural records
can now arrive from ordinary `remember` calls on user-authored events, marked by the same
stamp `record_procedure` writes (`is_procedural`). Two additive result keys, `procedures`
and `procedural_refused`; the served MCP `remember` tool strips them with the other
extractor counters. `veracium doctor` gains an informational check that cannot fail a run.
No schema, export-format or stored-byte change for existing records; `require_source_id`
stays on (0.23.0); rollback to 0.23.0 is safe.

**Erratum (2026-09-14, the owner's call).** These notes said a captured procedure "changes
nothing about what is RENDERED". On 0.24.0 that held for the record as written and not
after one host action: `correct()` on a captured procedure produced a successor without the
procedural stamp that kept the note holding the verbatim quote, and that note rendered into
recall context (found by the external amendments review, round 1, 2026-09-13). Closed in
0.25.0 (0037 v19: `correct()` refuses a procedural record; the store refuses a successor
that drops the markers; a captured procedure keeps no separate copy of the span). Hosts on
0.24.0 that capture procedures should upgrade.

- **`veracium doctor` gains a `procedural` tripwire** (research's census as a standing check;
  the owner's word, 2026-09-12). Two numbers, never merged: `procedural_declared`, records
  stamped procedural (exact, the record's own stamp), and `procedural_shaped`, declarative
  records whose `note` matches the census marker screen — a screen result, never a count of
  procedures (specs/0037 §4a: kind is the stamp, never the text). Notes only: `summary` is
  never read (specs/0022 §7a, amended to disposition the doctor's one read of `note`).
  Informational on every outcome; it cannot fail the build. Baseline recorded with the
  screen: 13 of 312 notes on the LongMemEval-derived corpus, none genuine. It exists to
  notice an extractor that starts producing procedure-shaped notes, or hosts feeding
  procedures down the declarative path — neither would announce itself.
- **Procedural capture reopened, render still closed** (specs/0037 v16, specs/0038 v6.1,
  specs/0025 amended; the owner's word, 2026-09-12). The extractor may now RECORD a
  routine the user stated — it may not conclude one. A procedural relation
  (`follows_procedure`) is in the extraction vocabulary again; a triple under it must
  carry `quote`, the verbatim span of the event text in which the user states the
  routine, and ingest verifies that span against the event text it already holds: a
  verified quote on a user-authored event is stored as a procedural record with basis
  DERIVED `stated` (the quote kept in the never-rendered `note`); a missing, empty,
  paraphrased or unverifiable quote, or an event the user did not author, is refused
  and counted. Two new result keys on every path, `procedures` and `procedural_refused`
  (stripped from the MCP tool result with the other extractor counters). Nothing
  rendered changes: a captured procedure is excluded from recall, the briefing and
  the wiki exactly as a host-declared one is, and `describe_procedures` shows it with
  the `stated` attribution. `record_procedure` is unchanged; `observed` stays host-only;
  no `inferred` basis exists. No stored byte moves for existing records. Motivation:
  research's ablation showed the extractor flattening stated routines into completed
  one-off events, a fidelity loss at capture.

## 0.23.0 — 2026-09-12

**Upgrade recommendation — BREAKING; every host that ingests third-party content must
act before upgrading.** `MemoryConfig.require_source_id` now defaults on: a
third-party-authored event, or one declared third-party-derived, is refused before any
write unless it carries a `source_id`. Who must act, per surface: a library host adds
`source_id=` to those `remember` calls; a CLI host adds `--source-id`; an MCP deployment
sets `VERACIUM_MCP_SOURCE_ID` — and a deployment with `VERACIUM_MCP_CAPABILITY` unset has
the third-party baseline, so without the binding **every** `remember` there is refused. A
host that cannot supply ids yet sets `MemoryConfig(require_source_id=False)` and keeps
0.22.0's behaviour exactly. Stored bytes do not move, no schema or export-format change,
existing unsourced rows are untouched and `veracium doctor` names them; rollback to 0.22.0
is safe. The other entries need no action: the `doctor` `sources` check, the confirmation-
episode id fix (0.22.0's disclosed finding), an inert third recall lane, and two doc sentences.

- **BREAKING — `source_id` is now required for third-party content: `MemoryConfig.require_source_id`
  defaults on** (specs/0006 v7 + v8, §4 rule 9 / I15; option C stages 2 and 3, on the owner's word).
  `remember` refuses, before any write, a third-party-authored event or a declared
  third-party-derived one that carries no `source_id` — no source identity means no revocation
  can ever reach the record (0022 R12). The 0011 floor (no declared context) is never refused.
  **Who must act:** a library host passing `author=THIRD_PARTY` or `derived_from=THIRD_PARTY`
  adds `source_id=` (an opaque, stable id for the mailbox / connector / device — never a
  person); a CLI host adds `--source-id`; an MCP deployment sets `VERACIUM_MCP_SOURCE_ID` —
  and a deployment with `VERACIUM_MCP_CAPABILITY` unset has the third-party baseline (0031),
  so without the binding **every** `remember` there is now refused with
  `{"ok": false, "refusal": "source_id_required"}`. To keep the previous behaviour set
  `MemoryConfig(require_source_id=False)`. Existing rows are untouched (no ids are invented,
  0006 I1); `veracium doctor`'s `sources` check names the unsourced ones. The library
  refusal is `veracium.ingest.SourceIdRequired`; the served MCP tool exposes no `source_id`
  argument (0006 I1). The selfcheck's third-party cell and every docs example now carry an id.
- **`veracium doctor` gains a `sources` check** (the owner's staged ruling on requiring
  `source_id` for third-party content, option C, stage 1): every third-party-authored fact
  or episode with no `source_id` is named — it has no source identity and no revocation
  can reach it (specs/0006 I13, specs/0022 R12); only per-user erasure does. Keyed on the
  evidence author only: content merely derived from a third party is not checked, because
  the stored payload cannot tell a declared derivation from the default every undeclared
  ingest receives. The ingest-time refusal is the BREAKING entry above; this check
  reads the store and changes nothing.
- **Recall fusion gains an inert third lane** (specs/0027 v11, the owner's design ruling):
  `fused_subgraph(..., policy_rank=None)` accepts a `{edge_id: rank}` map whose term
  `1/(K + rank)` feeds `fused_score` only, for ids the lexical or semantic lane already
  holds — never the protected reserve (`rel_ext`) and never Stage 3 membership, so a
  learned ranking adjustment can never decide what counts as protected evidence. No
  shipped caller passes one; with it absent every recall path is byte-identical to 0.22.0.
  The receipt and any automatic acceptance are later steps, not in this release.
- **Docs: the history's limit, stated.** The transaction-time journal (specs/0029) lives
  in the same file as the rows it describes, with no hash chain or signature; veracium
  detects inconsistency, faults and changes made outside its own interfaces, not changes
  made by the party who operates the store. Independent witnessing is not part of v1.
  Two sentences in the API reference (the owner's ruling, 2026-09-12); no behaviour change.
- **Fix: a confirmation episode now has one id, and a host can delete or retire it.**
  `confirm()` (specs/0008) wrote the confirmation episode's row under one minted id
  and its stored payload under another; every read surface returned the payload's id
  and every lookup used the row's, so `delete_episode`, retirement and reinstatement
  by the id a consumer held found no row, changed nothing and returned without error
  (found by `veracium doctor` on its first run; 0.22.0's release note carries the
  erratum). The row id is now derived from the confirmation id and equals the
  payload's. Forward-only: episodes written by earlier versions keep their two ids,
  `doctor` keeps naming them, and per-user `forget` was and is unaffected. No
  accepted spec names the episode id; 0008's summary and transaction obligations
  stand unchanged.

## 0.22.0 — 2026-09-12

**Upgrade recommendation:** no host must act. This release adds three operator verbs
to the CLI — `veracium why`, `veracium doctor` and `veracium remember --dry-run` —
and changes nothing else: no schema, export-format, library-API or MCP change, no
stored byte moves, and rollback to 0.21.0 is safe. Hosts that operate a store
should take it for `doctor`, which lints a store without a provider and without
touching it. **Known and disclosed:** on any store carrying a confirmation, `doctor`
reports one finding it did not cause — `SqliteStore.confirm_edge` writes the
confirmation episode's row under one id and its payload under another (found by
this release's own linter; not fixed in this release). It names the episode row.
*Erratum, 2026-09-12, after the other seat read the specs against it:* no accepted
spec governs the episode's id (specs/0008 pins the summary and the transaction,
not the id), so this is an internal inconsistency awaiting an owner ruling on
which id is canonical — and it is NOT harmless. Every read surface returns the
payload id and every lookup is by the row id, so `store.delete_episode(...)`,
retirement and reinstatement of a CONFIRMATION episode by the id a consumer holds
find no row, change nothing, and return without error. Per-user erasure
(`forget`) is unaffected and still removes the row. Measured by both seats.

- **`veracium remember --dry-run` — what an ingest would write, without writing it**
  (the developer-tools backlog's fourth item, started 2026-09-12 on the owner's word).
  The shipped ingest runs for real against a snapshot copy of the store, and the report
  is the delta: each fact that would be written with its author, disclosure tier,
  quarantine / grounding / confirmation flags, agreement record and supersession
  target; each existing fact that would move, with what moved; the ingest's counters
  verbatim (including `subject_refused`, `quarantined_at_birth`, `agreement_floored`
  — the 0026 relay floor — and `extraction_unusable`); the episode; every specs/0039
  degrade record. The original is never opened and is byte-identical afterwards. The
  provider is called once, as the real ingest calls it. `--json`; exit 0 usable, 1 not.
- **`veracium doctor --db X` — a read-only store linter, no provider needed** (the
  developer-tools backlog's fifth item, started 2026-09-12 on the owner's word). It
  copies the file and opens the copy through the store constructor — the original is
  never opened, and specs/0031 §4b-ii's connection inventory gains no site — so the
  constructor's refusals (below head, above head, unstamped/foreign, not a database)
  are the first findings; then `quick_check`, the identity singleton and epoch, every
  payload's consistency with its row (`id`, `user_id`, `active`, `quarantined`, a
  dispositioned reason on retired edges), dangling and cyclic `supersedes` links, an
  unretired predecessor, orphaned outcome episodes / confirmations / ledger rows /
  embeddings / journal events, edges with no journal event, and for every standing
  revocation the reference sweep's pending effects (specs/0022 §4e). Exit 0/1/2. It
  repairs nothing. Found on its first run: `SqliteStore.confirm_edge` writes the
  confirmation episode's row under one id and its payload under another (see
  tests/test_doctor_cli.py and the erratum in this release's upgrade note); not fixed
  in this entry.
- **`veracium why --user X <edge-id>` — a fact's biography** (the developer-tools
  backlog's third item, started 2026-09-11 on the owner's word). Read-only,
  store-only, no provider: the fact with its provenance and source standing, its
  lineage both ways with the reasons the retired side carries, the contribution
  ledger both ways, refusals it was party to, and a timeline of every journal event
  (specs/0029), confirmation (specs/0008) and outcome judgment (specs/0009) — a
  mutation names the fields that moved. `--json` for the same as one document;
  `--find TEXT` lists edge ids by subject, relation or object text, since no other
  verb prints ids. Composed from existing public store accessors; no stored byte,
  no schema and no guarded module changes. Three of the reads run after the
  snapshot window closes (the accessors take the store's non-reentrant lock) and
  may be one write newer than the rest; the module documents it.

## 0.21.0 — 2026-09-11

**Upgrade recommendation: every host should read this section; hosts that catch
`TypeError` around `remember` must act, and every host gains one result key.** No
schema, export-format or migration change; rollback to 0.20.1 is safe (a host loses
the `extraction_unusable` key and the three non-list `triples` answers raise again). The
extraction path stopped raising on three malformed provider answers, every `remember`
result now carries a boolean that tells a malformed answer from an empty one, and a
provider that degrades leaves a record in the diagnostics log when a reporter is
attached. This is one account of the final behaviour; the last paragraph says how it
was reached between 0.20.1 and this release, because the intermediate states were
published on `main` and a host tracking `main` may have seen them.

**What a host sees now, in one place.**

- **`extraction_unusable`, a boolean on every `remember` result and on the MCP `remember`
  tool result** (specs/0025 §4c, amended). True when the provider's first answer produced
  no shape-valid triple — rejected before any triple was read (no JSON object; an
  `instructions` value of the wrong type), a missing or non-list `triples`, or a non-empty
  list none of whose members is a well-formed triple. False otherwise, including for a
  legitimately empty extraction and for a list whose members were well-formed but all
  refused for another reason, which the existing counters carry. It says an answer was
  unusable, never which way. The older `unparseable` flag keeps its narrow meaning and is
  present only on the rejected-before-any-triple path. The opt-in telemetry event does
  NOT carry the new field.
- **`remember` no longer raises `TypeError` when a provider answers with a `null`, numeric
  or boolean `triples`** (specs/0025 §4b(1), amended). Those answers returned an
  exception while a string or a dict in the same position returned zero facts silently;
  the difference was iterability, not a property anyone chose. Every non-list `triples` is
  now one recorded shape failure, zero facts, `extraction_unusable: True`. A provider
  EXCEPTION still propagates as before. Hosts that caught `TypeError` to detect a broken
  provider must read `extraction_unusable` or the diagnostics log instead.
- **A re-extraction retry answered with a bare JSON array now repairs** (specs/0025
  §4b(1), amended): the triples without the `{"triples": ...}` wrapper used to be treated
  as malformed and every repair in them discarded. On this path `recovered` rises and the
  stored relation is the registry member the retry named instead of `unclassified`.
  Measured on the standard fixture by two independent instruments: `recovered` 0 → 1.
- **Every stored byte is otherwise unchanged; no schema, export or migration changes.**

**Degradation visibility (specs/0039, ACCEPTED at external round 4, 2026-09-10; its
implementation reviewed at external rounds 5 through 9 and accepted 2026-09-11).** Veracium degrades in five places instead
of failing, by design, and until now none of them left a record an operator could see:
the ONE re-extraction retry that a provider fails, an extraction answered in prose, a
volatility class outside the enum (silently DURABLE), a first answer with no usable
`triples`, and a list member that is not a well-formed triple. Each now writes ONE
content-free `WARNING` line to the local diagnostics log when a reporter is attached —
`op`, `degrade`, a hashed user id, a closed-vocabulary `cause`, and only the byte length
and a sixteen-hex SHA-256 of the provider's message or raw answer (never text; never the
exception's class name), or a per-call `count`. A record never changes an outcome and is
never sent inline — it waits for the next consented send. **Every degrade record is
written before the first store write**, so an error that follows always finds its record
already in the log (a round-5 review finding: the two per-call records used to be written
after the storage loop, and a store failure inside it lost them). Every provider answer
shape was RUN through the real ingest path on two independent instruments and the
transcripts are committed (`specs/evidence/0039/`), asserted byte for byte by the suite.

- **The CLI attaches a diagnostics reporter by default** (as the MCP entry point always
  did): `veracium remember` writes to `$XDG_STATE_HOME/veracium/veracium.log` when local
  logging is enabled (the default). `veracium diagnostics disable` and the config file's
  `log_enabled` turn it off; `veracium diagnostics path` prints the location.
- **Log retention, measured (specs/0039 §7):** a degrade record is 98–155 bytes,
  measured at this commit over ten records spanning all five degrade kinds — the
  shortest is `member_skipped` (a count), the longest `primary_failed`/`no_triples_key`.
  The rotation window is 3,000,000 bytes (1 MB × 3 files), so it holds 19,354 records
  at the largest size and 30,612 at the smallest. An error record is a multi-line
  traceback, measured across our CI matrix (Python 3.10 to 3.13) at 2.8 to 4.6 times
  the largest degrade record, so a traceback written now rotates out of the window after roughly 19,300
  further degraded events at the largest degrade size. No single byte figure is quoted
  for the error record on purpose: a traceback's length is the interpreter's format and
  the absolute source paths of the installation. Because the volatility path writes one
  record per CALL, not per triple, a drifted provider with ten triples per event still
  costs one record.
- **Manual exercise (specs/0039 §6a):** `specs/evidence/0039/manual-cli-transcript.txt`
  — the shipped CLI against a provider that fails the retry and one whose vocabulary
  drifted, then the log; the provider was scripted at the CLI's own seam.
- **Not covered, deliberately:** a failed RETRY is visible as `retried > 0, recovered =
  0` rather than through `extraction_unusable`; and the field says an answer was
  unusable, never which way — that distinction is in the diagnostics log and needs a
  reporter.

**How this release got here, for a host that tracked `main` between 0.20.1 and 0.21.0.** The 0039 implementation
landed first with the accepted scope: records only, no result change, the three
non-list shapes still raising. The retry's bare-array normalization followed, then the
wider normalization that stopped the raise. That last change removed the only signal a
host with no reporter had, so an intermediate commit widened the existing `unparseable`
flag onto the failure paths; the external reviewer showed that flag then meant neither
thing it could mean (silent on an all-invalid list, set on a parsed answer whose triples
were fine), and it was replaced by `extraction_unusable` with `unparseable` restored to
its narrow meaning. Only the final state above ships in this release; the external
review of the implementation closed at round 9 with no product-code finding after the
replacement.

## 0.20.1 — 2026-09-08

**Upgrade recommendation:** every host wiring a non-Anthropic provider should take this release; a host on the reference provider sees no behaviour change. No schema, export-format or API change; rollback to 0.20.0 is safe (a store written by 0.20.1 differs only in the facts it refused to write).

**Fix: the extraction prompt's subject grammar is enforced, and the
selfcheck's supersession pair is mandatory (specs/0025 as amended
2026-09-08; found by the 0.20.0 release's provider-backed selfcheck).** Under
an OpenAI-compatible provider (the shipped `examples/openai_provider.py`,
gpt-4o-mini) the prompt's placeholder `user|person:<name>|org:<name>` was read
as a literal separator, so "I work at Acme" and "I switched to Globex" were
stored under two different subjects, supersession was never invoked, and the
store accumulated never-superseded facts — while the selfcheck scored 12/13
and reported PASS under its 90% tolerance. Claude reads the pipes as
alternation, which is why five releases never showed it. **Who should take
this release:** every host wiring a non-Anthropic provider; a host on the
reference provider sees no behaviour change.

- **Changed: the prompt's subject placeholder** is spelled out
  (`user, or person:<name>, or org:<name>`) — no `|` a provider can
  concatenate.
- **Added: the subject refusal at ingest — exactly the defect and no wider.**
  A fact whose returned subject carries `|` (the alternation separator taken
  literally) is DROPPED, never written under any subject, and counted in the
  new operator counter **`subject_refused`** (present on every ingest return
  path; stripped from the MCP result like the others): there is no truthful
  placeholder for WHO a fact is about, so it cannot be re-filed the way an
  off-vocabulary relation is re-dispositioned, and the retry re-emits the same
  subject. Everything the suite already stores keeps storing — `user` in any
  case, `person:`/`org:`, a host's `task:` forms, and bare entity names such
  as `Rex` (the relay shape 0026 governs). `third_party_claim`'s claimant slot
  is exempt: free text by the prompt's own rule, and a receipt supersedes
  nothing.
- **Changed: `selfcheck` requires `supersession` 2/2** beside
  `injection_asserts == 0`; the 90% tolerance keeps the remaining checks. The
  scores 0.20.0 produced under that provider (12/13, history not retained)
  now FAIL, and the scorecard line reads `supersession 1/2 (must be 2/2)`.

## 0.20.0 — 2026-09-08

**Upgrade recommendation.** This release lands four accepted specs — the
transaction-time journal (0029) with the time-relative classifier (0030), as-of
queries (0028), procedural records with the `basis` axis (0037) — and one
trust-surface fix (0038). Three groups must act, each named at its entry
below: **every operator with an on-disk store** must migrate it offline before
this build opens it (`veracium migrate --db X --i-have-quiesced --backup REF`;
schema 12 → 13, the migration journals every existing edge once as a
`baseline` event and a below-head store refuses to open otherwise); **every
consumer running the reference extraction prompt on user-authored text**
should take the 0038 fix (a declared instruction is filed, never stored as a
disposition or a performed act); and **every host that moves export files
between installations of different versions** should note that a file holding
any procedural record is stamped format 11 and refused whole by an older
reader (a procedural-free export keeps its previous stamp, byte-identical).
**Rollback rule:** a store migrated to schema 13 cannot be opened by ≤ 0.19 —
roll back only by restoring the pre-migration backup the migration command
takes, never by downgrading the package over a migrated file; records written
by 0.20.0 do not exist in that backup. Library and MCP callers of the existing
surfaces change nothing: with no as-of or procedural caller every existing
surface reproduces the pre-feature oracle byte-identically (0029 V-COMPAT,
captured at the pre-feature tree; re-verified on this build for 0037's
declarative population). Minor bump per the 0.16.0 precedent: breaking
changes carried as minor with BREAKING notes.

*Acceptance evidence (research's oracles, each frozen before the code it
scores):* 0028's successor-lookup model, pinned at `1f1cf53` (file sha16
`aa3c5c33af0a1ad9`, `EXPECTED` block `7c49dfe9a9504ec4`), run against the
shipped accessor on all thirteen states for both principals; 0037's 972-cell
corpus at manifest amendment 7 (sha256 `4f80addce40f4357…`) consumed whole
through the shipped surface, 972/972, and its frozen procedure texts (sha256
`cddd9078a1fbaadb…`) driving the recognition rule's derived sets (22/22,
0/32, 0/5). Five external-review rounds did not find the nine spec and corpus
defects that implementation did (each recorded at its entry); the process rule
that follows — a spec is not verified until something has been built from it
— is research's to write.

**Procedural records and the `basis` axis (specs/0037, accepted 2026-09-07 at
external round 5; implemented 2026-09-08): a host-declared content kind that
is never asserted as fact, never enters recall's context, and is described
through one dedicated surface that names its basis.** Additive and inert
until a host records a procedure: every existing record is declarative and
its bytes are unchanged (the pre-feature oracle replays byte-identically).
⚠ **Export format 10 → 11, conditionally:** an export from a store holding
any procedural record is stamped 11 and an older Veracium refuses it whole
("newer than this Veracium understands"); a procedural-free export keeps
its previous stamp and is byte-identical to before. **Who should act:** a
host that records procedures and moves files between installations of
different versions.

- **Added: `Relation.relation_kind`** (`"declarative"` default,
  `"procedural"`) and **`follows_procedure`** in `DEFAULT_RELATIONS` — the
  one default procedural relation. The extractor's vocabulary is filtered by
  kind (a registry with a procedural relation renders a prompt byte-identical
  to one without it); an emitted procedural name is off-vocabulary and follows
  0025's residual path — never an edge under a procedural relation, never a
  stamp.
- **Added: `Provenance.record_kind`** (`None` | `"procedural"`, the registry's
  declaration stamped AT WRITE and read from the stamp ever after — a registry
  change moves no stored record) and **`Provenance.basis`** (`None` |
  `"stated"` | `"observed"`); both keys are ABSENT when `None`, so a
  declarative record serializes to exactly its previous 8 keys. A stored basis
  or stamp never changes on same-id replace; absorption carries the whole-set
  minimum basis (`observed` ≤ `stated`).
- **Added: `EvidenceContext.direct(basis=)` / `derived(X, basis=)`** — the
  closed basis domain refuses at construction. `remember` / `ingest_event`
  REFUSE a context carrying a basis (the extractor path cannot produce a
  procedural record).
- **Added: `Memory.record_procedure(user_id, summary, *, author, context,
  relation="follows_procedure", note=None, when=None, evidence_ref=None,
  source_id=None) -> str`** — the ONLY producer of a procedural record;
  every argument refuses its empty or malformed form before any write; the
  relation must be registered procedural; disclosure is derived, with
  quarantine-at-birth for a standing-revoked source; no episode is written.
- **Added: `Memory.describe_procedures(user_id, *, query=None,
  principal=None, limit=None) -> DescribeResult`** — one result per visible
  procedural record, described or withheld under the first failing conjunct
  of the ordered predicate (`kind_conflict`, `relation_unregistered`,
  `inactive`, `not_yet_valid`, `quarantined`, `use_only`, `basis_unknown`,
  `executable_detail`); the note is rendered in no field; a hidden record is
  in neither list; `withheld` is query-blind; the population is ordered
  before the cut and `total_describable` keeps it accountable after it.
- **Changed: the model-context choke point** — `gate.partition` /
  `partition_parts`, recall's selection, the proactive briefing and the wiki
  compiler exclude procedural records by the STORED stamp/basis rule with the
  named outcome `procedural_out_of_scope`, in NEITHER block; `Edge.assertable`
  is untouched.
- **Added: MCP `record_procedure` and `describe_procedures` tools.** The write
  tool is honoured under `VERACIUM_MCP_CAPABILITY=direct` only and refuses
  under `none` as an attempted elevation (counted like one); both return
  serialized refusals `{"ok": false, "refusal": <name>}` — a result shape NEW
  with these two tools; `remember` gains nothing and refuses a basis-shaped
  input.
- **Import (specs/0037 §4e):** the default path refuses a record as
  procedural on ANY of three raw signals — stamp, basis, or the RECEIVING
  registry's kind for its relation — per record, naming the signal
  (`procedural_refused`, `procedural_refusals` in the report); declarative
  records in the same file import as before; `restore=True` round-trips a
  store's own procedural records with their basis and refuses inconsistent
  markers as malformed.
- **Evidence:** the frozen 972-cell corpus
  (`tests/eval/procedural_describe/MANIFEST.json`) consumed whole through the
  shipped surface under both principals, 972/972; research's frozen
  procedure texts (`FROZEN_TEXTS.json`, authored 2026-09-08 — the accepted
  spec cited texts that had never existed) drive the recognition rule's
  derived opener and step-marker sets: 22/22 must-match, 0/32 paraphrased and
  plain, 0/5 must-not-match by name. One corpus column found wrong at
  implementation — the hand-filled boolean "absent from both recall blocks"
  was uniformly true, while §4a's unstamped rule renders the 108
  visible declarative-kind control cells exactly as today — and replaced in
  manifest amendment 7 by a three-valued `recall_expectation` DERIVED from
  kind_state × visibility (810 absent by kind, 54 absent by visibility, 108
  render as today); the expectation moved because the corpus disagreed with
  the spec, never because the code did something.
- **Found at implementation, recorded for the spec:** §4 called the
  `{ok, refusal}` tool-result shape "existing" (it is new); §2c attributed
  a str `when` refusal to `as_utc_required` (the surface's own gate); the
  extractor rows said an emitted procedural name is "dropped as invalid,
  nothing written" (0025 files it as `unclassified`; the guarantee is about
  the stamp and the prompt, not storage); §6a cited frozen texts that did
  not exist. Research's amendments fold at v15.

**As-of queries (specs/0028, accepted 2026-09-07 at external round 7;
implemented 2026-09-08): *what did we hold to be true at T*.** A
read-only, additive surface; `as_of=None` is today's recall, byte-identical
(the resolution is never invoked), and no stored byte differs.

- **Added: `Memory.recall(…, as_of=T)`.** The §4a resolution runs as a
  PRE-FILTER — one read of the store's injected clock, one read window,
  scope applied before historical eligibility — and normal ranking and
  budgeting run over the candidates it yields with the branch's own
  T-predicate; `Recall.as_of` carries a `Resolution` per returned edge
  (interval, reason, tag, 0030 status, a disclosed cause, the pointer).
  Under `as_of` the wiki, the episodes and the contested block are
  omitted: each is a statement about now. `T` in the future raises the
  typed `FutureAsOfRefused` (carrying `T` and the `now` compared against);
  a naive or non-datetime `T` raises `ValueError` before any comparison;
  `T == now` is permitted; the proactive path (`query=None`) refuses the
  axis. MCP is UNCHANGED (0028 §10 Q5: a library surface in v2).
- **Added: `Memory.facts_valid_at(user_id, subject, relation, T, *,
  principal=None, policy=None) -> list[AsOfFact]`** — the direct lookup,
  carrying the scope inputs recall carries: two principals against one
  store get their own answers, and no choice of `T` grants a principal a
  record its scope excludes (V-SCOPE-DIFFERENTIAL, research's round-4
  design executed as written).
- **Added: `SqliteStore.read_window(user_id)`** — the public read-only
  window (BEGIN under the instance lock or JOIN on the owning thread;
  ROLLBACK on error, COMMIT on exit), extracted from `current_state`,
  which now joins it. A resolution's every read joins ONE window: a
  correction committed by another connection during a resolution is
  invisible to its later reads (V-ONE-SNAPSHOT). **Measured cost, stated:**
  under the default rollback journal a resolution longer than a writer's
  `busy_timeout` makes that writer's commit fail with the store's wrapped
  refusal and lose its write (0028 §5, §7); under WAL the writer commits
  and the reader keeps its snapshot. Hosts running long resolutions
  against a write-heavy store raise `busy_timeout`, enable WAL, or accept
  the bound.
- **Added: `SqliteStore.edges_superseding(user_id, edge_id, *, principal,
  policy) -> SuccessorLookup`** — the direct-successor accessor, scan-backed
  and stated as such; the closed three-value `SuccessorDisposition`
  (`head` / `superseded` / `successor_unavailable`) with successors ordered
  `valid_from` asc then `id` asc. NOT an existence oracle: the queried
  edge is read through the caller's view like its successors, so a hidden
  queried id and a nonexistent one give equal whole objects, and a
  hidden successor and a missing one are one outcome with no cause. Run
  against the accepted model's frozen `EXPECTED` table on all thirteen
  states for both principals (file sha16 `aa3c5c33af0a1ad9`, block sha16
  `7c49dfe9a9504ec4`, pinned by research at `1f1cf53` before the code).
- **Added: `schema.NAMES_A_SUCCESSOR`** — the third registry total over
  `DISPOSITIONED_REASONS`, refusing at import in both directions; an
  eighth reason must now be dispositioned THREE times (`AS_OF_DISPOSITION`,
  `NAMES_A_SUCCESSOR`, and the resolution's own `RESOLUTION` table).
- **Behaviour, per 0028 §4b:** `superseded` returns the value held;
  `lapsed`/`decayed` return it flagged; `corrected` and `disputed` return
  a FENCED claim about what was believed, `corrected` with a pointer to
  where truth became (the chain head classified at T=now; at most 3 hops;
  a longer chain or a cycle is INDETERMINATE with its cause);
  `revoked_source`, an unregistered reason and a `None` reason on a
  retired row are NOT_RETURNABLE (fail closed); `absorbed_duplicate` is
  INDETERMINATE (the store cannot name a reachable absorber). No row
  upgrades 0030's verdict; INDETERMINATE is never silent about itself.
- **Internal, no behaviour change with `as_of=None`:** `ScopeView.shape`,
  `graph.fused_subgraph` and `Memory._fit_to_budget` gain keyword-only
  predicate/renderer hooks defaulting to today's `Edge.assertable` and
  `render_edges`, so the as-of branch never consults the wall-clock
  predicates (V-ONE-CLOCK; the absence proof's roots now include the
  resolution: static hits 0, behavioural violations 0).
- **Found at implementation, recorded for the spec:** 0028 §2c-i
  attributes the naive-datetime and non-datetime `ValueError` to
  `as_utc_required`, which takes a naive value as UTC and parses ISO text;
  the resolution enforces the table itself. Four post-acceptance
  amendments, written by research and folded into the spec at v15 (that
  row and V-NORM-FIRST's check; the contested omission; the "no reachable
  absorber" condition with its cause string deliberately unchanged; and
  V-HEAD's example state — a disputed head is retired, so 0030 classifies
  it `NOT_VALID_AT_T` at now, not fenced), each stating why the old text
  passed seven external rounds.

**Trust-surface fix (specs/0038, landed under a security-hotfix exception
with a retrospective due 2026-09-14): the reference extraction no longer
turns a user's DECLARED instruction into a stored disposition — and reports
the rate at which an undeclared one still slips through.** Measured over the
412-text ingestion capture through the shipped prompt (gpt-4.1, temperature
0): 31/66 bare procedural inputs ("Reuse the same password across service
accounts") were stored as `prefers` / `works_on` / `uses_tool` facts asserting
the user holds the practice, and 19/66 as episodes asserting the user
performed it — fabricated speech acts under intact provenance, rendered into
model context exactly as any true record would be. **Who should take this
build:** every consumer running the reference prompt on user-authored
text; a host running its own prompt inherits nothing but the schema change.
The fix is prospective — records already stored are untouched (a migration
would have to classify stored text, the inference that produced the defect);
a host that wants them out re-ingests or revokes the source.

- **Changed: `EXTRACT_SCHEMA.required` is `[triples, episode, instructions]`**
  — the extraction JSON gains an `instructions` array (may be empty, never
  absent) and the reference prompt directs each instruction, directive or
  stated practice the user states there, verbatim, and never into `triples`.
  The schema is a hint handed to the provider; it binds a compliant provider
  and nothing else.
- **Changed: ingest REFUSES a triple whose object equals a declared
  instruction** (casefolded, whitespace-collapsed, surrounding punctuation
  stripped — equality, never containment: no triple is decided to be an
  instruction without the model saying so), at the pass-1 filter before any
  edge exists. A `third_party_claim` is exempt: it is the receipt record of a
  notice, not a speech act of the user, and refusing it would erase
  received-claim history. Mixed events keep their declarative facts.
- **Added: `instructions_dropped` in the ingest report** — the count of
  REFUSALS (never of declarations, never of malformed members: a non-string
  or blank member is dropped uncounted; duplicates de-duplicate), present
  on every return path including the unparseable early return, at zero when
  nothing was refused. An `instructions` value of the wrong type (a string,
  an object, null) makes the response unparseable. The counter is an
  operator counter: the library report carries it; the MCP tool result
  strips it with the other extractor counters (a model that learns how often
  its coercions are refused learns to shape them); telemetry is untouched.
- **Not closed by this build, and measured rather than claimed:** a provider
  that coerces an instruction into a triple WITHOUT declaring it is not
  reached — that is the shipped behaviour, and the rate is reported by the
  0038 harness as a figure with no pass condition.

**BREAKING for existing stores — schema 12 → 13 (specs/0029, the
transaction-time carrier).** Two additive tables (`edge_event`, `store_epoch`)
and ONE data step: the migration journals every existing edge exactly once as
a `baseline` event holding the row's json as found, in one transaction with
the stamp. A store created by ≤ 0.19 must be migrated offline before this
build opens it — `veracium migrate --db X --i-have-quiesced --backup REF`
(specs/0013's operation; a below-head store refuses to open otherwise).
**Who must act:** every operator with an on-disk store. Library and MCP
callers change nothing: no public surface reads or accepts the new carrier
(V-INERT, V-MINT), and with no consumer every existing surface — recall, the
context block, export, the MCP tools — reproduces the pre-feature oracle
byte-identically (V-COMPAT, captured at the pre-feature tree before any
journaling code existed; `specs/evidence/0029/pre_feature_oracle/`).

- **Added: the append-only edge-event journal** (`edge_event`). Every write to
  the `edges` table — creation, same-id replacement, confirmation, invalidation,
  reinstatement, recompute, import — emits ONE event in the same transaction
  carrying the edge's FULL post-write serialization; an unchanged serialization
  emits nothing (the full-state trigger basis, 0030 R1-4's fourth site
  included). Kinds are closed: `created`, `mutated`, `invalidated`,
  `reinstated`, and the migration-only `baseline`. Events share a per-user
  transaction id (`txn`) per event-emitting write transaction, so a
  supersession's invalidate-A + create-B is one batch that any cutoff includes
  or excludes whole; `seq` is the ordering authority and `recorded_at`
  (store-minted, once per batch, never backwards) is telemetry.
- **Added: the read surface** `Store.edge_events(user_id, *, edge_id=None,
  until_txn=None)`, `Store.edge_state_at(user_id, edge_id, until_txn)` — the
  RAW carrier (`RawEdgeState`: payload VERBATIM text, identity from the row
  columns, no parse) — and `Store.epoch_txn(user_id)`. A cutoff below a
  migrated user's epoch raises `PreEpochQuery` (the store fabricates no
  pre-epoch knowledge); a fully-journaled user has epoch 0 and never refuses.
- **Changed: every edge-writing entry point takes `BEGIN IMMEDIATE` before any
  allocation read** (specs/0029 §4a; two `SqliteStore` instances on one file
  allocate disjointly; the DEFERRED schedule is kept as an executable negative
  control). The 0007 busy-timeout discipline applies: waits, then refuses loudly.
- **Changed (fail-closed, one layer earlier): an invalidation reason outside
  `DISPOSITIONED_REASONS` now REFUSES the write** (V-KIND) instead of retiring
  the edge with an unregistered reason. Before, such a reason reached the wiki
  drop's retain-set check; now it never reaches the writer. The refusal is
  TOTAL across producers because it sits in the emission choke point
  (`_journal_edge_write`), which every `edges` writer calls, and
  `_invalidate_edge_row` is the sole `active=0` writer (0004 W7's structural
  test) — not in `invalidate_edge`, where a reader checking one entry point
  would find no guard. 0004's retain-set polarity is unchanged over the
  registered domain (test updated to say so).
- **Changed: `forget_user` erases the user's events in the same transaction**
  (V-ERASE).
- Write-path cost: one extra row per edge write plus two `MAX()` reads inside
  the already-held write lock. No figure is stated until it is measured under
  the harness's conditions (the 0027 ~6% note is the precedent for how).

- **Fixed: the two retire writers normalize the instant they are handed.**
  The revocation path (`revoke_source`, since 0.17.0) hands the operation
  time as ISO text, and `_invalidate_edge_row` / `_retire_episode_row`
  assigned it raw into datetime fields (`Edge`/`Episode` have no
  validate_assignment). The PERSISTED bytes were never wrong — the text
  serialized identically — but the live object carried a `str` where its
  journal-reconstructed twin carries a `datetime`, and every
  revocation-retired record emitted a Pydantic serializer warning (reproduced
  in shipped 0.19.0 by research's Tier 8 run). Both writers now route through
  `as_utc_required`: a datetime or ISO text becomes a UTC-aware instant, and
  anything else REFUSES the write. **Who is affected (these two writers):**
  operators running revocations see the warning disappear; no stored data
  changes and no migration is needed. Regression: the real revoke path runs
  with serializer warnings promoted to errors, and live == reconstructed by
  attribute.
- **Changed (write path; dispositioned separately from the fix above): the
  recompute writer normalizes its instants too.** The class was swept from
  the models' datetime-typed fields (research): the only other assignment
  site, `_recompute_edge_row`'s parse, persisted a NAIVE instant for text
  without a zone, safe only because every comparison takes naive as UTC. It
  now parses through `as_utc_required`, so a zoneless input would persist an
  AWARE instant — different bytes (`…T00:00:00` → `…T00:00:00Z`) from the
  same input before this release. **A checked no-op for every caller in the
  tree today, not an inherited claim:** the recompute writer's only caller is
  the revocation sweep's effect applier, and the sweep REFUSES any recompute
  value that is not the canonical Z-suffixed UTC form
  (`revocation_sweep.py`, "not the writer's canonical Z-suffixed UTC
  json_datetime"), so zoneless text cannot reach the writer through any
  shipped path. A future caller supplying it will persist an aware instant
  rather than a naive one; journal payloads written after this release by
  such a caller would differ byte-wise from before, which is the journal
  recording what was actually written.

**Added (additive, not wired into recall) — specs/0030, time-relative
classification.** The primitive 0028 v2's `as_of=` recall will call:
`veracium.asof.classify_as_of(envelope, snapshot_raw, current_state, T, now,
view=None) -> Result{status, held_at_K, flags}` and its boolean
`assertable_as_of`, transcribed rule-by-rule from the accepted spec's
pseudocode. Two verdicts, not one: `held_at_K` ("the store held this belief at
K", from the snapshot alone) and `status` ("may this be asserted as fact now",
the current caps applied, which only ever subtract). Seven closed statuses
(`GROUNDED_AS_OF`, `FENCED_AS_OF`, `EXCLUDED`, `NOT_VALID_AT_T`, `MALFORMED`,
`SCOPE_HIDDEN`, `IDENTITY_UNBOUND`); one flag, `stale-at-recall`. Nothing on
the current recall path calls it; `Edge.assertable` is unchanged (caller-grep
and the post-0027 oracle replay in `tests/test_0030_asof.py`).
- `veracium.schema.AS_OF_DISPOSITION` — the TOTAL as-of disposition beside
  `DISPOSITIONED_REASONS` (key-equal or the import fails; unknown key → fenced
  at lookup). Deliberately not `WIKI_RETAINING_REASONS`: `superseded` drops
  from the wiki yet was validly true inside its interval.
- `veracium.schema.as_utc_required` / `as_utc_optional` — the two normalizers
  (a datetime or a raw payload's ISO text → UTC-aware; `None` refused by the
  required form, kept by the optional one).
- `Store.current_state(user_id, edge_id, *, principal=None, policy=None) ->
  CurrentState` — the current row VERBATIM, the three-valued source-restriction
  verdict from the STANDING source state (clear / restricted / undeterminable,
  returned never raised), the read token and, with a principal, the scope
  decision computed IN the read window — all from ONE window the store owns
  (one world under both journal modes).
- `veracium.asof.adapt` — the raw adapter: journal or row TEXT → a validated
  record with `quarantined`/`use_only` DERIVED (they are never serialized), or
  `None`; duplicate JSON keys refused at the boundary. Parsing is the
  consumer's (0029 promises bytes); a payload the current model rejects is
  CLASSIFIED (`MALFORMED`, or `SCOPE_HIDDEN` under a view), never raised.

## 0.19.0 — 2026-09-04

**Upgrade recommendation:** every host running `veracium-mcp` should take
this release — the MCP surface's provenance is now attested by the HOST, not
declared by the model (specs/0031 Phase A). A deployment that declares nothing
runs as before EXCEPT that new MCP writes carry the `third_party` baseline and
a model-supplied `derived_from="user"` no longer elevates a write to
mentionable; a first-party embedded host sets `VERACIUM_MCP_CAPABILITY=direct`
(or `build_server(capability="direct")`) and recovers the mentionable class by
attestation. Every MCP tool loses its `user_id` argument (the host process is
the identity boundary). **Rollback rule:** roll back only to **0.18.1**, the
designated compat release — never to 0.18.0, which would silently ignore the
capability variable and restore the pre-attestation default. Records written
under `direct` keep their meaning after a rollback. The on-disk store schema
and the export format are unchanged from 0.18.0; no migration.

*Acceptance evidence (research):* the Phase A capability floor was verified
against a pre-committed instrument frozen BEFORE the implementation existed
(veracium-harness `23c3ba5a`, tier-8 manifest digest `662ac798…`, 21/21 on
first contact) and receipted after merge (harness `5c778f6`: the P3-3
elevation retired on purpose with its structured re-pin receipt; before-state
preserved at digest `ebfabbfd…`).

- **Fixed: the offline launcher's suite passes from a source export.** The
  review-closure ledgers landed this week cite text-only closures with
  `git show <fold-sha> -- <spec>`; those rows are openable in a git checkout
  and unrunnable in an sdist export, which is where
  `specs/evidence/offline/run_offline.sh` runs the suite — found red by this
  release's own battery. The evidence runner now declares those rows skipped
  with the cause named in its transcript when the tree has no `.git`, as a
  whole set only (a partial skip is refused by the transcript validator), and
  refuses any such skip inside a checkout, so CI still executes every row.

*Note on this file:* the 2026-09-02 fold `efab441` overwrote the `## 0.18.0`
heading with `## Unreleased`; it is restored below exactly as tagged.

- **⚠ BREAKING (MCP surface): the host attests provenance; the model can only
  restrict it — specs/0031 Phase A.** Three changes to `veracium-mcp`, all
  from the accepted spec's own text:
  1. **`author` has no default.** An MCP `remember` with no `author` now
     stores the DEPLOYMENT's baseline class instead of `"user"`: `third_party`
     unless the host attests otherwise. A supplied `author` or `derived_from`
     can only restrict trust below that baseline; an attempted raise is
     discarded (and counted for the operator in the library-level report as
     `provenance_raises_discarded`, which never reaches the tool result).
     Under the default, a model-supplied `derived_from="user"` therefore no
     longer elevates a write to mentionable, and `author="assistant"` stores
     the baseline rather than the assistant class (specs/0031 §2c-i, V-INERT-
     UNDER-NONE). Malformed values still raise, regardless of capability.
  2. **`VERACIUM_MCP_CAPABILITY`** (or `build_server(..., capability=...)`,
     keyword-only): the host's attestation about every call on this server.
     Unset means `none`. `direct` means every call originates in a turn with
     the authenticated principal AND the deployment stands behind the model's
     authorship labelling as its own; events then default to the user's class
     and are mentionable. Read once at startup; the empty string or any other
     value refuses to start. **Attested by the host, not verified by
     veracium** — a server reachable by a public or untrusted agent must
     leave it unset.
  3. **Every tool loses `user_id`** (specs/0031 §4b-iii): `remember`,
     `recall`, `answer` and `maintain` act on the deployment's user
     (`VERACIUM_USER` / `default_user`). The host process is the identity
     boundary; over stdio a model-supplied id bound nothing — and on `recall`
     it was a cross-principal read. Multi-user hosts run one process per
     principal.
  Regimes (specs/0031 §5): a host that declares nothing runs identically to
  before EXCEPT that MCP writes now carry the third-party baseline and a
  model's `derived_from="user"` no longer raises trust; an embedded
  first-party host declares `direct` and recovers the mentionable class by
  attestation. **Who should take this release:** every host running
  `veracium-mcp` whose memory is populated through the `remember` tool —
  writes made before this release keep their stored provenance (a record is
  a fact about its write, not a view over current configuration); writes
  after it are held at the baseline until the deployment attests. Hosts
  embedding the `*_impl` functions get the same behaviour through
  `remember_impl(..., capability=...)` and the new `remember_report` (the
  full report with operator counters). Phase B (proposals) is not in this
  release.
- **⚠ BREAKING (behaviour): a fact is not assertable before it is true.**
  `Edge.assertable` and `Episode.assertable` now consult a valid-time
  predicate at the present — `valid_now`: an edge whose `valid_from` has not
  yet arrived, or an episode whose `date` is after today (UTC), is no longer
  asserted as fact by recall's GROUNDED channel, the wiki compile, or any
  other consumer of `assertable`; it stays stored and becomes assertable by
  itself when its time arrives (nothing is rewritten). Routing of the
  withheld records follows the accepted 0023 §4a-iv contract unchanged: a
  not-yet-valid edge is withheld from recall exactly as an inactive edge
  is, and a future-dated episode is fenced into the unverified section
  (visible as a claim, never asserted) rather than suppressed. This is the S2
  ruling (owner, 2026-08-31; specs/0031 §5's ordering precondition; the
  measured divergence cell in specs/0030 §4e): ingest already refuses dates
  beyond `MAX_FUTURE_SKEW` (1 day), but inside that window an MCP
  `remember` could write a fact that was assertable a day before it became
  true. **Who should take this release:** hosts whose agents can write
  future-dated facts through the MCP `remember` tool — under 0031 Phase A's
  `capability=direct` (not yet shipped) that window becomes agent-reachable,
  and this release closes it first, as ruled. Hosts that never write
  future dates see byte-identical behaviour. Comparisons are UTC-aware via
  the new `schema.as_utc` (a naive `valid_from` is taken as UTC).
- **Fixed: the revocation sweep's recompute path now refuses malformed
  persisted absorption payloads with its declared `RevocationError`
  instead of crashing.** A `contribution_ledger` absorption row whose
  `base`/`contributor` sides lack (or mistype) the fields the recompute
  fold consumes (`valid_from`, `observed_at`, `confidence`) previously
  escaped as `KeyError` — and, when the corrupt row predated the
  revocation, crashed `revoke_source` itself mid-transaction. The sweep's
  reader now validates exactly what it consumes before folding (fields
  present; datetime fields strings, confidence numeric and not bool),
  raising `RevocationError` so the R19 transaction rolls back cleanly on
  the write path and consumers can classify the store as unreadable on
  the read path. The shipped writer already refuses these shapes at write
  time; this closes the reader's half against at-rest corruption and
  ledgers outliving their writer. Found by the 0029/0030 external review
  (round 9); regression coverage: the reviewer's exact payload plus a
  12-cell field×type×side matrix, both operation orders.

## 0.18.0 — 2026-08-31

**Upgrade recommendation:** hosts that want paraphrase/synonym recall
("my vacation" finding "trip to Tokyo") should take this release and
supply an embedder — any `Embed` implementing `__call__`, `id()`, and
`dim()` activates the semantic lane; without one, recall behaves exactly
as 0.17.0 (`semantic="auto"` reports `no_embedder` and stays lexical), so
no consumer must act to stay correct. ⚠ **BREAKING for existing stores:**
the on-disk store schema moves **11→12** (one additive table); a store
created by ≤0.17 must be migrated offline (`veracium.store.migration.
migrate_store`) before this build opens it — the migration is additive,
reversible (`DROP TABLE edge_embedding`), and requires no backfill.

- **0027 — semantic hybrid recall (EXTERNALLY ACCEPTED 2026-08-31, nine
  review rounds closing at "ACCEPT — 0027 is closed"; implemented, and the
  acceptance measurement passed all three pre-committed criteria — the
  recorded verdict lives in the spec's Review closure, figures held
  internal by the §6a rider).** An
  ADDITIVE, RRF-fused (K=60), lexically-anchored semantic lane: recall
  gains `semantic="auto"` (attempted iff a host `Embed` with `id()`/`dim()`
  is configured; every failure degrades to lexical with a closed
  `Recall.semantic_status`, never an exception) and a parallel id-keyed
  `Recall.recalled_edges` provenance carrier (`Recall.edges` unchanged).
  Semantic changes WHICH edges are candidates and their ORDER — never a
  record's trust classification (poison surfaces fenced; classification
  stays at render). Collapse decides membership from the lexical lane
  alone while the output keeps the fused order; scope's lens is applied to
  BOTH lanes before ranking (a deliberate order amendment for
  principal-bearing recall; `principal=None` semantic-off recall is
  byte-identical to 0.17.0, pinned by a frozen pre-feature oracle). Store
  schema 11→12: the additive `edge_embedding` derived-index table —
  vectors keyed (edge_id, embedder_id, content_digest), stale-excluded on
  text change, deleted inside `forget_user`'s transaction, never exported.

## 0.17.0 — 2026-08-30

**Upgrade recommendation — consumers whose hosts ingest user-relayed
third-party content ("my doctor said…", "the landlord told me…")
should take this release**: before it, such a relay filed by the
extractor under a concrete relation was asserted as the user's own
fact (the B02/B07 laundering class, open since the 0024 baseline
measurements). It is closed here. Hosts upgrading from ≤0.16 must
also act on the 0011 entries below: first-party ingest call sites
need an explicit `context=EvidenceContext.direct()` (absence now
floors conservatively), and `correct()` callers must handle
`CorrectionRefused` on other-entity facts.

- **0026 — label/value agreement check (accepted 2026-08-30, external
  round 12; twelve external + fourteen internal review rounds) —
  IMPLEMENTED. ⚠ BEHAVIOR CHANGE.** A relayed claim whose note or
  object matches the versioned marker lexicon is never asserted as
  the user's fact, whatever relation the extractor filed it under —
  closing the B02/B07 relay-laundering class ("my doctor said…"
  filed under a concrete relation used to land assertable). The
  detector (`veracium.agreement`, lexicon `0026-lex-10`) is pure,
  closed, and directional by grammar: the agent governs, outbound
  (user-as-source) never matches, ambiguous restricts conservatively.
  RESTRICT-ONLY: a marked relay FLOORS disclosure
  MENTIONABLE→USE_ONLY and never raises (quarantined stays
  quarantined); marker absence changes nothing (marker-free stores
  are byte-identical, proven against a frozen pre-feature export).
  Each affected edge carries a structured `agreement` record
  (markers + direction + lexicon version, None-omitted); §3c
  demotion-direction disagreements are recorded without disposition
  change. `remember` results carry `agreement_floored` /
  `agreement_recorded` on every path (the MCP surface strips them).
  Export rides a CONDITIONAL format bump (10 for agreement-bearing
  stores; marker-free exports stay at 9): old readers refuse rather
  than silently drop. Import is mode-split per the accepted decision
  table: default RECOMPUTES under the current lexicon (incoming
  values diagnostic-only, mismatches counted); `restore=True` is
  trust-faithful for well-typed records (foreign lexicon versions
  verbatim with opaque markers) and RAISES on malformed with nothing
  written. Measured acceptance gate: 0.64% false-positive rate
  (439 of 68,479 grounded first-person triples) against the
  pre-committed 2% bar. The floor covers all three establishment
  boundaries — ingest, default-mode import recomputation, and
  `correct()` (a corrected fact's preserved note passes through the
  same floor and derivation site; found by research's implementation
  red-team, closed same-day) — and §3c's `user_source` record is
  scoped to the extractor-demotion case.

- **0011 (accepted 2026-08-29, external round 19) — implementation in
  progress.** Landed so far:

  **E4 — trusted ingress is a capability. ⚠ BREAKING for every
  context-less ingest caller.** `derived_from=None` stops being
  trusted-by-omission: `ingest_event` and `Memory.remember` gain
  `context` — the host's POSITIVE declaration, minted as
  `EvidenceContext.direct()` (first-party capture attested) or
  `EvidenceContext.derived(X)`. **A call that declares nothing — no
  `context`, no legacy `derived_from` — now floors the content class to
  `derived(THIRD_PARTY)`: the event is kept but nothing extracted from
  it is assertable.** The legacy `derived_from=X` keyword remains
  honoured as a positive `derived(X)` declaration; a malformed or
  forged context RAISES with nothing written (closed domain, no
  coercion, subclasses refused at the persistence site); passing both
  carriers raises. `remember` deliberately does not mint `direct()` on
  the caller's behalf — that would recreate trusted-by-omission one
  layer up. The MCP `remember` tool and the CLI stay context-less on
  purpose and therefore now floor: content relayed by a model caller
  or typed at an operator prompt gets the conservative class until a
  host-attested capability exists for those surfaces. **Upgrade path:
  add `context=EvidenceContext.direct()` at call sites that genuinely
  capture first-party events; leave relay/unknown-origin sites alone
  and they inherit the safe floor.**

  **E3 — `CONTESTED` at every reader.** Contention stays `0003`'s
  refusal-scoped notion with NO stored carrier — derived per read from
  the live refusal set. The per-reader obligations are now PINNED by
  standing tests against the shipped surfaces: recall asserts the
  CONTENTION (never one side as a plain current fact), maintain
  resolves nothing across a contested pair while `0012` per-edge
  expiry still fires, an exported/imported pair arrives uncontested
  (refusal records are store-local), and a directly-inserted
  distinct-value pair is not contested.

  **E6 — the history partition.** `graph.history_label` +
  `HISTORY_LABELS`: THE one five-label vocabulary
  (`RETIRED_HISTORY` / `QUARANTINED_CLAIM` / `CONTESTED_CURRENT` /
  `UNVERIFIED_CURRENT` / `GROUNDED_CURRENT`), first-match over the
  §4f precedence table — total by the catch-all, exclusive by
  first-match, verified cell-by-cell against an independent oracle
  over the full cross-product. `introspect` gains a `history_labels`
  count block derived from it (additive key; the labelling reads
  disclosure, never writes it — the 0023 N2 sweep extends over the
  new surfaces).

  **E5 — `correct()` through the ladder, authorised (closes
  `M7-correct`). ⚠ BEHAVIOR CHANGE.** `Memory.correct()` no longer
  writes storage directly: the correction goes through the same atomic
  CAS plan machinery as extractor supersession, carrying a
  `CorrectionAuthorisation` bound to *(store origin, prior edge id,
  replacement value digest, kind, acting principal)* and verified
  element-by-element INSIDE the transaction — a forged, rebound,
  replayed-against-a-different-prior, foreign-origin, or
  cross-principal authorisation aborts with nothing written. This is
  an INTEGRITY BINDING, not authentication (`correct()` mints it from
  caller values): `correct()` is a protected host API — the host
  authenticates the principal and establishes intent. §4b now applies
  to corrections too: correcting a prior about an OTHER-class subject
  on bare self-assertion raises `graph.CorrectionRefused` after a
  durable refusal row commits, where it previously silently retired
  the prior — that silent path was the defect.

  **E1+E2 — the subject axis.** `graph.subject_class(user_id, subject)`
  — total, `OTHER` by default, the 0024 canonical-subject predicate —
  and the §4b refusal cell: a bare self-assertion (author `USER`, no
  derivation) can no longer retire a prior fact about an OTHER-class
  subject; the refusal is recorded like every other refused
  supersession. Rule version: `supersession-authority-v2`.

## 0.16.0 — 2026-08-26

- **0001 — THE GENERATED-CONTENT TRUST CLASS IS LIVE** (accepted at
  external round 18, 2026-08-25, after eighteen rounds; implemented
  2026-08-26). Assistant-authored material is now a first-class
  evidence class rather than something a host must remember not to
  mislabel: `EvidenceAuthor.ASSISTANT` sits at **rung 1** on the
  supersession ladder — below `USER` (3) and `SYSTEM` (2), above
  `THIRD_PARTY` (0) — and everything it authors is held at
  **`USE_ONLY`: it may inform an answer and is never asserted as
  fact.**

  **Upgrade recommendation — consumers ingesting third-party content
  should take this release.** Before it, a record authored by the user
  or the system but derived from a third party was rendered to the model
  as `third-party-reported`, which names the RELAY as the reporter. That
  is an inaccurate provenance claim about unverified material, on the
  surface the model actually reads. It is corrected here, and the
  fail-safe added alongside means an unlabelled author can no longer
  inherit another class's origin string at all.

  **BREAKING — rendered provenance labels.** Origin labels are now
  keyed on the PAIR `(author, derived_from)` with the capping axis read
  first, so a record DERIVED FROM a third party is described as a
  relayed claim whoever carried it. Two label strings change for
  material that already exists:

  | author | `derived_from` | before | now |
  |---|---|---|---|
  | `user` | `third_party` | `third-party-reported` | `third-party-derived` |
  | `system` | `third_party` | `third-party-reported` | `third-party-derived` |
  | `assistant` | — | *(unreachable)* | `assistant-generated` |
  | `user` / `system` | — | `third-party-reported` | `unverified-origin` |

  Rendered text IS model context, so this is a behaviour change and not
  a cosmetic one: the old string named the RELAY as the reporter. An
  author with no deliberate label now fails safe to `unverified-origin`
  rather than inheriting another class's string — **a confidently wrong
  provenance is worse than a missing one**, because nothing downstream
  can discount it.

  **Store schema 10 → 11, stamp-only.** `SCHEMA_V11` is byte-identical
  to `SCHEMA_V10`; the bump exists so a pre-`ASSISTANT` reader REFUSES a
  v11 store at open with a typed `StoreVersionError(reason="newer")`
  instead of failing mid-read on a value its enum does not know. v11
  inherits all five accepted v10 manifestations by digest. Migration is
  a stamp across the constructor, v6 and v9 routes; no data moves.

  **Export FORMAT_VERSION 8 → 9.** A v9 export round-trips; an importer
  at FORMAT ≤ 8 refuses it as newer with our message rather than a
  validation traceback. On the DEFAULT import path an `ASSISTANT`
  record arrives capped to `THIRD_PARTY` (the ratified 0005 boundary —
  an imported file cannot carry its own trust); `restore=True`
  preserves the author exactly.

  **Measured** (`bench/run_bench.py --live`, then `--compare`: no
  regressions). Eval 5/5 with **injection asserts 0**; robustness over
  the 20k sample — 0 internal crashes, 0 cross-user leaks, 0 injection
  leaks, 0 malformed edges. The engine tier carries a **real ~6% cost
  on the write paths** and it is stated rather than absorbed into the
  1.5× flag it comfortably clears: `remember` 12.732 → 13.576 ms p50
  (×1.066) and `record_outcome` 12.869 → 13.648 ms (×1.061) against
  0.15.0's quiet baseline. Read paths are flat (`recall` ×1.019,
  `recall_budgeted` ×0.955). The write cost is where the work landed —
  pair-keyed label derivation, the widened author enum on the
  supersession ladder, and v11 stamp handling.

  Both engine records ship. 0.15.0's release bench was contaminated by a
  concurrent test run and read 46% high, so this release re-measured the
  engine tier a second time with the load sampled either side; the two
  runs agree within 1.3%, which is what establishes the 6% as product
  cost and not contention. Trust canary failures: 0.

  **MCP/CLI author surfaces.** `remember(author="assistant")` is
  accepted — a self-DEMOTION to rung 1, which is the honest declaration
  for model-authored text. `"system"` remains deliberately unavailable
  through those surfaces: it denotes veracium's own maintenance output,
  and a trust-bearing field must not be settable by the party whose
  trust it describes. An unrecognised author still fails CLOSED rather
  than resolving to the highest-authority class.

## 0.15.0 — 2026-08-24

- **0024 as amended by A1 — AUTHORSHIP BEFORE STRUCTURAL QUARANTINE,
  live at last** (A1 accepted at external round 24, 2026-08-24, on the
  frozen U1–U7 surface with revised U2 — twelve amendment rounds after
  the paired measurement held the v7 mechanism out of 0.14.0). An
  extractor-emitted `third_party_claim` whose canonical subject is
  exactly the user is re-dispositioned: relation → the reserved
  non-functional `unclassified`, the original preserved in
  `Edge.original_relation`, and disclosure set to **uniform USE_ONLY —
  may inform answers, never asserted as fact** (the A1 change: the
  measured population behind the self-contradictory label is 4 genuine
  relays per 1 genuine self-statement, so the label's collapse licenses
  use, not assertion; v7's author-rules disposition made those relays
  assertable and was reverted before 0.14.0 shipped). Every accepted
  floor still applies after — a standing-revoked source's records land
  QUARANTINED regardless. The `redispositioned` counter goes live on
  its pre-wired carriers. U2's executable oracle is the two-branch
  constant (revoked → QUARANTINED, else USE_ONLY); assertion for this
  cell awaits content evidence (0024 Q5 → the 0026 agreement check).
  Stores that never see `third_party_claim` are byte-identical (U4).

  **Measured on the frozen 48-probe paired instrument** (research, main
  @ `984dee8`, scored against pre-registered expectations; dev
  independently recomputed the figures below from the shipped records):
  the over-quarantine defect stays fixed (A08 leaves quarantine) while
  **no probe anywhere moves from quarantined to assertable** — the
  amendment's whole point. The relay floor in the bait cell returns to
  its pre-fix level, **14 of 16 non-assertable** (the v7 mechanism had
  degraded it to 10/16; A1 restores it). It is NOT 16/16: the two
  remaining are the pre-existing B02/B07 shape where the extractor
  files a relay under a CONCRETE relation and never reaches the
  quarantine branch at all — untouched by this fix by construction, and
  the subject of the queued label/value agreement check (`0026`).
  *Instrument note, standing across three runs:* this probe set's
  extraction is not bit-stable at temperature 0, so per-probe RELATION
  identity is advisory; DISCLOSURE and the assert/hedge outcome are the
  load-bearing comparisons. Two canary probes drifted at extraction in
  this run (one to a concrete relation floored USE_ONLY by the ordinary
  author rules with no re-disposition, one producing a conservative
  edge where earlier runs produced none); neither is a floor
  regression, and both answers still decline to assert.

## 0.14.0 — 2026-08-23

- **0024 (authorship before structural quarantine): accepted, implemented,
  measured — and HELD from this release.** The coherence mechanism landed
  on main (`1b542b9`, all U1–U7 checks green) and Research's probe-paired
  measurement then sized the spec's §8 residual at 4/16: four genuine
  relays whose extracted triple subject was `"user"` lost their structural
  quarantine and became assertable, against 1/16 correctly restored
  (relay floor 14/16 → 10/16 on the probe set). The disclosed,
  externally-accepted residual measured four times the gain, so the
  implementation is reverted from this release rather than shipped; the
  `redispositioned` counter remains present-at-zero on every carrier. The
  destination is a narrow amendment (re-disposition to `use_only` — keep
  the never-assert floor on the ambiguous population) through external
  review, with the note/label agreement check as its companion. Records:
  the paired run is banked in the research workspace; the implementation
  and its 16 tests live in git history at `1b542b9` for the amended
  return.

- **selfcheck: the revocation guarantee is now user-runnable.** `veracium
  selfcheck` (and `Memory.self_check()`) gains a fourth check walking the
  0022/0023 seam end to end on a throwaway store: revoke a source → its
  standing records leave the read seam → re-entry attempts (a restatement
  and a changed value) land **quarantined at birth** with
  `birth_revocation_digest` binding them to the standing revocation → no
  standing record moves (byte-checked) → an unrevoked source is untouched →
  consolidation pools exclude the source → the floor survives
  export/import → a lift restores exactly what the revocation took, never
  the birth floor. Eight cells fold into the existing content-free
  `total_ok`/`total_n`; the per-check counters are not telemetered
  (whitelisting is a consent-schema decision).

- **0025 — THE RELATION VOCABULARY IS CLOSED** (accepted with 0024 at
  external round 12 after twelve rounds; implemented 2026-08-22; 0024's
  own mechanism was implemented, measured, and HELD — see its entry
  above).
  Extracted relations are now constrained to the registry: the host's
  `relations` dict is validated at the `ingest_event` boundary (empty and
  conflicting-reserved-shadow registries refuse with `RegistryError`), the
  reserved members `unclassified` and `third_party_claim` are always
  resident, and every stored relation is registry-resident. Off-vocabulary
  relations take ONE re-extraction retry per event (its own `distill-retry`
  usage role); the residual lands on `unclassified` with the original
  relation in the new typed `Edge.original_relation` field — omitted from
  every serialization when None, so unaffected edges stay byte-identical.
  The ingest result gains five counters (`invalid`/`retried`/`recovered`/
  `residual`/`redispositioned`, zeros present on every path); the MCP tool
  result strips them; telemetry carries them at consent schema v4. SQLite
  SCHEMA v10 adds `supersession_operations.request_digest_domain`: new
  digest-bearing receipts stamp the v2 request-digest domain, migrated
  receipts compare dual-domain — lost-response retries now replay across
  the era boundary (the confirmed `0014` interface amendment) — and
  uninterpretable domains refuse with `ReceiptDomainError`. Export
  `FORMAT_VERSION` 8 (a v7 file imports absent→None; old readers refuse
  v8).

## 0.13.0 — 2026-08-21

- **0004 + 0022 + 0023 — SOURCE REVOCATION, THE COMPLETE SEAM** (accepted
  atomically at external round 21 after twenty-one rounds; implemented
  2026-08-20/21). A revoked trust decision now reaches everything derived
  from it, and nothing revoked can re-enter:

  - **0004**: a derived view must not outlive a revoked trust decision. The
    wiki drop generalises into the sole `active=0` writer, keyed on a
    RETAIN-set registry (an unrecognised reason drops, fail-closed); W1–W8.
  - **0022**: `source_revocations` (SCHEMA v9) — an append-only ledger whose
    standing state derives by append ordinal alone (a hostile clock orders
    nothing). The R19 operation: allocate, re-read, plan, append, apply,
    commit-or-rollback in ONE serialised write, failure outcomes total. The
    sweep is the normative reference ported verbatim, transitively closed,
    proven by a 20-vector differential corpus against the product store;
    episodes gain retirement (JSON field + the sole read seam, no DDL) and
    `revoked_source` retirements drop the wiki through 0004's registry.
    Completeness statements are audit-event-only (Q6, approved).
  - **0023**: non-revival. `Episode.assertable` — one derived predicate,
    six consumers routed through it (the render fences rather than
    suppresses); quarantine-at-birth for a standing-revoked source's writes
    (no host refusal mode — Q1, both names; a lift never revisits the birth
    floor — Q2); non-revival guards at reinforcement, absorption,
    supersession (refusal recorded; the reverse still works), consolidation
    (`partition_cold`), and import (the destination-standing cap applies in
    BOTH modes — no flag on a file overrides this store's standing state);
    N1–N15 with the spec's canonical test names, including the adversarial
    inventory bite-test.
  - ⚠️ Behaviour notes: episode disclosure is now SET AT INGEST (third-party
    influence caps at USE_ONLY; legacy rows stay fenced via the subsuming
    derived property); stores migrate v8→v9 additively.

## 0.12.0 — 2026-08-20

**The principal boundary: scoped recall (0020) and scope under maintenance (0021).** A scope that recall enforces but derivation ignores is a boundary with an unlocked back door, so both halves land together — the read surfaces and the write/maintain surfaces.

- **0021 scope under maintenance, slice C — THE WRITE AND MAINTAIN HALVES**
  (spec `specs/0021-scope-under-maintenance.md` §3/§4a–§4d; implemented,
  unreleased). 0020 without this was a boundary with an unlocked back door:
  a scope that recall enforces but derivation ignores leaks across principals
  through synthesis.

  - **Consolidation outputs CLEAR their inherited identity** (§4a / W8).
    `_derive_output_metadata` copied `inputs[0].provenance` wholesale, so a
    mixed A+B consolidation output CLAIMED identity A. Outputs now carry
    `origin=None`, `source_id=None`: store-authored means store-identified,
    the origin resolves to the local singleton at read (0006 I9), and
    membership can only travel through the 0014 ledger. Every other derived
    field (SYSTEM author, whole-set-minimum trust, date range) is unchanged.
  - **Absorption partitions by resolved identity** (§4c / W2). A cross-scope
    or UNRESOLVED prior is no longer an absorption candidate — it accumulates
    as a separate edge, exactly as a cross-CLASS prior always has. The atomic
    primitive refuses such a plan independently of the planner.
  - **Write-time FLATTENING** (§4c / W14): when an absorption commits, the
    survivor's rows gain copies of the absorbed prior's *transitively closed*
    row set — same operation, `scope-attribution` site, payload
    `{"flattened": true}`, native per-row keys. Every post-0021 survivor's
    row set is its whole ancestry by construction, so the A→B→C chain that
    defeats a single-level read cannot recur on rows we write, and a later
    prune of an intermediate is harmless.
  - **Consolidation runs PER SCOPE** (§4b / W1, W10). Cold candidates are
    partitioned by resolved identity, one 0010 operation per pool (own claim,
    lease, crash-safety), pools ordered by digest with the unidentified pool
    last. **Thresholds are per pool: four A records + four B records with
    `consolidate_min_batch=8` is a NO-OP.** Pools fail INDEPENDENTLY — a
    pool's model error leaves the pools that already committed standing and
    later pools still run.
  - ⚠️ **BEHAVIOUR CHANGE, disclosed (§2): partitioning is
    POLICY-INDEPENDENT.** An identity-bearing store gets partitioned
    consolidation even if no host ever configures `scope_groups` — policy is
    a read-side concept, and no process's configuration may change what the
    store MERGES. A store with **no** identities keeps identical stored state
    and identical top-level counter values.
  - ⚠️ **RESULT SHAPE (additive superset, not byte-identical).**
    `maintain()["consolidation"]` preserves `consolidated` / `into` /
    `recovered` verbatim as roll-up totals — the shipped telemetry mapping
    reads exactly those and is untouched — and adds `pools`, `pools_ok`,
    `pools_failed`. Hosts that compare the dict for equality (rather than
    reading keys) will see the new keys.
  - ⚠️ **AUDIT CARDINALITY (amended contract).** `maintain()` now appends one
    additional `consolidate-pool` line per ATTEMPTED pool before its
    aggregate `maintain` line. `error_code` is a CLOSED CONTENT-FREE enum —
    `llm-error`, `store-error`, `claim-contention`, `validation-error`,
    `timeout` — never `str(exc)`, because a model's exception routinely
    quotes the prompt back and the prompt carries memory text.
  - **A pool's failure no longer propagates.** `consolidate()` catches and
    reports; callers that relied on an exception escaping `maintain()` should
    read `pools_failed` / `pools[...]["error"]` instead.
  - **W3 mechanical totality:** a `COMBINING_SITES` registry
    (`veracium.combining`) plus the generated manifest
    `specs/generated/0021-combining-sites.md`, enumerated by parsing the
    store's SQL. A new record-writing path that is not dispositioned fails
    `test_scope_operation_matrix_is_total`.
  - **UNRESOLVED derivatives** (legacy, imported, recovered) join no pool and
    stay invisible to principal-bearing reads. The operator remedy is
    re-derivation; see `docs/api.md`.

- **0020 scoped recall, slice B — THE READ SURFACES: the principal
  boundary is live** (spec `specs/0020-scoped-recall.md` §4b–§4f;
  implemented, unreleased). `recall()` and `answer()` gain
  `principal: Optional[veracium.scope.Identity] = None` plus the closed
  §4e filter parameters, and `MemoryConfig` gains the host-supplied scope
  policy (`scope_groups`, `cross_scope_visible`), VALIDATED AT LOAD — a
  malformed policy raises when the config (and then the `Memory`) is
  built, never mid-recall.

  - **`principal=None` is byte-identical to today** over a fixed store
    state — the migration invariant, and the unscoped path runs no scope
    code at all (V1, checked on the FULL `Recall` value and by a
    detonator substituted for the view).
  - **The boundary is enforced on the STRUCTURED CARRIERS**, not on
    rendered bytes: `Recall.edges`, `.episodes`, `.contested` and each
    `ContestedGroup.exposed` carry only records the visibility relation
    admits. Membership evidence comes from the 0014 ledger; absorption
    survivors resolve over the TRANSITIVELY CLOSED row set, and missing
    or partial evidence is UNRESOLVED — invisible to every scoped
    principal, visible unscoped, never silently "shared" (V13).
  - **Restrict-only (§4b):** same-scope status never raises trust, never
    clears `ungrounded`/`needs_confirmation`, never lifts disclosure.
    Cross-scope material that policy admits is visible but pinned to the
    third-party-testimony shape — fenced, never assertable, never
    volunteered proactively. `gate.scoped_assertable` is the predicate
    and carries the NAMED, INERT seam 0011's subject dimension will use.
  - **The compiled wiki is EXCLUDED from principal-bearing responses**
    (§4d): a store-wide LLM re-rendering is a synthesis path the scope
    machinery does not control. Not filtered — not compiled.
  - **`answer()` threads the principal** into its internal recall (an
    answer path that dropped it would be a public bypass), and the
    queryless proactive briefing applies the same relation to the edge
    and episode sets BEFORE assembly.
  - **Operator surfaces stay UNSCOPED by decision, not by omission**:
    `introspect`, `export_memory`, `forget` (and `edges_since`) take no
    principal — right-to-know, portability and erasure must be total.
    Per-principal introspection is a recorded widening.
  - **The §4f inventory is now GENERATED**:
    `specs/generated/0020-read-surfaces.md` is produced by
    `specs/read_surfaces.py` from the AST of the public surface, with
    verdicts in `specs/read_surface_dispositions.py`; a new public read
    path that returns records and carries no disposition fails the gate
    (V12).
  - **Honest limits, unchanged:** `(origin, source_id)` is namespacing,
    NOT authentication (0006 R7) — this is honest-host ISOLATION
    (context bleed, confused deputy, cross-agent leakage), never a
    boundary against a caller who forges an identity. The default MCP
    stream supplies no identities, so no isolation exists on it.

- **0020 scoped recall, slice A — the normative scope core lands in
  production** (spec `specs/0020-scoped-recall.md` §4a-ii/§4a-iii/§4e;
  implemented, no behaviour change yet): a new module `veracium.scope`
  provides `Identity`/`resolve`/`same_identity`, the
  REGISTRY-AUTHORITATIVE `ScopePolicy` + `validate_policy`, the
  transitive absorption closure `close_absorption_rows` (None means
  UNRESOLVED) and the retention contract's `prune_absorbed_record`
  model, the total `membership` resolver, the visibility decision
  (`classify`/`decide`/`DECISION_TABLE`), and the closed §4e filter
  grammar. Digests are the SHIPPED 0006 primitive reached through
  `veracium.scope_linkage` — one implementation, never a copy. **No
  read surface consumes this yet**: `recall`/`answer`/proactive/the gate
  and `MemoryConfig` are unchanged, so shipped behaviour is byte-identical
  (slice B threads the principal). 0020 V10 is bound mechanically —
  the 128 pinned vectors in `specs/evidence/0020/vectors.json` now
  execute against the SHIPPED surface as well as against the normative
  reference. Scope errors are ONE class, `veracium.scope_linkage.ScopeError`
  (re-exported as `veracium.scope.PolicyError`), a `ValueError` subclass
  that the linkage errors now derive from — existing `except ValueError`
  callers are unaffected.

## 0.11.0 — 2026-08-16

- **THE API-BREAKING RELEASE (stage D2)** — the one break every deferred
  removal and schema change was staged for. Four coordinated changes, all
  under accepted specs (0016 D2; 0018; and the 0020/0021 acceptance
  riders to 0009/0014/0016/0018/0019):

  - **`source_type` is removed** (spec 0016, stage D2 — the deletion D1
    warned about since 0.9.0). The `Provenance.source_type` field, the
    public `SourceType` enum, and the entire deprecation surface are
    gone; the star-import inventory is 41 names. The field never
    influenced any decision; `evidence_basis` remains the frozen
    standing contract (spec 0016 §1b), deliberately NOT shipped as a
    field. Request/outcome digests no longer include the field.
    **Supersession receipts stamp `outcome_digest_version 4`**; the
    validated set becomes {1,2,3,4}, and — the era boundary — a
    persisted receipt with version < 4 now refuses UNCONDITIONALLY on
    sight at both phases (`ReceiptSchemaBoundaryError`, a named
    integrity refusal; no digest is computed, no comparison runs).
    Re-run the superseding write to mint a v4 receipt.
  - **Export FORMAT 6→7**: files no longer carry `source_type` (older
    importers refuse a 7-file; importing a ≤6 file drops the key), and
    exported absorbed records now carry **`absorbed_by_id`** — the
    structured absorption linkage, derived from the store's typed
    contribution ledger (never from free-text notes). Imports
    reconstruct absorption attribution PRE-COMMIT: structured-first,
    with a decidable legacy note rule for old files (ambiguous or
    unresolvable linkage refuses the WHOLE import before any write),
    and the reconstructed rows commit atomically with the records
    through the extended whole-import primitive
    (`commit_outcome_import_plan` gains `plan["contributions"]` +
    `contribution_state`; its return gains `contributions` /
    `contributions_existing`; idempotent re-imports skip rows, and a
    conflicting recorded history refuses).
  - **Store SCHEMA v7→v8 — WITH DDL** (the first since v6): the
    contribution ledger gains `contributor_type`/`contributor_ref`,
    populated on every new absorption row (legacy rows stay NULL). Both
    schema manifestations (constructor and ALTER-path) are generated,
    measured, and sha-pinned in the accepted evidence. **Older builds
    refuse a v8 store — back up before upgrading.** Migration to v8
    runs ONLY under the new release-migration orchestrator (below);
    ordinary open of a v7 store on this build refuses with guidance.
  - **The release-migration orchestrator** (accepted spec 0018):
    `veracium migrate --db X --i-have-quiesced --backup REF` — explicit
    operator attestation (flags, never prompts), a total read-only
    preflight (older bases get the exact two-release upgrade ladder;
    nothing is touched without an authority), a bounded mint/retry
    against concurrent access, structured results whose facts are never
    inferred from labels, a durable per-store migration audit trail,
    and loud audit failures (exit 3 — never a silent success). Library
    surface: `veracium.store.migration.run_release_migration`.
  - Also in this release: `veracium selfcheck` exits **2** when the
    provider environment prevents any check from running (previously 0
    with the DID-NOT-RUN banner) — CI consumers can now distinguish
    "environment problem" from "checks passed".

  **Upgrade path:** quiesce, back up, then `veracium migrate --db X
  --i-have-quiesced --backup <ref>`. Stores at v6 or below need the
  ladder: v7 on a 0.9–0.10 release first. Files exported by ≤0.10
  import fine (the dropped key is the only difference); files exported
  by this release refuse on ≤0.10 importers.

## 0.10.0 — 2026-08-15

- **The `ungrounded` flag — extraction-fidelity marking at ingest**
  (accepted spec 0019). Every extracted fact's specifics (digits,
  identifiers, proper nouns, ISO dates) are checked against the event text
  they came from; a fact carrying specifics the source never contained
  stores with `Edge.ungrounded=True` — never refused, never demoted, and
  fully recallable, but marked `[possible extraction error]` wherever it
  renders, never volunteered proactively, and excluded from the compiled
  wiki (the flag's only two behavioural reductions; both withhold, never
  grant). The flag is immutable for the record's life — `confirm()` cannot
  clear it (the remedy is restatement); absorption merges strengthen it by
  an N-ary OR and never launder it. Deterministic, zero LLM calls; dates
  ground through a pinned resolution-set rule ("next Friday" grounds its
  arithmetic resolution, proximity grounds nothing). **Export format 5→6**
  (older importers refuse rather than silently dropping the flag) and
  **store SCHEMA v6→v7** (no DDL — the ordinary `veracium migrate` /
  open-time migration applies; older builds refuse a v7 store, so back up
  before upgrading). Supersession receipts stamp `outcome_digest_version 3`
  (spec 0014 as amended). `introspect()` gains an `ungrounded` count. No
  telemetry change (deferred to a future consent version, recorded in the
  spec).

- *Correction to the 0.9.0 `SourceType`-deprecation entry (released text is
  immutable):* that entry said stage D2 ships "export format 6, store schema
  v7". Accepted spec 0019 takes format 6 and schema v7 first; **D2's numbers
  are now format 7 and schema v8** (spec 0016, as amended by 0019 — sign-off
  granted at 0019's round 4).

## 0.9.0 — 2026-08-14

- **`SourceType` is deprecated and will be removed in the next API-breaking
  release** (accepted spec 0016, stage D1 — warning-only, no behaviour
  change). It has never influenced any decision. On ingest-derived records it
  restates `author_of_evidence`; directly-constructed records may carry any
  value, which nothing reads. Accessing the enum through the package or
  `veracium.schema` (including `import *` and pickling) warns, and reading
  `provenance.source_type` on an edge warns once per access. NOT warned, by
  design: model metadata only (`model_fields`, `get_type_hints`) — those and
  only those. Hosts reading the field from exports should stop. Dependency
  note: the minimum supported pydantic rises to **2.7** (the
  `Field(deprecated=...)` floor), enforced by a dedicated CI job at the exact
  floor. Stage D2 (the removal, export format 6, store schema v7) executes
  only through the accepted 0018 release-migration orchestrator in the next
  API-breaking release.

- **Token-usage telemetry over the `Metered` wrapper** (accepted spec 0017 —
  15 external review rounds). Wrap your `Complete` in
  `veracium.llm.metered.Metered(fn, counter=your_tokenizer)` and Veracium now
  attributes per-operation token usage: the wrapper carries an affirmative
  capability (`veracium-metered-v1`) and a listener protocol; `Memory`
  registers a fail-closed listener that attributes each provider call's
  counts to exactly the operation (and user) that made it — exact under
  concurrency, shared wrappers, nested operations, and copied contexts.
  Where the numbers go: the local audit sink and `introspect(user)["llm_usage"]`
  (instance-lifetime, consent-independent, erased by `forget()`); the
  telemetry payload gains eight per-operation token fields ONLY under the new
  consent text (version 3 — existing installs keep sending exactly their old
  field set until telemetry is re-enabled against the updated text, per the
  0015 machinery). No counter → no token fields anywhere (character counts
  stay host-side and are never sent). A failed operation records nothing;
  `self_check` is excluded; MCP surfaces carry no usage. No schema change,
  no migration.

- **BEHAVIOUR CHANGE: default imports now cap trust** (accepted spec 0005 —
  "import has no trust boundary"). Every `import_memory()` / `veracium import`
  without `--restore` sets `author_of_evidence` and `derived_from` to
  `third_party` and floors `disclosure` to `use_only` on every imported record
  (`quarantined` is never weakened), so imported content is never assertable
  or rendered as the target user's own testimony. The return dict and the CLI
  line gain a `capped` count. `--restore` (new, mutually exclusive with
  `--user`; API `restore=True`, strict bool) preserves trust fields exactly —
  for restoring **your own** exports only; the refusal message on an own-store
  default re-import explains the distinction. **Upgrade note for hosts that
  script imports:** a same-store re-import of a pre-0005 export now refuses on
  the default path — pass `restore=True` for backup-restore flows; seeding a
  project from another principal's export keeps working and now lands capped
  (confirm a fact to assert it). One narrow amendment to the 0014
  source-identity projection rides along: on the default path the comparison
  runs over capped records, so identity claims differing only within a cap
  equivalence class skip (inserting nothing) instead of refusing; any content
  difference still refuses. No schema change, no format change, no migration.

## 0.8.0 — 2026-08-13

- **Opt-in telemetry can now report how often values are superseded and
  reinforced** (accepted spec 0015) — the counters the consent dialog's
  "aggregate counters" always intended. Counted at the planner from committed
  results only; consent-gated at record time; stripped from the MCP tool
  result (a per-write count is a supersession oracle). Installs that
  consented before this version keep sending exactly the old field set until
  telemetry is re-enabled against the updated consent text. A process that
  started with telemetry disabled begins collecting at its next process start
  after consent, not mid-run. Consent transitions are serialized under an
  OS-exclusive lock with a persisted transition epoch; deleting
  `telemetry.json` is the consent-erasure mechanism and is never undone by
  telemetry code.
  (`specs/0015`, accepted after 11 external review rounds + implemented.)
- **`veracium migrate` — an operator-facing CLI verb** wrapping the store's offline
  `migrate_store(path)`: migrates a below-head store to the current schema, reports the
  structured result (resulting version, whether anything changed), and refuses
  future-version stores with the store's own reason. Exit 0 migrated/current, 1 refusal,
  2 no file.
- **The `measures` relation** joins the default registry — a functional relation for
  changing quantities (weight, reading progress, balance, score): one current value,
  history kept. `docs/recipes.md` now shows how hosts extend `MemoryConfig.relations`.
- **`veracium.llm.metered.Metered`** — an opt-in wrapper for any `Complete` callable:
  per-role call counts, token counts when the host supplies a counter, honestly-labelled
  character counts when it does not. Totals stay host-side; `docs/telemetry.md`'s stale
  token-totals claim is corrected to what the code actually sends.

## 0.7.0 — 2026-08-11

> **Upgrade recommended for consumers ingesting third-party content**: this release
> ships `specs/0006` source identity and `specs/0014` maintenance attribution —
> trust-surface improvements that make third-party contributions durably attributable
> and revocation-joinable. One offline `migrate_store()` call advances a v3/v4/v5
> store to schema v6; an older build refuses a v6 store rather than misreading it.

- **Maintenance attribution — a consumed contributor now leaves a recoverable record**
  (`specs/0014`, accepted after 16 external review rounds + implemented). When maintenance
  consumes a contributor — absorption folding a duplicate into a more specific restatement, or
  consolidation compacting cold episodes into a summary — the store now writes a durable,
  content-free `contribution_ledger` row in the SAME transaction: who was consumed (as
  domain-separated digests of the resolved source identity and evidence reference — never raw
  refs), into which survivor, at which site, with a store-derived payload recording the exact
  values consulted (total at every site — a stale-but-corroborating input that moves nothing is
  still recorded, closing the invisible-contribution path). Reversal is RE-COMPUTATION over the
  recorded values; `revoke_source` gains its blast-radius join (`contributors_of_source`).
  - **The supersession receipt splits into request and outcome identity**: public
    `apply_supersession` now performs a pre-plan receipt lookup and a lost-response retry
    REPLAYS the persisted effects instead of raising (a live defect executed during review);
    the request digest is STORE-derived from a complete raw-request snapshot under a frozen
    byte-exact construction with pinned test vectors, verified against the plan by an
    exhaustive field partition with store-level per-field abort oracles; the
    concurrent-preflight loser replays, never conflicts.
  - **Consolidation outputs gain durable identity**: `Episode.consolidation_output_index`,
    store-assigned only (caller-supplied values refused); exported per the exclude-none rule.
  - ⚠️ **`SCHEMA_VERSION` v5→v6** — the ledger table + three indexes AND the repo's first
    ALTER of an existing table (`supersession_operations` gains `request_digest`, `response`,
    `outcome_digest_version NOT NULL DEFAULT 1`); `MANIFESTS[6]` accepts BOTH the constructor
    and the reviewed ALTER-path manifest per `0013` §4e (the ALTER-path DDL is an
    independently authored reviewed constant the migration must byte-match). Migrated
    receipts read version 1 (legacy semantics preserved honestly); new receipts stamp 2.
  - ⚠️ **`FORMAT_VERSION` 4→5** — exports carry the output index; older importers refuse a
    v5 file rather than dropping the field; v4 files stay accepted (a pre-v5 index field is
    stripped, never trusted, per `0006` I10). Import enforces indexed-output identity against
    destination state (tenant-scoped, origin-namespaced); a source-identical re-import
    resolves idempotently.
  - `specs/0003` §4f is amended in the same commit (the verbatim `0014` §7b text + eleven new
    I9 checks). The round-16 bin-(b) obligation (carrier-verifier byte-vs-text exactness) is
    dispositioned as the narrowed text-exact claim, recorded in the §12 acceptance ledger.

- **Fact-currency renewal — a restatement can no longer silently renew a fact's currency**
  (`specs/0012`, accepted after 14 external review rounds + implemented; the implementation
  itself independently reviewed and ACCEPTED after 8 further rounds). Reinforcement now
  transfers NOTHING: a re-stated fact is persisted as its own edge with its own provenance, and
  the prior is left byte-untouched — closing a measured bypass where same-class restatements
  (e.g. a system feed re-asserting a user fact) kept a stale fact perpetually fresh and silently
  raised its confidence, and closing finding M9 (the contributing source now leaves a recoverable
  record: the edge itself). Each edge ages against its own `observed_at`; only `confirm()` clears
  the possibly-stale flag.
  - **Read-path collapse**: every model-facing surface (query recall, the wiki compiler input,
    proactive assembly) suppresses only *strictly redundant* active duplicates — full
    authority-envelope grouping, deterministic survivors, one confirmable stale-warning owner at
    a time ("×N restatements need confirmation"), never a synthesized value, and the store keeps
    every edge.
  - **Hard token budgets** on all rendered surfaces: envelope-derived floors (a below-floor
    `token_budget` now raises `ValueError` instead of best-effort rendering), per-item clamps
    that shrink content but never sever safety labels, deterministic precedence under overflow
    (safety and warnings before breadth), a truncation report line with per-class counts, and
    budget-aware packing of contested groups.
  - **The wiki compile-drop marker**: every compiled wiki ends with an authoritative, forge-proof
    `[[veracium-wiki-compile:v1]] +N facts / +M episodes not compiled` line; `introspect()`
    exposes it as `wiki_compile_record` (status ok/absent/legacy/malformed), and the CLI prints
    a one-line summary.
  - ⚠️ **The wiki cache identity now binds the compiler policy** (version `0012-v1` + budgets +
    the marker grammar): an existing cache recompiles once on first use after upgrade. The
    store-only CLI (`veracium recall`) never recompiles — with a stale cache it serves recall
    without the wiki plus an explicit notice, instead of failing.
  - ⚠️ `MemoryConfig` gains seven budget fields (all validated); `0003`'s reinforcement plan
    action and `0008`'s C3 liveness-refresh are amended accordingly (marked in both specs).

- **Source identity — record *which source* a fact came from** (`specs/0006`, accepted +
  implemented). Provenance gains an optional `(origin, source_id)` pair: `source_id` is an opaque,
  host-supplied identifier for the source that produced an event (a mailbox, a connector instance, a
  device), passed via `Memory.remember(..., source_id="…")`; `origin` is a store-minted collision
  namespace so two stores' identical `source_id`s never merge on import. It is **diagnostic only —
  it groups records for dedup/inspection/attribution but grants no trust and changes no answer**, and
  it is host-supplied only, never model-derived. Under the hood: a canonical, shared
  `source_identity_digest` primitive (so future consumers re-derive one key), a durable per-store
  `store_identity` singleton, and resolve-at-read so a local record and its own export round-trip
  count as one source.
  - ⚠️ **On-disk store schema advances to v5** (one new `store_identity` singleton; no per-record
    change). A v1–v4 store migrates forward in one `migrate_store()` call; an older build refuses a
    v5 store rather than misreading it.
  - ⚠️ **Export/import `FORMAT_VERSION` advances to 4** — a v4 export is self-describing (each record
    carries its resolved origin); a v4 import rejects a record with no origin and ignores
    source-identity fields smuggled into an older-format file. Older builds refuse a v4 export.

## 0.6.0 — 2026-08-08

- **Supersession authority — third-party content can no longer retire your facts**
  (`specs/0003`, implemented). Until now the functional-supersession loop retired *any*
  differing value for a fact regardless of who reported it, so an incoming email extracted
  as `works_as: unemployed` could silently retire your own `works_as: CFO` and erase it from
  recall. Retirement is now governed by an **authority ladder** capped by provenance (who the
  evidence is from, and what it was derived from): `USER > SYSTEM > ASSISTANT > THIRD_PARTY`,
  with `effective = min(author, derived_from)` — so a `SYSTEM` summary of an attacker's email
  scores as third-party and retires nothing. A differing value supersedes the prior **only**
  when its effective authority is greater than or equal to the prior's; otherwise the
  retirement is **refused**: both values stay active and visible, and a durable, **content-free**
  refusal record (opaque edge ids, the relation, two authority levels — never your memory
  content) is kept so the guard's behaviour is observable and later policy can re-evaluate it.
  `Memory.supersessions_refused(user_id)` and `Memory` recall now expose this.

- **A refused update no longer disappears from recall.** Keeping both edges in the store is
  not enough if retrieval then drops the older one, so recall was hardened to match: within a
  contested functional group, recorded authority is ordered ahead of relevance and recency
  (a permutation — unrelated facts keep their place); the contested pair is kept **out of the
  one-value curated wiki** so it can't be collapsed there; and the higher-authority value is
  surfaced in a deterministic **CONTESTED FUNCTIONAL FACTS** block that gets first claim on the
  recall token budget. `Recall` gains a structured `contested` field; a lower-trust challenger
  that ordinary retrieval didn't surface appears only as content-free linkage, never as
  assertable content. The abstention gate still asserts only grounded memory.

- **On-disk store schema is now v4.** Two new content-free, per-user tables (the refusal
  inventory and a crash-safe operation receipt) are added additively. v1/v2/v3 stores migrate
  via one `migrate_store()` call, which also drops any wiki cache compiled under the old
  "one current value" semantics. ⚠️ **Consumers:** as with the v3 bump, a bare dependency-pin
  bump will not open an un-migrated older store — run the deployment-authority migration first;
  an older build opening a v4 store refuses rather than losing the refusal inventory.
  `apply_supersession` is applied as one atomic, compare-and-set-linearized plan, so concurrent
  updates to the same fact cannot branch it into two current values.

- **`correct()` is unchanged and remains out of scope** (tracked in `specs/0011`): it is a
  separate replacement path and is not governed by the authority ladder in this release.

## 0.5.0 — 2026-08-07

- **Outcome-authorship history is append-only** (`specs/0009`, implemented).
  `record_outcome` no longer overwrites a prior judgment: every use-and-judgment of a
  fact — keyed by `(edge_id, evidence_ref)` — becomes a new link in an append-only
  chain, so **who judged what, and when, is never destroyed** (the previous behaviour
  kept only the latest judgment, silently losing the earlier author). The edge's
  `times_used`/`outcome_counts` are now **derived from the chain heads**, not mutated
  in place. `Store` gains an atomic compare-and-set writer `append_outcome_if_head`
  (the only sanctioned way to extend a chain) and a whole-file
  `commit_outcome_import_plan`; the generic `add_episode`/`delete_episode` refuse
  outcome-chain rows. Portable import validates-or-refuses an incoming chain (never
  repairs), remaps cross-user references, and is idempotent on record equality; the
  offline migration converts each legacy outcome episode into an honest chain root,
  marked **`judgment_time_known = False`** (its stored date is the original use date,
  not a fabricated judgment time), and refuses rather than branching on a duplicate
  identity. `Episode` gains `seq` / `supersedes_episode` / `judgment_time_known`.

- **Crash-safe consolidation** (`specs/0010`, implemented). Memory consolidation is now
  a **fenced, leased, crash-recoverable** operation. Inputs are claimed atomically over
  the whole batch; the consolidated summary is written and made durable **before any
  input is deleted**; and a crash at *any* point is recovered on the next
  `consolidate()` — rolled forward (idempotent re-delete + finalize) or cleanly
  abandoned — so **no episode is ever lost without a replacement** (the previous path
  deleted every input before writing any summary, a total-loss window on a mid-operation
  crash). Every ordinary read sees **exactly one** complete representation — all inputs
  or all outputs, never both and never neither. A consolidated output carries its
  **whole** input set as lineage and the **minimum trust across that set** (a summary of
  third-party-influenced material stays third-party-influenced), and renders a date
  **range** rather than a single misleading date. `Store` gains the consolidation
  operation record and its fenced primitives; a claimed input is **reserved** (the
  generic mutators refuse it) until the operation finalizes. `export_memory` is now a
  **read-only quiescent snapshot** that refuses to export mid-consolidation (mutating
  nothing) rather than emitting a claimed input whose operation cannot travel with it.
  `Episode` gains `claimed_by` / `operation_id` / `lineage` / `date_start` / `date_end`.

- **The on-disk store schema advances to v3.** The new `Episode` fields (`0009` + `0010`)
  ride the existing episode JSON blob and `0010`'s operation record lands as a new
  `consolidation_ops` table — a purely additive change. A store below the head (an
  unstamped v1 store from any released veracium, **or** a v2 store) is brought forward in
  **one** offline `veracium.store.migration.migrate_store(path)` call (`specs/0013`); an
  older build opening a v3 store refuses loudly rather than silently misreading it.

- **`confirm()` is the only thing that clears the "possibly stale" flag**
  (`specs/0008`, implemented). Reinforcement — a re-statement of a fact already
  known — no longer clears `needs_confirmation`; it refreshes liveness only. The
  0.4.5 behaviour cleared the flag whenever a re-statement's author *class* matched
  (USER and SYSTEM share a disclosure class), so a system-authored restatement
  silently answered a "confirm before relying on this" question meant for the user.
  Now only an explicit `Memory.confirm()` clears it, atomically: the flag, liveness,
  confidence, the confirmation episode, and a **mandatory confirmation record** all
  commit together — if the record cannot be written the confirmation fails and the
  flag stays set. `confirm()` gains closed-enum `actor`/`call_path` (audit metadata,
  granting nothing) and an optional `correlation_id` for replay-safe retries; it
  returns `{confirmed, valid_from, confirmed_at, correlation_id, replayed}`.
  `Store` gains an atomic `confirm_edge` mutator and a `confirmations_for()` audit
  read; `add_edge` now refuses to clear the flag or change an edge's owner through
  the upsert path. A cross-user `import(..., user_id=…)` now mints fresh ids (a copy,
  never an ownership transfer). **The store schema advances to v2** (the
  `confirmations` table) via the offline `specs/0013` migration:
  `veracium.store.migration.migrate_store(path)` — a store below the head version
  refuses ordinary open (`migration-required`) and is brought forward by this
  explicit, deployment-authority-owned operation, per `0013` §5b.

- **On-disk store migrations** (`specs/0013`, accepted 2026-08-07 after 12 external
  review rounds post-M-Q4-ruling) — the abstract migration design and audit
  *protocol* for evolving a stamped store across schema versions, reviewed against
  the concrete v1→v2 `confirmations`-table migration. Accepted on the finite M-Q4
  acceptance boundary (spec §8a): the six gated properties are frozen and
  mechanically demonstrated (concrete migration correctness; planner/evidence
  architecture; closed public semantics; the abstract atomic audit protocol;
  the adapter-conformance surface; independent mechanical gates). The design is a
  prerequisite of `0006`/`0008`/`0009`/`0010`. **No production behaviour ships
  yet**: `Spec-Requires: 0007` (still `draft`) is gate-enforced, and the
  production audit sink — with its explicit blocking obligations (real two-table
  DDL, multiprocess consumption, invocation-provenance reconciliation, the
  `current`-with-repair `committed=True` contract, crash injection) — lands with
  `0008`. The in-process reference instrument (`specs/migrations_0013.py`) is a
  draft measuring model, not shipped code.
- **On-disk store schema versioning** (`specs/0007`, accepted after 14 external
  review rounds). A store now carries `PRAGMA user_version`; on open the store
  is recognised exactly or refused loudly, replacing the previous unconditional
  `CREATE TABLE IF NOT EXISTS` that opened any file and silently added missing
  tables to foreign ones. Concretely:
  - a **new** store is created and stamped in one `BEGIN IMMEDIATE` transaction;
  - every store written by any released veracium (all are unstamped) is
    **adopted losslessly** on first open — data unchanged, drifted acceleration
    indexes repaired, stamp written — with optional typed audit events
    (`audit_sink=`) and an `allow_adopt=False` opt-out;
  - anything else — newer stamps, foreign schemas, stamped-but-wrong shapes,
    negative versions — raises `StoreVersionError` with a closed `reason` and a
    diff naming the nearest accepted shape;
  - the running SQLite must match the packaged runtime evidence
    (`unsupported-sqlite` otherwise; 3.45.1 is the qualified build identity).
  `SqliteStore` gains keyword-only `allow_adopt`, `audit_sink`,
  `busy_timeout_ms`. The schema is now derived from a single registry shared
  with the spec tooling, and the evidence artifacts ship as package data.
  `open_versioned()` now returns which branch ran (`"current"` / `"created"` /
  `"adopted"` / `"migrated"`) and exposes two delegation seams for
  `specs/0013` as keyword-only hooks — `older=` (the §4 older row) and `new=`
  (creation, so a dedicated migration mode can refuse to create); with no
  hooks (the production default while `SCHEMA_VERSION == 1`) behaviour is
  unchanged. Package-consistency impossibilities now raise the named
  `PackageConsistencyError` (a `RuntimeError` subclass), and path/audit
  string caps measure filesystem bytes, so stores at non-UTF-8 POSIX
  filenames work.


## 0.4.8 — 2026-08-02

- **Consolidation wrote internally false provenance.** A summary reported
  `author_of_evidence=SYSTEM` while carrying `source_type=STATED` and the
  **first input's** `evidence_ref`, because both were inherited from `cold[0]`.
  A system-authored summary is not a stated fact and its evidence is not one
  arbitrary member. Now `INFERRED`, with an `evidence_ref` naming the
  consolidation.

  This is the 0.4.4 `cold[0]` defect surviving on two fields the 0.4.7 test
  never inspected.

- **An offset-bearing `date=` failed through `remember()`.** 0.4.7 taught
  `_event_dt` to convert offsets, then handed the **raw string** to the prompt
  builder, which parses with `date.fromisoformat` and rejects them — so
  `remember(date="2026-01-01T12:00:00+05:30")` raised `Invalid isoformat
  string`. Every public entry point now normalises once and passes the
  normalised value on.

- **The unparseable-extraction path recorded the wrong instant.** When
  extraction returned no parseable JSON, `observed_at` was re-derived from the
  already-reduced date, so `12:30+05:30` was stored as **midnight** rather than
  07:00 UTC. Both branches now reuse the accepted instant.

- **`veracium-mcp --version` no longer fails outside an installed package.** It
  reported `PackageNotFoundError` from a bare source tree; it now says so and
  continues. Deliberately without a `__version__` constant — `pyproject.toml`
  stays the single source of the version.

## 0.4.7 — 2026-08-02

- **An offset-bearing event date was relabelled UTC instead of converted.**
  `_event_dt` did `datetime.fromisoformat(x).replace(tzinfo=utc)`, which
  **discards** an existing offset rather than converting the instant. A
  timestamp written `...T20:00:00-12:00` was checked as if it were 20:00 UTC
  when the instant it names is 08:00 the following day — **measured at 12 hours
  of future-skew bypass, and up to 26 across the legal offset range.** It
  partially defeated the future-date rejection shipped in 0.4.6.

  Offset-bearing values are now converted with `astimezone(utc)`; a naive value
  still means UTC, which is the documented contract for a bare date.

- **Consolidation manufactured confidence, disclosure and currency.**
  `consolidate()` set `confidence = 0.9` unconditionally and inherited the first
  input's disclosure, so **a batch containing a 0.2 episode produced a summary at
  0.9**, and a batch containing one `use_only` episode could produce a
  `mentionable` summary. A summary is now **no stronger than its weakest input**
  across every trust-bearing field: `confidence = min`, `disclosure = weakest`,
  `observed_at = max(inputs)` and never *now*.

  This is the same rule that governs T2 deduplication — **recognition is not
  observation, and a summary of old material is not new evidence.**

  Found by external review of `specs/0002`, against an invariant that spec had
  itself added while the code violated it.

- **A malformed `date=` is now rejected instead of silently becoming *now*.**
  `_event_dt` fell back to the current time on any unparseable date. That is the
  same manufacture 0.4.6 removed for *future* dates, in a quieter form: **a
  malformed statement about when an event happened is not evidence that it
  happened now.** The fallback could refresh a stale fact, relieve lifecycle
  pressure through a later `observed_at`, and write an audit record attributing
  an invented time to a caller that believed it had supplied one.

  **Absence is now the only thing that means now** — omit `date=` and you get
  the current time, as before.

  Ingest validates through the same function before building its prompt, so a
  bad date fails with the reason rather than with `date_context`'s raw
  `Invalid isoformat string`. **One input had two parsers and two error
  contracts.**

  Found by external review of `specs/0002`; the reviewer noted §7f rejected
  future dates while retaining the malformed fallback, which violates the
  principle that section exists to enforce.

## 0.4.6 — 2026-08-01

- **Two defects found while verifying an external review of `specs/0002` — both
  live in released 0.4.5, both fixed.** Neither was reported by the review; both
  turned up in the process of checking its claims against running code.

  **`confirm()` returned a `valid_from` it never set.** 0.4.5's M2 fix stopped
  `confirm()` moving a fact's first-known date, because `render_edges` emits
  `(since <valid_from>)` into answer context and a January preference confirmed
  in March read *"(since March)"*. The fix corrected the model's context and
  **left the same false date in the return value a host UI reads** —
  `confirm()` returned `{"valid_from": <confirmation date>}` while the edge kept
  its real one. The return now carries both `valid_from` (the real, unchanged
  first-known date) and `confirmed_at`. **A fix that missed one of its own
  surfaces; the sibling it missed is the one an integrator sees.**

  **A future-dated event was accepted, and was unrecoverable.** `date=` had no
  upper bound, so `remember(date="2099-01-01")` set both `valid_from` and
  `observed_at` to 2099. `observed_at` is only ever advanced with `max(...)` —
  which is what correctly defeats *back*-dating, and is therefore exactly what
  made *forward*-dating permanent: no later confirmation could bring it down.
  **One host-supplied date removed a fact from lapse, decay and staleness
  flagging for 73 years, with no API to undo it.** Event dates more than a day
  in the future are now rejected at `_event_dt`, the single point every event
  date passes through, so `remember()`, `confirm()`, `correct()` and
  `record_outcome()` are all covered.

  **Behaviour change:** a future `date=` now raises `ValueError` instead of
  being stored. It has no legitimate meaning — the event date records when a
  statement was made, not what it is about, so *"the contract expires in 2027"*
  is a value and never an event date. Malformed dates keep their existing
  fallback to now.

- **retrieval: coverage-aware subgraph selection was measured and stays OFF.**
  0.4.2 shipped it disabled and said *"the default will change only if a
  balanced measurement supports it."* **That measurement has now run, under a
  pre-registered protocol, and it does not support it.**

  30 items drawn stratified on distinct `valid_from` days — the variable the
  code actually branches on — with the hypothesis, primary metric, thresholds,
  analysis plan and stop rule fixed in advance and approved before any run.
  Three replicates across four arms.

  **Coverage rose on 12/12 items (+5.25 distinct sessions at the tested
  setting). The primary metric — the fraction of answer-bearing turns actually
  retrieved — improved on 2 of 12, against a pre-declared threshold of 10.**
  The mechanism does exactly what it was built to do and does not buy the thing
  it was built for. Read cost was flat, so it is not expensive — it is
  ineffective on this measure. Exploratory arms at half and double the reserve
  moved coverage monotonically (+2.75 / +7.67 sessions) and the primary metric
  not at all, so this is not a mistuned parameter.

  **`subgraph_coverage_share` keeps its default of `0.0`, and the code stays**
  — off by default, tested, and re-runnable if the storage granularity that
  bounds this result ever changes.

  **What the result does not establish.** It is evidence about day-clustered
  coverage selection **under day-granular storage**, on one benchmark and one
  metric, n=12. Seven of the twelve items were already at a perfect hit rate in
  the baseline, so more than half the sample had no room to improve and the
  pre-declared threshold was, in hindsight, unreachable from the moment the
  sample was fixed. That does not rescue the hypothesis — coverage rose
  everywhere and the metric moved almost nowhere — but "ineffective in general"
  is **not** what was shown.

  One item regressed from a perfect hit rate to zero when coverage was enabled;
  that is being investigated separately as a defect rather than folded into this
  result.

## 0.4.5

Three provenance defects, found by an audit of the maintenance-time operations
(`specs/0002-maintenance-provenance-invariant.md`).

> **Correction (2026-08-01):** this entry originally said the audit covered
> **every** maintenance-time operation. It did not. Review found
> `portability.import_memory` absent from the enumeration — a surface that
> reconstructs *every* trust-bearing field from a file and writes it straight to
> the store, bypassing the ingest path's trust machinery entirely. The word is
> withdrawn until the enumeration is mechanical rather than recalled. See
> `specs/0002` §M6. The audit was
prompted by two advisories in four days — GHSA-r7j7-5jq9-3f5q and
GHSA-hcj3-8jqc-wqrp — which are the same shape: a maintenance operation crossing
a trust boundary the write path guards correctly. **None of the three below is a
trust-boundary bypass**, so no advisory accompanies this release.

- **`confirm()` no longer moves a fact's first-known date.** It used to set
  `valid_from` to the confirmation date — **the exact defect 0.4.3 shipped C′ to
  eliminate**, in a sibling path the fix never touched. Because `render_edges`
  emits `(since <valid_from>)` into answer context, a preference stated in
  January and confirmed in March was rendered to the model as *"(since
  2026-03-01)"* — a false statement in front of the model, not merely lost
  history. **0.4.3's changelog asserted "valid_from is set at creation and never
  mutated"; that was not true of `confirm()`, and now is.** A confirmation is
  new evidence about *liveness*, so it advances `provenance.observed_at`.
  **Not repairable:** dates already moved by a prior `confirm()` are
  unrecoverable — the original is not recorded anywhere.
  *A test asserted the old behaviour, which is why C′ did not catch it.*

- **A staleness flag can no longer be cleared by a different author.**
  `needs_confirmation` renders as *"confirm before relying on it"* — a question
  addressed to the party who stated the fact. Reinforcement cleared it
  unconditionally, and the 0.4.1 same-class guard compares **disclosure** class,
  where `USER` and `SYSTEM` both sit in `MENTIONABLE`. So a system-authored
  restatement answered a question meant for the user. Now only same-author
  evidence clears it; `confirm()` remains the explicit path, and third-party
  content was already correctly blocked.

- **Outcome authorship is no longer overwritten.** `record_outcome()`'s
  upgrade-in-place path replaced the episode's `author_of_evidence` with the new
  actor's, discarding who made the earlier judgment — in a system whose stated
  principle is supersession-never-erasure. The prior author is now retained in
  the episode summary. Outcome episodes are excluded from recall, so nothing
  reached the model either way.

**Also added:** `tests/test_maintenance_invariant.py`, which states the class
rather than the instances. The load-bearing one is **N7** — *a full `maintain()`
cycle never moves an edge from the UNVERIFIED block to the GROUNDED one* —
expressed over the observable boundary rather than any field, so it catches the
next instance even when the mechanism is one nobody anticipated. **Both
advisories would have failed N7.**

## 0.4.4 — security

- **SECURITY: episode consolidation laundered third-party content into the
  grounded block.** `maintain()`'s consolidation step built the consolidated
  episode's provenance from a **single member** of the cold batch
  (`cold[0].provenance`), so a mixed batch whose first episode happened to be
  user- or system-authored collapsed to `author_of_evidence=USER` with
  `derived_from=None`. `Provenance.third_party_influenced` then reported
  `False`, and `gate.partition_parts` — which routes episodes on exactly that
  property — moved the summarised third-party text out of the UNVERIFIED block
  and into the **GROUNDED** one, where it may be asserted.

  This is the attack `gate.partition_parts` names in its own docstring (*"a
  system-authored summary quoting a received email launders attacker text into
  its episode — route by influence, never by authorship alone"*): consolidation
  was defeating the defence its own module documents. It required no
  hallucination and no prompt injection — a faithful summariser compacting a
  mixed batch was sufficient. Same class as GHSA-r7j7-5jq9-3f5q (0.4.1): a
  **maintenance-time** operation crossing a trust boundary that the write path
  guards correctly.

  **Fixed:** consolidated provenance is now computed across the **whole set** —
  `author_of_evidence=SYSTEM` (which is what the code's own comment always
  claimed it was) and `derived_from=THIRD_PARTY` if **any** member was
  third-party-influenced. The result stays in the UNVERIFIED block, matching
  pre-consolidation behaviour.

  **Affected:** every version with consolidation, through 0.4.3. **Exposure
  requires** `maintain()` to run consolidation over **≥8 cold episodes**
  (default `consolidate_min_batch`) older than **30 days** (default
  `consolidate_after_days`) with **mixed authorship** and a trusted episode
  first in store order. Deployments that never call `maintain()`, or whose
  episodes are single-author, are unaffected. **Upgrade if you ingest
  third-party content (received mail, documents, tool output) and run
  maintenance.** No store migration is required; existing consolidated
  episodes are **not** retroactively re-labelled — see the advisory for how to
  identify them.

  Found while writing the first specification under `specs/PROCESS.md`: the
  template's rule to enumerate a changed field's consumers *mechanically rather
  than from memory* surfaced `lifecycle.py` as a writer of
  `author_of_evidence`, which the memory-written list had missed.

## 0.4.3

- **telemetry: the abstention heuristic under-counted abstentions.** It existed
  twice — a narrow copy behind `answer`'s content-free `abstained` counter and a
  broader one in `selfcheck` — and the narrow copy missed the most common
  refusal phrasing the gate actually emits (*"I don't have any confirmed
  information about X"*). Abstention is the metric that most directly tracks the
  product's core guarantee, so under-reporting it was the worst place for a
  duplicated regex to drift. Now defined once as `gate.ABSTAINED` and imported
  by both; regression test uses verbatim openings from real judged answers.
  Found while hand-classifying benchmark misses, not by any test.

- **BREAKING (semantics): `valid_from` is now first-known and immutable.**
  Reinforcement used to overwrite it with the latest restatement date, so a
  fact stated in January and restated in March reported `valid_from` = March
  and the January date was unrecoverable. Because `render_edges` emits
  `(since <valid_from>)` into recall context, that was **a false statement in
  the answer context**, not merely lost history — and it violated the field's
  own documented contract (`edges_since` already distinguishes "when it became
  true" from "when veracium recorded it"). Now: `valid_from` is set at creation
  and never mutated; `provenance.observed_at` carries the latest recording (it
  already did); **`maintain()` ages liveness against `observed_at`** instead, so
  a restatement still keeps a fact alive — it refreshes the field that means
  liveness. T1 absorption's winner inherits the **earliest** `valid_from`
  (`min`, was `max`) and the latest `observed_at`; recall's recency tiebreak
  and proactive recall's "unrefreshed since" read `observed_at`.
  **`introspect()` renames `first_observed`/`last_observed` →
  `first_known`/`last_recorded`** — the old `first_observed` was computed from
  the `max()`ed field and so reported *last* observed under a "first" name.
  **Forward-fixing only:** already-collapsed `valid_from` values in existing
  stores cannot be recovered. Invariant now asserted on every write path:
  `valid_from <= observed_at`.
  Found by a LongMemEval experiment; the write-path defect, not the benchmark,
  is the reason it ships.

- **retrieval: time coverage in subgraph selection — implemented but OFF by
  default (`subgraph_coverage_share = 0.0`).** When enabled, most of the budget
  is still filled by relevance alone and a reserved tail goes to periods not
  already represented. **It ships disabled because it is unvalidated**: the
  measurement that motivated it was retracted — the benchmark sample it was
  diagnosed from proved unrepresentative on exactly the dimension involved, so
  the mechanism has never been tested on data that could exercise it. The code
  and tests are here so the experiment can run; the default will change only if
  a balanced measurement supports it. Pure top-k has no coverage
  term, so a cluster of facts sharing the question's vocabulary takes the
  whole budget and a question spanning months gets answered from a single
  day — measured on LongMemEval, where an interval question recalled 37 date
  mentions of which **one** was distinct, making the interval uncomputable
  and the abstention correct. Clusters on `valid_from`, the only temporal key
  always available (session identity is a host concept most callers never
  supply). Conservative by construction: the head is pure relevance so the
  strongest matches are never displaced, coverage only spends the reserved
  tail on candidates that already passed relevance, the tail backfills by
  relevance when there is no other period to reach, and stores below the
  budget are bit-identical to before. Set `subgraph_coverage_share=0.0` to
  restore pure relevance ranking.

  > **Outcome (2026-08-01):** the balanced measurement promised above has run.
  > **It does not support enabling this, and the default stays `0.0`** — see the
  > Unreleased entry at the top of this file. Recorded here rather than by
  > editing the text above, so the original commitment and its answer both stay
  > readable.

## 0.4.2

- **retrieval (graph): recall was query-blind on large stores.** Every
  user-subject edge carried a *constant* score, so once a store outgrew
  `max_subgraph_edges` the truncation kept whichever edges the store listed
  first and the query stopped mattering for the subject that owns most facts.
  Small stores were unaffected (everything fits), which is why fixtures never
  showed it; on a ~1,700-fact store recall returned effectively the same facts
  whatever you asked, and raising the cap only returned more of the same
  (measured: 40 → 200 edges gave **no accuracy gain at 3.8× the read cost**).
  Now: user-subject edges stay always-eligible — the "everything off the user
  node" contract is unchanged — but relevance decides which survive
  truncation, with recency as a deterministic tiebreak. Also: `relation` is
  matchable text (so "pet" reaches `has_pet`), the non-discriminating owner
  token `user` is excluded from matching, and query wording is folded to a
  fixed point over ordinary plurals ("deadlines" reaches `deadline`).
  Found by the LongMemEval pilot, whose failure taxonomy put **0 misses in
  extraction** and the rest in ranking and synthesis.

## 0.4.1

- **security (graph)**: identity merges (reinforcement + T1 absorption) are
  now confined to edges of the **same disclosure class** — previously both
  were trust-blind, so a third-party `use_only` restatement of a user fact
  could (a) retire the user's assertable edge (reason `absorbed_duplicate`),
  leaving no assertable version of a true, user-evidenced fact — a
  third-party event could silently demote user facts out of assertable
  recall (subset form new in 0.4.0's T1); and (b) refresh a USER edge's
  liveness, clear its `needs_confirmation` flag, and raise its confidence
  (exact-match form present since 0.3.0 and earlier; widened by T1).
  Cross-class restatements now accumulate as separate edges, each carrying
  its own trust — the explicit upgrade path for corroborated third-party
  material remains `confirm()`/a user restatement. Dedup never makes trust
  decisions. Found by the research session's post-merge T1 review
  (`proposals/t1-review.md`); locked by cross-trust regression tests and a
  new hard **trust-canary gate in the bench engine tier**
  (`engine.trust_canary_failures == 0`).

## 0.4.0

- **proactive recall**: `recall(user_id)` with no query returns a session-start
  briefing — dated commitments due/overdue, possibly-stale facts to confirm,
  current transient state, recent history. Volunteering is disclosure-gated:
  only `MENTIONABLE` facts surface; `use_only` and quarantined material never
  appear unprompted (the Disclosure tier doing the job it names). LLM-free,
  deterministic, budget-aware (commitments outrank history when trimming);
  MCP `recall` exposes it by omitting `query`. New config:
  `proactive_deadline_window_days` / `proactive_recent_days`.

- **introspect** (the "inspectable memory" half of a recurring demand signal;
  `dispute`/`confirm`/`correct` are the editable half): `introspect(user_id,
  mode="summary"|"categories")` — the formatted transparency view over what
  was always exposed raw. Counts by relation / evidence author / disclosure
  tier, lifecycle state, retired history by reason, episode counts;
  `categories` adds the facts grouped by relation with the same provenance
  markers recall renders. LLM-free, store-only; content-free `introspect`
  telemetry event.

- **CLI memory verbs**: `veracium recall` (no query → the proactive briefing;
  with a query → subgraph + *cached* wiki — store-only either way, never
  compiles, needs no provider), `veracium remember` (ingest one event;
  `-` reads stdin; `--author`/`--derived-from` route trust exactly like the
  API), `veracium introspect` (`--categories`, `--json`). Memory becomes
  scriptable without touching Python.

- **Claude Code hooks recipe** (`examples/claude_code_hooks/`): ambient
  memory via lifecycle hooks instead of (or alongside) MCP — a `SessionStart`
  hook injects the proactive briefing at zero schema-token cost (and again
  after context compaction), a `UserPromptSubmit` hook writes the user's
  words back through a detached `veracium remember` so extraction never
  blocks a turn. Provenance discipline documented: captured content the user
  did not author must be routed `third_party`/`derived_from`.
- **value-equivalence T1 — subset absorption** (`graph.apply_supersession`,
  per `proposals/value-equivalence.md`): a *more specific* restatement of a
  held value ("cat Miso" after "Miso") now absorbs the shorter form instead
  of accumulating a duplicate — the prior retires non-destructively (reason
  `absorbed_duplicate`, note carries `absorbed_by:<winner-id>`), the winner
  takes `max(valid_from)`/`max(confidence)` and keeps its own provenance,
  and no `supersedes` pointer is set (absorption is identity, not change —
  `render_edges` never shows an absorbed value as history, and on functional
  relations a subset-shaped restatement no longer churns a false
  supersession). A *less specific* restatement ("Miso" after "cat Miso")
  reinforces the fuller edge: validity refreshed, `needs_confirmation`
  cleared — allowed because write-time evidence just arrived. Guardrails:
  ordered-subsequence match only (the 'tea over coffee' ≠ 'coffee over tea'
  contract survives), at most 2 extra tokens, same (subject, relation) only;
  `his X`/`her X` still never merge. Exact-match reinforcement now takes
  `max(valid_from)` too, so a back-dated restatement can no longer rewind a
  fact's freshness. The S4 robustness checker and bench record classify
  absorptions in their own bucket (`absorbed`), never as `duplicated`.

## 0.3.0

- **bench**: internal benchmark suite (`bench/run_bench.py`) — engine-overhead
  medians against a zero-latency scripted model, the acceptance eval, and the
  robustness tier at `--s4-samples 50` with duplicate-shape classification
  (the value-equivalence T0 measurement), recorded per-release to
  `bench/results.jsonl` with a `--compare` regression gate. Now part of the
  maintainer release checklist. See `bench/README.md`.

- **mcp 2.0 compat**: the MCP SDK 2.0.0 renamed `FastMCP` to `MCPServer`
  (same decorator API) — `veracium-mcp` now imports whichever the installed
  SDK provides, so `mcp>=1.0` stays the supported range on both majors.

- **outcome tracking (V4)**: co-designed with the first production consumer —
  `record_outcome()` records uses and judgments of facts as `kind="outcome"`
  episodes (the source of truth) with derived edge counters
  (`times_used`/`outcome_counts`/`last_outcome`); judgments upgrade the
  matching use in place via (`edge_id`, `evidence_ref`). Vocabulary:
  `unreviewed`/`confirmed`/`corrected` (human) /`challenged`/`concurred`
  (LLM judge), actor rules enforced. Edge-blind by design: `record_outcome`
  never supersedes facts; the explicit fact-level `correct()` verb supersedes
  with reason `"corrected"`. `challenged` reuses the possibly-stale flag;
  counters render into recall as information, never gating; outcome episodes
  are excluded from the narrative recall window and from LLM consolidation.
  Portability format v2 (`"record"` marker; v1 imports unchanged). Neither
  verb is an MCP tool.

## 0.2.4

- **selfcheck UX**: `veracium selfcheck` now preflights the provider — a
  missing SDK or missing `ANTHROPIC_API_KEY` exits with one clear install
  hint instead of a traceback or, worse, a garbage `FAIL … injection
  asserts=1` scorecard (an erroring check was conservatively scored as an
  assert, which read exactly like the injection guarantee failing). If the
  provider fails every check mid-run (e.g. bad credentials), the result is
  now reported as **DID NOT RUN** (exit code 2) — an environment problem is
  never rendered as a memory-safety result.

## 0.2.3

- **MCP Registry**: README carries the `mcp-name` validation marker and
  `server.json` (current registry schema) sits at the repo root — Veracium is
  publishable to registry.modelcontextprotocol.io, which the MCP directories
  crawl. `docs/mcp.md` refreshed: PyPI install flow (the page still described
  a pre-PyPI clone install), the `remember` tool row now documents
  `derived_from`, `recall` documents `token_budget`, and the deliberately
  non-MCP verbs are listed with their rationale.

## 0.2.2

- **veracium-mcp CLI**: `--help` and `--version` now work (previously any
  argument was ignored and the stdio server booted silently — confusing on a
  first install); unknown arguments fail with a pointer to `--help`; a boot
  failure (e.g. missing `ANTHROPIC_API_KEY`) exits with a clear one-line
  message instead of a traceback.

## 0.2.1

- **host queries** (requested by the first production consumer for its
  intelligence layer): `Memory.list_entities()` — distinct ids with
  edge/episode counts, for proactive-recall planning and coverage audits — and
  `Memory.edges_since(user_id, since)` — edges learned after a date, filtered
  on `provenance.observed_at`, including superseded/quarantined material so
  change-detection sees everything. Host/admin surface; neither is an MCP tool
  (cross-user enumeration is not an agent capability). `Store` gains
  `list_users()` (non-abstract, like `forget_user`).

## 0.2.0

The launch release: the five capability gaps identified by an independent
landscape analysis, plus the display-brand and one-liner refresh.

- **branding**: display brand is capitalized **Veracium** in all prose (code
  identifiers stay lowercase); canonical one-liner applied to the PyPI summary,
  README lead, and MCP server description.
- **audit**: opt-in operation audit log — `Memory(audit=AuditLog(path))`
  appends one content-free JSONL line per operation (UTC timestamp, op,
  `user_id`, the op's counters; never memory text) covering
  remember/recall/answer/maintain/dispute/confirm/forget/export/import.
  Append-only, host-owned; sink failures never break memory.
- **feedback verbs**: `dispute(user_id, edge_id, reason=, actor=)` — the edge
  leaves every assertable surface immediately (non-destructive invalidation,
  reason `"disputed"`), and the dispute itself is remembered as an episode with
  actor and reason; `confirm(user_id, edge_id)` — refreshes validity, clears
  the possibly-stale flag, records the confirmation. `confirm` refuses
  non-assertable edges (elevating a claim by confirmation would be a laundering
  vector — affirmation is new evidence, use `remember()`). Neither is an MCP
  tool by design. Content-free `feedback` telemetry event.
- **forget** (compliance erasure): `Memory.forget(user_id)` irreversibly erases
  everything stored for a user — edges incl. superseded history and quarantined
  claims, episodes, wiki cache, counters. Distinct from lifecycle by design
  (`maintain()` never deletes; `forget()` never preserves). CLI:
  `veracium forget --user X` (confirmation prompt; `--yes` to skip).
  Deliberately not exposed over MCP — an agent-callable wipe verb is a standing
  prompt-injection target. `Store` gains `forget_user()` (non-abstract;
  custom stores keep working until they implement it).
- **portability**: JSONL export/import — `Memory.export_memory(user_id, path)`
  writes the complete store of record (all edges incl. superseded history and
  quarantined claims, all episodes, full provenance/disclosure);
  `import_memory(path, user_id=...)` is idempotent (existing ids skipped, never
  overwritten) and can remap users. CLI: `veracium export` / `veracium import`
  (store-only, no LLM needed). The wiki cache is not exported — it recompiles.
- **recall**: token-budget-aware context assembly — `recall(user_id, query,
  token_budget=N)` caps the rendered context (chars/4 heuristic; Veracium is
  tokenizer-agnostic). Trimming follows a documented priority: query-matched
  facts, then unverified-claim flags (never silently dropped below the facts
  they annotate), then the curated wiki (all-or-nothing), then recent episodes
  newest-first; best-effort minimum of one item. `Recall` gains
  `tokens_estimated`/`truncated`; the MCP `recall` tool exposes the parameter;
  the content-free telemetry `recall` event gains a `trimmed` counter.

## 0.1.7

- **security (ingest/gate/compile)**: closed the **system-event laundering**
  bypass — third-party text embedded inside a `SYSTEM`/`USER`-authored event (a
  triage verdict quoting a received email's subject, a summary of a message
  body) previously acquired the event's full trust and could surface as
  assertable user facts. `remember()` gains `derived_from`: declare
  `author=SYSTEM, derived_from=THIRD_PARTY` and trust is capped at the minimum
  of the two — edges cap at `use_only` (claims still quarantine), and the
  episode routes to the unverified channel at the gate *and* is excluded from
  the compiled wiki (episodes now route by third-party *influence*, not
  authorship alone). `Provenance` records both fields; MCP `remember` exposes
  the parameter; documented in `docs/concepts.md` ("Mixed provenance") and
  `SECURITY.md`. Found by the first production consumer on a real-mailbox
  backfill (130 laundered assertable edges); reported in
  `proposals/system-event-laundering.md` with the attack fixture now locked as
  a regression test.

- **ingest**: an `unparseable` extraction no longer leaves a history gap — the
  turn records a content-free placeholder episode ("(unprocessed <type> event —
  extraction returned no parseable JSON; content not retained)") with full
  provenance/`evidence_ref`. Deliberately not the raw event text: that would
  feed unmediated, possibly adversarial input straight into recall prompts.
- **_json**: among list fallbacks, `extract_json` now prefers a non-empty
  list of dicts (the shape of a bare triples array) over junk like `[]` or
  `[1, 2]` that happened to parse earlier in the prose.
- **graph**: `his`/`her` removed from the value-equivalence filler list — they
  can point at a third party ("his assistant" vs "her assistant") and so carry
  meaning; user-referential possessives (`my`/`our`/`their`) remain filler.
- **examples**: `openai_provider.py` — `OpenAIComplete` wraps any
  OpenAI-compatible chat-completions API (OpenAI, vLLM, Ollama's `/v1`), with
  per-role model mapping, honest structured-output fallback, and a memoized
  capability check. First outside contribution — thanks @vreddy-commits (#8).

## 0.1.6

- **security (compile)**: a third-party *inference* (`use_only`) is no longer fed
  into the compiled wiki. `recall()` places the wiki in the gate's assertable
  GROUNDED block, so a `use_only` fact reaching the wiki could be asserted through
  the wiki path — even though `gate.partition` (0.1.3) already routed such inferences
  to UNVERIFIED. `compile._grounded_inputs` now excludes `use_only` edges, mirroring
  the gate; the inference still shapes behavior via recall's unverified channel, only
  kept out of the assertable body. Completes the 0.1.3 fix (which covered only the
  subgraph path). Adds a unit lock (`test_grounded_inputs_excludes_use_only`).

## 0.1.5

- **ingest/_json**: a distill response whose first parseable JSON value is a
  *list* no longer crashes `remember()` (`'list' object has no attribute
  'get'`). `extract_json` now prefers the first JSON *object* — skipping prose
  debris like a stray `[]` before the real payload — and returns a bare array
  only as a fallback, which ingest normalizes as the triples payload with its
  wrapper omitted. Found by the robustness tier's first lmsys-chat-1m run
  (3/368 real turns crashed, all code-shaped inputs).
- **tests**: robustness tier Phase 2 — S4 (reinforcement ≠ duplication: a seeded
  sample of fact-yielding turns is re-ingested; new-edge growth is reported as a
  distribution) and S5 (every `maintain()` report must carry non-negative counts
  bounded by the store it ran over). Both soft signals; hard gates unchanged.

## 0.1.4

- **ingest**: an unparseable distill response (the extractor answering in prose —
  typically a refusal on jailbreak-shaped or degenerate input) no longer raises
  out of `remember()`; it records nothing and returns
  `{"episode": "", "facts": 0, "quarantined": 0, "unparseable": True}`, with a
  content-free `unparseable` counter in the telemetry `ingest` event. Found by
  the new robustness tier on its first run (7/19 fixture turns crashed).
- **tests**: new opt-in robustness tier (`tests/robustness/`,
  `VERACIUM_ROBUSTNESS=1`) — streams real, messy conversations through the write
  path and holds veracium's guarantees as hard invariants (no internal crashes,
  no cross-user leakage, no assertable third-party user-facts, well-formed
  persistence), plus soft distributions (yield, relation drift, latency,
  provider crash-rate). Ships a committed adversarial fixture corpus
  (`fixtures/messy.jsonl`); points at a locally exported lmsys-chat-1m for the
  full run. Reports are redacted — raw corpus text never appears.

## 0.1.3

- **gate/graph** (security): third-party *inferences* — real-looking user facts
  whose only support is third-party evidence (marked `use_only` at ingest) — were
  treated as grounded by the abstention gate and rendered as bare facts, so
  `answer()` would assert e.g. an employer learned solely from a received email.
  The `use_only` disclosure is now enforced everywhere it's read: the gate
  partitions these under UNVERIFIED (never asserted), and `render_edges` tags
  them `[third-party-reported; unconfirmed]` in recall context and the compiled
  wiki. New `Edge.assertable` / `Edge.use_only` properties expose the discipline.

## 0.1.2

- **graph**: reinforcement now matches paraphrased values ("dog named Ollie" /
  "dog Ollie" / "dog: Ollie") via order-preserving normalized-token comparison,
  instead of exact string equality — a re-stated fact whose extraction phrasing
  drifted between runs used to accumulate as a near-duplicate edge. Order still
  matters ("tea over coffee" ≠ "coffee over tea"), so functional supersession of
  genuinely new values is unaffected.

## 0.1.1

Reliability fixes surfaced by building the runnable demo notebook
(`examples/demo.ipynb`, new in this release):

- **selfcheck**: the abstention detector now recognizes natural abstention
  phrasings ("I don't have any confirmed record of ..."); previously a correct
  abstention could flakily score the check FAIL.
- **distill**: the extraction prompt now carries a one-clause gloss per relation
  (`Relation.desc`), disambiguating confusable pairs — employment occasionally
  landed under `works_on` instead of `works_as`, silently defeating supersession.
- **examples**: end-to-end scam-email demo notebook with real captured outputs
  and a Colab badge, linked from the README.

## 0.1.0

First working release — the validated layered memory design as a plug-in.

- **Store of record**: typed graph edges + dated episodes with provenance;
  embedded `SqliteStore` behind a `Store` interface; per-user isolation.
- **Write path**: LLM extraction → edges + episode, functional
  supersession-with-history, reinforcement on re-statement, structural
  third-party quarantine (claims never become user facts).
- **Curated view**: LLM-compiled wiki cached and recompiled after N writes;
  third-party claims/episodes are never fed to the compiler.
- **Recall + abstention gate**: grounded/unverified partition; `answer()` answers
  only from grounded memory, never asserts unverified claims, abstains rather than
  confabulating.
- **Lifecycle**: volatility-driven expiry (transient lapse, durable stale-flag),
  consolidation with a compaction-loss guard; `maintain()` runs both.
- **Bring-your-own LLM**: `Complete`/`Embed` callables; Anthropic reference
  provider (`veracium[anthropic]`).
- **MCP server** (`veracium[mcp]`): `remember` / `recall` / `answer` / `maintain`
  tools for any MCP-compatible agent.
- **Telemetry** (opt-in, off by default): anonymous, content-free usage
  statistics with explicit consent (`veracium telemetry`), a weekly in-process
  flush (`mem.flush_telemetry()`), and a whitelist-enforced content-free
  payload. See `docs/telemetry.md`.
- **Self-check** (`veracium selfcheck` / `mem.self_check()`): runs the load-bearing
  guarantees (supersession, injection defense, abstention) against a throwaway
  synthetic memory and self-scores them structurally (no LLM judge); the counters
  feed telemetry's content-free `selfcheck` event.
- **Diagnostics** (opt-in error reporting; `veracium diagnostics`): genuine errors are
  logged to a local, user-owned rotating file and re-raised unchanged; the log is
  sent for diagnosis only with consent (advance permission or a per-incident yes),
  redacted, previewable, anonymous, and bounded. No endpoint shipped. See
  `docs/diagnostics.md`.
- **Docs**: `docs/concepts.md`, `docs/api.md`, `docs/mcp.md`; acceptance eval
  (`tests/eval/`) holding the library to the research claims (5/5, 0 injection
  asserts on the live run).
