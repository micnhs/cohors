"""ORM tables of the product database (schema ``pms``, additive; FKs only to device_master / lot)."""
from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import Boolean, Float, ForeignKey, Integer, Unicode, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from ..models import Base, DateCol, JSONText, NText, UTCDateTime, _uuid, utcnow


class ProductTechnical(Base):
    """One row per device master (incl. legacy variants) -> product code of the technical file."""

    __tablename__ = "product_technical"
    product_technical_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=_uuid)
    device_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("device_master.device_id"), unique=True)
    product_code: Mapped[str] = mapped_column(Unicode(20), index=True)
    slug: Mapped[str] = mapped_column(Unicode(60))
    is_primary: Mapped[bool] = mapped_column(Boolean, default=True)
    summary: Mapped[str | None] = mapped_column(NText)
    assembly: Mapped[list | None] = mapped_column(JSONText)
    interfaces: Mapped[list | None] = mapped_column(JSONText)
    clinical: Mapped[list | None] = mapped_column(JSONText)
    construction_ref: Mapped[str | None] = mapped_column(Unicode(40))
    source_version: Mapped[str] = mapped_column(Unicode(64))
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class ProductSpec(Base):
    __tablename__ = "product_spec"
    spec_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=_uuid)
    device_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("device_master.device_id"), index=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    attribute: Mapped[str] = mapped_column(Unicode(200))
    value: Mapped[str] = mapped_column(Unicode(400))
    unit: Mapped[str | None] = mapped_column(Unicode(40))
    tolerance: Mapped[str | None] = mapped_column(Unicode(200))
    source_doc: Mapped[str | None] = mapped_column(Unicode(40))


class DesignComponent(Base):
    """Bill of materials / component tree (hierarchical via parent_id)."""

    __tablename__ = "design_component"
    component_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=_uuid)
    device_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("device_master.device_id"), index=True)
    parent_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("design_component.component_id"))
    item_no: Mapped[str] = mapped_column(Unicode(20))
    name: Mapped[str] = mapped_column(Unicode(200))
    material: Mapped[str | None] = mapped_column(Unicode(400))
    standard: Mapped[str | None] = mapped_column(Unicode(200))
    dimensions: Mapped[str | None] = mapped_column(Unicode(400))
    supplier: Mapped[str | None] = mapped_column(Unicode(200))
    process: Mapped[str | None] = mapped_column(NText)
    lot_key: Mapped[str | None] = mapped_column(Unicode(60))
    hazard_ids: Mapped[list | None] = mapped_column(JSONText)
    test_refs: Mapped[list | None] = mapped_column(JSONText)
    source_doc: Mapped[str | None] = mapped_column(Unicode(40))


class VerificationTest(Base):
    """Design verification bench test results (one row per measured feature)."""

    __tablename__ = "verification_test"
    verification_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=_uuid)
    device_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("device_master.device_id"), index=True)
    test_id: Mapped[str] = mapped_column(Unicode(30))
    title: Mapped[str] = mapped_column(Unicode(200))
    standard: Mapped[str | None] = mapped_column(Unicode(300))
    n: Mapped[int | None] = mapped_column(Integer)
    n_text: Mapped[str | None] = mapped_column(Unicode(200))
    feature: Mapped[str] = mapped_column(Unicode(200))
    criterion: Mapped[str | None] = mapped_column(Unicode(200))
    measured: Mapped[str | None] = mapped_column(Unicode(300))
    value_min: Mapped[float | None] = mapped_column(Float)
    value_mean: Mapped[float | None] = mapped_column(Float)
    value_max: Mapped[float | None] = mapped_column(Float)
    value_sd: Mapped[float | None] = mapped_column(Float)
    result: Mapped[str | None] = mapped_column(Unicode(60))
    report_ref: Mapped[str | None] = mapped_column(Unicode(40))
    conclusion: Mapped[str | None] = mapped_column(NText)


class LotRelease(Base):
    """Lot release record header (device history record excerpt)."""

    __tablename__ = "lot_release"
    lot_release_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=_uuid)
    lot_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("lot.lot_id"), unique=True)
    record_ref: Mapped[str] = mapped_column(Unicode(40))
    quantity: Mapped[int | None] = mapped_column(Integer)
    release_date: Mapped[date | None] = mapped_column(DateCol)
    legacy: Mapped[bool] = mapped_column(Boolean, default=False)
    remarks: Mapped[list | None] = mapped_column(JSONText)
    deviation_refs: Mapped[list | None] = mapped_column(JSONText)  # NCR / CAPA / change request / change notice


class LotQaRecord(Base):
    __tablename__ = "lot_qa_record"
    qa_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=_uuid)
    lot_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("lot.lot_id"), index=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    test_key: Mapped[str | None] = mapped_column(Unicode(20))
    test: Mapped[str] = mapped_column(Unicode(200))
    method: Mapped[str | None] = mapped_column(Unicode(200))
    n: Mapped[str | None] = mapped_column(Unicode(20))
    value: Mapped[float | None] = mapped_column(Float)
    text_value: Mapped[str | None] = mapped_column(Unicode(300))
    lower_limit: Mapped[float | None] = mapped_column(Float)
    upper_limit: Mapped[float | None] = mapped_column(Float)
    nominal: Mapped[float | None] = mapped_column(Float)
    unit: Mapped[str | None] = mapped_column(Unicode(30))
    status: Mapped[str] = mapped_column(Unicode(20))  # PASS | NEAR_LIMIT | OOS | INFO
    margin_pct: Mapped[float | None] = mapped_column(Float)  # distance to the nearest limit, % of the tolerance band
    record_ref: Mapped[str | None] = mapped_column(Unicode(40))


class LotComponent(Base):
    """Component / supplier lots used in a production lot (resolved to the BOM item)."""

    __tablename__ = "lot_component"
    lot_component_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=_uuid)
    lot_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("lot.lot_id"), index=True)
    component_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("design_component.component_id"))
    entry: Mapped[str] = mapped_column(Unicode(300))
    component_lot: Mapped[str | None] = mapped_column(Unicode(60))
    supplier: Mapped[str | None] = mapped_column(Unicode(200))


class RiskHazard(Base):
    __tablename__ = "risk_hazard"
    risk_hazard_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=_uuid)
    device_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("device_master.device_id"), index=True)
    hazard_id: Mapped[str] = mapped_column(Unicode(30))
    hazard: Mapped[str] = mapped_column(Unicode(300))
    harm: Mapped[str | None] = mapped_column(NText)
    imdrf_codes: Mapped[list | None] = mapped_column(JSONText)
    severity: Mapped[int | None] = mapped_column(Integer)
    probability_before: Mapped[int | None] = mapped_column(Integer)
    probability_after: Mapped[int | None] = mapped_column(Integer)
    expected_side_effect: Mapped[bool] = mapped_column(Boolean, default=False)
    rate_per_1000_quarter: Mapped[float | None] = mapped_column(Float)
    sequence: Mapped[str | None] = mapped_column(NText)
    controls: Mapped[str | None] = mapped_column(NText)
    verification: Mapped[str | None] = mapped_column(NText)
    residual_risk: Mapped[str | None] = mapped_column(NText)
    component_items: Mapped[list | None] = mapped_column(JSONText)
    report_ref: Mapped[str | None] = mapped_column(Unicode(40))


class TechnicalDocument(Base):
    __tablename__ = "technical_document"
    technical_document_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=_uuid)
    device_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("device_master.device_id"), index=True)
    lot_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("lot.lot_id"))
    doc_no: Mapped[str] = mapped_column(Unicode(40), unique=True)
    doc_type: Mapped[str] = mapped_column(Unicode(40))
    title: Mapped[str] = mapped_column(Unicode(300))
    path: Mapped[str] = mapped_column(Unicode(300))


TABLES = [t.__table__ for t in (ProductTechnical, ProductSpec, DesignComponent, VerificationTest, LotRelease, LotQaRecord,
                                LotComponent, RiskHazard, TechnicalDocument)]
