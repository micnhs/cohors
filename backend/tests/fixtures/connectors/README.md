# Connector test fixtures: provenance

The connector tests run offline. `backend/tests/connector_fixtures.py` answers every request with a file from this folder
or with a short synthetic PDF written by `make_pdf`. Manufacturer letters are never committed.

| File | Source | Recorded | Terms | Changes | Content |
|---|---|---|---|---|---|
| `fsn/mhra_search.json` | GOV.UK Search API (`www.gov.uk/api/search.json`, format `medical_safety_alert`) | 20.11.2026 | Open Government Licence v3.0 | trimmed | real MHRA list data |
| `fsn/mhra_week.json` | GOV.UK Content API, page "Field Safety Notices: 9 to 13 November 2026" | 20.11.2026 | Open Government Licence v3.0 | trimmed | real MHRA list data |
| `fsn/bfarm_rss.xml`, `fsn/bfarm_detail_99904-26.html` | none; structure modelled on the BfArM feed and detail page for manufacturer customer information | – | MIT (this repository) | – | synthetic, fictional product |
| `fsn/hpra_october-2026.html`, `fsn/hpra_september-2026.html` | none; list markup modelled on the HPRA monthly "Summary of Field Safety Notices" page | – | MIT (this repository) | – | fictional entries; links use the reserved domain `example.invalid` |
| `fsn/ansm_list.html` | ANSM, <https://ansm.sante.fr/informations-de-securite/> | 20.11.2026; checked against the source 24.11.2026 | French public-sector information re-use (CRPA art. L. 321-1 ff., L. 322-1) | abridged extract; entry texts unchanged | real ANSM entries |
| `fsn/ansm_detail_relay.html` | ANSM detail page of the entry published 19.11.2026 | 20.11.2026; checked against the source 24.11.2026 | as above | abridged extract; text unchanged | real ANSM entry; the manufacturer letter it links to is not included |
| `eudamed/actors_own.json`, `eudamed/udi_own.json`, `eudamed/udi_tst_sample.json` | none; structure modelled on EUDAMED public API responses | – | MIT (this repository) | – | fictional actors and devices |
| `literature/` (6 files) | none; structure modelled on PubMed efetch, Europe PMC, Crossref, ClinicalTrials.gov and openFDA responses | – | MIT (this repository) | – | fictional records; PMIDs and PMCIDs unassigned (checked 24.11.2026), DOI prefix 10.0000 not registered |

Synthetic PDFs written by `connector_fixtures.py`:

- `STENT_LINES`: fictional stent recall (Beispielstent TBY).
- `DUNVORAL_LINES`: fictional field safety notice for an own product.
- `ANSM_PLACEHOLDER_LINES`: content-free placeholder for the manufacturer letter that the ANSM detail page links to.

## Attribution and conditions

- MHRA files: Contains public sector information licensed under the Open Government Licence v3.0
  (<https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/>).
- ANSM files: Source : ANSM, <https://ansm.sante.fr/informations-de-securite/>, entries published 19.11.2026 and
  20.11.2026, no update date shown, consulted 24.11.2026. Re-use only unaltered, without distorting the meaning and with
  source and date; the ANSM logo and third-party documents are excluded.
- The MHRA and ANSM content is not covered by the MIT licence of this repository.
- Notices for all third-party content in this repository: [THIRD_PARTY_NOTICES.md](../../../../THIRD_PARTY_NOTICES.md).
