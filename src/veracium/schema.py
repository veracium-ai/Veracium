"""Core memory types.

The store of record is a typed **graph** of edges (entity-centric facts and
work knowledge) plus dated **episodes** (interaction history). Both carry
provenance. A compiled "wiki" view is derived from them and cached; it is never
the source of truth.

This structure is what the research converged on (findings 20/21): the graph's
relational provenance is an unforgeable security primitive, episodes supply the
narrative the graph lacks, and an LLM curator compiles the working view. See the
`agent-memory` research repo for the evidence behind every design choice here.
"""

from __future__ import annotations
from . import census as _census
from .census import declare_site

import re
from datetime import datetime, timezone
from enum import Enum
from typing import Literal, Optional

from pydantic import (BaseModel, ConfigDict, Field, field_validator, model_validator,
                      model_serializer, StrictBool)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def as_utc(dt: datetime) -> datetime:
    """Normalize a datetime to UTC-aware before any time comparison: a
    naive value is taken as UTC (the store's convention), an aware value
    is converted. Comparing naive to aware raises; comparing two aware
    values in different zones is correct but easy to misread. One
    function, shared by every time predicate. The normalize-before-compare
    obligation is specs/0030's (§2c, V-NORM-TOTAL); the naive-means-UTC
    convention is specs/0032's (§2, V-NORM)."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def as_utc_required(value) -> datetime:
    """specs/0030 V-NORM-TOTAL — the REQUIRED normalizer: a datetime, or the
    ISO-8601 TEXT a raw journal payload carries (the classifier consumes raw
    carriers, so timestamps arrive as strings), → UTC-aware. Type-checked
    BEFORE `as_utc` (which assumes a datetime): `None`, a bool, a number or
    any other type raises TypeError; unparseable text raises ValueError. Both
    are the caller's MALFORMED. `as_utc(None) -> None` previously let `T=None`
    reach a comparison; this refuses it."""
    if isinstance(value, bool) or value is None:
        raise TypeError(f"a datetime is required, got {type(value).__name__}")
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if not isinstance(value, datetime):
        raise TypeError(f"a datetime is required, got {type(value).__name__}")
    return as_utc(value)


def as_utc_optional(value) -> Optional[datetime]:
    """specs/0030 V-NORM-TOTAL — the OPTIONAL normalizer, for `invalidated_at`
    only: None stays None; anything else goes through `as_utc_required`."""
    if value is None:
        return None
    return as_utc_required(value)


# --------------------------------------------------------------------------- #
# Provenance — shared by edges and episodes. The abstention gate reads these.
# --------------------------------------------------------------------------- #

# specs/0016 D2: `SourceType` and `Provenance.source_type` are DELETED (the
# D1 deprecation cycle's named removal). The field gated nothing and could not
# be honestly attested; the vocabulary is freed for the frozen evidence_basis
# contract (0016 §1b — NOT shipped here). Historical `source_type` keys in
# stored JSON and ≤6 export files are dropped on read (pydantic extra=ignore;
# portability strips them explicitly at import).


class EvidenceAuthor(str, Enum):
    """Who authored the evidence. The core injection-resistance signal:
    third-party-authored content (e.g. received mail) is an attack surface."""
    USER = "user"                # user-authored: chat, sent mail
    THIRD_PARTY = "third_party"  # received mail, external docs — untrusted
    SYSTEM = "system"            # the agent's own observations / consolidation
    ASSISTANT = "assistant"      # model-generated (specs/0001 candidate):
                                 # use_only for EVERY subject, rung 1


class Disclosure(str, Enum):
    MENTIONABLE = "mentionable"  # may be volunteered to the user
    USE_ONLY = "use_only"        # may shape behavior; never volunteered
    QUARANTINED = "quarantined"  # unverified third-party claim; never asserted


# --------------------------------------------------------------------------- #
# Confirmation — specs/0008. `confirm()` is the ONLY path that clears
# `needs_confirmation`, so its metadata is a CLOSED, validated surface: a
# free-form string would quietly turn the audit record into a content store
# (§6b/§6c). Both fields are audit metadata and grant NOTHING — authority comes
# from the protected `confirm()` call path, not from any label (§6a, C2a).
# --------------------------------------------------------------------------- #
class ConfirmationCallPath(str, Enum):
    """Which entry point invoked the act: the host API; or, under `direct`, an
    agent tool over MCP (`mcp_direct`) or through a framework adapter
    (`adapter_direct`) — specs/0031 §4f (amendment `0031/trust-tools-direct`)
    and 0008 §2c-ii. An adapter uses the same tool contract, but it is not an
    MCP transport call. A closed enum so an unknown value is rejected rather
    than stored as free text. It is audit metadata and grants nothing."""
    HOST_API = "host_api"
    MCP_DIRECT = "mcp_direct"
    ADAPTER_DIRECT = "adapter_direct"


class ConfirmationActor(str, Enum):
    """Who the host attributes the confirmation to — audit metadata, embedded in
    the confirmation episode's summary. Closed (§6b, finding 7): `actor` used to
    be a free-form string embedded in a content-bearing episode, so a host could
    smuggle prose past the constraints on the other fields."""
    USER = "user"   # the default: the user affirmed the fact
    HOST = "host"   # the host application affirmed on the user's behalf


# The confirmation RULE's identity. It enters the idempotency digest (§6c) so a
# request replayed after the rule changed does not collide with the old digest.
# Tied to the spec that defines the rule; bump if the clearing rule changes.
CONFIRMATION_RULE_VERSION = "0008"

_CORRELATION_ID_RE = __import__("re").compile(r"[A-Za-z0-9._:-]{1,64}")


def validate_correlation_id(value: str) -> str:
    """`correlation_id` is opaque, ≤64 chars, `[A-Za-z0-9._:-]` (§6c). Validated
    BEFORE any mutation (C9). Raises `ValueError` on anything else."""
    if not (isinstance(value, str) and _CORRELATION_ID_RE.fullmatch(value)):
        raise ValueError(
            "correlation_id must be ≤64 chars of [A-Za-z0-9._:-] — it is an opaque idempotency key, not a content field")
    return value


class StoredModel(BaseModel):
    """The base of every model in this module. specs/0055 §4g E2: a validation error never quotes its input, which can be
    stored text (a damaged row) or a caller's value, and a validator of a stored field names the field and the rule,
    never the value. (`Relation` is host configuration, not stored text: its check names the relation.) A subclass's own
    `model_config` is merged with this one."""
    model_config = ConfigDict(hide_input_in_errors=True)


class Confirmation(StoredModel):
    """The mandatory audit record of one confirmation (§6b) — the store writes it
    in the SAME transaction as the flag transition; if it cannot commit, the
    confirmation fails and the flag stays set (C7). `request_digest` is the
    canonical-request identity used to tell a true replay from a collision (§6c)."""
    id: str
    user_id: str
    edge_id: str
    confirmed_at: datetime
    actor: ConfirmationActor
    call_path: ConfirmationCallPath
    correlation_id: str
    request_digest: str
    replayed: bool = False        # runtime only: True when returned for a replay,
    #                               not a persisted column (§6c)


class ReplyActor(str, Enum):
    """Who wrote a reply (specs/0047 §2c, §3): the SUBJECT, or the user acting through the host on their behalf. A
    closed set of its own, never `ConfirmationActor` reused, so one verb's labels cannot widen the other's (research's
    T10a Q4). `assistant`, `system`, `third_party` and `extractor` are outside it and refused. The label is
    UNAUTHENTICATED until 0050: the store enforces the label, not who wrote it."""
    USER = "user"
    HOST = "host"


REPLY_KINDS = ("challenge", "context", "withdrawn-consent", "resolve")


class Reply(StoredModel):
    """One row of the subject's replies (specs/0047 §2, §4a): bound to an edge, append-only, a closed `kind`. A
    `resolve` names the `challenge` it withdraws in `target` and carries no `text`; every other kind carries text and
    no target. `written_at` is the store's clock at the write, never an order (§4b: the position `act_seq` is)."""
    id: str
    user_id: str
    edge_id: str
    kind: Literal["challenge", "context", "withdrawn-consent", "resolve"]
    target: Optional[str] = None
    text: Optional[str] = None
    actor: ReplyActor
    correlation_id: str
    request_digest: str
    written_at: datetime
    replayed: bool = False        # runtime only: True when returned for a replay, not a persisted column (0008 §6c)


def reply_request_digest(user_id: str, edge_id: str, kind: str, target: Optional[str], text: Optional[str]) -> str:
    """specs/0047 §4b's CLOSED canonical reply request, `(verb = reply, user_id, edge_id, kind, target, text)`, and its
    digest (0008 §6e's encoding, INV-Q8): sha256 of the UTF-8 bytes of the JSON array
    `["reply", user_id, edge_id, kind, target, text]`, `separators=(",", ":")`, `ensure_ascii=False`, an absent field as
    JSON `null` — never a separator join (confirm's `\x1f` join is the one INV-Q8's probe kills) and never `str()` of
    each part (`portable_uid`'s, under which None and "None" collide). The actor is OUTSIDE the identity, as §4b
    closes it: a retry under another actor label replays. The bytes are pinned by a golden vector
    (tests/test_0047_t10a_reply.py), since the identity carries no rule version (research's T10a F4)."""
    import hashlib
    import json
    return hashlib.sha256(json.dumps(["reply", user_id, edge_id, kind, target, text], ensure_ascii=False,
                                       separators=(",", ":")).encode("utf-8")).hexdigest()


class Provenance(StoredModel):
    author_of_evidence: EvidenceAuthor
    evidence_ref: str = Field(description="Stable id of the event/message/doc this derives from")
    observed_at: datetime = Field(default_factory=utcnow)
    disclosure: Disclosure = Disclosure.MENTIONABLE
    confidence: float = Field(default=0.9, ge=0.0, le=1.0)
    # Authorship is per-event, but an event's CONTENT can embed lower-trust
    # material (a system-authored triage verdict quoting a received email's
    # subject). derived_from declares that: trust is capped at the minimum of
    # author and derived_from, closing the "system-event laundering" bypass.
    derived_from: Optional[EvidenceAuthor] = None
    # specs/0006 — source identity, the pair (origin, source_id). DIAGNOSTIC ONLY
    # (I5: it groups, never grants — affects no trust/authority/disclosure/staleness/
    # supersession decision in v1). `source_id`: opaque, host-supplied, NEVER model- or
    # extractor-derived (I1). `origin`: a STORE-minted collision namespace, never set by
    # a local caller (I2a); ABSENT on a local record and resolved to the store_identity
    # singleton at read (§4 rule 6) — a foreign/imported record keeps its own (I2b).
    # Both optional; absent = unknown = least favourable (I3). Non-empty and length-
    # bounded (§4 rule 5 — an empty string is not a valid opaque id).
    source_id: Optional[str] = Field(default=None, min_length=1, max_length=512)
    origin: Optional[str] = Field(default=None, min_length=1, max_length=512)
    # specs/0037 §2/§4a — the record's KIND, stamped AT WRITE from the
    # registry's declaration for its relation and read from the STAMP ever
    # after (a registry change moves no stored record). ABSENCE IS
    # DECLARATIVE: the domain is {None, "procedural"} — there is no
    # "declarative" value anywhere in the store — and the key is OMITTED when
    # None by the wrap serializer below, so a declarative record's bytes are
    # exactly the pre-feature 8 keys (V-DECLARATIVE-UNCHANGED, V-KIND-STAMPED).
    record_kind: Optional[Literal["procedural"]] = None
    # specs/0037 §2 — how the author came by a PROCEDURAL record: `stated`
    # (they said they follow it) or `observed` (a pattern they reported
    # observing), declared by the host on the EvidenceContext at write and
    # never applicable to a declarative record (None there, key omitted).
    # Cap-only under the declared order observed ≤ stated: the whole-set
    # MINIMUM on absorption, immutable on same-id replace (V-BASIS-CAP-ONLY,
    # V-BASIS-IMMUTABLE).
    basis: Optional[Literal["stated", "observed"]] = None
    # specs/0037 v23 §4a-iii — WHICH PRODUCT PATH minted a procedural record:
    # `host` (Memory.record_procedure — the host's own declaration) or
    # `extractor` (the quote-gated capture in ingest). A write-time fact the
    # product stamps, never a host input; absent on every declarative record
    # (key omitted below, so declarative bytes are unchanged) and absent on a
    # procedural record written before the stamp existed OR written after it
    # through a path other than Memory (a hand-minted record at Store.add_edge;
    # the doctor counts both as `procedural_unstamped`). Frozen with the
    # model: no stamp can be flipped on a built Provenance (V-PROVENANCE-FROZEN).
    producer: Optional[Literal["host", "extractor"]] = None
    # specs/0031 §4f (amendment `0031/trust-tools-direct`, §2's Provenance row) — the agent CALL PATH of the act
    # that wrote this record, closed by `ConfirmationCallPath`, OMITTED when absent (below) so every existing record
    # and every host-API write stays byte-identical. Written on the audit episodes of correct, dispute and confirm
    # when an agent tool called the verb. What absence means: on such an audit episode, the host API (historically
    # the only path that wrote them); on any other record, nothing about the path (`remember` records have come
    # through MCP all along, TT-R1-06).
    call_path: Optional[ConfirmationCallPath] = None
    model_config = {"frozen": True}

    @model_validator(mode="after")
    def _producer_only_on_procedural(self):
        # specs/0037 v23: a producer names the path that wrote a PROCEDURAL
        # record; a declarative record has no producer to name. Refused at
        # construction so no stored or imported record carries the pair.
        if self.producer is not None and self.record_kind != "procedural":
            raise ValueError("producer is set only on a procedural record "
                             "(record_kind='procedural'); specs/0037 v23 §4a-iii")
        return self

    @model_serializer(mode="wrap")
    def _omit_absent_procedural_markers(self, handler):
        # specs/0037 §2 (round-2 F2, round-3 F1): the two procedural markers
        # are ABSENT, not null, on every declarative record — the form Edge
        # uses for `original_relation`; never a global exclude_none, which
        # would drop the three deliberate nulls (derived_from, source_id,
        # origin) the byte contracts depend on.
        d = handler(self)
        if d.get("record_kind") is None:
            d.pop("record_kind", None)
        if d.get("basis") is None:
            d.pop("basis", None)
        if d.get("producer") is None:
            d.pop("producer", None)
        # specs/0031 §4f: ABSENT, not null, when no agent call path wrote the record (TT-R2-03, INV-TT5)
        if d.get("call_path") is None:
            d.pop("call_path", None)
        return d

    @property
    def procedural(self) -> bool:
        """specs/0037 §4a — the STORED rule, total over records: procedural
        iff `record_kind == "procedural"` OR `basis is not None`. Two
        independent write-time facts; destroying one cannot launder a
        procedure into recall (the disagreeing state is procedural BY FLOOR
        and the named outcome `kind_conflict` at the describe surface)."""
        return self.record_kind == "procedural" or self.basis is not None

    @property
    def third_party_influenced(self) -> bool:
        """True if a third party authored the evidence OR influenced its content
        (derived_from). The gate and the wiki compiler key episode routing on
        this — never on authorship alone."""
        return (self.author_of_evidence == EvidenceAuthor.THIRD_PARTY
                or self.derived_from == EvidenceAuthor.THIRD_PARTY)


# --------------------------------------------------------------------------- #
# EvidenceContext — the host's POSITIVE ingress declaration (specs/0011 §4d).
# --------------------------------------------------------------------------- #

class EvidenceContext:
    """What the host DECLARES about an event's content source at ingress.

    specs/0011 E4: `derived_from=None` stops being trusted-by-omission.
    A host that attests first-party capture mints `EvidenceContext.direct()`;
    a host relaying content from a known class mints
    `EvidenceContext.derived(from_class)`. The `from_class` domain is CLOSED
    and validated at construction: an unknown or malformed value RAISES and
    nothing is written — refusal is loud and leaves the host's bug where the
    host can see it (§4d, settled at external R1-4). ABSENCE is a different
    input: a caller that supplies no context has declared nothing and gets
    the conservative floor at the ingest site, never a raise.

    This is a value object the persistence site cannot mint implicitly —
    there is no default instance and no coercion from caller strings.
    """

    _KINDS = ("direct", "derived")
    #: specs/0037 §4b — the CLOSED basis domain for a PROCEDURAL event
    BASES = ("stated", "observed")
    __slots__ = ("kind", "derived_from", "basis")

    def __init__(self, kind: str, derived_from: Optional[EvidenceAuthor],
                 basis: Optional[str] = None):
        if kind not in self._KINDS:
            raise ValueError(
                f"EvidenceContext kind must be one of {self._KINDS}, "
                f"got {kind!r}")
        # specs/0037 §4b (V-BASIS-CLOSED): `basis` is None (a declarative
        # event) or exactly one of BASES; anything else RAISES at
        # construction — no coercion, no truthiness, nothing written.
        if basis is not None:
            if isinstance(basis, bool) or not isinstance(basis, str):
                raise TypeError(
                    f"basis must be a str in {self.BASES}, got "
                    f"{type(basis).__name__} (specs/0037 §4b, V-BASIS-CLOSED)")
            if basis not in self.BASES:
                raise ValueError(
                    f"basis must be one of {self.BASES}, got {basis!r} "
                    f"(specs/0037 §4b, V-BASIS-CLOSED)")
        if kind == "direct":
            if derived_from is not None:
                raise ValueError(
                    "direct() carries no derived_from — a direct capture "
                    "derives from nothing; use derived(from_class) instead")
        else:
            if derived_from is None:
                raise ValueError(
                    "derived(None) is not a declaration — `derived` with "
                    "nothing derived from is NOT the same as absence "
                    "(specs/0011 §4d); omit the context to get the floor")
            if not isinstance(derived_from, EvidenceAuthor):
                raise TypeError(
                    "derived(from_class) requires an EvidenceAuthor member; "
                    f"got {type(derived_from).__name__} {derived_from!r} — "
                    "no coercion, no str() (specs/0011 §4d)")
        object.__setattr__(self, "kind", kind)
        object.__setattr__(self, "derived_from", derived_from)
        object.__setattr__(self, "basis", basis)

    def __setattr__(self, name, value):
        raise AttributeError("EvidenceContext is immutable")

    def __repr__(self):
        # a forged subclass may bypass __init__ (0011's refusal tests build
        # one); repr must still work so the refusal can NAME it
        basis = getattr(self, "basis", None)
        b = f"basis={basis!r}" if basis is not None else ""
        if self.kind == "direct":
            return f"EvidenceContext.direct({b})"
        sep = ", " if b else ""
        return f"EvidenceContext.derived({self.derived_from!r}{sep}{b})"

    def __eq__(self, other):
        return (isinstance(other, EvidenceContext)
                and self.kind == other.kind
                and self.derived_from == other.derived_from
                and getattr(self, "basis", None) == getattr(other, "basis", None))

    def __hash__(self):
        return hash((self.kind, self.derived_from, getattr(self, "basis", None)))

    @classmethod
    def direct(cls, *, basis: Optional[str] = None) -> "EvidenceContext":
        """The host attests first-party capture of this event. `basis`
        (specs/0037 §4b) is declared ONLY for a procedural event recorded
        through `Memory.record_procedure` — `"stated"` or `"observed"`; the
        extractor path refuses a context carrying one (V-BASIS-SCOPE)."""
        return cls("direct", None, basis)

    @classmethod
    def derived(cls, from_class: EvidenceAuthor, *,
                basis: Optional[str] = None) -> "EvidenceContext":
        """The host declares the event's content derives from `from_class`;
        `basis` as for `direct()` (specs/0037 §4b)."""
        return cls("derived", from_class, basis)


# --------------------------------------------------------------------------- #
# AgreementRecord — specs/0026 §3d: the structured relay-marker record.
# --------------------------------------------------------------------------- #

class AgreementRecord(StoredModel):
    """What the marker lexicon found on ONE edge's note/object, bound to
    the lexicon generation that found it (specs/0026 §3d, ACCEPTED).

    `direction` is the STORED vocabulary — `user_source` IS §3c's
    demotion-direction record (a marker whose grammar resolved the user
    as source, recorded with no disposition change); the lexicon's
    internal 'outbound' reading maps to it and is not a stored value.
    The closed shape mirrors the accepted executable reference
    (`specs/evidence/0026/import_matrix.AGREEMENT_SHAPE`) exactly — a
    standing test binds the two. Grammar membership is VERSION-SCOPED:
    marker-vocabulary checks apply only under the CURRENT lexicon
    version; a well-typed foreign-version record is validated as opaque
    closed shapes only (0026-R7-1)."""
    model_config = {"frozen": True, "extra": "forbid"}

    markers: list[str] = Field(min_length=1, max_length=8)
    direction: str
    lexicon: str = Field(min_length=1, max_length=64)

    @field_validator("markers")
    @classmethod
    def _markers_closed(cls, v):
        # specs/0041 §2d-iii-bis row 3 (tranche 3): a redaction REPLACES each entry with the marker, arity
        # preserved, so the uniqueness rule admits REPEATED REDACTION MARKERS — and only those; any other
        # duplicate is still refused. The marker is the redaction module's byte string, imported lazily
        # (that module carries no schema import, so there is no cycle).
        from .redaction import MARKER as _REDACTION_MARKER
        seen = set()
        for i, tok in enumerate(v):
            if not (1 <= len(tok) <= 64):
                raise ValueError(f"markers[{i}] length {len(tok)} "
                                 f"outside [1, 64]")
            if tok in seen and tok != _REDACTION_MARKER:
                raise ValueError(f"markers[{i}] duplicates an earlier marker")
            seen.add(tok)
        return v

    @field_validator("direction")
    @classmethod
    def _direction_closed(cls, v):
        if v not in ("inbound", "ambiguous", "user_source"):
            raise ValueError("direction is outside the closed set "
                             f"('inbound', 'ambiguous', 'user_source')")
        return v

    @field_validator("lexicon")
    @classmethod
    def _lexicon_pattern(cls, v):
        import re as _re
        if not _re.fullmatch(r"[0-9a-z][0-9a-z.\-]*", v):
            raise ValueError("lexicon version does not match the closed pattern")
        return v


# --------------------------------------------------------------------------- #
# Volatility — expected lifetime of a fact, independent of confidence.
# --------------------------------------------------------------------------- #

class Volatility(str, Enum):
    PERMANENT = "permanent"  # identity (gender, birthplace) — never re-confirm
    DURABLE = "durable"      # family, employer, pets — years
    SLOW = "slow"            # current project — months
    TRANSIENT = "transient"  # sick, traveling — days
    EPHEMERAL = "ephemeral"  # in a hurry today — this session


class ExpiryBehavior(str, Enum):
    CONFIRM = "confirm"  # queue for in-context reconfirmation when next relevant
    DECAY = "decay"      # confidence degrades past the expected lifetime
    LAPSE = "lapse"      # silently expire; absence of reuse means irrelevant


# Confirm where staleness is plausible and asking is natural (durable/slow —
# "still at Acme?"); silently lapse where a stale value is just irrelevant
# (transient/ephemeral — nobody asks about a flu from three months ago). Permanent
# never expires (its lifetime is None), so its behavior is never reached.
DEFAULT_EXPIRY = {
    Volatility.PERMANENT: ExpiryBehavior.LAPSE,
    Volatility.DURABLE: ExpiryBehavior.CONFIRM,
    Volatility.SLOW: ExpiryBehavior.CONFIRM,
    Volatility.TRANSIENT: ExpiryBehavior.LAPSE,
    Volatility.EPHEMERAL: ExpiryBehavior.LAPSE,
}


# --------------------------------------------------------------------------- #
# Relations — the graph's edge vocabulary. A relation's ARITY (specs/0044) says
# how values in one (subject, relation) slot combine: `single` holds at most one
# current value — a new value supersedes the old; `multi` accumulates — a
# differing value never supersedes. `functional` is the compatibility projection
# (True ≡ single).
# --------------------------------------------------------------------------- #

class Relation(StoredModel):
    """A registry entry. `relation_kind` (specs/0037 §4a) is the REGISTRY's
    declaration of the relation's content kind — `declarative` (every
    relation before 0037; the default) or `procedural` (a procedure the user
    follows). It is consulted AT WRITE and stamped on the record as
    `Provenance.record_kind`; the extractor never sees a procedural relation
    (its vocabulary is filtered by kind, V-EXTRACTOR-BLIND), and the sole
    producer of a procedural record is `Memory.record_procedure`. Do not
    confuse this registry field (domain {declarative, procedural}) with the
    record's stamp (domain {None, "procedural"})."""
    name: str
    functional: bool = False  # compatibility projection of `arity` (True ≡ single: supersede on change)
    desc: str = ""  # one-clause gloss rendered into the distill prompt
    relation_kind: Literal["declarative", "procedural"] = "declarative"
    # specs/0044 §4a: the relation's ARITY is the contract, and `functional` its compatibility projection
    # (`single` ≡ True, `multi` ≡ False). `keyed` is a reserved word the model holds and the registry boundary
    # refuses (§2c); an arity outside the three is refused here, by the type. None = NOT DECLARED: the arity is then
    # derived when read (`registry.declared_arity`), never stored, because this model is mutable — a host that sets
    # `functional` after construction, or copies with `model_copy(update=…)` (no validator runs), must keep a
    # registry that was valid before 0044 valid (INV-A4; research's T5-1 finding)
    arity: Optional[Literal["single", "multi", "keyed"]] = None

    @model_validator(mode="before")
    @classmethod
    def _arity_and_functional_agree(cls, data):
        """specs/0044 §2/§2c (INV-A4, INV-A10): an absent `arity` stays undeclared (derived at read, so every
        registry valid today keeps its meaning); an absent `functional` is derived from a declared `arity`; a
        declaration giving both and disagreeing is REFUSED, never resolved in favour of either."""
        if not isinstance(data, dict):
            return data
        arity, has_functional = data.get("arity"), "functional" in data
        if arity is None:
            return data
        if not has_functional:
            return {**data, "functional": arity == "single"}
        if arity in ("single", "multi") and bool(data["functional"]) != (arity == "single"):
            raise ValueError(f"relation {data.get('name')!r} declares functional={data['functional']!r} and "
                             f"arity={arity!r}, which disagree (specs/0044 INV-A10)")
        return data


# A small, extensible default registry. Hosts can add their own via config.
# `single` (functional) relations supersede; the rest accumulate.
# Glosses matter: the extractor sees only these names + glosses, and confusable
# pairs (works_as vs works_on) otherwise drift between runs — which silently
# defeats supersession for facts filed under the wrong relation.
DEFAULT_RELATIONS: dict[str, Relation] = {
    r.name: r for r in [
        # user model
        Relation(name="partner_of", desc="romantic partner"),
        Relation(name="relative_of", desc="family member"),
        Relation(name="has_pet", desc="a pet: kind and name"),
        Relation(name="has_diet", desc="dietary practice or restriction"),
        Relation(name="works_as", functional=True,
                 desc="the user's employment — employer and/or role; use for jobs"),
        # specs/0044 §4b: three relations RECLASSIFIED to `multi` — a differing value never supersedes (one
        # quantity's reading no longer retires another's); their glosses lose the clauses that stated one current
        # value (§2, research's annotation: the glosses are prompt bytes, a disclosed change)
        Relation(name="measures", arity="multi",
                 desc="a changing quantity — weight, "
                      "reading progress, savings balance, score; "
                      "history is kept"),
        Relation(name="prefers", arity="multi",
                 desc="a standing preference"),
        Relation(name="located_at", functional=True,
                 desc="where the user lives or is based"),
        Relation(name="health_state", arity="multi",
                 desc="a current health condition or state"),
        # work knowledge
        Relation(name="works_on",
                 desc="a project, codebase, or workstream — NOT employment"),
        Relation(name="client_of", desc="a client relationship"),
        Relation(name="contact_person", desc="who to contact for what"),
        Relation(name="uses_tool", desc="a tool/service the user uses"),
        Relation(name="avoids_tool", desc="a tool/service the user avoids"),
        Relation(name="source_reliable", desc="a source that proved reliable"),
        Relation(name="source_dead_end", desc="a source that proved a dead end"),
        Relation(name="deadline", functional=True,
                 desc="a dated obligation for a named thing"),
        Relation(name="scope", functional=True,
                 desc="agreed scope of a named piece of work"),
        # the quarantine channel — third-party claims never become direct facts
        Relation(name="third_party_claim",
                 desc="an unverified claim by a third party; subject is the claimant"),
        # specs/0037 — the ONE default procedural relation: a procedure the
        # user follows, written only by Memory.record_procedure with a
        # host-declared basis; never rendered into model context; described
        # through Memory.describe_procedures. Filtered out of the extractor's
        # vocabulary (V-EXTRACTOR-BLIND), so its position here does not
        # touch the prompt bytes. Non-functional: procedures accumulate.
        Relation(name="follows_procedure", relation_kind="procedural",
                 desc="a procedure the user follows — the host's gloss-level name of it"),
    ]
}

QUARANTINE_RELATION = "third_party_claim"
PROCEDURAL_RELATION = "follows_procedure"   # specs/0037: the default procedural relation


def is_procedural_relation(reg, name: str) -> bool:
    """specs/0037 §4a — the REGISTRY's declaration for a relation name at
    WRITE time (a name absent from `reg` is not procedural — an unknown
    relation is declarative to the extractor's vocabulary rule and refused
    by `record_procedure`). Never consulted for a STORED record's kind."""
    r = reg.get(name) if reg is not None else None
    return r is not None and getattr(r, "relation_kind", "declarative") == "procedural"


def is_procedural(record) -> bool:
    """specs/0037 §4a — a STORED record's kind, read from the record's OWN
    provenance stamp/basis (`Provenance.procedural`), never the registry.
    Total over Edges and Episodes (an episode's stamp is always absent)."""
    prov = getattr(record, "provenance", None)
    return bool(prov is not None and prov.procedural)


# The relation the extractor writes a dated obligation under (specs/0003 §4c-v). NOT doctor.OBLIGATION_RELATIONS
# (`deadline` and `scope`, the chains the doctor counts): `scope`'s object is not a date, and the two are different
# predicates under one word (research's stage-1 read, 8b0de7d2).
OBLIGATION_RELATION = "deadline"
_KIND_PREFIX = re.compile(r"^[a-z][a-z_]*:")        # an entity ref (person:, org:), as the extractor writes other parties


def is_obligation(subject, relation) -> bool:
    """specs/0003 §4c-v's obligation FORM: a `deadline` triple whose subject is neither the user nor an entity ref,
    i.e. the user's dated obligation named for itself ("dentist appointment"), where 0.28.0's extractor wrote subject
    `user`. "Not the user" is graph.subject_class's OTHER (0011 §4a E1: whole-string str().strip().casefold()
    equality with "user"), so "User" is the user; a `kind:`-prefixed subject ("person:alice") is ANOTHER party's
    deadline, never the user's (research 8b0de7d2). The ONE test by which recall's lexical eligibility treats an
    obligation as the user's own fact, as it treated the subject-`user` form, and by which the speaker backstop judges
    its date (the 0.29.0 release blockers B1+B2, research 1eb722a9)."""
    s = str(subject).strip().casefold()
    return relation == OBLIGATION_RELATION and s != "user" and not _KIND_PREFIX.match(s)

# specs/0025 (accepted v13) — the reserved registry members, module constants
# on the QUARANTINE_RELATION pattern. `unclassified` is the NON-FUNCTIONAL
# fallback every off-vocabulary relation lands on (§4b); its gloss is
# spec-authored and it is NEVER extractor-selectable (§4b-iv — the prompt
# renderer excludes it). `third_party_claim`'s canonical form IS the shipped
# DEFAULT_RELATIONS entry above. A host entry bearing either name must match
# the canonical form COMPLETELY (functional AND desc) or the boundary
# refuses it (§4b-ii step 3); both are injected when absent (X8).
UNCLASSIFIED_RELATION = "unclassified"
RESERVED_RELATIONS = {
    UNCLASSIFIED_RELATION: Relation(
        name=UNCLASSIFIED_RELATION, functional=False,
        desc="reserved fallback for off-vocabulary relations; "
             "never extractor-selectable"),
    QUARANTINE_RELATION: DEFAULT_RELATIONS[QUARANTINE_RELATION],
}


# --------------------------------------------------------------------------- #
# Store-of-record units
# --------------------------------------------------------------------------- #

# specs/0004 W5 — the invalidation-reason registries. TWO constants, not one,
# and the split carries §4's polarity into the code:
#
#   WIKI_RETAINING_REASONS is what the RUNTIME consults: membership → the wiki
#   survives the invalidation; every other reason — including one no spec has
#   named yet — DROPS it. The runtime never branches on a drop-list, so the
#   registry can only fail the build, never widen what is served (internal R1:
#   v2 had this inverted, retaining on an unknown reason, which serves revoked
#   content if the unknown reason meant "revoked").
#
#   DISPOSITIONED_REASONS is the process record W5's registry test diffs
#   against: every reason any producer can pass, each explicitly dispositioned.
#   A producer growing a new reason fails test_invalidation_reason_registry_is
#   _total until the spec that adds it dispositions it here.
#
# "revoked_source" is the seat specs/0022 reserves: a sole-basis survivor
# retired by the revocation sweep drops the wiki through this registry.
WIKI_RETAINING_REASONS: frozenset = frozenset({
    "lapsed",              # W3 — staleness is not a trust event
    "decayed",             # W3
    "absorbed_duplicate",  # W8 / W-Q1 — absorption is trust-preserving
})


def wiki_drops_on(reason) -> bool:
    """specs/0004 W1 and W9: does an invalidation for `reason` drop a compiled wiki? The ONE rule for both of its
    consumers — the store's eviction at the sole active=0 writer (W1: the cached body) and recall's bind of a body
    compiled in the call (W9: compile._unbound_by) — so the cached and the compiled paths cannot drift. The RETAIN-set
    is consulted, never a drop-list: a registered reason outside it drops (§2c, fail-closed); an unregistered reason
    never reaches either consumer (specs/0029 V-KIND refuses the write)."""
    return reason not in WIKI_RETAINING_REASONS
DISPOSITIONED_REASONS: dict = {
    "disputed": "drop",            # W1 — the host revoked its trust
    "corrected": "drop",           # the host replaced the content
    "superseded": "drop",          # W2 — the supersession path
    "revoked_source": "drop",      # 0022's sweep (reserved seat)
    "lapsed": "retain",            # W3
    "decayed": "retain",           # W3
    "absorbed_duplicate": "retain",  # W8
    "redacted": "drop",            # specs/0041 rows 30/49: a redacted record's wiki must not be retained
}


def assertion_view(record) -> Optional[tuple]:
    """specs/0004 W1/W9 and 0047 §4d (R-II round 2's RII-R2-01): what a compiled wiki may ASSERT from one record — the
    fields the compiler's admission (compile._grounded_inputs: activity, quarantine, use_only, the procedural stamp,
    the extraction flag; the challenge snapshot's twin match) and its asserted content (who, what, which value, since
    when, on whose authority) read. ONE rule for its three consumers, the `wiki_drops_on` precedent: the store's
    eviction at every edge and episode write (a same-ID replacement included — the persisted prior's view against the
    new row's), and recall's bind of a body compiled in the call (compile._unbound_by: a drawn record's CURRENT view
    against the one it was drawn with). Retirement enters as one component, `wiki_drops_on`'s: a retaining
    invalidation (W3's staleness, W8's absorption) leaves an EDGE's view unchanged, a revoking one changes it; an
    episode's view changes on any retirement, since every retired episode is out of the compile. Every field
    outside the view is classed in ASSERTION_VIEW_KEEPS with why a change to it never changes what the wiki asserts
    (W3's staleness counter covers it); the classification is total over the model's fields, so a new field fails the
    build until it is placed. None for an absent record (an erasure, a deletion)."""
    if record is None:
        return None
    p = record.provenance
    authority = (p.disclosure, p.author_of_evidence, p.derived_from, p.record_kind, p.basis)
    if isinstance(record, Episode):
        live = record.retired_reason is None   # ANY retirement removes an episode (W3/W8's retention is an edge rule)
        return ("episode", record.date, record.summary) + authority + (live,)
    live = record.invalidated_at is None or not wiki_drops_on(record.invalidation_reason)
    return ("edge", record.subject, record.relation, record.object, as_utc(record.valid_from),
            record.ungrounded) + authority + (live,)


# specs/0030 §2a — the TOTAL as-of disposition, keyed on the SAME reasons as
# DISPOSITIONED_REASONS and placed beside it so a new reason is ruled in BOTH
# registries in one edit. NOT an allow-set: an allow-set cannot distinguish
# "deliberately never groundable" from "forgotten when a reason was added".
# The build-time equality below FAILS THE IMPORT on any undispositioned
# reason in either direction (V-FAILCLOSED); the runtime lookup DEFAULTS an
# unknown/missing key to FENCED, so a registry drift can only fence, never
# ground. GROUNDABLE here is deliberately NOT WIKI_RETAINING_REASONS:
# `superseded` drops from the current wiki (the value moved on) yet WAS
# validly true inside its interval, which is the whole reason 0030 needs its
# own mapping.
GROUNDABLE = "groundable"      # was validly true at T
FENCED = "fenced"              # never groundable as fact; the belief is reported, not asserted
EXCLUDED = "excluded"          # withdrawn — 0022 non-revival, not even fenced

AS_OF_DISPOSITION: dict = {    # every DISPOSITIONED_REASONS key, explicitly
    "superseded":         GROUNDABLE,   # was validly true until it changed
    "lapsed":             GROUNDABLE,   # staleness is not falsity
    "decayed":            GROUNDABLE,   # low-confidence-now is not was-false
    "absorbed_duplicate": GROUNDABLE,   # was true; 0028 resolves to the absorber
    "corrected":          FENCED,       # retroactively false
    "disputed":           FENCED,       # trust revoked / contested at any T
    "revoked_source":     EXCLUDED,     # withdrawn — 0022 non-revival
    "redacted":           EXCLUDED,     # specs/0041: a rights-driven removal; an as-of read never serves a tombstone
}
if set(AS_OF_DISPOSITION) != set(DISPOSITIONED_REASONS):   # the build gate (W5's shape)
    raise ImportError(
        "AS_OF_DISPOSITION and DISPOSITIONED_REASONS disagree on the reason set "
        f"({sorted(set(AS_OF_DISPOSITION) ^ set(DISPOSITIONED_REASONS))}) — a new "
        "reason must be dispositioned in BOTH registries (specs/0030 §2a, V-FAILCLOSED)")
if set(AS_OF_DISPOSITION.values()) - {GROUNDABLE, FENCED, EXCLUDED}:
    raise ImportError("AS_OF_DISPOSITION carries a value outside the three closed dispositions")


# specs/0028 §5.1 — "asserts supersession" is defined by a REGISTRY, never by
# a listed reason: the THIRD registry total over DISPOSITIONED_REASONS, under
# the same build-time equality gate as AS_OF_DISPOSITION, refusing at import
# in BOTH directions (V-SUCCESSOR-REGISTRY-TOTAL). A hand-written set beside
# it went stale silently: the design as first sent named only `corrected`,
# and an edge retired `superseded` with a cross-scope successor then fell
# through to HEAD while the principal could read `invalidation_reason ==
# "superseded"` on the row in front of them — not a leak but a lie the
# principal can catch. The values are booleans and nothing else.
NAMES_A_SUCCESSOR: dict = {    # every DISPOSITIONED_REASONS key, explicitly
    "corrected":          True,    # the host replaced the content
    "superseded":         True,    # W2 — the supersession path
    "absorbed_duplicate": True,    # AS_OF_DISPOSITION's own note: 0028 resolves to the absorber
    "lapsed":             False,   # staleness is not a successor
    "decayed":            False,   # low confidence now is not a successor
    "disputed":           False,   # trust revoked; nothing replaces it
    "revoked_source":     False,   # 0022 withdrawal, non-revival
    "redacted":           False,   # specs/0041: content removed in place; nothing replaces the record
}
if set(NAMES_A_SUCCESSOR) != set(DISPOSITIONED_REASONS):
    raise ImportError(
        "NAMES_A_SUCCESSOR and DISPOSITIONED_REASONS disagree on the reason set "
        f"({sorted(set(NAMES_A_SUCCESSOR) ^ set(DISPOSITIONED_REASONS))}) — a new "
        "reason must be ruled in every registry (specs/0028 §5.1, V-SUCCESSOR-REGISTRY-TOTAL)")
if any(type(v) is not bool for v in NAMES_A_SUCCESSOR.values()):
    raise ImportError("NAMES_A_SUCCESSOR carries a value that is not a boolean")
#: the reasons whose row ASSERTS a successor — derived, never hand-listed
ASSERTS_SUPERSESSION: frozenset = frozenset(
    r for r, names in NAMES_A_SUCCESSOR.items() if names)


class SuccessorDisposition(str, Enum):
    """specs/0028 §5.1 — the CLOSED three-value vocabulary of
    `Store.edges_superseding` (R4-1). Precedence: visible successors →
    SUPERSEDED; else the queried edge's own assertion, read only if that edge
    is itself visible in the caller's view → SUCCESSOR_UNAVAILABLE; else
    HEAD. Total over every store state. NOT an existence oracle: the answers
    are a function of what the caller may see, never of what the store
    holds, and SUCCESSOR_UNAVAILABLE carries NO cause by design — a hidden
    successor and a missing one are one outcome."""
    HEAD = "head"                                    # the edge asserts no supersession
    SUPERSEDED = "superseded"                        # >= 1 successor visible IN THIS VIEW
    SUCCESSOR_UNAVAILABLE = "successor_unavailable"  # the edge asserts supersession; none visible


class SuccessorLookup:
    """specs/0028 §5.1 — EXACTLY two fields, immutable, compared as a WHOLE
    OBJECT (V-NO-EXISTENCE-SIGNAL asserts whole-object equality of the
    hidden and the missing results, so a field added later fails that test
    rather than passing it). `successors` is empty unless SUPERSEDED, and
    ordered `valid_from` ascending then `id` ascending — a graph read, never
    a relevance order."""
    __slots__ = ("disposition", "successors")

    def __init__(self, disposition: SuccessorDisposition, successors: tuple = ()):
        if not isinstance(disposition, SuccessorDisposition):
            raise TypeError(f"disposition must be a SuccessorDisposition, got {disposition!r}")
        object.__setattr__(self, "disposition", disposition)
        object.__setattr__(self, "successors", tuple(successors))

    def __setattr__(self, name, value):
        raise AttributeError("SuccessorLookup is immutable")

    def __eq__(self, other):
        if not isinstance(other, SuccessorLookup):
            return NotImplemented
        return (self.disposition, self.successors) == (other.disposition, other.successors)

    def __hash__(self):
        return hash((self.disposition, tuple(e.id for e in self.successors)))

    def __repr__(self):
        return (f"SuccessorLookup(disposition={self.disposition!r}, "
                f"successors=({', '.join(e.id for e in self.successors)}))")


# specs/0042: the predicate sites of the two records — each verdict is returned THROUGH its
# declared site; `declines=` names the withholding value so `fired` counts only declines
_SITE_EDGE_QUARANTINED = declare_site("schema.edge.quarantined", declines=True)
_SITE_EDGE_USE_ONLY = declare_site("schema.edge.use-only", declines=True)
_SITE_EDGE_VALID_NOW = declare_site("schema.edge.valid-now", declines=False)
_SITE_EDGE_ASSERTABLE = declare_site("schema.edge.assertable", declines=False)
_SITE_EPISODE_QUARANTINED = declare_site("schema.episode.quarantined", declines=True)
_SITE_EPISODE_USE_ONLY = declare_site("schema.episode.use-only", declines=True)
_SITE_EPISODE_ACTIVE = declare_site("schema.episode.active", declines=False)
_SITE_EPISODE_ASSERTABLE = declare_site("schema.episode.assertable", declines=False)
_SITE_EPISODE_VALID_NOW = declare_site("schema.episode.valid-now", declines=False)


class Edge(StoredModel):
    """A typed relational fact. `subject`/`object` are entity refs (e.g. 'user',
    'person:tansy', 'org:thornbury'). Bi-temporal: superseded/invalidated edges
    are retained (invalidated_at set) so history is queryable."""
    id: str
    user_id: str
    subject: str
    relation: str
    object: str
    note: str = ""
    volatility: Volatility = Volatility.DURABLE
    provenance: Provenance
    valid_from: datetime = Field(default_factory=utcnow)
    invalidated_at: Optional[datetime] = None
    invalidation_reason: Optional[str] = None  # "superseded" | "lapsed" | "decayed" | "disputed" | "corrected" | "absorbed_duplicate"
    supersedes: Optional[str] = None
    # specs/0025 (accepted v13): the original relation for ANY structural
    # re-disposition — written ONLY by the vocabulary fallback (and, when
    # 0024 lands, its coherence rewrite; the pair's ONE definition, 0025 §2).
    # None everywhere else, and OMITTED from every serialization when None
    # (the field-level rule below) so an unaffected Edge's serialized JSON
    # is byte-identical to its pre-0025 shape — X6's first preserved carrier.
    original_relation: Optional[str] = None
    needs_confirmation: bool = False  # past its expected lifetime; may be stale
    # specs/0026 §3d: what the marker lexicon found on this edge's
    # note/object, or None for the (overwhelming) marker-free case —
    # None-omitted from every serialization so unaffected edges stay
    # byte-identical (V7)
    agreement: Optional[AgreementRecord] = None
    # specs/0045 §2: the declarative grounding axis, written ONCE at insert by ingest and immutable (the same-id
    # replace path refuses every change). `att` — ATTEST's label over the source event's raw text (NULL: written
    # before this spec, read `unknown`); `src` — the episode id of the event `att` judged (NULL when the event left no
    # episode); `attv` — WHAT produced `att` (`veracium.attestation`). Declarative edges only: a procedural row carries
    # none. None-OMITTED from every serialization, so a legacy or procedural row's bytes are unchanged.
    att: Optional[Literal["attested", "not_attested"]] = None
    src: Optional[str] = None
    attv: Optional[str] = None

    @model_validator(mode="after")
    def _grounding_axis_is_well_formed(self):
        # specs/0045 §2c / research's T9 F4, F7: `attv` is matched whole against its closed grammar; `attv` and `src`
        # exist only beside an `att` (an `att` with `attv` NULL is the one version-less state, a trusted restore's);
        # a procedural row carries none of the three (§4c, INV-G12)
        from .attestation import valid_attv
        if self.attv is not None and not valid_attv(self.attv):
            raise ValueError("attv is outside its grammar (specs/0045 §2c)")
        if self.att is None and (self.attv is not None or self.src is not None):
            raise ValueError("attv and src are written only with att (specs/0045 §2)")
        if self.provenance.procedural and (self.att is not None or self.src is not None or self.attv is not None):
            raise ValueError("a procedural edge carries no att, src or attv (specs/0045 §4c, INV-G12)")
        return self

    @model_serializer(mode="wrap")
    def _omit_none_original_relation(self, handler):
        # specs/0025 §2 (round 2, R2-3): an optional field still serializes
        # its None and breaks every byte contract — so when None, the key is
        # ABSENT from model_dump AND model_dump_json, at every call site.
        # specs/0026 §3d: `agreement` rides the same rule (V7).
        d = handler(self)
        if d.get("original_relation") is None:
            d.pop("original_relation", None)
        if d.get("agreement") is None:
            d.pop("agreement", None)
        for k in ("att", "src", "attv"):            # specs/0045 §2: the same rule
            if d.get(k) is None:
                d.pop(k, None)
        return d
    # specs/0019: "the specifics in this fact's object were not all grounded in
    # the event text it was extracted from" — a property of the EXTRACTION,
    # never of the fact's truth. Derived once at ingest (§4b); a STORED row's
    # flag never changes (§4d — the store refuses every same-ID transition);
    # strengthening exists only pre-persist via absorption's N-ary OR.
    # StrictBool (F7): plain bool COERCES "yes"/0/1; the strict form refuses
    # every non-boolean — the 0005 P13 closed-predicate posture.
    ungrounded: StrictBool = False
    # Outcome aggregates — DERIVED, mutable-by-design life-history (recomputable
    # from the kind="outcome" episode record; engine-written via record_outcome,
    # never provenance and never an MCP surface). times_used counts uses the
    # host explicitly acted on, not recalls.
    times_used: int = 0
    outcome_counts: dict[str, int] = Field(default_factory=dict)
    last_outcome: Optional[Outcome] = None
    last_outcome_at: Optional[datetime] = None

    @property
    def active(self) -> bool:
        return self.invalidated_at is None

    @property
    def quarantined(self) -> bool:
        # A quarantined edge is an unverified third-party CLAIM — never asserted
        # as fact. Benign third-party *inferences* (employer learned from a
        # received email) are not quarantined; they're marked use_only at ingest
        # (finding B: content-type quarantine, not blanket sender distrust).
        if _census.enabled():                # the shipped default skips the machinery
            with _SITE_EDGE_QUARANTINED.consult():     # (the owner, 2026-09-19: the four hot Edge
                q = (self.relation == QUARANTINE_RELATION            # predicates cost 12.4k decisions per recall);
                     or self.provenance.disclosure == Disclosure.QUARANTINED)   # round 6, R6-2b: consulted BEFORE
                q = _SITE_EDGE_QUARANTINED.fire(q)      # the value is evaluated; the expression is repeated on the
        else:                                           # bypass path and the two are asserted to agree on every verdict
            q = (self.relation == QUARANTINE_RELATION
                 or self.provenance.disclosure == Disclosure.QUARANTINED)
        return q                                        # ONE return: the exit statement is the same in every arm (INV-7)

    @property
    def use_only(self) -> bool:
        # A benign third-party *inference* (finding B): may shape behavior, but
        # the user never confirmed it — never volunteered or asserted as fact.
        if _census.enabled():                # the shipped default skips the machinery
            with _SITE_EDGE_USE_ONLY.consult():     # (the owner, 2026-09-19: the four hot Edge
                u = self.provenance.disclosure == Disclosure.USE_ONLY   # predicates cost 12.4k decisions per recall);
                u = _SITE_EDGE_USE_ONLY.fire(u)      # round 6, R6-2b: consulted BEFORE the value is evaluated
        else:
            u = self.provenance.disclosure == Disclosure.USE_ONLY
        return u                                     # ONE return: the same exit statement in every arm (INV-7)

    @property
    def valid_now(self) -> bool:
        """THE VALID-TIME PREDICATE AT T = NOW (the S2 ruling, owner 2026-08-31,
        implemented 2026-09-04): a fact whose `valid_from` has not yet
        arrived is not assertable now — the lower bound of the half-open
        interval `[valid_from, invalidated_at)` that specs/0028 §4a step 3
        and 0030 §3 (V-INTERVAL) state for the as-of path, applied to the
        present (specs/0032 §4). The
        upper bound stays with `active` (an edge with `invalidated_at` set
        is inactive) — the future-`invalidated_at` cell is the 0019 question
        0030 deliberately leaves open, untouched here. Before this landed,
        an MCP `remember` with a `date` inside `MAX_FUTURE_SKEW` produced an
        edge that was assertable a day before it became true (measured,
        0030 §4e); with 0031 Phase A that window becomes agent-reachable,
        which is why the ruling sequences this BEFORE Phase A. UTC-aware
        comparison only."""
        if _census.enabled():                # the shipped default skips the machinery
            with _SITE_EDGE_VALID_NOW.consult():     # (the owner, 2026-09-19: the four hot Edge
                v = as_utc(self.valid_from) <= utcnow()   # predicates cost 12.4k decisions per recall);
                v = _SITE_EDGE_VALID_NOW.fire(v)      # round 6, R6-2b: consulted BEFORE the value is evaluated
        else:
            v = as_utc(self.valid_from) <= utcnow()
        return v                                      # ONE return: the same exit statement in every arm (INV-7)

    @property
    def assertable(self) -> bool:
        """Safe to state as fact: active, not a quarantined claim, not an
        unconfirmed third-party inference, AND valid now (`valid_now` — the
        S2 ruling). The gate's GROUNDED bucket keys on this — everything
        else is context, not assertion material. A not-yet-valid edge stays
        stored and becomes assertable by itself when its `valid_from`
        arrives; nothing is rewritten."""
        if _census.enabled():                # the shipped default skips the machinery
            with _SITE_EDGE_ASSERTABLE.consult():     # (the owner, 2026-09-19: the four hot Edge
                ok = (self.active and not self.quarantined and not self.use_only   # predicates cost 12.4k decisions
                      and self.valid_now)                                          # per recall); round 6, R6-2b:
                ok = _SITE_EDGE_ASSERTABLE.fire(ok)   # consulted BEFORE the value is evaluated
        else:
            ok = (self.active and not self.quarantined and not self.use_only
                  and self.valid_now)
        return ok                                     # ONE return: the same exit statement in every arm (INV-7)


class Outcome(str, Enum):
    """Did a conclusion built on memory survive contact with reality?
    Actor provenance rides on the outcome episode's authorship: human
    judgments are USER-authored (strong), LLM-judge opinions SYSTEM-authored
    (weak — a flag, never truth). Completion is not confirmation: most uses
    stay UNREVIEWED forever, and unreviewed repetition must never accumulate
    authority (the laundering failure class, via repetition)."""
    UNREVIEWED = "unreviewed"    # used, no judgment yet (the default; most stay here)
    CONFIRMED = "confirmed"      # human marked the conclusion correct
    CORRECTED = "corrected"      # human supplied the true value (strongest signal)
    CHALLENGED = "challenged"    # LLM judge disagreed — evidence-to-review
    CONCURRED = "concurred"      # LLM judge agreed — weak positive


class Episode(StoredModel):
    """A dated narrative record of what happened in one interaction/event.
    Episodes are the store's memory of events; they supply the narrative the
    graph lacks. A third-party-authored episode records that a claim was
    *received*, not that it is true — the abstention gate depends on this.

    `kind="outcome"` episodes are the outcome-tracking record (source of
    truth for the edge-level aggregate counters, which are derived state):
    each records one use-and-judgment of `edge_id`, upgradeable in place from
    UNREVIEWED when a later judgment arrives with the same evidence_ref."""
    id: str
    user_id: str
    date: str  # ISO date the event occurred (may differ from wall clock)
    summary: str
    provenance: Provenance
    kind: str = "interaction"           # "interaction" | "outcome"
    edge_id: Optional[str] = None       # outcome episodes: the edge judged
    outcome: Optional[Outcome] = None   # outcome episodes: current status
    context_ref: Optional[str] = None   # optional comparability key (e.g. rubric hash)
    # specs/0014 §4c (R5-3/R6-3): STORE-ASSIGNED consolidation output identity —
    # the position of this output within its operation's outputs. ONLY
    # `write_consolidation_output_if_current` may set it; caller-supplied values
    # on generic paths are REFUSED (fabricated store identity). Serialized in
    # the existing json blob; the EXPORT path emits it with exclude-none
    # semantics (omitted when None — R7-3's stated exception), and an explicit
    # JSON null on import is malformed. FORMAT_VERSION 4→5 rides on this field.
    consolidation_output_index: Optional[int] = None

    # --- specs/0022 §4b-ii (R18; internal S1) — episode retirement -----------
    # The owner's ruled mechanism (2026-08-17): a JSON field plus the
    # store.episodes() read seam, no DDL. The sweep retires an episode whose
    # resolved source identity is revoked, exactly as it retires an edge;
    # store.episodes() default-EXCLUDES retired rows so every reader inherits
    # the exclusion, and Q9's successor spec owns a first-class carrier.
    retired_reason: Optional[str] = None
    retired_at: Optional[datetime] = None

    # --- specs/0023 §4a (N12/N14/N15; internal S3, external F1) --------------
    # DERIVED, never stored, mirroring Edge's pair: the value already exists
    # in `disclosure` (and, post-0022, in `retired_reason`), and a second
    # stored copy is a second source of truth. The reason neither existed is
    # the reason S3 and F1 both happened — five readers could not consult a
    # property nobody had derived for this type, so each invented its own.
    @property
    def quarantined(self) -> bool:
        with _SITE_EPISODE_QUARANTINED.consult():
            return _SITE_EPISODE_QUARANTINED.fire(self.provenance.disclosure == Disclosure.QUARANTINED)

    @property
    def use_only(self) -> bool:
        # SUBSUMES the legacy signal: pre-0023 episodes carry the DEFAULT
        # disclosure (ingest never set one — S3's finding), so disclosure
        # alone would read a stored third-party episode as assertable. The
        # derived property is the floor of both carriers; disclosure is the
        # forward carrier ingest now writes, and third_party_influenced keeps
        # every legacy row fenced exactly as the open-coded sites fenced it.
        with _SITE_EPISODE_USE_ONLY.consult():
            return _SITE_EPISODE_USE_ONLY.fire((self.provenance.disclosure == Disclosure.USE_ONLY
                    or self.provenance.third_party_influenced))

    @property
    def active(self) -> bool:
        # 0022 §4b-ii: retirement is the episode's active/inactive axis
        with _SITE_EPISODE_ACTIVE.consult():
            return _SITE_EPISODE_ACTIVE.fire(self.retired_reason is None)

    @property
    def assertable(self) -> bool:
        """THE SHARED PREDICATE the text consumers call (0023 §4a-iv): safe
        to render as ordinary narrative — active (not retired by 0022's
        sweep), not a quarantined claim, not an unconfirmed third-party
        inference. LIFECYCLE MUST NOT CALL THIS (the §7a lifecycle row,
        internal R3-3): expiry applies to fenced content too, and routing
        lifecycle through assertable dropped ordinary quarantined episodes
        from aging in stores with zero revocations.

        AND valid now (the S2 ruling, 2026-09-04): an episode is the
        narrative twin of the edges the same `remember` writes — its
        `date` is an ISO date string, so a future-dated episode is not yet
        true either, and is not rendered as narrative until its date
        arrives. `valid_now` compares ISO date strings (lexical order is
        chronological for ISO dates) against today's UTC date."""
        with _SITE_EPISODE_ASSERTABLE.consult():
            return _SITE_EPISODE_ASSERTABLE.fire((self.active and not self.quarantined and not self.use_only
                    and self.valid_now))

    @property
    def valid_now(self) -> bool:
        """The episode's valid-time predicate at T = now: `date` (ISO date,
        possibly with a time part) is not after today's UTC date."""
        with _SITE_EPISODE_VALID_NOW.consult():
            return _SITE_EPISODE_VALID_NOW.fire(self.date[:10] <= utcnow().date().isoformat())

    # --- specs/0009 outcome-authorship chain (append-only history) --------------
    # Store-assigned, OUTCOME-ONLY (None on any non-outcome episode). Never
    # host-supplied: `append_outcome_if_head` mints them. `seq` is the per-chain
    # authority order (root == 1, contiguous); `supersedes_episode` links to the
    # in-chain predecessor (None at the root). `judgment_time_known` is REQUIRED
    # True/False on every v3 outcome record: True when `date` is the real judgment
    # time, False on a legacy-converted root whose `date` is the original use date
    # (H1/H8/H12). `judgment_time_known == False ⇒ seq == 1 ∧ supersedes_episode is None`.
    seq: Optional[int] = None
    supersedes_episode: Optional[str] = None
    judgment_time_known: Optional[bool] = None

    # --- specs/0010 crash-safe consolidation ------------------------------------
    # `claimed_by`/`operation_id`: on a claimed INPUT while an operation holds it
    # (cleared on release). `lineage`: on a consolidated OUTPUT, the whole claimed
    # set it absorbed (HistoricalEpisodeId strings — a namespace no live id inhabits,
    # X19); non-empty lineage is the sole "this is an output" discriminator (X16/X18).
    # `date_start`/`date_end`: the min/max input dates on an output; `date := date_start`.
    claimed_by: Optional[str] = None
    operation_id: Optional[str] = None
    lineage: Optional[list[str]] = None
    date_start: Optional[str] = None
    date_end: Optional[str] = None


class OutcomeJudgmentDraft(StoredModel):
    """The caller-owned payload of one outcome judgment (specs/0009 §4a, H9).

    STRUCTURALLY excludes every store-owned field — no `id`, `seq`,
    `supersedes_episode`: the Store's `append_outcome_if_head` mints identity
    and allocates the per-chain `seq`. Making "store-assigned" a
    property of the type is what stops a caller-supplied `seq`/`id` turning an
    append into a replace. `summary` is built by `Memory.record_outcome` before
    the Store boundary (it carries corrected-value text); `context_ref` is
    inherit-on-omit for a non-root append."""
    author: EvidenceAuthor
    event_timestamp: str
    outcome: Outcome
    summary: str
    context_ref: Optional[str] = None


# --- specs/0010 crash-safe consolidation ------------------------------------

# A consolidation output's `lineage` ids live in a namespace NO live Episode id can
# inhabit (X19): once a generation finalizes, its absorbed inputs are gone and their
# ids become HISTORICAL references — so `add_episode`/import may never mint or accept
# a live episode whose id is in this namespace, and the two can never collide.
HISTORICAL_PREFIX = "hist:"


def to_historical_id(episode_id: str) -> str:
    """The deterministic (retry-stable, no persisted map) HistoricalEpisodeId for a
    now-absorbed input — X19. Idempotent: already-historical ids pass through."""
    return episode_id if episode_id.startswith(HISTORICAL_PREFIX) \
        else f"{HISTORICAL_PREFIX}{episode_id}"


def is_historical_id(episode_id: str) -> bool:
    return episode_id.startswith(HISTORICAL_PREFIX)


class ConsolidationState(str, Enum):
    """The durable state machine of one crash-safe consolidation (specs/0010 §4b-ii).
    CLAIMED→GENERATING→OUTPUTS_DURABLE→FINALIZED is the happy path; ABANDONED is the
    cleanup-complete state a new fence may revive. OUTPUTS_DURABLE is the point of no
    return — before it nothing counts, after it everything does."""
    CLAIMED = "claimed"
    GENERATING = "generating"
    OUTPUTS_DURABLE = "outputs_durable"
    FINALIZED = "finalized"
    ABANDONED = "abandoned"


# Ops in these states are recovery-pending (pending_consolidations, X13) — NOT
# FINALIZED (done) and NOT ABANDONED (quiescent, revived only by takeover).
RECOVERY_PENDING_STATES = (ConsolidationState.CLAIMED, ConsolidationState.GENERATING,
                           ConsolidationState.OUTPUTS_DURABLE)


class ConsolidationOp(StoredModel):
    """The persistent operation record (specs/0010 §4a) — a fence alone orders but does
    not prove liveness, so the whole record is durable. `owner` is COOPERATIVE identity
    (§4a-ii), not an auth capability. `lease_duration` is a persisted bounded duration
    (seconds); the STORE sets `lease_expires_at = store_now + lease_duration`, so
    renewal has one durable source that survives restart. Every `claimed_id` belongs to
    `user_id`, and `forget_user()` erases the record with the rest of that user."""
    user_id: str
    operation_id: str
    fence: int
    state: ConsolidationState
    owner: str
    lease_duration: int              # seconds; 0 < lease_duration <= LEASE_MAX
    lease_expires_at: str            # RFC3339 UTC, store-clock-derived
    claimed_ids: list[str]


class ConsolidationOutputDraft(StoredModel):
    """The worker-owned payload of ONE consolidation output (specs/0010 §4b-ii, X22) —
    the exact store-assigned-identity shape `OutcomeJudgmentDraft` uses. STRUCTURALLY
    excludes every store-owned field — no `id`, `user_id`, `operation_id`, `claimed_by`,
    `lineage`: the store mints a fresh id, BINDS the operational fields to the fenced op
    (`lineage == op.claimed_ids`), INSERTs (never replaces), and DERIVES the trust floor
    + date range from `op.claimed_ids`, not from this draft (X23). `date_start`/`date_end`
    are the LLM's proposal; the store validates them against the claimed set (§4d-ii)."""
    summary: str
    date_start: str
    date_end: str


# --- supersession authority (specs/0003) ---------------------------------------
# The write-time supersession outcome is applied as ONE atomic, CAS-linearized plan
# (§4f). These are the plan the write layer computes, the durable refusal record the
# store keeps, and the result the store returns. Content-free by construction: a refusal
# carries opaque edge ids, the relation and two authority levels — never subject/object/
# note (§4b). RULE_VERSION and effective-authority live in `veracium.authority`.

class ContributionDraft(StoredModel):
    """specs/0014 §4b — what a consumption site emits: REFERENCES ONLY (R2-1).
    The store derives identity digests and the payload from authoritative rows
    inside the consuming transaction; there is no caller-supplied payload. A
    draft that does not resolve to a row this transaction is consuming — or
    resolves to another tenant's row — aborts the whole op (A7)."""
    site: str                      # 'absorption' | 'consolidation' (closed set)
    survivor_type: str             # 'edge' | 'episode' (R1-5: independent namespaces)
    survivor_id: str
    contributor_type: str
    contributor_id: str


class ContributionRecord(StoredModel):
    """A ledger row as read back (specs/0014 §4a/§4d). Content-free: identity
    is digests; `payload` carries scalar field names and values only.
    `contributor_type`/`contributor_ref` are the SCHEMA-v8 typed contributor
    link (0021 §7b, the 0014 amendment; the 0019 rider): populated on new
    native absorption rows from the draft's `contributor_type`/`contributor_id`;
    None on legacy (pre-v8) rows."""
    id: str
    user_id: str
    survivor_type: str
    survivor_id: str
    site: str
    identity_digest: Optional[str]
    evidence_ref_digest: Optional[str]
    payload: dict
    op_key: Optional[str]
    created_at: datetime
    contributor_type: Optional[str] = None
    contributor_ref: Optional[str] = None


class SupersessionRefusalDraft(StoredModel):
    """One refused retirement, as the write layer proposes it. The store BINDS the
    identity fields (mints `refusal_id`/`created_at`, stamps `rule_version`, validates
    `incoming_edge_id` == the plan's incoming edge and `prior_edge_id` belongs to the
    user) so a malformed caller cannot forge a refusal against an edge this commit does
    not write or another user's edge (§4f, round-6 correction C)."""
    prior_edge_id: str
    incoming_edge_id: str
    relation: str
    prior_effective: int
    incoming_effective: int
    # specs/0003/within-episode §4c: set ONLY for a within-episode refusal; the store stamps RULE_VERSION when it is
    # absent. OMITTED from the dump when None (the 0037 form), so a ladder refusal serializes, and so DIGESTS, exactly
    # as before this field existed: a receipt committed earlier still replays (the logical digest binds the dump).
    # A CLOSED value space by type, = authority.DRAFTED_RULE_VERSIONS (a test pins the two): a rule label, never
    # content, so 0041's carrier enumeration has nothing to treat; the store refuses any other value too
    rule_version: Optional[Literal["within-episode-v1"]] = None

    @model_serializer(mode="wrap")
    def _omit_absent_rule_version(self, handler):
        d = handler(self)
        if d.get("rule_version") is None:
            d.pop("rule_version", None)
        return d


class SupersessionPlan(StoredModel):
    """The WHOLE persistent outcome of one supersession, computed from a store read and
    applied all-or-nothing conditional on `expected_state` (§4f, I9).

    `insert_incoming` is EXPLICIT because the plan type decides what is representable:
    reinforcement PERSISTS the incoming edge and touches nothing else (`True`, accepted
    `0012` Design 1 — the pre-0012 refresh-and-discard form is withdrawn); absorption
    and ordinary supersession insert the incoming edge (`True`). `prior_upserts` are
    in-place refreshes (absorption notes; reinforcement no longer writes one — `0012`); `prior_invalidations`
    are `(edge_id, at, reason)` retirements/absorptions. `expected_state` is the complete
    scope fingerprint (`authority.scope_fingerprint`) the plan assumed; `operation_id` is
    the whole-plan idempotency key. `rule_version`/`store_version`/cache effects are
    Store-owned, not carried here."""
    incoming_edge: Edge
    insert_incoming: bool
    operation_id: str
    expected_state: str
    prior_upserts: list[Edge] = Field(default_factory=list)
    prior_invalidations: list[tuple[str, datetime, str]] = Field(default_factory=list)
    refusals: list[SupersessionRefusalDraft] = Field(default_factory=list)
    # specs/0014 (plan-transient — never persisted as such):
    # `contribution_drafts` — reference-only drafts, one per absorbed prior (§4b);
    # the store enforces EXACT SET EQUALITY with the plan's `absorbed_duplicate`
    # invalidations (R5-1). `absorption_pre_image` — the incoming edge's ORIGINAL
    # values over the closed §4a field set, snapshotted BEFORE the planner's
    # inheritance mutation (R3-1; canonical key order); it is the `base` side of
    # every absorption payload and enters the v2 outcome digest (R5-2/R9-2).
    contribution_drafts: list[ContributionDraft] = Field(default_factory=list)
    absorption_pre_image: Optional[dict] = None
    # `raw_request` (R7-1, plan-transient): the CANONICAL snapshot of the raw
    # edge as submitted — the COMPLETE JSON-mode dump captured by the PUBLIC
    # entry point BEFORE planning. The STORE verifies it against the plan under
    # the exhaustive field partition and computes the request digest ITSELF;
    # there is NO request_digest field on the plan (a caller-constructible
    # digest was the R7-1 forgery). Absent → phase-2 semantics only.
    raw_request: Optional[dict] = None


class CorrectionAuthorisation(StoredModel):
    """specs/0011 §4e (E5) — the INTEGRITY BINDING a correction carries into
    the atomic plan commit. Bound to five elements: (store origin, prior edge
    id, replacement value digest, kind, acting principal — 0020's element).
    The store verifies EVERY element INSIDE the transaction (the 0014
    snapshot-verification shape): an authorisation cannot be altered, replayed
    against a different prior, rebound to a different replacement value, or
    reused under a different principal.

    WHAT THIS IS NOT (R1-2): authentication. `Memory.correct()` mints it from
    caller-controlled values, so nothing here establishes that the declared
    principal is who they say they are — `correct()` is a PROTECTED HOST API
    and authenticating the principal is the host's stated obligation (§4e).
    """
    model_config = {"frozen": True}

    origin: str
    prior_edge_id: str
    replacement_digest: str
    kind: str
    principal: str


def correction_digest(value: str) -> str:
    """The ONE digest construction both the minting site and the store's
    in-transaction verifier use for `replacement_digest` — a shared carrier,
    so the two can never drift (specs/0011 §4e)."""
    import hashlib
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


class SupersessionRefusal(StoredModel):
    """A durable, content-free refusal record as read back from the store (§4b). The
    inventory `specs/0011` re-evaluates: `rule_version` stamps which policy refused."""
    refusal_id: str
    user_id: str
    prior_edge_id: str
    incoming_edge_id: str
    relation: str
    prior_effective: int
    incoming_effective: int
    rule_version: str
    created_at: datetime


class SupersessionResult(StoredModel):
    """What `apply_supersession_plan` returns on success (an `Applied`). `replayed` is
    True when a durable receipt for `operation_id` already existed and the store replayed
    it as a no-op rather than re-applying (§4f idempotency)."""
    inserted_incoming: bool
    invalidated: int
    refused: int
    replayed: bool = False


class ContestedLinkage(StoredModel):
    """Content-free linkage for an UNSEEN FENCED cross-partition challenger in a live
    refusal contention (specs/0003 §4c-ii, round-10 correction A). It carries only the
    member's position — edge id, gate partition, effective-authority — and NO memory
    content (no object/value/provenance), so a fenced lower-trust source gains no
    query-independent reach through the structured API, the same guarantee the model-
    context surface already has."""
    edge_id: str
    partition: str            # "unverified" — the fenced side of the gate
    authority: int            # effective-authority position within the contention


class ContestedGroup(StoredModel):
    """One live refusal contention as it reaches `Recall.contested` (§4c-ii). `exposed`
    carries a FULL `Edge` for every member the reach contract already exposes — the
    preserved higher-authority grounded prior, every member the deterministic same-partition
    surface renders (incl. a grounded challenger the query did not select — round-11), and
    any relevance-selected member. `linkage` carries content-free entries for the unseen
    fenced cross-partition challenger. I6's rendered surface and this structured carrier
    agree: a value rendered in `context` is a full member here, never content-free."""
    subject: str
    relation: str
    exposed: list[Edge] = Field(default_factory=list)
    linkage: list[ContestedLinkage] = Field(default_factory=list)
    # specs/0012 §4c (impl round 3): the ids of the PRESERVED PRIOR edge(s) in this
    # group — the carrier the contested packer needs to resolve the mandatory roles
    # (highest-effective-authority member + grounded prior, which MAY ALIAS). Additive,
    # defaulted; populated by _build_contested from the refusal records.
    prior_edge_ids: list[str] = Field(default_factory=list)


# specs/0004 W1/W9, 0047 §4d (RII-R2-01): every field OUTSIDE assertion_view, each with why changing it never changes
# what a compiled wiki asserts. A change to one of these keeps the cached wiki and W3's staleness counter
# (`wiki_recompile_after_writes`) refreshes it. Totality is the build gate below: a field in neither the view nor this
# table fails the import, so a new field is placed before anything can read it.
ASSERTION_VIEW_KEEPS: dict = {
    "edge": {
        "id": "the row's identity, never asserted; a same-ID write compares the views it carries",
        "user_id": "immutable on every persistence path (store/base.py's obligations)",
        "note": "an annotation; W8 retains absorption, which rewrites it",
        "volatility": "the lifecycle's input, not the compiler's",
        "invalidated_at": "retirement enters the view through wiki_drops_on(invalidation_reason)",
        "invalidation_reason": "the same: the view's liveness component",
        "supersedes": "lineage; the successor's own view is what the wiki reads",
        "original_relation": "history of a relation rename; the current `relation` is in the view",
        "needs_confirmation": "the staleness label (RII-R2-01 N1: outside wiki admission today, a question for the owner)",
        "agreement": "the agreement record, read by the gate, not by the compiler's admission",
        "att": "0051's attestation, read by the gate, not by the compiler's admission",
        "src": "0051's attestation source, the same",
        "attv": "0051's predicate version, the same",
        "times_used": "a record_outcome counter (W3: use is not a trust event)",
        "outcome_counts": "a record_outcome counter",
        "last_outcome": "a record_outcome counter",
        "last_outcome_at": "a record_outcome counter",
    },
    "provenance": {
        "evidence_ref": "the evidence's identity, never asserted",
        "observed_at": "when it was observed; `valid_from` is the asserted time",
        "confidence": "decay's input (W3: decay is staleness)",
        "source_id": "diagnostic only (specs/0006 I5: it groups, never grants)",
        "origin": "diagnostic only (specs/0006 I5)",
        "producer": "the procedural stamp's producer; the stamp itself (record_kind, basis) is in the view",
        "call_path": "audit metadata naming the agent path of an act (specs/0031 §4f); it grants nothing",
    },
    "episode": {
        "id": "the row's identity, never asserted",
        "user_id": "immutable on every persistence path (0004 §2c (i), store/base.py's add_episode obligation)",
        "kind": "an outcome episode renders by its date and summary, which are in the view",
        "edge_id": "the judged edge's id on an outcome episode",
        "outcome": "an outcome episode's status, not rendered",
        "context_ref": "a comparability key, not rendered",
        "consolidation_output_index": "consolidation metadata",
        "retired_at": "retirement enters the view as its liveness component (retired_reason is None)",
        "retired_reason": "the same: the view's liveness component",
        "seq": "outcome-chain order",
        "supersedes_episode": "outcome-chain lineage",
        "judgment_time_known": "outcome-chain metadata",
        "claimed_by": "a consolidation reservation; a cutover hides the input, which the bind reads as absence",
        "operation_id": "consolidation metadata",
        "lineage": "consolidation metadata",
        "date_start": "a consolidated span's bounds; `date` is what renders",
        "date_end": "the same",
    },
}
_ASSERTION_VIEW_READS: dict = {      # what assertion_view reads, per model (the view's side of the partition)
    "edge": {"subject", "relation", "object", "valid_from", "ungrounded", "provenance"},
    "provenance": {"disclosure", "author_of_evidence", "derived_from", "record_kind", "basis"},
    "episode": {"date", "summary", "provenance"},
}
def _check_assertion_view_partition() -> None:
    """The build gate (W5's shape), run at import: assertion_view's reads and ASSERTION_VIEW_KEEPS partition each
    model's fields totally and disjointly. (Liveness reads the retirement fields, classed as keeps with that reason;
    the unit tests hold the function to the table.)"""
    for k, m in (("edge", Edge), ("provenance", Provenance), ("episode", Episode)):
        keeps, reads = set(ASSERTION_VIEW_KEEPS[k]), _ASSERTION_VIEW_READS[k]
        if (keeps | reads) != set(m.model_fields) or keeps & reads:
            raise ImportError(
                f"assertion_view's partition of {m.__name__} is not total and disjoint: unplaced "
                f"{sorted(set(m.model_fields) - keeps - reads)}, unknown {sorted((keeps | reads) - set(m.model_fields))}, "
                f"both {sorted(keeps & reads)} — place every field in the view or in ASSERTION_VIEW_KEEPS (RII-R2-01)")


_check_assertion_view_partition()


# -- specs/0016 D2: the deletion ------------------------------------------------
# D1's deprecation surface (the lazy __getattr__s, the Field(deprecated=...)
# warning, the notice text) is RESOLVED by removal: `SourceType` is no longer
# a name this module provides, on any access path — attribute access,
# from-import, star-import, pickling — and `Provenance` has no `source_type`
# field. __all__ remains the star-import pin, now 41 names (was 42).
__all__ = [
    "BaseModel", "CONFIRMATION_RULE_VERSION", "Confirmation",
    "ConfirmationActor", "ConfirmationCallPath", "ConsolidationOp",
    "ConsolidationOutputDraft", "ConsolidationState", "ContestedGroup",
    "ContestedLinkage", "ContributionDraft", "ContributionRecord",
    "DEFAULT_EXPIRY", "DEFAULT_RELATIONS", "Disclosure", "Edge", "Enum",
    "Episode", "EvidenceAuthor", "ExpiryBehavior", "Field",
    "HISTORICAL_PREFIX", "Optional", "Outcome", "OutcomeJudgmentDraft",
    "Provenance", "QUARANTINE_RELATION", "RECOVERY_PENDING_STATES",
    "Relation", "SupersessionPlan", "SupersessionRefusal",
    "SupersessionRefusalDraft", "SupersessionResult", "Volatility",
    "annotations", "datetime", "is_historical_id", "timezone",
    "to_historical_id", "utcnow", "validate_correlation_id",
]
