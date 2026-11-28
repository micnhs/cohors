# Third-party notices

## What this page answers

- Which content in this repository comes from third parties.
- Where each item comes from and on which terms it is included.
- Which content the MIT License of this repository does not cover.
- Which test data only imitates third-party sources.

The MIT License in [LICENSE](LICENSE) covers the project's own code and documentation. It does not cover the third-party content listed on this page; each item remains subject to its own terms.

## IMDRF Adverse Event Terminology

**Source.** International Medical Device Regulators Forum (IMDRF), IMDRF/AE WG/N43FINAL, *Terminologies for Categorized Adverse Event Reporting (AER): terms, terminology and codes*, Updated Annexes (Release No. 2026): Annex A (Medical Device Problem), Annex E (Health Effects - Clinical Signs and Symptoms or Conditions) and Annex F (Health Effects - Health Impact). <https://www.imdrf.org/documents/terminologies-categorized-adverse-event-reporting-aer-terms-terminology-and-codes>, retrieved 24 November 2026.

**Content in this repository.** IMDRF codes from Annexes A, E and F with their official English terms. The repository contains no IMDRF definitions; the `definition` field of the code catalog only names the source annex. The codes and terms appear in the code catalog (`backend/app/seed_data/imdrf_codes.json`, with a copy in `samples/seed/imdrf_codes.json`), in the agent prompts and in the seed, knowledge, sample and test data.

**German labels.** German labels for IMDRF codes, for example in the frontend mock (`frontend/src/mock/mockAgents.ts`), are the project's own, unofficial translations. They are not translations by the IMDRF.

**Terms.** The preface of the guidance document IMDRF/AE WG/N43FINAL:2020 (Edition 4), 18 March 2020, states:

> There are no restrictions on the reproduction, distribution or use of this document; however, incorporation of this document, in part or in whole, into any other document, or its translation into languages other than English, does not convey or represent an endorsement of any kind by the International Medical Device Regulators Forum.

Source of the quotation: <https://www.imdrf.org/sites/default/files/docs/imdrf/final/technical/imdrf-tech-200318-ae-terminologies-n43.pdf>, Preface.

**No endorsement.** The IMDRF does not endorse or support Cohors, its authors or any product named in this repository.

**License.** The IMDRF terminology is not covered by the MIT License of this repository. Copyright in the terminology remains with the IMDRF.

## ANSM safety information (France)

**Source.** Agence nationale de sécurité du médicament et des produits de santé (ANSM), "Informations de sécurité": the list page <https://ansm.sante.fr/informations-de-securite/> and the detail page of one entry published 19/11/2026. The URL of the detail page is in the source comment of its fixture. Recorded 20 November 2026; checked against the source on 24 November 2026.

**Content in this repository.** Two HTML test fixtures: `backend/tests/fixtures/connectors/fsn/ansm_list.html` (abridged extract of the list page with five entries) and `backend/tests/fixtures/connectors/fsn/ansm_detail_relay.html` (abridged extract of the detail page). The text of the entries is unchanged; header, footer and navigation are omitted. The ANSM logo and the manufacturer's letter that the detail page links to are not included. Where the tests need that letter, they use a content-free synthetic placeholder (`ANSM_PLACEHOLDER_LINES` in `backend/tests/connector_fixtures.py`); it is not a document of the manufacturer or of ANSM.

**Terms.** The ANSM legal notice (<https://ansm.sante.fr/page/mentions-legales>, section "Réutilisation des informations et copyright", retrieved 24 November 2026) states:

> En cas de réutilisation de ces informations, les articles L. 321-1 et suivants du code des relations entre le public et l'administration (CRPA) doivent être respectés. En conséquence, les informations ne doivent pas être altérées, leur sens ne doit pas être dénaturé et leur source et date de dernière mise à jour doivent être mentionnées, conformément à l'article L. 322-1 du CRPA.

**Attribution.** Source: ANSM, <https://ansm.sante.fr/informations-de-securite/>, entries published 19/11/2026 and 20/11/2026 (no later update indicated), abridged extract with the text of the entries unchanged, consulted 24/11/2026.

**No endorsement.** The ANSM logo is not used. ANSM does not endorse or support Cohors, its authors or any product named in this repository.

**License.** The ANSM content is not covered by the MIT License of this repository. Its re-use is subject to the conditions quoted above.

## MHRA field safety notices (GOV.UK)

**Source.** Medicines and Healthcare products Regulatory Agency (MHRA), weekly "Field Safety Notices" pages on GOV.UK, as returned by the GOV.UK Search API (<https://www.gov.uk/api/search.json>) and the GOV.UK Content API (<https://content-api.publishing.service.gov.uk/>). Recorded 20 November 2026.

**Content in this repository.** `backend/tests/fixtures/connectors/fsn/mhra_search.json` and `backend/tests/fixtures/connectors/fsn/mhra_week.json`: trimmed API responses with MHRA list data. The notices themselves are hosted outside GOV.UK; they appear as links only and are not included. The fixtures contain no logos or crests.

**Terms.** Open Government Licence v3.0 (OGL), <https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/>. Attribution statement required by the licence:

> Contains public sector information licensed under the Open Government Licence v3.0.

**No endorsement.** The OGL does not permit use of the information in a way that suggests any official status or that the Information Provider endorses the user or the use of the information. The MHRA does not endorse or support Cohors, its authors or any product named in this repository.

**License.** The MHRA information is licensed under the OGL, not under the MIT License of this repository. Among other exemptions, the OGL does not cover personal data, logos and crests, third-party rights, trade marks or patents.

## EU legal texts and MDCG guidance

**Source.** Regulation (EU) 2017/745 of the European Parliament and of the Council of 5 April 2017 on medical devices (OJ L 117, 5.5.2017, p. 1; CELEX 32017R0745), <https://eur-lex.europa.eu/eli/reg/2017/745/oj>, and guidance documents endorsed by the Medical Device Coordination Group (MDCG), <https://health.ec.europa.eu/medical-devices-sector/new-regulations/guidance-mdcg-endorsed-documents-and-other-guidance_en>.

**Content in this repository.** Summaries and paraphrases of, and references to, provisions of the Regulation and of MDCG guidance in the documentation, the rule packs (`backend/app/rules/packs/`), the agent prompts (`backend/app/agents/prompts/`) and other code and data files. They are the authors' own wording, not an official version. Only the Regulation as published in the Official Journal of the European Union is authentic; consolidated versions are a documentation tool without legal effect.

**Terms.** EUR-Lex legal notice, "Copyright notice © European Union, 1998-2026", version of 18 November 2026 (<https://eur-lex.europa.eu/content/legal-notice/legal-notice.html>):

> The Commission's document reuse policy is based on Decision 2011/833/EU. Unless otherwise specified, you can re-use the legal documents published in EUR-Lex for commercial or non-commercial purposes.

> The copyright for the editorial content of this website, the summaries of EU legislation and the consolidated texts, which is owned by the EU, is licensed under the Creative Commons Attribution 4.0 International licence. This means that you can re-use the content provided you acknowledge the source and indicate any changes you have made.

Commission legal notice (<https://commission.europa.eu/legal-notice_en>, retrieved 24 November 2026):

> Unless otherwise indicated (e.g. in individual copyright notices), content owned by the EU on this website is licensed under the Creative Commons Attribution 4.0 International (CC BY 4.0) licence.

MDCG guidance documents state:

> The document is not a European Commission document and it cannot be regarded as reflecting the official position of the European Commission. Any views expressed in this document are not legally binding and only the Court of Justice of the European Union can give binding interpretations of Union law.

**Attribution.** Source: EUR-Lex, © European Union, 1998-2026. Changes: provisions summarised and paraphrased by the authors.

**No endorsement.** The EU and EUR-Lex logos are not used. The European Union does not endorse or support Cohors, its authors or any product named in this repository.

**License.** The EU legal texts and the MDCG documents are not covered by the MIT License of this repository; they remain subject to the terms above.

## Recursive typeface

**Source.** Recursive, by The Recursive Project Authors, <https://github.com/arrowtype/recursive>, licensed under the SIL Open Font License, Version 1.1 (<https://openfontlicense.org/>).

**Content in this repository.** WOFF2 subsets of the font (font family "Recursive Variable"), Base64-encoded in `@font-face` rules inside eight SVG diagrams:

- `docs/diagrams/ai-agents-correlation-risk.svg`
- `docs/diagrams/ai-agents-medical.svg`
- `docs/diagrams/ai-agents-overview.svg`
- `docs/diagrams/extension/extension-overview.svg`
- `docs/diagrams/extension/extension-plm-detail.svg`
- `docs/diagrams/readme/architektur-uebersicht.svg`
- `docs/diagrams/readme/fabric-datenfluss.svg`
- `docs/diagrams/readme/prozess-end-to-end.svg`

Subsetting and format conversion make the subsets Modified Versions in the sense of the OFL.

**Copyright.** Copyright 2020 The Recursive Project Authors (https://github.com/arrowtype/recursive). The license declares no Reserved Font Name.

**Terms.** The full text of the SIL Open Font License, Version 1.1, is in [licenses/OFL-Recursive.txt](licenses/OFL-Recursive.txt), an unchanged copy of the upstream `OFL.txt`. Among other conditions, the Font Software may not be sold by itself, each copy must contain the copyright notice and the license, and Modified Versions must be distributed entirely under the OFL.

**License.** The font data inside the SVG files is licensed under the SIL Open Font License, Version 1.1, not under the MIT License of this repository. The diagrams themselves (shapes, text and layout) are covered by the MIT License.

## Microsoft architecture icons

**Source.** Official Microsoft icon sets for architecture diagrams on Microsoft Learn (date = last update of the page):

- Azure Architecture Icons V25, <https://learn.microsoft.com/en-us/azure/architecture/icons/> (5 November 2026), package `Azure_Public_Service_Icons_V25.zip` with Terms of Use and FAQ;
- Microsoft Fabric icons, <https://learn.microsoft.com/en-us/fabric/fundamentals/icons> (17 February 2026), npm package `@fabric-msft/svg-icons` 6.1.0;
- Microsoft Entra architecture icons, <https://learn.microsoft.com/en-us/entra/architecture/architecture-icons> (15 June 2026), package "Microsoft Entra architecture icons - Oct 2023";
- Microsoft 365 architecture icons, <https://learn.microsoft.com/en-us/previous-versions/microsoft-365/solutions/architecture-icons-templates> (13 March 2026, archived page), Content Icons 2024.

**Content in this repository.** 73 icons, graphically unchanged, embedded as SVG data URIs in the thirteen diagram sources of the production architecture concept and contained in the exported `.svg` and `.png` files: 71 icons in the eleven diagrams of the production target architecture, `docs/production-architecture/diagrams/*.drawio`, and two more in the two diagrams of the rejected Fabric-only variant, `docs/rejected-designs/fabric-only/diagrams/*.drawio`. Section 11.3 of [docs/production-architecture/sources-and-icons.md](docs/production-architecture/sources-and-icons.md) lists the icon used for each building block. The pilot diagrams `docs/pilot/architecture/pms-pilot-architecture` and `docs/diagrams/cohors-architecture`, `cohors-network`, `cohors-agents-dataflow` and `pilot-target-architecture` (each `.drawio`, `.svg` and `.png`) contain 44 unchanged icons in the same way: 37 from the Azure Architecture Icons V25 package, 6 from the npm package `@fabric-msft/svg-icons` 6.1.0 and 1 from the package "Microsoft Entra architecture icons - Oct 2023"; 24 of them (17 Azure, 6 Fabric, 1 Entra) also appear in the production architecture diagrams.

**Terms.** The Azure icons page states:

> Microsoft permits the use of these icons in architectural diagrams, training materials, or documentation. You can copy, distribute, and display the icons only for the permitted use unless granted explicit permission by Microsoft. Microsoft reserves all other rights.

The Fabric, Entra and Microsoft 365 pages state the same terms; the Entra page has "might" and the Microsoft 365 page "may" instead of "can". The guidelines on the Azure, Fabric and Entra pages and the FAQ in the Azure package also ask not to crop, flip, rotate or distort the icons, to label each icon with the product name and not to use Microsoft product icons to represent one's own product or service. The npm package `@fabric-msft/svg-icons` is in addition licensed under the MIT License, Copyright (c) 2025 Microsoft Corporation; the full text is in [licenses/MIT-fabric-msft-svg-icons.txt](licenses/MIT-fabric-msft-svg-icons.txt), an unchanged copy of the package's `LICENSE` file.

**Use in the diagrams.** The icons stand only for the Microsoft products and services that provide or host the building blocks shown or, as generic symbols, for systems, organisations, people and concepts, never for Cohors itself.

**License.** The icons are not covered by the MIT License of this repository; they remain subject to Microsoft's terms above. The diagrams themselves (shapes, text and layout) are covered by the MIT License.

## certifi

**Source.** certifi, <https://github.com/certifi/python-certifi>, licensed under the Mozilla Public License 2.0 (<https://www.mozilla.org/en-US/MPL/2.0/>).

**Content in this repository.** None. certifi is installed as a dependency of `httpx` (listed in `backend/requirements.txt`) when the backend requirements are installed, including in container images built from `backend/Dockerfile`.

**License.** certifi remains under the MPL 2.0; the MIT License of this repository does not apply to it. If you distribute a container image built from this repository, keep the license notices of the installed certifi package unchanged; its source code is available at the link above. Like certifi, all other dependencies installed from the dependency manifests are not part of this repository and remain under their own licenses.

## Synthetic test data (not third-party content)

**Content in this repository.** Several connector test fixtures imitate the structure of third-party sources but contain no content from them (paths relative to `backend/tests/fixtures/connectors/`):

- HPRA monthly summaries of field safety notices (`fsn/hpra_*.html`);
- the BfArM feed and detail page for manufacturer customer information (`fsn/bfarm_*`);
- EUDAMED public API responses (`eudamed/`);
- PubMed, Europe PMC, Crossref, ClinicalTrials.gov and openFDA responses (`literature/`);
- the PDFs that `backend/tests/connector_fixtures.py` writes at test time: fictional manufacturer letters and the content-free ANSM placeholder.

Manufacturers, products, identifiers and URLs in them are invented or use reserved example domains. Any similarity to real products, companies or notices is unintentional. The provenance of each file is listed in [backend/tests/fixtures/connectors/README.md](backend/tests/fixtures/connectors/README.md).

**License.** Own work under the MIT License of this repository.
