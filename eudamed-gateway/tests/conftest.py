from __future__ import annotations

import asyncio
import copy
import time
from typing import Any

import httpx
import pytest

from app.config import Settings
from app.main import create_app

MANUFACTURER = {"srn": "IE-MF-000012345", "name": "Example Cardio-Ortho Ltd", "country": "IE"}
AVTX = {"basicUdiDi": "B-UDI-IEMF-AVTX", "udiDi": "05391234500017", "tradeName": "AortaValve TX", "model": "AVTX-26",
        "riskClass": "III", "lot": "L2026-11", "emdn": "P070201", "gmdn": "47264", "certificateNumber": "NB9901-TD-2024-0101"}
SDC = {"basicUdiDi": "B-UDI-IEMF-SDC", "udiDi": "05391234500055", "tradeName": "SpinaDisc C", "riskClass": "III",
       "certificateNumber": "NB9901-TE-2021-0077"}
LEGACY_ICD = {"basicUdiDi": "B-UDI-IEMF-DVLICD-MDD", "udiDi": "05391234500079", "tradeName": "Dunvoral ICD (legacy MDD)",
              "riskClass": "III", "legacy": True}


def mir_payload(**overrides: Any) -> dict[str, Any]:
    p = {
        "reportId": "MIR-CASE-0001", "reportVersion": 1, "caseId": "CASE-0001",
        "manufacturer": MANUFACTURER, "device": AVTX,
        "incident": {
            "awarenessDate": "2026-11-10", "incidentDate": "2026-11-08", "countryOfIncident": "IE",
            "seriousness": "SERIOUS_DETERIORATION", "description": "Early leaflet thrombosis after TAVI implantation",
            "patientOutcome": "Reintervention", "patient": {"pseudonym": "PAT-7781", "age": 78, "sex": "F"},
            "imdrf": {"A": ["A0401"], "E": ["E0506"]},
        },
        "manufacturerAnalysis": {"status": "ONGOING", "preliminaryResults": "Lot review ongoing", "causality": "POSSIBLE"},
    }
    p.update(overrides)
    return p


def fsca_payload() -> dict[str, Any]:
    return {
        "reportId": "FSCA-2026-0007", "manufacturer": MANUFACTURER, "devices": [AVTX],
        "fsca": {"reportType": "INITIAL", "actionType": "RECALL", "reasonForFsca": "Sterile barrier defect in lot L2026-11",
                 "actionDescription": "Quarantine and return affected lots", "lots": ["L2026-11", "L2026-12"],
                 "countriesAffected": ["IE", "DE"],
                 "fsn": {"title": "Urgent Field Safety Notice", "summary": "Do not implant devices from the listed lots",
                         "actionsForUsers": "Quarantine stock"}},
    }


def trend_payload() -> dict[str, Any]:
    return {
        "reportId": "MTR-2026-0003", "manufacturer": MANUFACTURER, "devices": [AVTX],
        "trend": {"indicators": [{"name": "Valve thrombosis rate", "method": "POISSON_EXACT", "threshold": 1.5,
                                  "observedRate": 3.2, "eventCount": 9, "exposure": 2800, "baselineRate": 1.1,
                                  "pValue": 0.004, "observationWindow": {"start": "2026-05-01", "end": "2026-10-31"}}],
                  "trendDescription": "Statistically significant increase of valve thrombosis",
                  "countriesConcerned": ["IE", "DE"]},
    }


def psr_payload() -> dict[str, Any]:
    return {
        "reportId": "PSR-2026-0002", "manufacturer": MANUFACTURER, "devices": [AVTX],
        "psr": {"agreementReference": "HPRA-PSR-AGR-2025-014", "coordinatingAuthority": "HPRA", "participatingCountries": ["IE"],
                "reportingPeriod": {"start": "2026-08-01", "end": "2026-10-31"}, "eventDescription": "Known paravalvular leak",
                "cases": [{"caseId": "CASE-0101", "eventDate": "2026-08-14", "country": "IE", "imdrfCodes": ["A0502"]}]},
    }


def psur_payload() -> dict[str, Any]:
    return {
        "reportId": "PSUR-AVTX-2026", "manufacturer": MANUFACTURER, "devices": [AVTX],
        "psur": {"notifiedBody": {"number": "9901", "name": "Fictional Notified Body Europe"},
                 "certificateNumber": "NB9901-TD-2024-0101", "leadingBasicUdiDi": "B-UDI-IEMF-AVTX",
                 "reportingPeriod": {"start": "2025-11-01", "end": "2026-10-31"}, "salesVolume": {"IE": 410, "DE": 980},
                 "incidentSummary": [{"imdrfCode": "A0401", "term": "Thrombosis", "serious": 4, "nonSerious": 1, "ratePer1000": 3.6}],
                 "benefitRiskConclusion": "Benefit-risk remains favourable"},
    }


PAYLOADS = {"MIR_INITIAL": mir_payload, "FSCA": fsca_payload, "TREND": trend_payload, "PSR": psr_payload, "PSUR": psur_payload}
# Fictitious test values (identical in backend/tests/conftest.py); real values come from .env or azd.
API_KEY = "test-gateway-api-key"
ACK_SECRET = "test-ack-secret"


@pytest.fixture
def payloads():
    return {k: (lambda f=f: copy.deepcopy(f())) for k, f in PAYLOADS.items()}


@pytest.fixture
def settings(tmp_path) -> Settings:
    # sim_admin_enabled: the API tests drive faults and the inbox through /sim/admin, which is off by default
    return Settings(
        data_dir=tmp_path, sim_ack_delay_seconds=0.05, interim_ack_delay_seconds=0.05, as4_timeout_seconds=0.5,
        as4_backoff_seconds=0.01, as4_max_retries=2, sim_timeout_seconds=2.0, callback_retries=1,
        api_key=API_KEY, ack_secret=ACK_SECRET, sim_admin_enabled=True,
    )


@pytest.fixture
async def app(settings):
    application = create_app(settings)
    yield application
    await application.state.runtime.shutdown()


@pytest.fixture
async def client(app):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test",
                                 headers={"X-API-Key": API_KEY}) as c:
        yield c


async def wait_final(client: httpx.AsyncClient, submission_id: str, timeout: float = 5.0) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    while True:
        sub = (await client.get(f"/gateway/submissions/{submission_id}")).json()
        if sub["status"] in ("ACKNOWLEDGED", "FAILED") or time.monotonic() > deadline:
            await asyncio.sleep(0.05)  # let callback tasks complete
            return (await client.get(f"/gateway/submissions/{submission_id}")).json()
        await asyncio.sleep(0.05)
