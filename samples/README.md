# Demo data and input signals

Case examples, persons, hospitals, manufacturers and devices in this demo data are **fictional**; any resemblance to
real institutions, companies or products is unintended. The manufacturer is
*Example Cardio-Ortho Ltd* (SRN `IE-MF-000012345`), the notified body NB 9901.

Not fictional are the IMDRF codes with their official English terms (among others in `seed/imdrf_codes.json`) and the
references to the MDR and MDCG guidance; the project summarises their content in its own words
(`knowledge/regulatory-corpus.jsonl`). The connector test data in
[`backend/tests/fixtures/connectors/`](../backend/tests/fixtures/connectors/README.md) also contain excerpts
from public authority pages (MHRA, ANSM) with real safety notices. Sources and terms:
[THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md).

## Contents

| Path | Content |
|---|---|
| `signals/*.json` | 21 demo signals according to the concept, section 12 (S01–S14 incl. series a–d), each with the expected classification under `expected` |
| `precedent_candidates/*.json` | 4 precedent candidates (PC1–PC4, Eval2 M6). They have **no gold**; the reviewers decide. `expected.note` contains only the learning objective; see [`docs/learning-loop-precedents.md`](../docs/learning-loop-precedents.md) section 10 |
| `documents/` | Physician's letter TAVI (PDF), physician's letter hip loosening (TXT), ICD short letter (TXT), hospital e-mail stent (EML) |
| `scenarios.json` | Scenarios: `tavi`, `stent`, `icd-cluster`, `hip-fracture`, `hip-trend`, `gb-ni`, `all` |
| `seed/` | Export of the seed data from `backend/app/seed_data`, see below |
| `inject.py` | Injector that uses only the standard library |
| `generate_samples.py` | Regenerates the documents in `documents/` |

The files in `seed/`:

- Actors (manufacturer, AR, importer, blocked manufacturer, GB manufacturer)
- Devices, lots and exposure per market and quarter
- Profile of the historical signals (8 quarters, for baselines)
- NB certificates (valid, expiry in 45 days, expired MDD)
- PMS plan indicators
- IMDRF code extract

The backend loads the seed data automatically at start-up (`SEED_ON_STARTUP=true`).

## Injecting signals

```bash
python samples/inject.py --list                                  # show samples and scenarios
python samples/inject.py S02-STENT-TOD                           # one signal (JSON)
python samples/inject.py --scenario icd-cluster                  # one scenario
python samples/inject.py --scenario all --user admin
python samples/inject.py S01-TAVI-THROMBOSE --as-document        # upload the associated PDF instead of JSON
python samples/inject.py --file samples/documents/S17_email_klinik_stent.eml --source HOSPITAL --jurisdiction IE
python samples/inject.py --base-url https://<app-gateway>/api --token <entra-access-token> S02-STENT-TOD
python samples/inject.py --candidates                            # all precedent candidates (PC1–PC4)
python samples/inject.py --candidates PC2-HIP-LITERATUR-EINZELFALL
```

`awarenessDaysAgo` and `eventDaysAgo` are resolved relative to today, so that the deadlines (2/10/15 days) in the demo
are always running. Document uploads go to `POST /api/signals/upload`. Text, PDF with a text layer and e-mail are
extracted via LLM. Scans and images go through Content Understanding if it is enabled; otherwise the case is flagged for manual
review.
