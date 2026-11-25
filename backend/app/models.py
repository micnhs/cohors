"""Canonical data model (concept section 5) – SQLAlchemy ORM, schema ``pms``.

Naming follows the Fabric mirroring contract (snake_case, ``<entity>_id`` keys, uniqueidentifier/bigint/int
primary keys, JSON as nvarchar(max), no xml/vector columns).
Ledger tables: UPDATABLE_LEDGER_TABLES (updatable, system-versioned, e.g. case, submission, deadline, precedent) and
APPEND_ONLY_LEDGER_TABLES (append-only, e.g. audit_event, review_decision, reportability_decision); see the tuples below.
"""
from __future__ import annotations

import json
import uuid
from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    MetaData,
    Unicode,
    UnicodeText,
    Uuid,
    func,
    literal_column,
)
from sqlalchemy.dialects import mssql
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy.types import TypeDecorator

SCHEMA = "pms"

UPDATABLE_LEDGER_TABLES = ("case", "regulatory_report", "submission", "deadline", "case_link",
                           "precedent", "change_proposal", "gold_case")
APPEND_ONLY_LEDGER_TABLES = ("audit_event", "review_decision", "reportability_decision",
                             "ai_correction", "gold_set_version", "eval_gate_run", "shadow_run")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class UTCDateTime(TypeDecorator):
    """Stores naive UTC (datetime2), returns timezone-aware UTC."""

    impl = DateTime
    cache_ok = True

    def load_dialect_impl(self, dialect):
        return dialect.type_descriptor(mssql.DATETIME2() if dialect.name == "mssql" else DateTime())

    def process_bind_param(self, value: datetime | None, dialect):
        if value is None:
            return None
        if value.tzinfo is not None:
            value = value.astimezone(timezone.utc).replace(tzinfo=None)
        return value

    def process_result_value(self, value: datetime | None, dialect):
        if value is None:
            return None
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


class JSONText(TypeDecorator):
    """JSON persisted as nvarchar(max) (Fabric-mirroring friendly)."""

    impl = UnicodeText
    cache_ok = True

    def load_dialect_impl(self, dialect):
        return dialect.type_descriptor(mssql.NVARCHAR("max") if dialect.name == "mssql" else UnicodeText())

    def process_bind_param(self, value: Any, dialect):
        if value is None:
            return None
        return json.dumps(value, ensure_ascii=False, default=str, sort_keys=True)

    def process_result_value(self, value: str | None, dialect):
        if value is None:
            return None
        return json.loads(value)


NText = UnicodeText().with_variant(mssql.NVARCHAR("max"), "mssql")
DateCol = Date().with_variant(mssql.DATE(), "mssql")
BigId = BigInteger().with_variant(Integer, "sqlite")


class Base(DeclarativeBase):
    metadata = MetaData(schema=SCHEMA)


def _uuid() -> uuid.UUID:
    return uuid.uuid4()


def change_counter():
    """Per-row change counter of the tables the Fabric views read (replication watermark, see
    ``fabric_analytics.WATERMARK_TABLES``): 1 on insert, raised by the database itself in every ORM/Core UPDATE
    (``SET change_count = coalesce(change_count, 0) + 1``), so no increment can get lost between concurrent writers.
    Nullable because ledger tables only accept new nullable columns; rows that predate the column count as 0."""
    return mapped_column(Integer, default=1, onupdate=func.coalesce(literal_column("change_count"), 0) + 1)


# --------------------------------------------------------------------------- master data
class Actor(Base):
    __tablename__ = "actor"
    actor_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=_uuid)
    srn: Mapped[str] = mapped_column(Unicode(40), unique=True)
    role: Mapped[str] = mapped_column(Unicode(40))  # MANUFACTURER / AUTHORISED_REPRESENTATIVE / IMPORTER / NB
    name: Mapped[str] = mapped_column(Unicode(200))
    country: Mapped[str | None] = mapped_column(Unicode(2))
    status: Mapped[str] = mapped_column(Unicode(20), default="ACTIVE")
    source: Mapped[str] = mapped_column(Unicode(20), default="SEED")
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class Certificate(Base):
    __tablename__ = "certificate"
    certificate_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=_uuid)
    nb_number: Mapped[str] = mapped_column(Unicode(10))
    nb_name: Mapped[str | None] = mapped_column(Unicode(200))
    certificate_number: Mapped[str] = mapped_column(Unicode(60), unique=True)
    certificate_type: Mapped[str] = mapped_column(Unicode(200))
    valid_from: Mapped[date | None] = mapped_column(DateCol)
    valid_until: Mapped[date | None] = mapped_column(DateCol)
    # Art. 120(2) MDR / Reg. (EU) 2023/607: transition extension of a legacy (MDD/AIMDD) certificate
    transition_extended_until: Mapped[date | None] = mapped_column(DateCol)
    status: Mapped[str] = mapped_column(Unicode(20), default="VALID")
    actor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("actor.actor_id"))
    basic_udi_dis: Mapped[list | None] = mapped_column(JSONText)
    source: Mapped[str] = mapped_column(Unicode(20), default="SEED")
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class DeviceMaster(Base):
    __tablename__ = "device_master"
    device_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=_uuid)
    basic_udi_di: Mapped[str] = mapped_column(Unicode(60))
    udi_di: Mapped[str] = mapped_column(Unicode(60), unique=True)
    trade_name: Mapped[str] = mapped_column(Unicode(200))
    model: Mapped[str | None] = mapped_column(Unicode(100))
    device_family: Mapped[str] = mapped_column(Unicode(40))
    risk_class: Mapped[str] = mapped_column(Unicode(10), default="III")
    markets: Mapped[list | None] = mapped_column(JSONText)
    emdn_code: Mapped[str | None] = mapped_column(Unicode(30))
    legacy_flag: Mapped[bool] = mapped_column(Boolean, default=False)
    registered_in_eudamed: Mapped[bool] = mapped_column(Boolean, default=True)
    psr_agreements: Mapped[list | None] = mapped_column(JSONText)
    keywords: Mapped[list | None] = mapped_column(JSONText)
    actor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("actor.actor_id"))
    certificate_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("certificate.certificate_id"))
    source: Mapped[str] = mapped_column(Unicode(20), default="SEED")
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    change_count: Mapped[int | None] = change_counter()


class Lot(Base):
    __tablename__ = "lot"
    lot_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=_uuid)
    device_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("device_master.device_id"))
    lot_number: Mapped[str] = mapped_column(Unicode(60), unique=True)
    udi_pi: Mapped[str | None] = mapped_column(Unicode(80))
    manufacturing_date: Mapped[date | None] = mapped_column(DateCol)
    change_count: Mapped[int | None] = change_counter()


class LotExposure(Base):
    __tablename__ = "lot_exposure"
    exposure_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=_uuid)
    lot_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("lot.lot_id"))
    market: Mapped[str] = mapped_column(Unicode(2))
    period_start: Mapped[date] = mapped_column(DateCol)
    period_end: Mapped[date] = mapped_column(DateCol)
    units_sold: Mapped[int] = mapped_column(Integer, default=0)
    units_implanted: Mapped[int] = mapped_column(Integer, default=0)
    change_count: Mapped[int | None] = change_counter()


class ImdrfCode(Base):
    __tablename__ = "imdrf_code"
    imdrf_code_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    imdrf_code: Mapped[str] = mapped_column(Unicode(20), unique=True)
    annex: Mapped[str] = mapped_column(Unicode(2))
    term: Mapped[str] = mapped_column(Unicode(200))
    definition: Mapped[str | None] = mapped_column(NText)
    parent_code: Mapped[str | None] = mapped_column(Unicode(20))


class PmsPlanIndicator(Base):
    __tablename__ = "pms_plan_indicator"
    indicator_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=_uuid)
    code: Mapped[str] = mapped_column(Unicode(60), unique=True)
    name: Mapped[str] = mapped_column(Unicode(200))
    method: Mapped[str] = mapped_column(Unicode(30))  # POISSON | CUSUM | THRESHOLD
    threshold: Mapped[float] = mapped_column(Float)  # rate per 1000 implants (THRESHOLD) / alpha / CUSUM h
    observation_window: Mapped[str] = mapped_column(Unicode(20), default="QUARTER")
    baseline_quarters: Mapped[int] = mapped_column(Integer, default=8)
    alpha: Mapped[float] = mapped_column(Float, default=0.05)
    device_family: Mapped[str] = mapped_column(Unicode(40))
    imdrf_code: Mapped[str | None] = mapped_column(Unicode(20))
    market: Mapped[str | None] = mapped_column(Unicode(2))
    serious_only: Mapped[bool | None] = mapped_column(Boolean)  # True=serious only, False=non-serious only (Art. 88), NULL=all
    plan_version: Mapped[str] = mapped_column(Unicode(30))
    change_count: Mapped[int | None] = change_counter()


# --------------------------------------------------------------------------- signals & cases
class Signal(Base):
    __tablename__ = "signal"
    signal_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=_uuid)
    external_ref: Mapped[str | None] = mapped_column(Unicode(100))
    source: Mapped[str] = mapped_column(Unicode(20))
    reporter_type: Mapped[str | None] = mapped_column(Unicode(100))
    title: Mapped[str | None] = mapped_column(Unicode(300))
    narrative: Mapped[str | None] = mapped_column(NText)  # PII-redacted
    raw_document_ref: Mapped[str | None] = mapped_column(Unicode(500))
    content_type: Mapped[str | None] = mapped_column(Unicode(100))
    raw_sha256: Mapped[str | None] = mapped_column(Unicode(64))
    submitted_fields: Mapped[dict | None] = mapped_column(JSONText)
    extracted_fields: Mapped[dict | None] = mapped_column(JSONText)
    extraction_confidence: Mapped[float | None] = mapped_column(Float)
    # method (llm|cu|llm_vision|manual), document kind, model/analyzer + version, per-field confidence and quote
    extraction_meta: Mapped[dict | None] = mapped_column(JSONText)
    pii_redactions: Mapped[int] = mapped_column(Integer, default=0)
    awareness_date: Mapped[datetime] = mapped_column(UTCDateTime)
    event_date: Mapped[date | None] = mapped_column(DateCol)
    jurisdiction: Mapped[str | None] = mapped_column(Unicode(2))
    country: Mapped[str | None] = mapped_column(Unicode(2))
    device_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("device_master.device_id"))
    lot_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("lot.lot_id"))
    imdrf_code: Mapped[str | None] = mapped_column(Unicode(20))  # historical/seed signals
    is_serious: Mapped[bool | None] = mapped_column(Boolean)
    dedup_key: Mapped[str | None] = mapped_column(Unicode(64))
    duplicate_of_signal_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    is_historical: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(Unicode(20), default="RECEIVED")
    # evaluation/test data (eval harness, orphaned eval runs): excluded from statistics, correlation and default lists
    is_eval_data: Mapped[bool | None] = mapped_column(Boolean)
    trace_id: Mapped[str | None] = mapped_column(Unicode(32))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    change_count: Mapped[int | None] = change_counter()


class Case(Base):
    __tablename__ = "case"
    case_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=_uuid)
    case_number: Mapped[str] = mapped_column(Unicode(30), unique=True)
    status: Mapped[str] = mapped_column(Unicode(30), default="RECEIVED")
    title: Mapped[str | None] = mapped_column(Unicode(300))
    case_type: Mapped[str] = mapped_column(Unicode(20), default="INCIDENT")  # INCIDENT | TREND
    device_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("device_master.device_id"))
    lot_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("lot.lot_id"))
    device_family: Mapped[str | None] = mapped_column(Unicode(40))
    jurisdiction: Mapped[str | None] = mapped_column(Unicode(2))
    patient_pseudonym: Mapped[str | None] = mapped_column(Unicode(40))
    event_description: Mapped[str | None] = mapped_column(NText)
    event_date: Mapped[date | None] = mapped_column(DateCol)
    awareness_date: Mapped[datetime] = mapped_column(UTCDateTime)
    is_serious: Mapped[bool | None] = mapped_column(Boolean)
    ai_category: Mapped[str | None] = mapped_column(Unicode(60))
    final_category: Mapped[str | None] = mapped_column(Unicode(60))
    proposal: Mapped[dict | None] = mapped_column(JSONText)  # current consolidated AI proposal (+ medical changes)
    manual_assessment_required: Mapped[bool] = mapped_column(Boolean, default=False)
    # field -> {value, before, by, at, justification}: master data corrected by a reviewer (precedes AI extraction)
    manual_corrections: Mapped[dict | None] = mapped_column(JSONText)
    trend_signal_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    is_eval_data: Mapped[bool | None] = mapped_column(Boolean)  # see Signal.is_eval_data
    # agent output language override for this case (en|de); NULL = system/tenant setting (app.i18n)
    output_language: Mapped[str | None] = mapped_column(Unicode(5))
    first_decision_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)
    closed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    change_count: Mapped[int | None] = change_counter()

    signals: Mapped[list["CaseSignal"]] = relationship(back_populates="case", cascade="all")
    imdrf_codes: Mapped[list["CaseImdrf"]] = relationship(back_populates="case", cascade="all")


class CaseSignal(Base):
    __tablename__ = "case_signal"
    case_signal_id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    case_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("case.case_id"))
    signal_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("signal.signal_id"))
    link_type: Mapped[str] = mapped_column(Unicode(20), default="PRIMARY")  # PRIMARY | DUPLICATE | CLUSTER
    linked_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    case: Mapped[Case] = relationship(back_populates="signals")


class CaseLink(Base):
    """Updatable ledger: manual reviewer link of a case to another case, signal or (historical/KB) document.
    Removal is a status change (REMOVED + who/when/why), never a delete."""
    __tablename__ = "case_link"
    link_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=_uuid)
    case_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("case.case_id"))
    target_type: Mapped[str] = mapped_column(Unicode(20))  # CASE | SIGNAL | DOCUMENT
    target_id: Mapped[str] = mapped_column(Unicode(200))
    target_label: Mapped[str | None] = mapped_column(Unicode(300))
    link_type: Mapped[str] = mapped_column(Unicode(30))  # DUPLICATE_OF | RELATED | SAME_LOT_TREND | LITERATURE_FSN
    justification: Mapped[str] = mapped_column(NText)
    status: Mapped[str] = mapped_column(Unicode(20), default="ACTIVE")  # ACTIVE | REMOVED
    created_by: Mapped[str] = mapped_column(Unicode(100))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    removed_by: Mapped[str | None] = mapped_column(Unicode(100))
    removed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    removal_justification: Mapped[str | None] = mapped_column(NText)


class CaseImdrf(Base):
    __tablename__ = "case_imdrf"
    case_imdrf_id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    case_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("case.case_id"))
    imdrf_code: Mapped[str] = mapped_column(Unicode(20))
    annex: Mapped[str] = mapped_column(Unicode(2))
    origin: Mapped[str] = mapped_column(Unicode(10), default="AI")  # AI | HUMAN
    case: Mapped[Case] = relationship(back_populates="imdrf_codes")


class AgentAssessment(Base):
    __tablename__ = "agent_assessment"
    assessment_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=_uuid)
    case_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("case.case_id"))
    signal_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("signal.signal_id"))
    agent_name: Mapped[str] = mapped_column(Unicode(60))
    agent_version: Mapped[str] = mapped_column(Unicode(20))
    provider: Mapped[str] = mapped_column(Unicode(20))
    model: Mapped[str | None] = mapped_column(Unicode(60))
    model_version: Mapped[str | None] = mapped_column(Unicode(60))
    deployment: Mapped[str | None] = mapped_column(Unicode(60))
    reasoning_effort: Mapped[str | None] = mapped_column(Unicode(10))
    prompt_hash: Mapped[str | None] = mapped_column(Unicode(64))
    ruleset_version: Mapped[str | None] = mapped_column(Unicode(60))
    kb_snapshot: Mapped[str | None] = mapped_column(Unicode(60))
    status: Mapped[str] = mapped_column(Unicode(20), default="OK")  # OK | FAILED
    output: Mapped[dict | None] = mapped_column(JSONText)
    evidence: Mapped[list | None] = mapped_column(JSONText)
    confidence: Mapped[float | None] = mapped_column(Float)
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    trace_id: Mapped[str | None] = mapped_column(Unicode(32))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class ReportabilityDecision(Base):
    """Append-only ledger: RA reviewer decision vs. AI proposal."""

    __tablename__ = "reportability_decision"
    decision_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=_uuid)
    case_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("case.case_id"))
    ai_category: Mapped[str | None] = mapped_column(Unicode(60))
    final_category: Mapped[str] = mapped_column(Unicode(60))
    is_reportable: Mapped[bool] = mapped_column(Boolean)
    deadline_days: Mapped[int | None] = mapped_column(Integer)
    ai_overridden: Mapped[bool] = mapped_column(Boolean, default=False)
    report_type: Mapped[str | None] = mapped_column(Unicode(30))
    jurisdictions: Mapped[list | None] = mapped_column(JSONText)
    channels: Mapped[list | None] = mapped_column(JSONText)
    ai_proposal: Mapped[dict | None] = mapped_column(JSONText)
    justification: Mapped[str] = mapped_column(NText)
    decided_by: Mapped[str] = mapped_column(Unicode(120))
    decided_by_role: Mapped[str] = mapped_column(Unicode(30))
    trace_id: Mapped[str | None] = mapped_column(Unicode(32))
    decided_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


def current_decision_order() -> tuple:
    """ORDER BY for the current (latest) reportability decision of a case. Deterministic on equal timestamps and
    identical to the ontology view pms_ontology.fact_case (decided_at DESC, then decision id as string DESC)."""
    from sqlalchemy import String, cast

    return ReportabilityDecision.decided_at.desc(), cast(ReportabilityDecision.decision_id, String(36)).desc()


class ReviewDecision(Base):
    """Append-only ledger: every human decision (medical review, report edit/approval) with diff + justification."""

    __tablename__ = "review_decision"
    review_decision_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=_uuid)
    case_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("case.case_id"))
    report_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    review_type: Mapped[str] = mapped_column(Unicode(30))  # MEDICAL_REVIEW | REPORT_EDIT | REPORT_APPROVAL
    action: Mapped[str] = mapped_column(Unicode(30))
    changes: Mapped[dict | None] = mapped_column(JSONText)
    diff: Mapped[list | None] = mapped_column(JSONText)
    ai_overridden: Mapped[bool] = mapped_column(Boolean, default=False)
    justification: Mapped[str | None] = mapped_column(NText)
    user_id: Mapped[str] = mapped_column(Unicode(120))
    role: Mapped[str] = mapped_column(Unicode(30))
    trace_id: Mapped[str | None] = mapped_column(Unicode(32))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class RegulatoryReport(Base):
    __tablename__ = "regulatory_report"
    report_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=_uuid)
    case_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("case.case_id"))
    report_type: Mapped[str] = mapped_column(Unicode(30))
    version: Mapped[int] = mapped_column(Integer, default=1)
    channel: Mapped[str | None] = mapped_column(Unicode(20))
    jurisdiction: Mapped[str | None] = mapped_column(Unicode(2))
    status: Mapped[str] = mapped_column(Unicode(20), default="DRAFT")
    title: Mapped[str | None] = mapped_column(Unicode(300))
    device_family: Mapped[str | None] = mapped_column(Unicode(40))
    period_start: Mapped[date | None] = mapped_column(DateCol)
    period_end: Mapped[date | None] = mapped_column(DateCol)
    payload: Mapped[dict | None] = mapped_column(JSONText)
    rendered_markdown: Mapped[str | None] = mapped_column(NText)
    lineage: Mapped[dict | None] = mapped_column(JSONText)
    precheck: Mapped[dict | None] = mapped_column(JSONText)
    created_by: Mapped[str] = mapped_column(Unicode(120))
    updated_by: Mapped[str | None] = mapped_column(Unicode(120))
    approved_by: Mapped[str | None] = mapped_column(Unicode(120))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    approved_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    # linked follow-up chain (contract Eval2 section 3.6): NULL = initial report / sequence 0
    parent_report_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    initial_report_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    chain_sequence: Mapped[int | None] = mapped_column(Integer)
    follow_up_reason: Mapped[str | None] = mapped_column(NText)
    # approval of an incomplete MIR (section 3.5): {by, byName, at, justification}
    incomplete_ack: Mapped[dict | None] = mapped_column(JSONText)
    change_count: Mapped[int | None] = change_counter()


class Submission(Base):
    __tablename__ = "submission"
    submission_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=_uuid)
    report_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("regulatory_report.report_id"))
    gateway_submission_id: Mapped[str | None] = mapped_column(Unicode(80))
    message_id: Mapped[str | None] = mapped_column(Unicode(80))
    correlation_id: Mapped[str] = mapped_column(Unicode(80))
    channel: Mapped[str] = mapped_column(Unicode(20))
    jurisdiction: Mapped[str | None] = mapped_column(Unicode(2))
    status: Mapped[str] = mapped_column(Unicode(20), default="QUEUED")
    ack_code: Mapped[str | None] = mapped_column(Unicode(20))
    eudamed_reference: Mapped[str | None] = mapped_column(Unicode(60))
    processing_report: Mapped[dict | list | None] = mapped_column(JSONText)
    error: Mapped[str | None] = mapped_column(NText)
    submitted_by: Mapped[str] = mapped_column(Unicode(120))
    trace_id: Mapped[str | None] = mapped_column(Unicode(32))
    submitted_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    acknowledged_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    change_count: Mapped[int | None] = change_counter()


class Deadline(Base):
    __tablename__ = "deadline"
    deadline_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=_uuid)
    case_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("case.case_id"))
    report_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    deadline_type: Mapped[str] = mapped_column(Unicode(60))
    jurisdiction: Mapped[str | None] = mapped_column(Unicode(2))
    days: Mapped[int | None] = mapped_column(Integer)
    legal_basis: Mapped[str | None] = mapped_column(Unicode(200))
    start_date: Mapped[datetime] = mapped_column(UTCDateTime)
    due_at: Mapped[datetime] = mapped_column(UTCDateTime)
    status: Mapped[str] = mapped_column(Unicode(20), default="OPEN")  # OPEN | MET | MISSED | CANCELLED
    escalation_level: Mapped[int] = mapped_column(Integer, default=0)  # 0 | 50 | 75 | 90 | 100
    met_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class Alert(Base):
    __tablename__ = "alert"
    alert_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=_uuid)
    deadline_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    case_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    severity: Mapped[str] = mapped_column(Unicode(20))  # INFO | ESCALATION | CRITICAL | OVERDUE
    escalation_level: Mapped[int] = mapped_column(Integer)
    deadline_type: Mapped[str | None] = mapped_column(Unicode(60))
    target_role: Mapped[str | None] = mapped_column(Unicode(30))
    message: Mapped[str] = mapped_column(NText)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    acknowledged_at: Mapped[datetime | None] = mapped_column(UTCDateTime)


class TrendSignal(Base):
    __tablename__ = "trend_signal"
    trend_signal_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=_uuid)
    indicator_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("pms_plan_indicator.indicator_id"))
    device_family: Mapped[str] = mapped_column(Unicode(40))
    imdrf_code: Mapped[str | None] = mapped_column(Unicode(20))
    market: Mapped[str | None] = mapped_column(Unicode(2))
    window_start: Mapped[datetime] = mapped_column(UTCDateTime)
    window_end: Mapped[datetime] = mapped_column(UTCDateTime)
    observed: Mapped[int] = mapped_column(Integer)
    exposure: Mapped[int] = mapped_column(Integer)
    value: Mapped[float] = mapped_column(Float)  # rate per 1000 implants
    baseline: Mapped[float | None] = mapped_column(Float)
    threshold: Mapped[float | None] = mapped_column(Float)
    p_value: Mapped[float | None] = mapped_column(Float)
    is_breach: Mapped[bool] = mapped_column(Boolean, default=False)
    method: Mapped[str] = mapped_column(Unicode(30))
    details: Mapped[dict | None] = mapped_column(JSONText)
    plan_version: Mapped[str | None] = mapped_column(Unicode(30))
    case_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class AuditEvent(Base):
    """Append-only ledger table + SHA-256 hash chain (the chain is the ledger emulation on SQLite)."""

    __tablename__ = "audit_event"
    audit_event_id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    event_time: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    event_type: Mapped[str] = mapped_column(Unicode(60))
    object_type: Mapped[str] = mapped_column(Unicode(40))
    object_id: Mapped[str | None] = mapped_column(Unicode(60))
    case_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    actor: Mapped[str] = mapped_column(Unicode(120))
    actor_type: Mapped[str] = mapped_column(Unicode(10))  # USER | AGENT | SYSTEM
    actor_role: Mapped[str | None] = mapped_column(Unicode(30))
    from_status: Mapped[str | None] = mapped_column(Unicode(30))
    to_status: Mapped[str | None] = mapped_column(Unicode(30))
    agent_name: Mapped[str | None] = mapped_column(Unicode(60))
    agent_version: Mapped[str | None] = mapped_column(Unicode(20))
    model: Mapped[str | None] = mapped_column(Unicode(60))
    model_version: Mapped[str | None] = mapped_column(Unicode(60))
    prompt_hash: Mapped[str | None] = mapped_column(Unicode(64))
    ruleset_version: Mapped[str | None] = mapped_column(Unicode(60))
    kb_snapshot: Mapped[str | None] = mapped_column(Unicode(60))
    justification: Mapped[str | None] = mapped_column(NText)
    payload: Mapped[dict | None] = mapped_column(JSONText)
    payload_hash: Mapped[str] = mapped_column(Unicode(64))
    prev_hash: Mapped[str] = mapped_column(Unicode(64))
    record_hash: Mapped[str] = mapped_column(Unicode(64))
    trace_id: Mapped[str | None] = mapped_column(Unicode(32))


# ------------------------------------------------------------------------------------------ learning loop (controlled)
class AiCorrection(Base):
    """Append-only ledger: one row per field a human corrected vs. the AI result (feedback dataset, reason catalogue)."""

    __tablename__ = "ai_correction"
    correction_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=_uuid)
    case_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    review_decision_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    source: Mapped[str] = mapped_column(Unicode(20))  # MEDICAL_REVIEW | RA_REVIEW | FIELD_EDIT | DUPLICATE_LINK
    field: Mapped[str] = mapped_column(Unicode(60))
    agent_name: Mapped[str | None] = mapped_column(Unicode(60))
    ai_value: Mapped[Any] = mapped_column(JSONText, nullable=True)
    human_value: Mapped[Any] = mapped_column(JSONText, nullable=True)
    ai_origin: Mapped[bool] = mapped_column(Boolean, default=True)  # False: value was not produced by an agent
    reason_code: Mapped[str] = mapped_column(Unicode(40))
    reason_text: Mapped[str | None] = mapped_column(NText)
    justification: Mapped[str | None] = mapped_column(NText)
    agent_version: Mapped[str | None] = mapped_column(Unicode(20))
    model: Mapped[str | None] = mapped_column(Unicode(60))
    prompt_hash: Mapped[str | None] = mapped_column(Unicode(64))
    ruleset_version: Mapped[str | None] = mapped_column(Unicode(60))
    device_family: Mapped[str | None] = mapped_column(Unicode(40))
    jurisdiction: Mapped[str | None] = mapped_column(Unicode(2))
    user_id: Mapped[str] = mapped_column(Unicode(120))
    role: Mapped[str | None] = mapped_column(Unicode(30))
    trace_id: Mapped[str | None] = mapped_column(Unicode(32))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class Precedent(Base):
    """Updatable ledger: QA-approved, closed, pseudonymised case with the reviewers' final decision (precedent index)."""

    __tablename__ = "precedent"
    precedent_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=_uuid)
    precedent_key: Mapped[str] = mapped_column(Unicode(30))  # PRC-0001
    case_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    status: Mapped[str] = mapped_column(Unicode(20), default="CANDIDATE")  # CANDIDATE | APPROVED | RETIRED
    device_family: Mapped[str | None] = mapped_column(Unicode(40))
    product_name: Mapped[str | None] = mapped_column(Unicode(200))
    lot_number: Mapped[str | None] = mapped_column(Unicode(60))
    jurisdiction: Mapped[str | None] = mapped_column(Unicode(2))
    source: Mapped[str | None] = mapped_column(Unicode(30))
    outcome: Mapped[str | None] = mapped_column(Unicode(30))  # DEATH | SERIOUS | NON_SERIOUS | NONE
    outcomes: Mapped[list | None] = mapped_column(JSONText)
    failure_mechanism: Mapped[list | None] = mapped_column(JSONText)  # IMDRF Annex A/E codes
    imdrf: Mapped[dict | None] = mapped_column(JSONText)
    summary: Mapped[str | None] = mapped_column(NText)  # pseudonymised narrative summary
    final_category: Mapped[str | None] = mapped_column(Unicode(60))
    reportable: Mapped[bool | None] = mapped_column(Boolean)
    deadline_days: Mapped[int | None] = mapped_column(Integer)
    causality: Mapped[str | None] = mapped_column(Unicode(40))
    severity: Mapped[str | None] = mapped_column(Unicode(30))
    decision_rationale: Mapped[str | None] = mapped_column(NText)
    ai_corrected: Mapped[bool] = mapped_column(Boolean, default=False)
    ruleset_version: Mapped[str | None] = mapped_column(Unicode(60))
    review_due: Mapped[date | None] = mapped_column(DateCol)
    pseudonymised: Mapped[bool] = mapped_column(Boolean, default=False)
    created_by: Mapped[str] = mapped_column(Unicode(120))
    approved_by: Mapped[str | None] = mapped_column(Unicode(120))
    approved_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class ChangeProposal(Base):
    """Updatable ledger: rule/prompt change proposal derived from correction patterns (change control, four-eyes)."""

    __tablename__ = "change_proposal"
    proposal_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=_uuid)
    proposal_key: Mapped[str] = mapped_column(Unicode(30))  # CP-0001
    kind: Mapped[str] = mapped_column(Unicode(10))  # RULE | PROMPT
    title: Mapped[str] = mapped_column(Unicode(300))
    target_agent: Mapped[str | None] = mapped_column(Unicode(60))
    pattern: Mapped[dict | None] = mapped_column(JSONText)
    change: Mapped[dict | None] = mapped_column(JSONText)
    evidence: Mapped[list | None] = mapped_column(JSONText)
    status: Mapped[str] = mapped_column(Unicode(20), default="PROPOSED")  # PROPOSED|UNDER_REVIEW|APPROVED|RELEASED|REJECTED
    shadow: Mapped[bool] = mapped_column(Boolean, default=False)
    released_version: Mapped[str | None] = mapped_column(Unicode(60))
    gate_run_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    created_by: Mapped[str] = mapped_column(Unicode(120))
    reviewed_by: Mapped[str | None] = mapped_column(Unicode(120))
    approved_by: Mapped[str | None] = mapped_column(Unicode(120))
    released_by: Mapped[str | None] = mapped_column(Unicode(120))
    decision_note: Mapped[str | None] = mapped_column(NText)
    approved_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    released_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class GoldCase(Base):
    """Updatable ledger: curated gold case (expected values) for the evaluation gate; TWIN = anti-anchoring twin."""

    __tablename__ = "gold_case"
    gold_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=_uuid)
    gold_key: Mapped[str] = mapped_column(Unicode(40))
    case_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    kind: Mapped[str] = mapped_column(Unicode(10), default="CASE")  # CASE | TWIN
    origin: Mapped[str] = mapped_column(Unicode(20), default="PROMOTED")  # SEED | PROMOTED | TWIN
    twin_of: Mapped[str | None] = mapped_column(Unicode(40))  # precedent_key / gold_key
    status: Mapped[str] = mapped_column(Unicode(20), default="CANDIDATE")  # CANDIDATE | APPROVED | REJECTED
    contested: Mapped[bool] = mapped_column(Boolean, default=False)
    signal: Mapped[dict | None] = mapped_column(JSONText)  # pseudonymised input (signal JSON)
    expected: Mapped[dict | None] = mapped_column(JSONText)
    debatable: Mapped[bool] = mapped_column(Boolean, default=False)
    note: Mapped[str | None] = mapped_column(NText)
    pseudonymised: Mapped[bool] = mapped_column(Boolean, default=False)
    created_by: Mapped[str] = mapped_column(Unicode(120))
    curated_by: Mapped[str | None] = mapped_column(Unicode(120))
    approved_by: Mapped[str | None] = mapped_column(Unicode(120))
    approved_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class GoldSetVersion(Base):
    """Append-only ledger: immutable, versioned snapshot of the approved gold set."""

    __tablename__ = "gold_set_version"
    gold_set_version_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=_uuid)
    version: Mapped[str] = mapped_column(Unicode(20))
    gold_keys: Mapped[list | None] = mapped_column(JSONText)
    entries: Mapped[list | None] = mapped_column(JSONText)
    changelog: Mapped[str | None] = mapped_column(NText)
    content_hash: Mapped[str] = mapped_column(Unicode(64))
    created_by: Mapped[str] = mapped_column(Unicode(120))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class EvalGateRun(Base):
    """Append-only ledger: evaluation gate run (gold set vs. production or candidate version)."""

    __tablename__ = "eval_gate_run"
    gate_run_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=_uuid)
    candidate_label: Mapped[str] = mapped_column(Unicode(120))
    proposal_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    gold_set_version: Mapped[str | None] = mapped_column(Unicode(20))
    provider: Mapped[str | None] = mapped_column(Unicode(20))
    status: Mapped[str] = mapped_column(Unicode(20))  # PASSED | FAILED | ERROR
    metrics: Mapped[dict | None] = mapped_column(JSONText)
    baseline_metrics: Mapped[dict | None] = mapped_column(JSONText)
    failures: Mapped[list | None] = mapped_column(JSONText)
    results: Mapped[list | None] = mapped_column(JSONText)
    created_by: Mapped[str] = mapped_column(Unicode(120))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class ShadowRun(Base):
    """Append-only ledger: candidate version assessed a live case in parallel (comparison only, never applied)."""

    __tablename__ = "shadow_run"
    shadow_run_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=_uuid)
    case_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    proposal_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    candidate_label: Mapped[str] = mapped_column(Unicode(120))
    production: Mapped[dict | None] = mapped_column(JSONText)
    candidate: Mapped[dict | None] = mapped_column(JSONText)
    delta: Mapped[list | None] = mapped_column(JSONText)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class MirrorHeartbeat(Base):
    """Single row (id 1) the backend rewrites every FABRIC_HEARTBEAT_SECONDS (off by default). Mirrored to Fabric, its
    age in ``pms_analytics.v_data_freshness`` tells Power BI and the Data Agent how far replication has progressed.
    Technical, not regulatory data: no ledger, never part of the replication watermark."""

    __tablename__ = "mirror_heartbeat"
    heartbeat_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    beat_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    interval_seconds: Mapped[int] = mapped_column(Integer)
    stale_after_seconds: Mapped[int] = mapped_column(Integer)
    writer: Mapped[str | None] = mapped_column(Unicode(120))


class AppSetting(Base):
    """System/tenant settings (e.g. agent output language, report language). Changes are audited."""

    __tablename__ = "app_setting"
    key: Mapped[str] = mapped_column(Unicode(80), primary_key=True)
    value: Mapped[str | None] = mapped_column(Unicode(400))
    updated_by: Mapped[str | None] = mapped_column(Unicode(200))
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class UserPreference(Base):
    """Per-user UI preferences (language). Not regulatory data – no ledger."""

    __tablename__ = "user_preference"
    user_id: Mapped[str] = mapped_column(Unicode(200), primary_key=True)
    language: Mapped[str | None] = mapped_column(Unicode(5))
    display_name: Mapped[str | None] = mapped_column(Unicode(200))  # user directory for display (decisions, reports)
    email: Mapped[str | None] = mapped_column(Unicode(200))
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


from .technical import models as _technical_models  # noqa: E402,F401  (product database tables, additive)
