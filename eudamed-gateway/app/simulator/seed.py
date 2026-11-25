"""Fictional EUDAMED master data served by the simulator (Actor, UDI/Device, Certificate modules).

All identifiers are fictional. Certificate dates are computed relative to ``today`` so that the
"expiring soon" and "expired" scenarios stay stable regardless of when the pilot is run.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

MANUFACTURER_SRN = "IE-MF-000012345"
MANUFACTURER_NAME = "Example Cardio-Ortho Ltd"
GB_MANUFACTURER_SRN = "GB-MF-000034567"
AUTHORISED_REP_SRN = "DE-AR-000098765"
IMPORTER_SRN = "DE-IM-000055501"
SUSPENDED_MANUFACTURER_SRN = "IE-MF-000099999"
NOTIFIED_BODY_CODE = "NB-9901"
NOTIFIED_BODY_NUMBER = "9901"
NOTIFIED_BODY_NAME = "Fictional Notified Body Europe"
# Identifiers aligned with backend/app/seed_data
BASIC_UDI = {
    "AVTX": "B-UDI-IEMF-AVTX", "JLDES": "B-UDI-IEMF-JLDES", "GLVR": "B-UDI-IEMF-GLVR",
    "LRV": "B-UDI-IEMF-LRV", "SDC": "B-UDI-IEMF-SDC", "DVLICD": "B-UDI-IEMF-DVLICD", "DVLICD_LEGACY": "B-UDI-IEMF-DVLICD-MDD",
}


def actors() -> list[dict[str, Any]]:
    return [
        {
            "actorCode": MANUFACTURER_SRN, "role": "MF", "name": MANUFACTURER_NAME, "status": "ACTIVE",
            "address": {"street": "Parkmore Business Park West 12", "city": "Galway", "postalCode": "H91 X2Y3", "country": "IE"},
            "email": "vigilance@cardio-ortho.example", "competentAuthority": "HPRA", "lastUpdate": "2025-11-03",
        },
        {
            "actorCode": GB_MANUFACTURER_SRN, "role": "MF", "name": "Example Cardio-Ortho UK Ltd", "status": "ACTIVE",
            "address": {"street": "1 Cathedral Quarter", "city": "Belfast", "postalCode": "BT1 2AB", "country": "GB"},
            "email": "uk-vigilance@cardio-ortho.example", "competentAuthority": "MHRA", "lastUpdate": "2025-09-18",
        },
        {
            "actorCode": AUTHORISED_REP_SRN, "role": "AR", "name": "Aurelis EU Representative GmbH (fiktiv)", "status": "ACTIVE",
            "address": {"street": "Friedrichstrasse 100", "city": "Berlin", "postalCode": "10117", "country": "DE"},
            "email": "ar@aurelis-eurep.example", "competentAuthority": "BfArM",
            "mandates": [GB_MANUFACTURER_SRN], "lastUpdate": "2025-06-30",
        },
        {
            "actorCode": IMPORTER_SRN, "role": "IM", "name": "MedImport Rhein GmbH (fiktiv)", "status": "ACTIVE",
            "address": {"street": "Rheinallee 7", "city": "Koeln", "postalCode": "50667", "country": "DE"},
            "email": "regulatory@medimport-rhein.example", "competentAuthority": "BfArM", "lastUpdate": "2025-04-11",
        },
        {
            "actorCode": SUSPENDED_MANUFACTURER_SRN, "role": "MF", "name": "Defunct Implants Ltd (fiktiv)", "status": "SUSPENDED",
            "address": {"city": "Cork", "country": "IE"}, "competentAuthority": "HPRA", "lastUpdate": "2024-12-01",
        },
        {
            "actorCode": NOTIFIED_BODY_CODE, "role": "NB", "name": NOTIFIED_BODY_NAME, "status": "ACTIVE",
            "address": {"street": "Stationsplein 1", "city": "Utrecht", "postalCode": "3511 ED", "country": "NL"},
            "email": "psur@fictional-nb.example", "competentAuthority": "IGJ", "lastUpdate": "2025-01-20",
        },
    ]


def _device(basic: str, udi: str, trade: str, model: str, family: str, emdn: str, gmdn: str, certs: list[str],
            legacy: bool = False, status: str = "REGISTERED") -> dict[str, Any]:
    return {
        "basicUdiDi": basic, "udiDi": udi, "issuingEntity": "GS1", "tradeName": trade, "model": model,
        "deviceFamily": family, "riskClass": "III", "implantable": True, "emdnCode": emdn, "gmdnCode": gmdn,
        "manufacturerSrn": MANUFACTURER_SRN, "legacyDevice": legacy, "registrationStatus": status,
        "marketStatus": "ON_THE_MARKET", "markets": ["IE", "DE", "FR", "NL", "XI"],
        "certificateNumbers": certs, "lastUpdate": "2025-10-01",
    }


def devices() -> list[dict[str, Any]]:
    qms = "NB9901-QMS-2024-0001"
    return [
        _device(BASIC_UDI["AVTX"], "05391234500017", "AortaValve TX", "AVTX-26", "Heart Valve", "P070201", "47264",
                [qms, "NB9901-TD-2024-0101"]),
        _device(BASIC_UDI["JLDES"], "05391234500024", "Jelmoran DES", "JL-DES-3.0x18", "Stent", "P0704030102", "47906",
                [qms, "NB9901-TD-2024-0101"]),
        _device(BASIC_UDI["GLVR"], "05391234500031", "Gelvaro Pro", "GLVR-STEM-12", "Hip", "P0908010101", "35666",
                [qms, "NB9901-TD-2024-0102"]),
        _device(BASIC_UDI["LRV"], "05391234500048", "Lorvinta", "LRV-CR-4", "Knee", "P0909010101", "35673",
                [qms, "NB9901-TD-2024-0102"]),
        _device(BASIC_UDI["SDC"], "05391234500055", "SpinaDisc C", "SDC-6", "Spine", "P0912010201", "62147",
                [qms, "NB9901-TD-2024-0102", "NB9901-TE-2021-0077"]),
        _device(BASIC_UDI["DVLICD"], "05391234500062", "Dunvoral ICD", "DVL-ICD-VR", "ICD", "J0105010101", "35852",
                [qms, "NB9901-TD-2024-0101"]),
        # Legacy device (MDD certificate, expired) - EUDAMED registration not required for legacy devices
        _device(BASIC_UDI["DVLICD_LEGACY"], "05391234500079", "Dunvoral ICD (legacy MDD)", "DVL-ICD-VR-L", "ICD", "J0105010101",
                "35852", ["NB9901-MDD-2019-0042"], legacy=True, status="NOT_REGISTERED"),
    ]


def certificates(today: date | None = None) -> list[dict[str, Any]]:
    today = today or date.today()

    def cert(number: str, ctype: str, legislation: str, issue: date, expiry: date, status: str, basics: list[str],
             transition_extended_until: date | None = None) -> dict:
        return {
            "certificateNumber": number, "notifiedBodyNumber": NOTIFIED_BODY_NUMBER, "notifiedBodyName": NOTIFIED_BODY_NAME,
            "certificateType": ctype, "legislation": legislation, "manufacturerSrn": MANUFACTURER_SRN,
            "issueDate": issue.isoformat(), "expiryDate": expiry.isoformat(), "status": status, "basicUdiDis": basics,
            # Art. 120(2) MDR extension (legacy certificates only); None = no extension -> pre-check FAIL once expired
            "transitionExtendedUntil": transition_extended_until.isoformat() if transition_extended_until else None,
        }

    b = BASIC_UDI
    return [
        cert("NB9901-QMS-2024-0001", "EU quality management system certificate (Annex IX Ch. I)", "MDR", date(2024, 3, 1),
             date(2029, 2, 28), "VALID", [b["AVTX"], b["JLDES"], b["GLVR"], b["LRV"], b["SDC"], b["DVLICD"]]),
        cert("NB9901-TD-2024-0101", "EU technical documentation assessment certificate (Annex IX Ch. II)", "MDR", date(2024, 3, 1),
             date(2029, 2, 28), "VALID", [b["AVTX"], b["JLDES"], b["DVLICD"]]),
        cert("NB9901-TD-2024-0102", "EU technical documentation assessment certificate (Annex IX Ch. II)", "MDR", date(2024, 6, 1),
             date(2029, 5, 31), "VALID", [b["GLVR"], b["LRV"], b["SDC"]]),
        # expiring soon (inside the 90-day warning window, relative to today)
        cert("NB9901-TE-2021-0077", "EU type-examination certificate (Annex X)", "MDR", date(2021, 9, 1),
             today + timedelta(days=45), "VALID", [b["SDC"]]),
        # expired legacy MDD certificate without Art. 120(2) extension (relative to today) -> pre-check FAIL
        cert("NB9901-MDD-2019-0042", "EC design-examination certificate (MDD Annex II.4)", "MDD", date(2019, 5, 1),
             today - timedelta(days=30), "EXPIRED", [b["DVLICD_LEGACY"]]),
    ]


def master_data(entity: str, today: date | None = None) -> list[dict[str, Any]]:
    return {"ACTOR": actors, "DEVICE": devices, "CERTIFICATE": lambda: certificates(today)}[entity]()
