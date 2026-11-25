"""Certificate rules shared by the pre-check and the EUDAMED simulator business rules."""

from __future__ import annotations

from datetime import date
from typing import Any


def legacy_transition_extension(cert: dict[str, Any], today: date) -> str | None:
    """Art. 120(2) MDR (as amended by Reg. (EU) 2023/607): an expired MDD/AIMDD certificate of a legacy device only
    remains usable if it is covered by a transition extension that has not ended and was not withdrawn/suspended.
    Same rule as the backend pre-check (backend/app/services/submissions.py). Returns the extension end date or None."""
    until = cert.get("transitionExtendedUntil")
    if not until or cert.get("status") in ("WITHDRAWN", "SUSPENDED"):
        return None
    return until if date.fromisoformat(until) >= today else None