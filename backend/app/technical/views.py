"""UI projection (camelCase) of the technical correlation stored in the correlation agent output."""
from __future__ import annotations

ATTRIBUTION_LABEL = {"DESIGN": "designbezogen", "LOT": "chargenbezogen", "USE": "anwendungsbezogen",
                     "UNDETERMINED": "nicht bestimmbar"}


def technical_view(tc: dict | None, llm_assessment: str | None = None) -> dict | None:
    if not tc:
        return None
    return {
        "productCode": tc.get("product_code"), "tradeName": tc.get("trade_name"), "lotNumber": tc.get("lot_number"),
        "attribution": tc.get("attribution"), "attributionLabel": ATTRIBUTION_LABEL.get(tc.get("attribution") or "", "–"),
        "attributionBasis": tc.get("attribution_basis"), "summary": tc.get("summary"),
        "llmAssessment": llm_assessment if isinstance(llm_assessment, str) else None,
        "hazards": [{"hazardId": h["hazard_id"], "hazard": h["hazard"], "imdrf": h.get("imdrf") or [],
                     "matchedBy": h.get("matched_by") or [], "reportRef": h.get("report_ref")} for h in tc.get("hazards") or []],
        "components": [{"item": c["item"], "name": c["name"], "material": c.get("material"), "supplier": c.get("supplier"),
                        "componentLot": c.get("componentLot")} for c in tc.get("components") or []],
        "findings": tc.get("findings") or [],
        "lotAnomalies": tc.get("lot_anomalies") or [],
        "deviationRefs": tc.get("deviation_refs") or [],
        "citations": tc.get("citations") or [],
        "disclaimer": tc.get("disclaimer"),
    }
