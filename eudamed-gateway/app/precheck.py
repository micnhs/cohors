"""Pre-submission check (MDR Art. 123(3)(ec) / Art. 29, 31, 56):
manufacturer actor active, device registered in UDI/Device module, certificate valid.

Master data is retrieved from EUDAMED (simulator, playground or production) via AS4 PullRequest.
GB-only submissions (MHRA MORE, GB form) are outside EUDAMED: checks are NOT_APPLICABLE.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from . import masterdata_service as mds
from .certificates import legacy_transition_extension
from .mapping.reports import MappingResult

PASS, WARN, FAIL, NA = "PASS", "WARNING", "FAIL", "NOT_APPLICABLE"


def _check(check: str, status: str, subject: str | None, message: str) -> dict[str, Any]:
    return {"check": check, "status": status, "subject": subject, "message": message}



async def _lookup(rt, entity: str, key: str, value: str) -> dict[str, Any] | None:
    res = await mds.pull(rt, entity, {key: value}, page_size=5, use_cache=True)
    return res["items"][0] if res["items"] else None


async def run_precheck(rt, result: MappingResult, jurisdiction: str, channel: str, today: date | None = None) -> dict[str, Any]:
    today = today or date.today()
    checks: list[dict[str, Any]] = []
    if jurisdiction == "GB":
        checks.append(_check("EUDAMED_MASTER_DATA", NA, None,
                             "GB (Great Britain) is outside EUDAMED - MHRA device registration applies (not checked by the prototype)"))
        return _summary(checks)
    warning_days = rt.settings.certificate_warning_days
    try:
        srn = result.manufacturer_srn or rt.settings.srn
        actor = await _lookup(rt, "ACTOR", "actorCode", srn)
        if not actor:
            checks.append(_check("ACTOR_ACTIVE", FAIL, srn, f"actor {srn} not registered in EUDAMED (Art. 31 MDR)"))
        elif actor.get("status") != "ACTIVE":
            checks.append(_check("ACTOR_ACTIVE", FAIL, srn, f"actor {srn} status is {actor.get('status')}"))
        else:
            checks.append(_check("ACTOR_ACTIVE", PASS, srn, f"{actor.get('name')} is ACTIVE"))

        seen_certs: set[str] = set()
        for dev in result.devices:
            label = dev.get("basicUdiDi") or dev.get("udiDi") or dev.get("tradeName") or "device"
            master = None
            if dev.get("basicUdiDi"):
                master = await _lookup(rt, "DEVICE", "basicUdiDi", dev["basicUdiDi"])
            if master is None and dev.get("udiDi"):
                master = await _lookup(rt, "DEVICE", "udiDi", dev["udiDi"])
            legacy = bool(dev.get("legacy")) or bool(master and master.get("legacyDevice"))
            if dev.get("identified") is False and result.incomplete_fields is not None:
                # Art. 87(6) MDR: a missing identification must not hold up the deadline of an approved incomplete
                # initial/follow-up MIR; the registration check (Art. 29) is due with the complete report
                checks.append(_check("DEVICE_IDENTIFIED", WARN, label,
                                     "device not identified yet - approved incomplete report (Art. 87(6) MDR); "
                                     "UDI-DI and registration check due with the follow-up or final report"))
            elif legacy:
                checks.append(_check("DEVICE_REGISTERED", NA, label, "legacy device (Art. 120 MDR) - UDI/device registration not required"))
            elif not master:
                checks.append(_check("DEVICE_REGISTERED", FAIL, label, "device/UDI-DI not registered in EUDAMED (Art. 29 MDR)"))
            elif master.get("registrationStatus") != "REGISTERED":
                checks.append(_check("DEVICE_REGISTERED", FAIL, label, f"registration status {master.get('registrationStatus')}"))
            else:
                checks.append(_check("DEVICE_REGISTERED", PASS, label, f"{master.get('tradeName')} registered (UDI-DI {master.get('udiDi')})"))

            cert_numbers = [dev["certificateNumber"]] if dev.get("certificateNumber") else list((master or {}).get("certificateNumbers") or [])
            if result.certificate_number and result.certificate_number not in cert_numbers:
                cert_numbers.append(result.certificate_number)
            if not cert_numbers:
                checks.append(_check("CERTIFICATE_VALID", WARN, label, "no certificate referenced for the device"))
            for number in cert_numbers:
                if number in seen_certs:
                    continue
                seen_certs.add(number)
                cert = await _lookup(rt, "CERTIFICATE", "certificateNumber", number)
                if not cert:
                    checks.append(_check("CERTIFICATE_VALID", FAIL, number, "certificate not found in EUDAMED (Art. 56(5) MDR)"))
                    continue
                expiry = date.fromisoformat(cert["expiryDate"])
                if cert.get("status") != "VALID" or expiry < today:
                    ext = legacy_transition_extension(cert, today) if legacy else None
                    if ext:
                        checks.append(_check("CERTIFICATE_VALID", WARN, number,
                                             f"legacy certificate {cert.get('status')} (expired {cert['expiryDate']}) - covered by "
                                             f"Art. 120(2) MDR transition extension until {ext}"))
                    else:
                        checks.append(_check("CERTIFICATE_VALID", FAIL, number, f"certificate {cert.get('status')} - expired {cert['expiryDate']}"
                                             + (" - legacy device without Art. 120 MDR transition extension" if legacy else "")))
                elif (expiry - today).days <= warning_days:
                    checks.append(_check("CERTIFICATE_VALID", WARN, number, f"certificate expires on {cert['expiryDate']} ({(expiry - today).days} days)"))
                else:
                    checks.append(_check("CERTIFICATE_VALID", PASS, number, f"valid until {cert['expiryDate']}"))
    except mds.MasterDataError as exc:
        checks.append(_check("EUDAMED_MASTER_DATA", FAIL, None, f"master data not available: {exc.code}: {exc.message}"))
    return _summary(checks)


def _summary(checks: list[dict[str, Any]]) -> dict[str, Any]:
    failed = [c for c in checks if c["status"] == FAIL]
    return {
        "passed": not failed,
        "checks": checks,
        "errors": [f"{c['check']} {c['subject'] or ''}: {c['message']}".strip() for c in failed],
        "warnings": [f"{c['check']} {c['subject'] or ''}: {c['message']}".strip() for c in checks if c["status"] == WARN],
    }
