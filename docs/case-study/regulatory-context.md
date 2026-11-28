# Regulatory context

> **Phase:** Case · **Status:** Context for all phases · **As of:** 2026-11-28

## What this page answers

- How the electronic systems of EUDAMED become mandatory one at a time, and their status.
- Where vigilance reports go while the EUDAMED vigilance module is not yet mandatory.
- What Cohors does today for the reporting route, and what production needs.

This page sets the regulatory context of the [post-market surveillance process](README.md): how EUDAMED becomes mandatory and which reporting route applies until then. MDR provisions are paraphrased from the [consolidated MDR of 2026-11-09](https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:02017R0745-20261109) and vigilance guidance from MDCG 2023-3 Rev. 2 (January 2025), both retrieved 2026-11-23. The paraphrases are not legal text. All sources, with retrieval dates, are in [References](../references.md); terms follow the [Glossary](../glossary.md). How the pilot traces each obligation to a mechanism, code and tests is in [Compliance traceability](../pilot/compliance-traceability.md).

> [!IMPORTANT]
> Cohors is a prototype. It is not a medical device and has not been validated under ISO 13485 or IEC 62304. This page is not legal advice.

## EUDAMED and its gradual roll-out

EUDAMED is the European database on medical devices (Art. 33). It consists of several electronic systems; the one on vigilance and post-market surveillance is Art. 33(2)(f), described in Art. 92. The systems become mandatory one at a time:

1. **Audit and notice.** Once independent audits show that one or more systems are functional, the Commission informs the Medical Device Coordination Group (MDCG) and publishes a notice in the Official Journal (Art. 34(2) and (3), paragraph 2 as amended by Regulation (EU) 2024/1860).
2. **Six months later.** Under Art. 123(3)(d), as amended by Regulation (EU) 2024/1860, the obligations linked to a system, including Art. 87 to 90 for vigilance, apply six months after its notice. Until then the corresponding provisions of Directives 90/385/EEC and 93/42/EEC continue to apply.
3. **Interim route.** MDCG 2023-3 Rev. 2, question 21: until the vigilance module is mandatory, manufacturers report through the national processes described in MDCG 2021-1 Rev. 1 and MDCG 2022-12. Once it is mandatory, Art. 8 of Implementing Regulation (EU) 2021/2078 governs what happens when EUDAMED is technically unavailable.

**Status as checked on 2026-11-24.**

| EUDAMED system | Status | Source |
|---|---|---|
| Actor registration; UDI and device registration; notified bodies and certificates; market surveillance | Mandatory since 28 May 2026 | [Commission Decision (EU) 2025/2371](https://eur-lex.europa.eu/eli/dec/2025/2371/oj/eng); [EUDAMED overview](https://health.ec.europa.eu/medical-devices-eudamed/overview_en) |
| Vigilance and post-market surveillance | "In development". The roadmap of November 2025 plans the notice for Q4 2026 and mandatory use for Q2 2027, and says this "might be updated depending on the audit results". | [EUDAMED overview](https://health.ec.europa.eu/medical-devices-eudamed/overview_en); [EUDAMED roadmap](https://health.ec.europa.eu/document/download/04ce2012-97df-4dd0-8a39-d4f6993b9e16_en?filename=md_eudamed_roadmap_en.pdf) |
| Manufacturer incident report (MIR) form | Version 7.3.1 mandatory from 1 May 2026 | [PMS and vigilance reporting forms](https://health.ec.europa.eu/medical-devices-sector/new-regulations/guidance-mdcg-endorsed-documents-and-other-guidance/pmsv-reporting-forms_en), updated 7 May 2026 |

Art. 123(3)(ec) ties device registration to reports submitted through the vigilance system. Actor and device registration are already mandatory, so Cohors checks registration before every submission, although the report itself still travels the national route.

**What Cohors does today.**

- Each rule pack names a channel. The EU pack uses `EUDAMED`. The packs for Ireland (`HPRA`), Great Britain and Northern Ireland (both `MHRA_MORE`) extend the EU pack ([`backend/app/rules/packs/`](../../backend/app/rules/packs/)).
- The gateway runs in one of three modes, `SIMULATOR`, `PLAYGROUND` or `PRODUCTION` (`EUDAMED_MODE`). In `PRODUCTION` the simulator endpoints are not mounted ([`eudamed-gateway/app/config.py`](../../eudamed-gateway/app/config.py), [`eudamed-gateway/app/main.py`](../../eudamed-gateway/app/main.py)).
- The payload follows a pilot schema (`pms-pilot-v0`) modelled on MIR 7.3.1. It has not been validated against the official schema ([gap 2](../pilot/compliance-traceability.md#known-gaps)).
- The rule pack fields `eudamed_vigilance_live` and `interim_note` document the interim route; no code reads them.

**What production needs.** An actor registration with a single registration number (SRN); an eDelivery AS4 access point operated by the manufacturer for machine-to-machine (M2M) exchange with EUDAMED; the official EUDAMED schemas; and, until the vigilance module is mandatory, an adapter for the national reporting route of each competent authority. See [Adapting Cohors](../adapting-cohors.md) and the [gateway documentation](../../eudamed-gateway/README.md).

## Related

- [Post-market surveillance with Cohors](README.md): the process and the obligations this context applies to.
- [Compliance traceability](../pilot/compliance-traceability.md): traceability matrix from MDR article to mechanism, code and test, the ISO 13485 view of the ledger and the known gaps.
- [Where reports go today](../pilot/README.md#where-reports-go-today): the reporting route in the pilot.
- [Adapting Cohors](../adapting-cohors.md): production channels, rule packs and other reporting duties.
- [Glossary](../glossary.md) and [References](../references.md): terms and sources with retrieval dates.
