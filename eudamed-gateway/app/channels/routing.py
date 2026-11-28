"""Channel routing: EUDAMED (AS4/M2M) vs. national interim channels (HPRA, MHRA MORE)."""

from __future__ import annotations

CHANNELS = ("EUDAMED", "HPRA", "MHRA_MORE")
JURISDICTIONS = ("EU", "IE", "GB", "NI")
DEFAULT_CHANNEL = {"EU": "EUDAMED", "IE": "HPRA", "GB": "MHRA_MORE", "NI": "MHRA_MORE"}


class RoutingError(ValueError):
    pass


def resolve_channel(report_type: str, jurisdiction: str, channel: str | None) -> str:
    """Return the effective channel or raise ``RoutingError`` for invalid combinations.

    * EUDAMED: EU, IE (once the vigilance module is mandatory) and NI (EU MDR applies under the Windsor Framework);
      PSURs always go to the Notified Body via EUDAMED (Art. 86(2) MDR).
    * HPRA: national interim channel for IE (e-mail package) - not for PSUR.
    * MHRA_MORE: GB (GB MIR form) and NI (EU MIR form) - not for PSUR.
    """
    jurisdiction = jurisdiction.upper()
    if jurisdiction not in JURISDICTIONS:
        raise RoutingError(f"jurisdiction must be one of {JURISDICTIONS}")
    if report_type == "PSUR":
        if jurisdiction == "GB":
            raise RoutingError("PSUR for GB is not submitted electronically (UK MDR: PSUR kept on file / Approved Body); not supported by the prototype")
        if channel not in (None, "EUDAMED"):
            raise RoutingError("PSUR is submitted to the Notified Body via EUDAMED only (Art. 86(2) MDR)")
        return "EUDAMED"
    channel = (channel or DEFAULT_CHANNEL[jurisdiction]).upper()
    if channel not in CHANNELS:
        raise RoutingError(f"channel must be one of {CHANNELS}")
    if channel == "EUDAMED" and jurisdiction == "GB":
        raise RoutingError("GB reports cannot be submitted to EUDAMED - use MHRA_MORE")
    if channel == "HPRA" and jurisdiction != "IE":
        raise RoutingError("HPRA channel is only valid for jurisdiction IE")
    if channel == "MHRA_MORE" and jurisdiction not in ("GB", "NI"):
        raise RoutingError("MHRA_MORE channel is only valid for jurisdictions GB and NI")
    return channel
