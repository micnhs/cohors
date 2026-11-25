"""API input schemas (Pydantic). Accept the frontend camelCase shape and snake_case aliases."""
from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, field_validator

# frontend criticality enum (types.ts) <-> detailed rule-pack category
RULE_TO_UI = {
    "SPHT": "SPHT",
    "DEATH_OR_UNANTICIPATED_SERIOUS_DETERIORATION": "DEATH_OR_SERIOUS_DETERIORATION",
    "OTHER_SERIOUS_INCIDENT": "SERIOUS_INCIDENT",
    "NON_SERIOUS_INCIDENT": "NON_SERIOUS",
    "EXPECTED_SIDE_EFFECT": "NON_SERIOUS",
    "TREND": "NON_SERIOUS",
    "INSUFFICIENT_INFORMATION": "NON_SERIOUS",
    "NOT_DEVICE_RELATED": "NOT_AN_INCIDENT",
    "NO_INDIVIDUAL_INCIDENT": "NOT_AN_INCIDENT",
}
UI_TO_RULE = {
    "SPHT": "SPHT",
    "DEATH_OR_SERIOUS_DETERIORATION": "DEATH_OR_UNANTICIPATED_SERIOUS_DETERIORATION",
    "SERIOUS_INCIDENT": "OTHER_SERIOUS_INCIDENT",
    "NON_SERIOUS": "NON_SERIOUS_INCIDENT",
    "NOT_AN_INCIDENT": "NOT_DEVICE_RELATED",
}
DAYS_TO_RULE = {2: "SPHT", 10: "DEATH_OR_UNANTICIPATED_SERIOUS_DETERIORATION", 15: "OTHER_SERIOUS_INCIDENT"}


def rule_category(value: str | None) -> str | None:
    if not value:
        return None
    v = value.upper()
    return v if v in RULE_TO_UI else UI_TO_RULE.get(v, v)


def _a(*names: str) -> AliasChoices:
    return AliasChoices(*names)


class _In(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="allow")


class DeviceIn(_In):
    udi_di: str | None = Field(None, validation_alias=_a("udiDi", "udi_di"))
    trade_name: str | None = Field(None, validation_alias=_a("tradeName", "trade_name"))
    lot: str | None = Field(None, validation_alias=_a("lot", "lotNumber", "lot_number"))
    serial_number: str | None = Field(None, validation_alias=_a("serialNumber", "serial_number"))


class PatientIn(_In):
    age_years: int | None = Field(None, validation_alias=_a("ageYears", "age_years", "age"))
    sex: str | None = None


SIGNAL_SOURCES = ("HOSPITAL", "LITERATURE", "AUTHORITY", "EUDAMED", "QUALITY_TEST", "PATIENT", "SOCIAL_MEDIA")


class SignalIn(_In):
    """``POST /api/signals`` (frontend SignalCreate; sample files use the same shape)."""
    source_type: str = Field("HOSPITAL", validation_alias=_a("sourceType", "source_type", "source"))
    jurisdiction: str | None = None
    country: str | None = None
    awareness_date: datetime | date | None = Field(None, validation_alias=_a("awarenessDate", "awareness_date"))
    title: str | None = None
    narrative: str | None = None
    document_text: str | None = Field(None, validation_alias=_a("documentText", "document_text"))
    reporter: str | None = Field(None, validation_alias=_a("reporter", "reporterType", "reporter_type"))
    device: DeviceIn | None = None
    patient: PatientIn | None = None
    event_date: date | None = Field(None, validation_alias=_a("eventDate", "event_date"))
    outcome: str | None = None
    external_ref: str | None = Field(None, validation_alias=_a("externalRef", "external_ref", "sampleId", "sample_id"))

    @field_validator("source_type")
    @classmethod
    def _known_source(cls, v: str) -> str:
        v = (v or "").strip().upper()
        if v not in SIGNAL_SOURCES:
            raise ValueError(f"unknown sourceType {v!r}; allowed: {', '.join(SIGNAL_SOURCES)}")
        return v

    def normalized(self) -> dict[str, Any]:
        aw = self.awareness_date
        if isinstance(aw, date) and not isinstance(aw, datetime):
            aw = datetime(aw.year, aw.month, aw.day, 9, 0)
        narrative = self.narrative or ""
        if self.outcome and self.outcome.lower() not in narrative.lower():
            narrative = f"{narrative}\nOutcome: {self.outcome}".strip()
        d = self.device or DeviceIn()
        p = self.patient or PatientIn()
        return {
            "source": self.source_type.upper(), "title": self.title, "narrative": narrative,
            "document_text": self.document_text,
            "device": {"trade_name": d.trade_name, "udi_di": d.udi_di, "lot_number": d.lot, "serial_number": d.serial_number},
            "patient": {"age": p.age_years, "sex": (p.sex or "U").upper()[:1]},
            "country": self.country, "jurisdiction": self.jurisdiction, "event_date": self.event_date.isoformat() if self.event_date else None,
            "awareness_date": aw, "reporter_type": self.reporter, "external_ref": self.external_ref,
        }


class MedicalChanges(_In):
    harm_severity: str | None = Field(None, validation_alias=_a("harmSeverity", "harm_severity"))
    causality: str | None = None
    imdrf_codes: list[Any] | None = Field(None, validation_alias=_a("imdrfCodes", "imdrf_codes"))
    serious: bool | None = None
    spht: bool | None = None
    category: str | None = None
    deadline_days: int | None = Field(None, validation_alias=_a("deadlineDays", "deadline_days"))
    trend_relevant: bool | None = Field(None, validation_alias=_a("trendRelevant", "trend_relevant"))
    summary: str | None = None
    rationale: str | None = None


class MedicalReviewIn(_In):
    action: Literal["ACCEPT", "ACCEPT_WITH_CHANGES", "DEFER", "REQUEST_INFO", "REACTIVATE"]
    changes: MedicalChanges | None = None
    justification: str | None = None
    # correction-reason catalogue (learning loop): per field or one code for all changed fields
    reason_codes: dict[str, str] | None = Field(None, validation_alias=_a("reasonCodes", "reason_codes"))
    reason_code: str | None = Field(None, validation_alias=_a("reasonCode", "reason_code"))
    reason_text: str | None = Field(None, validation_alias=_a("reasonText", "reason_text"))
    # M1: explicit human resolution of a decision-relevant verifier dissent (ACCEPT / ACCEPT_WITH_CHANGES)
    dissent_resolution: Literal["ADOPT_VERIFIER", "KEEP_PRIMARY", "OWN_ASSESSMENT"] | None = Field(
        None, validation_alias=_a("dissentResolution", "dissent_resolution"))
    # M4: decision on an agent-only SPHT proposal (sphtCheck.decisionRequired), ACCEPT / ACCEPT_WITH_CHANGES only
    spht_decision: Literal["CONFIRM", "REJECT"] | None = Field(None, validation_alias=_a("sphtDecision", "spht_decision"))
    # M3a: REQUEST_INFO with concrete missing-information keys and an addressee
    requested_items: list[str] | None = Field(None, validation_alias=_a("requestedItems", "requested_items"))
    recipient: str | None = None


class RaReviewIn(_In):
    decision: Literal["REPORTABLE", "NOT_REPORTABLE"]
    report_type: Literal["MIR_INITIAL", "MIR_FOLLOWUP", "MIR_FINAL", "FSCA", "TREND"] | None = Field(
        None, validation_alias=_a("reportType", "report_type"))
    jurisdictions: list[Literal["EU", "IE", "GB", "NI"]] | None = None
    channels: list[Literal["EUDAMED", "HPRA", "MHRA_MORE"]] | None = None
    justification: str | None = None
    reason_code: str | None = Field(None, validation_alias=_a("reasonCode", "reason_code"))
    reason_text: str | None = Field(None, validation_alias=_a("reasonText", "reason_text"))
    # deadline guard R1: required (true/false) when REPORTABLE would relax an open reporting deadline
    confirm_deadline_change: bool | None = Field(None, validation_alias=_a("confirmDeadlineChange",
                                                                          "confirm_deadline_change"))

    @field_validator("report_type", mode="before")
    @classmethod
    def _report_type(cls, v: Any) -> Any:
        if isinstance(v, str):
            v = v.strip().upper()
            return "MIR_INITIAL" if v == "MIR" else v
        return v


class AwarenessClarificationIn(_In):
    """M3a: RA/PRRC awareness clarification (API contract section 3.4); repeatable, never changes a deadline."""
    outcome: Literal["AWARE", "IN_DOUBT", "NOT_AWARE"]
    justification: str | None = None


class ReportUpdateIn(_In):
    sections: list[dict] | None = None
    payload: dict | None = None
    justification: str | None = None


class ApproveIn(_In):
    comment: str | None = None
    # Eval2 section 3.5: explicit acknowledgement to approve an incomplete MIR
    acknowledge_incomplete: bool | None = Field(None, validation_alias=_a("acknowledgeIncomplete", "acknowledge_incomplete"))
    incomplete_justification: str | None = Field(None, validation_alias=_a("incompleteJustification",
                                                                           "incomplete_justification"))


class FollowUpIn(_In):
    """Eval2 section 3.6: linked follow-up report to the report in the path."""
    report_type: Literal["MIR_FOLLOWUP", "MIR_FINAL"] = Field(validation_alias=_a("reportType", "report_type"))
    reason: str | None = None


class AckIn(_In):
    submission_id: str | None = Field(None, validation_alias=_a("submissionId", "submission_id"))
    message_id: str | None = Field(None, validation_alias=_a("messageId", "message_id"))
    correlation_id: str | None = Field(None, validation_alias=_a("correlationId", "correlation_id"))
    status: str | None = None
    ack_code: str | None = Field(None, validation_alias=_a("ackCode", "ack_code"))
    eudamed_reference: str | None = Field(None, validation_alias=_a("eudamedReference", "eudamed_reference"))
    processing_report: Any = Field(None, validation_alias=_a("processingReport", "processing_report"))
    error: Any = None
    evidence: list[dict] | None = None
    acknowledged_at: str | None = Field(None, validation_alias=_a("acknowledgedAt", "acknowledged_at"))


class MasterSyncIn(_In):
    entity: Literal["ACTOR", "DEVICE", "CERTIFICATE", "ALL"] = "ALL"
    criteria: dict | None = None


class PeriodicReportIn(_In):
    device_family: str = Field("Hip", validation_alias=_a("deviceFamily", "device_family"))
    period_from: date | None = Field(None, validation_alias=_a("periodFrom", "period_from"))
    period_to: date | None = Field(None, validation_alias=_a("periodTo", "period_to"))
    indicator: str | None = None
    jurisdiction: str | None = None


class CloseIn(_In):
    justification: str | None = None
