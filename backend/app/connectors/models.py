"""Connector tables (schema ``pms``) in their own metadata so ``app.db_schema``/``schema.sql`` stay untouched.

The tables reference core rows (signal, device_master, case) by plain uuid columns (no cross-metadata foreign keys);
``ensure_tables`` creates them idempotently after ``init_db`` on SQLite and on Azure SQL.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import Boolean, Float, Integer, MetaData, Unicode, UniqueConstraint, Uuid
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from ..models import SCHEMA, DateCol, JSONText, NText, UTCDateTime, _uuid, utcnow


class ConnectorBase(DeclarativeBase):
    metadata = MetaData(schema=SCHEMA)


class ConnectorRun(ConnectorBase):
    """One fetch run (FSN authority, EUDAMED master data, literature source)."""
    __tablename__ = "connector_run"
    run_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=_uuid)
    kind: Mapped[str] = mapped_column(Unicode(20))  # FSN | MASTERDATA | LITERATURE
    source: Mapped[str] = mapped_column(Unicode(40))  # MHRA | BFARM | HPRA | ANSM | EUDAMED | PUBMED | ...
    trigger: Mapped[str] = mapped_column(Unicode(20), default="SCHEDULE")  # SCHEDULE | MANUAL | TEST
    status: Mapped[str] = mapped_column(Unicode(20), default="RUNNING")  # RUNNING | OK | PARTIAL | FAILED | SKIPPED
    started_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    stats: Mapped[dict | None] = mapped_column(JSONText)
    error: Mapped[str | None] = mapped_column(NText)
    cursor_before: Mapped[str | None] = mapped_column(Unicode(200))
    cursor_after: Mapped[str | None] = mapped_column(Unicode(200))
    started_by: Mapped[str | None] = mapped_column(Unicode(100))


class ConnectorCursor(ConnectorBase):
    """Last-seen cursor per source for incremental fetching (e.g. ``FSN:MHRA`` -> ISO timestamp)."""
    __tablename__ = "connector_cursor"
    cursor_key: Mapped[str] = mapped_column(Unicode(80), primary_key=True)
    value: Mapped[str | None] = mapped_column(Unicode(200))
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)


class FsnNotice(ConnectorBase):
    """Normalised Field Safety Notice of a competent authority (FSN signal)."""
    __tablename__ = "fsn_notice"
    __table_args__ = (UniqueConstraint("authority", "authority_ref", name="uq_fsn_notice_authority_ref"),)
    fsn_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=_uuid)
    authority: Mapped[str] = mapped_column(Unicode(10))  # BFARM | HPRA | MHRA | ANSM
    country: Mapped[str | None] = mapped_column(Unicode(2))
    authority_ref: Mapped[str] = mapped_column(Unicode(120))
    title: Mapped[str] = mapped_column(Unicode(500))
    manufacturer: Mapped[str | None] = mapped_column(Unicode(200))
    device_name: Mapped[str | None] = mapped_column(Unicode(300))
    device_type: Mapped[str | None] = mapped_column(Unicode(200))
    models: Mapped[list | None] = mapped_column(JSONText)  # model / REF numbers
    lots: Mapped[list | None] = mapped_column(JSONText)
    udi_dis: Mapped[list | None] = mapped_column(JSONText)
    action_type: Mapped[str] = mapped_column(Unicode(20), default="OTHER")  # RECALL|IFU_CHANGE|SOFTWARE_UPDATE|ADVISORY|OTHER
    problem: Mapped[str | None] = mapped_column(NText)
    risk: Mapped[str | None] = mapped_column(NText)
    implantable: Mapped[bool | None] = mapped_column(Boolean)
    implanted_devices_affected: Mapped[bool | None] = mapped_column(Boolean)
    required_actions: Mapped[str | None] = mapped_column(NText)
    response_deadline: Mapped[date | None] = mapped_column(DateCol)
    published_at: Mapped[date | None] = mapped_column(DateCol)
    url: Mapped[str] = mapped_column(Unicode(1000))
    document_url: Mapped[str | None] = mapped_column(Unicode(1000))
    raw_document_ref: Mapped[str | None] = mapped_column(Unicode(500))
    content_type: Mapped[str | None] = mapped_column(Unicode(100))
    raw_sha256: Mapped[str | None] = mapped_column(Unicode(64))
    text: Mapped[str | None] = mapped_column(NText)
    extraction: Mapped[dict | None] = mapped_column(JSONText)  # method, per-field quotes
    match_class: Mapped[str] = mapped_column(Unicode(30), default="IRRELEVANT")  # OWN_PRODUCT|COMPETITOR_SIMILAR|IRRELEVANT
    match_details: Mapped[dict | None] = mapped_column(JSONText)
    matched_device_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    device_family: Mapped[str | None] = mapped_column(Unicode(40))
    # NEW | FORWARDED (signal created) | TRANSFER_REVIEW | REVIEWED | FILTERED | DUPLICATE
    status: Mapped[str] = mapped_column(Unicode(20), default="NEW")
    dedup_key: Mapped[str | None] = mapped_column(Unicode(64))
    duplicate_of_fsn_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    signal_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    review_category: Mapped[str | None] = mapped_column(Unicode(30))  # NOT_AN_INCIDENT for transferability reviews
    review_outcome: Mapped[str | None] = mapped_column(Unicode(30))  # NOT_TRANSFERABLE | TRANSFERABLE | ...
    review_comment: Mapped[str | None] = mapped_column(NText)
    reviewed_by: Mapped[str | None] = mapped_column(Unicode(100))
    reviewed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    run_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)


class MasterdataDelta(ConnectorBase):
    """Difference between EUDAMED (official data API) and local master data – review item, never auto-applied."""
    __tablename__ = "masterdata_delta"
    delta_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=_uuid)
    entity: Mapped[str] = mapped_column(Unicode(20))  # ACTOR | DEVICE | CERTIFICATE
    local_key: Mapped[str] = mapped_column(Unicode(120))  # SRN / UDI-DI / certificate number
    local_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    field: Mapped[str] = mapped_column(Unicode(60))
    local_value: Mapped[str | None] = mapped_column(Unicode(500))
    remote_value: Mapped[str | None] = mapped_column(Unicode(500))
    severity: Mapped[str] = mapped_column(Unicode(10), default="INFO")  # INFO | WARNING | CRITICAL
    rule: Mapped[str | None] = mapped_column(Unicode(60))  # e.g. ART120_CERT_EXPIRED
    message: Mapped[str | None] = mapped_column(NText)
    remote_snapshot: Mapped[dict | None] = mapped_column(JSONText)  # PII-stripped
    applicable: Mapped[bool] = mapped_column(Boolean, default=True)  # accepting writes remote_value locally
    status: Mapped[str] = mapped_column(Unicode(20), default="OPEN")  # OPEN | ACCEPTED | REJECTED | RESOLVED
    fingerprint: Mapped[str] = mapped_column(Unicode(64))
    decided_by: Mapped[str | None] = mapped_column(Unicode(100))
    decided_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    decision_comment: Mapped[str | None] = mapped_column(NText)
    run_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    last_seen_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class LiteratureProfile(ConnectorBase):
    """Versioned literature search profile per product (each change = new row, previous row ``is_current=False``)."""
    __tablename__ = "literature_profile"
    __table_args__ = (UniqueConstraint("profile_key", "version", name="uq_literature_profile_version"),)
    profile_row_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=_uuid)
    profile_key: Mapped[str] = mapped_column(Unicode(60))
    version: Mapped[int] = mapped_column(Integer, default=1)
    is_current: Mapped[bool] = mapped_column(Boolean, default=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    name: Mapped[str] = mapped_column(Unicode(200))
    device_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    device_family: Mapped[str | None] = mapped_column(Unicode(40))
    emdn_code: Mapped[str | None] = mapped_column(Unicode(30))
    trade_names: Mapped[list | None] = mapped_column(JSONText)
    manufacturer: Mapped[str | None] = mapped_column(Unicode(200))
    device_terms: Mapped[list | None] = mapped_column(JSONText)  # device type / synonyms
    hazard_terms: Mapped[list | None] = mapped_column(JSONText)  # from the risk management file
    sources: Mapped[list | None] = mapped_column(JSONText)
    change_note: Mapped[str | None] = mapped_column(Unicode(500))
    created_by: Mapped[str | None] = mapped_column(Unicode(100))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class LiteratureHit(ConnectorBase):
    """Publication / registry record found by a search profile, screened by ``pms-literature-screening``."""
    __tablename__ = "literature_hit"
    hit_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=_uuid)
    source: Mapped[str] = mapped_column(Unicode(20))  # PUBMED | EUROPEPMC | CROSSREF | CTGOV | OPENFDA
    source_id: Mapped[str] = mapped_column(Unicode(120))
    pmid: Mapped[str | None] = mapped_column(Unicode(20))
    pmcid: Mapped[str | None] = mapped_column(Unicode(20))
    doi: Mapped[str | None] = mapped_column(Unicode(200))
    nct_id: Mapped[str | None] = mapped_column(Unicode(20))
    dedup_key: Mapped[str] = mapped_column(Unicode(220))
    title: Mapped[str] = mapped_column(Unicode(1000))
    authors: Mapped[str | None] = mapped_column(Unicode(1000))
    journal: Mapped[str | None] = mapped_column(Unicode(300))
    publication_date: Mapped[date | None] = mapped_column(DateCol)
    publication_type: Mapped[str | None] = mapped_column(Unicode(200))
    abstract: Mapped[str | None] = mapped_column(NText)
    url: Mapped[str | None] = mapped_column(Unicode(1000))
    open_access: Mapped[bool] = mapped_column(Boolean, default=False)
    fulltext_available: Mapped[bool] = mapped_column(Boolean, default=False)
    raw_document_ref: Mapped[str | None] = mapped_column(Unicode(500))
    content_type: Mapped[str | None] = mapped_column(Unicode(100))
    raw_sha256: Mapped[str | None] = mapped_column(Unicode(64))
    profile_key: Mapped[str | None] = mapped_column(Unicode(60))
    profile_version: Mapped[int | None] = mapped_column(Integer)
    matched_terms: Mapped[list | None] = mapped_column(JSONText)
    # CASE_REPORT_OWN_DEVICE | SAFETY_SIGNAL_DEVICE_CLASS | STATE_OF_THE_ART | IRRELEVANT
    classification: Mapped[str | None] = mapped_column(Unicode(40))
    confidence: Mapped[float | None] = mapped_column(Float)
    rationale: Mapped[str | None] = mapped_column(NText)
    citations: Mapped[list | None] = mapped_column(JSONText)
    screening: Mapped[dict | None] = mapped_column(JSONText)  # agent meta (model, prompt hash, provider, ...)
    matched_device_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    device_family: Mapped[str | None] = mapped_column(Unicode(40))
    # NEW | MANUAL_SCREENING | IMPORTED (signal) | TRANSFER_REVIEW | SOTA | FILTERED | ACCEPTED | DISCARDED | DUPLICATE
    status: Mapped[str] = mapped_column(Unicode(20), default="NEW")
    duplicate_of_hit_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    signal_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    linked_case_ids: Mapped[list | None] = mapped_column(JSONText)
    linked_signal_ids: Mapped[list | None] = mapped_column(JSONText)
    decided_by: Mapped[str | None] = mapped_column(Unicode(100))
    decided_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    decision_reason: Mapped[str | None] = mapped_column(NText)
    run_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)


def ensure_tables(engine: Engine | None = None) -> None:
    """Create the connector tables if missing (idempotent; SQLite translates schema ``pms`` away)."""
    if engine is None:
        from ..database import get_engine

        engine = get_engine()
    ConnectorBase.metadata.create_all(engine, checkfirst=True)
