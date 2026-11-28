# EUDAMED registration and certificates

> **Phase:** Pilot (as built) · **Status:** Implemented · **As of:** 2026-11-28

**What this page answers**

- Which registrations a manufacturer of class III implants needs in EUDAMED before Cohors can submit anything, and in which order.
- What "certificate" means here. There are two meanings: the **regulatory certificate** that a notified body issues and enters in EUDAMED, and the **technical certificate** of the eDelivery access point used for machine-to-machine (M2M) exchange.
- How an organisation gets M2M access: access point, onboarding, security keys, Playground, Production.
- Which vigilance and PMS reports go through EUDAMED, and since when they must.
- Where each result ends up in the Cohors configuration, who is responsible, and how much effort to expect.

**PMS relation.** *Process step:* the preconditions for electronic vigilance and PMS reporting. *Obligation:* manufacturers register as actors (MDR Art. 31) and register their devices with a Basic UDI-DI (Art. 29) before placing them on the market. Notified bodies enter the certificates they issue (Art. 56(5)). For class III and implantable devices a summary of safety and clinical performance (SSCP) is made available through EUDAMED (Art. 32). Serious incidents, FSCAs, trend reports and PSURs go through the electronic system (Art. 86(2), 87, 88, 92). *Role:* this page is for the regulatory affairs team, the PRRC (Art. 15) and the platform team. The steps in sections 2 to 4 are regulatory acts done in the EUDAMED web interface; Cohors does not perform them. Section 5 sets up the technical channel the [EUDAMED gateway](eudamed-gateway.md) uses.

> Cohors is a prototype, not a medical device, and this page is not legal advice. Example Cardio-Ortho Ltd (SRN `IE-MF-000012345`), its notified body `9901`, its devices, party IDs and certificates are **fictional** and serve only as examples. Real identifiers are assigned by EUDAMED, the notified body and the issuing entities.

**Evidence labels.** *observed*: seen on an official page or in the code, with source. *configured*: a setting in Cohors. *estimated*: an assessment without measurement. *PENDING*: not verifiable at the time of writing. Official pages were retrieved on 2026-11-24.

## 1. Overview

| # | Step | Legal basis | Done by | Result | Lands in Cohors as |
|---|---|---|---|---|---|
| 1 | EU Login account | – | each user | personal login | – |
| 2 | Actor registration | MDR Art. 31 | manufacturer (non-EU: with authorised representative) | **SRN** after validation by the competent authority | `EUDAMED_SRN` |
| 3 | LAA/LUA, user roles, PRRC | Art. 15, Annex VI Part A | manufacturer | users with roles | – |
| 4 | UDI/device registration | Art. 27, 29 | manufacturer | Basic UDI-DI and UDI-DI in EUDAMED | master data, checked by the pre-check |
| 5 | Regulatory certificate | Art. 56(5) | notified body | certificate in EUDAMED, linked to the devices | master data, checked by the pre-check |
| 6 | SSCP | Art. 32 | manufacturer drafts, notified body validates | SSCP published | – |
| 7 | M2M access point and technical certificate | data-exchange rules of EUDAMED | manufacturer or service provider | active access point, **party ID** | `EUDAMED_PARTY_ID`, `EUDAMED_AS4_ENDPOINT` |
| 8 | Security keys per module | data-exchange rules of EUDAMED | LAA | one key per module | Key Vault `eudamed-token-<module>` |
| 9 | Playground tests, then Production | data-exchange rules of EUDAMED | manufacturer | proof of testing, production access | `EUDAMED_MODE` |

Steps 1 to 6 are needed whatever the input mode (web interface, XML upload or M2M). Steps 7 to 9 are needed only for M2M, which the Cohors gateway uses.

## 2. Registration of the organisation

### 2.1 EU Login

Every person who works in EUDAMED signs in with an EU Login account, the Commission's authentication service (observed: EUDAMED user guides). The account belongs to the person, not to the company. Use a work e-mail address and enable two-factor authentication. The first user of a company is the one who requests the actor registration and becomes its Local Actor Administrator (section 2.3).

### 2.2 Actor registration and SRN (Art. 31)

1. A user signs in to EUDAMED and requests the registration of the organisation as an actor with the role *manufacturer*, entering the data required by Annex VI Part A Section 1.
2. A manufacturer established outside the EU must first have an active authorised representative in EUDAMED. The request contains a summary of the mandate, which the authorised representative verifies first (observed: Commission actor-registration page).
3. The competent authority of the Member State where the actor is established assesses the request (observed: Commission actor-registration page).
4. After validation EUDAMED issues the **single registration number (SRN)** (Art. 31(2)). The SRN identifies the actor in all EUDAMED modules and, for M2M, appears as `nodeCode` in every message.

*Example (fictional):* Example Cardio-Ortho Ltd is established in Ireland. Its request is validated by the Irish competent authority and it receives the SRN `IE-MF-000012345`.

Importers register in the same way (Art. 31). Authorised representatives register in their own role.

### 2.3 Local actor administrator, users and roles

The user who submits the actor registration becomes the **Local Actor Administrator (LAA)**. The LAA manages the actor data, approves further users and assigns their roles; **Local User Administrators (LUA)** can help manage users. The LAA also manages the M2M access points (section 5). Roles per module (observed: EUDAMED help, "User profiles"):

| Actor | Actor module | Device module | Certificates module |
|---|---|---|---|
| Manufacturer | LAA, LUA, mandate manager, viewer | confirmer, proposer, viewer | – |
| Authorised representative | verifier | reviewer | – |
| Notified body | – | confirmer | confirmer, proposer |
| Competent authority | validator | – | – |

Every registered actor, including notified bodies, has its own LAA.

Recommendation (estimated): name at least two LAAs so that access does not depend on one person, and keep the role assignment as a controlled record.

### 2.4 Person responsible for regulatory compliance (Art. 15)

The manufacturer names its PRRC, and the PRRC's name and contact details are part of the actor data (Annex VI Part A Section 1). In Cohors the PRRC releases the regulatory reports; in EUDAMED the PRRC does not need a separate role, but should have read access to the vigilance data.

## 3. Device registration

### 3.1 UDI and device data (Art. 27, 29)

1. **Issuing entity.** The manufacturer assigns UDIs under the rules of an issuing entity designated by the Commission: GS1, HIBCC, ICCBBA or IFA (Commission Implementing Decision (EU) 2019/939). A licence or membership with the entity comes first.
2. **Basic UDI-DI.** The primary identifier of the device model in EUDAMED. It links the device to its certificate, declaration of conformity, technical documentation and SSCP. Before placing a device on the market the manufacturer assigns the Basic UDI-DI and provides it, with the other core data elements, to the UDI database (Art. 29(1)).
3. **UDI-DI.** Identifies each device variant or package level and is registered under its Basic UDI-DI.
4. **Certificate link (class III).** For devices that require a notified body, the device record refers to the certificate. The certificate must be in EUDAMED (section 4), and the notified body has a *confirmer* role in the device module (observed: EUDAMED help, "User profiles").

*Example (fictional):* Example Cardio-Ortho registers the Basic UDI-DI of its heart valve AortaValve TX and its cervical disc SpinaDisc C, both class III and implantable, each with UDI-DIs for the sizes on the market, and links them to its notified-body certificates. The Cohors simulator holds similar seed data for its pre-check.

Legacy devices under a directive certificate (Art. 120) follow special rules; the Cohors pre-check treats them as "not applicable" for the device check and warns on legacy certificates ([EUDAMED gateway, section 3](eudamed-gateway.md#3-end-to-end-flow-of-one-report)).

### 3.2 Summary of safety and clinical performance (Art. 32)

For implantable devices and class III devices the manufacturer drafts an SSCP. The notified body validates it, and it is made available to the public through EUDAMED (Art. 32(1)). During the gradual roll-out, the SSCP upload obligation for the devices covered by the transition rule applies once their certificate is entered in EUDAMED (MDR Art. 123(3)(eb) as amended by Regulation (EU) 2024/1860; observed in the text of that regulation). Which of your devices fall under that rule is a regulatory assessment (*PENDING* per device). Guidance: MDCG 2019-9 rev.1 (*PENDING*: link not retrieved). The Commission announced an SSCP webinar on its EUDAMED overview page (observed).

## 4. Regulatory certificates (notified bodies and certificates module)

The "Notified bodies and certificates" module holds the certificates notified bodies issue under the MDR, and their changes: issued, supplemented, suspended, reinstated, withdrawn or refused (Art. 56(5); observed: Commission module page).

- **Who enters.** The notified body enters the certificate. The manufacturer does not upload it.
- **Order.** The manufacturer, if applicable its authorised representative, and the Basic UDI-DIs covered by the certificate must already be registered (observed: Commission module page). Order: actor (section 2), device (section 3), certificate (this section).
- **What the manufacturer does.** Checks that the certificate and the linked Basic UDI-DIs are correct, that the device records refer to the right certificate, and that the validity date is tracked. Any change of the certificate (suspension, expiry, withdrawal) affects whether devices can be reported against and sold.
- **Class III.** A class III device without a valid certificate in EUDAMED cannot complete its registration (estimated, from the order above). The Cohors pre-check reads the certificate and rejects a report if it is missing or expired, and warns 90 days before expiry (`eudamed-gateway/app/precheck.py:72-98`; configured).

*Example (fictional):* notified body `9901` enters Example Cardio-Ortho's QMS certificate and two technical-documentation certificates. One technical-documentation certificate expires within 90 days, so Cohors shows a warning on each report for the devices it covers.

## 5. Technical certificate and M2M access

EUDAMED offers three data-exchange modes (observed: EUDAMED help, "Requirements for the different modes of data input"):

| Mode | How | Suits |
|---|---|---|
| Web interface | Manual entry | Low volume |
| XML bulk upload | Upload of XML files in the web interface | Medium volume, without an access point |
| M2M | Automated exchange through an eDelivery AS4 access point | High volume, integrated systems. The Commission calls it the most complex and costly mode. |

The Cohors gateway is built for M2M. The other two modes remain possible as a manual fallback: the gateway's `report.xml` evidence shows what was intended, but it uses pilot schemas, not the official ones ([EUDAMED gateway, section 12](eudamed-gateway.md#12-deviations-from-real-eudamed)).

The M2M prerequisites are (observed: EUDAMED help, M2M "Prerequisites"):

1. an eDelivery AS4 product installed,
2. the actor registered, with an active LAA,
3. the LAA knows the party ID of the access point,
4. a security key per module,
5. onboarding completed successfully in Playground before Production.

### 5.1 Choose and run an access point

EUDAMED uses the eDelivery AS4 profile. Any conformant access point product can be used; the EUDAMED side runs Domibus (observed: EUDAMED help, "M2M data exchange architecture").

| Option | What the manufacturer does | What to consider |
|---|---|---|
| Own access point (for example Domibus) | Installs and runs it; holds its certificate and keys | Full control; operation, patching and certificate renewal stay with the manufacturer |
| Service provider | Uses a third party's access point | A signed third-party agreement is needed for each environment (observed: "Request the use of a new AP") |

An economic operator may use up to two access points; a competent authority or notified body only one. Each EUDAMED service is linked to exactly one access point (observed: "Request the use of a new AP").

*Cohors.* If Example Cardio-Ortho runs its own access point in Azure, it is a separate component next to the gateway: the gateway talks to the access point's backend interface (`EUDAMED_AS4_ENDPOINT`), and the access point talks AS4 to EUDAMED. The AP certificate stays in the access point.

### 5.2 Access point certificate, party ID and PMode

- **AP certificate.** The access point signs and encrypts AS4 messages with its own certificate and key pair, and verifies the messages it receives. This is the "technical certificate". Which certificate authority issues it and which exact profile it must follow are agreed during technical onboarding (*PENDING*: not stated on the pages retrieved).
- **Party ID.** The identifier of the access point in eDelivery. In M2M messages it is the `nodeID`, next to the SRN as `nodeCode` (observed: EUDAMED help, "Message exchange").
- **PMode.** The processing mode configuration on both access points: parties, services and actions, endpoints, certificates and security settings. It is exchanged during onboarding (*PENDING*: exact parameters).

*Example (fictional):* Example Cardio-Ortho's access point has the party ID `EXCO-AP-01`.

### 5.3 Request M2M access and onboard the access point

Observed: EUDAMED help, "Request the use of a new AP", "How to configure your AP" and "Annex 3 – AP statuses".

1. The LAA opens *My actor data → Access point management → Request a new M2M access*.
2. The request names:
   - own access point or third party (with the agreement);
   - technical and legal contacts;
   - the services the access point will use.
3. The request has to be justified, depending on the environment:
   - for Playground, a business justification;
   - for Production, a **proof of testing**: SRN, party ID, and an XML request and response from Playground; a registered Basic UDI-DI and UDI-DI if device services are requested.
4. The request goes through the statuses *Draft → Submitted → Connectivity under validation*. It can be *Rejected*.
5. In *Connectivity under validation* the manufacturer fills in the technical onboarding template and sends it to the EUDAMED support mailbox named in the EUDAMED help.
6. After the support team's configuration the access point becomes *Active*. Later statuses are *Maintenance* and *Terminated*.

### 5.4 Generate the security keys

Once the access point is active, the LAA generates a **security key per module** (observed: EUDAMED help, "Generate your security key"):

- EUDAMED checks the key together with the sender SRN in every message (`serviceAccessToken`).
- The key is shown **only once**. If it is lost, a new one is generated and the old one stops working.
- Playground and Production are separate environments with separate access-point registrations, so each needs its own keys (estimated).

*Cohors (configured):* store each key immediately as a Key Vault secret `eudamed-token-actor`, `eudamed-token-device`, `eudamed-token-certificate`, `eudamed-token-vigilance` and `eudamed-token-psur`. The gateway reads them with its managed identity outside `SIMULATOR` (`eudamed-gateway/app/config.py:153-173`). Do not keep a copy elsewhere. The keys must be in the vault of the matching environment.

### 5.5 Playground, then Production

- **Playground** is a separate EUDAMED environment with "valid but fake" data. It contains the vigilance module (observed: EUDAMED help, "EUDAMED environments"). Successful onboarding there is required before Production access (observed: M2M "Prerequisites").
- Test there what Cohors sends: master-data pulls and each report type. Keep the XML request and response as proof of testing (section 5.3).
- Then request a new M2M access for **Production**, with its own access point configuration and its own security keys. Switch the gateway to `EUDAMED_MODE=PRODUCTION` only after the release in the [deployment guide, section 10](installation/README.md#10-release-for-pms-use).
- Schema changes: when EUDAMED is fully functional the Commission announces XSD changes 6 months ahead, during development 4 to 6 weeks ahead (observed: "Requirements for the different modes of data input"). A message in an outdated XSD version is rejected (observed: "Message exchange"). Plan a mapper release for every XSD change.

### 5.6 Not to be confused with the TLS certificate

The Cohors Application Gateway has a TLS certificate for HTTPS access by users. It has nothing to do with EUDAMED. Replacing it is described in the [deployment guide, "Replace the pilot certificate"](installation/README.md#replace-the-pilot-certificate).

| Certificate | Issued by | Held by | Purpose |
|---|---|---|---|
| Notified-body certificate | notified body | EUDAMED (certificates module) | Regulatory conformity of the device |
| AP certificate | agreed at onboarding (*PENDING*) | access point | Signing and encryption of AS4 messages |
| Module security key | EUDAMED (LAA generates) | Key Vault | Authorisation of the sender per module |
| TLS certificate | public or company certificate authority | Application Gateway / Key Vault | HTTPS for users of Cohors |

## 6. Vigilance and PMS reporting

### 6.1 Reports

| Report | MDR | Format | Recipient |
|---|---|---|---|
| Manufacturer incident report (MIR): initial, follow-up, final | Art. 87, 89 | MIR form 7.3.1 and the matching XSD | competent authority |
| FSCA and field safety notice | Art. 87(1)(b), 89(8) | FSCA form | competent authority |
| Trend report | Art. 88 | trend report form | competent authority |
| Periodic summary report (PSR) | Art. 87(9) | PSR form | competent authority |
| PSUR | Art. 86 | per MDCG 2022-21 | notified body (class III, implantable) |

**MIR form.** Version 7.3.1 is mandatory from 1 May 2026. The versions of December 2025 are accepted; earlier releases of 7.3.1 can no longer be used. The Commission publishes the form, the XSD and the XSL on its "PMSV reporting forms" page (observed).

**PSUR.** Each class III or implantable device should have at least one linked PSUR in EUDAMED. As long as EUDAMED is not available for this, the PSUR goes to the notified body by other appropriate means (observed: MDCG 2022-21).

### 6.2 Gradual roll-out

Regulation (EU) 2024/1860 lets the EUDAMED modules become mandatory one by one. A module becomes mandatory 6 months after the Commission publishes a notice that it is functional (MDR Art. 34(3), 123(3)(d) as amended).

| Module | Status (2026-11-24) | Mandatory since / from |
|---|---|---|
| Actor registration | functional notice published | 28 May 2026 (observed) |
| UDI/device registration | functional notice published | 28 May 2026 (observed) |
| Notified bodies and certificates | functional notice published | 28 May 2026 (observed) |
| Market surveillance | functional notice published | 28 May 2026 (observed) |
| Vigilance and post-market surveillance | in development; no voluntary phase planned | 6 months after its notice; no notice yet (*PENDING*) |
| Clinical investigations and performance studies | under analysis | *PENDING* |

Source of the 28 May 2026 date: Commission Decision (EU) 2025/2371 of 26 November 2025, published on 27 November 2025, and the Commission's EUDAMED overview (observed). Until the vigilance module is mandatory, vigilance reports go to the competent authorities by national routes. Cohors models HPRA for Ireland and MHRA MORE for Great Britain and Northern Ireland ([EUDAMED gateway, interim channels](eudamed-gateway.md#interim-channels)).

## 7. Mapping to Cohors

### 7.1 What goes where

All variables are listed in the [configuration reference](installation/configuration-reference.md#eudamed-gateway-and-simulator). This table only shows which registration step feeds which setting.

| Step | Cohors setting | Where | Note |
|---|---|---|---|
| SRN (2.2) | `EUDAMED_SRN` | gateway environment | Unset outside `SIMULATOR`: placeholder `XX-MF-000000000` and a warning (`eudamed-gateway/app/config.py:99-103`) |
| Party ID (5.2) | `EUDAMED_PARTY_ID` | gateway environment | `nodeID` of the sender |
| EUDAMED party ID | `EUDAMED_RECIPIENT_PARTY_ID` | gateway environment | From the onboarding |
| Access point (5.1) | `EUDAMED_AS4_ENDPOINT` | gateway environment | Backend interface of the own access point; required outside `SIMULATOR` |
| Module keys (5.4) | `eudamed-token-<module>` | Key Vault | Read with the managed identity |
| Environment (5.5) | `EUDAMED_MODE` | gateway environment | `SIMULATOR`, `PLAYGROUND`, `PRODUCTION` |
| Devices, certificates (3, 4) | none | EUDAMED | Read by master-data pull; checked before each report |
| AP certificate (5.2) | none | access point | Never in the gateway |
| `/sim/admin` | `SIM_ADMIN_ENABLED` (default `false`) | gateway environment | Off by default (404; the web app's EUDAMED mailbox page shows a notice). For demos switch it on deliberately with `SIM_ADMIN_ENABLED=true`: locally in `.env`; in Azure first set `simAdminAllowedIpRanges` (empty means open), then `azd env set SIM_ADMIN_ENABLED true` before `azd provision`; switch it off after the demo. Never active with `EUDAMED_MODE=PRODUCTION` (simulator not mounted). The WAF rule `RestrictSimulatorAdmin` (priority 10) applies only when `simAdminAllowedIpRanges` is set. See [EUDAMED mailbox page for demos](installation/README.md#eudamed-mailbox-page-for-demos). |
| `GATEWAY_API_KEY` | Container Apps secret, generated by the preprovision hook | backend and gateway | Before Playground: the access point must send it as `X-API-Key` on `/gateway/as4/inbound` |
| `GATEWAY_ACK_SECRET` | Container Apps secret, generated by the preprovision hook | backend and gateway | Rotate before Production |

### 7.2 Responsibilities

| Step | Manufacturer | Authorised representative | Notified body | Competent authority | Platform team |
|---|---|---|---|---|---|
| EU Login, actor request | does | verifies the mandate (non-EU manufacturer) | – | validates, SRN | – |
| Users, roles, PRRC | does (LAA) | – | – | – | – |
| UDI/device registration | does | reviews | confirms (class III) | – | – |
| Certificate | checks | – | enters | – | – |
| SSCP | drafts | – | validates | – | – |
| Access point, onboarding | requests (LAA) | – | – | – | installs, runs |
| Security keys | generates (LAA) | – | – | – | stores in Key Vault |
| Playground tests | approves | – | – | – | runs |
| Switch to Production | releases (QA, PRRC) | – | – | – | configures |

### 7.3 Effort (estimated)

All figures are estimated for one manufacturer with about six class III device families; waiting times of authorities and notified bodies are outside the manufacturer's control.

| Block | Effort | Calendar time |
|---|---|---|
| EU Login, actor registration, users | 2–3 person-days | 2–8 weeks, mostly validation by the competent authority |
| UDI/device registration | 0.5–1 person-day per Basic UDI-DI | parallel to the certificate entry |
| Certificates and SSCP | 1–2 person-days of coordination | depends on the notified body |
| Access point (own Domibus in Azure) | 15–30 person-days | 4–8 weeks |
| Access point (service provider) | 3–5 person-days | 2–4 weeks plus contract |
| Gateway changes: official XSDs, access-point interface (see [EUDAMED gateway, section 12](eudamed-gateway.md#12-deviations-from-real-eudamed)) | 20–35 person-days | 4–6 weeks |
| Playground onboarding and tests | 5–10 person-days | 2–6 weeks, including support turnaround |
| Production onboarding | 2–3 person-days | 1–3 weeks |

## Sources

All retrieved 2026-11-24 unless marked *PENDING*.

- Regulation (EU) 2017/745 (MDR), consolidated version of 10 January 2025, https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:02017R0745-20250110.
- Regulation (EU) 2024/1860 (gradual roll-out of Eudamed), https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:32024R1860.
- Commission Decision (EU) 2025/2371 of 26 November 2025, https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=OJ:L_202502371.
- Commission Implementing Regulation (EU) 2021/2078 (rules for the administration of EUDAMED), https://eur-lex.europa.eu/eli/reg_impl/2021/2078/oj.
- Commission Implementing Decision (EU) 2019/939 (UDI issuing entities). *PENDING*: not retrieved.
- European Commission, *EUDAMED – overview*, https://health.ec.europa.eu/medical-devices-eudamed/overview_en.
- European Commission, *Actor registration module*, https://health.ec.europa.eu/medical-devices-eudamed/actor-registration-module_en.
- European Commission, *Notified bodies and certificates module*, https://health.ec.europa.eu/medical-devices-eudamed/notified-bodies-and-certificates-module_en.
- EUDAMED help, *User profiles*, https://webgate.ec.europa.eu/eudamed-help/en/getting-started/user-profiles.html.
- EUDAMED help, *EUDAMED environments*, https://webgate.ec.europa.eu/eudamed-help/en/getting-started/eudamed-environments.html.
- EUDAMED help, *Requirements for the different modes of data input*, https://webgate.ec.europa.eu/eudamed-help/en/data-exchange/guidelines-on-data-exchange/requirements-for-the-different-modes-of-data-input.html.
- EUDAMED help, *Machine to machine*, https://webgate.ec.europa.eu/eudamed-help/en/data-exchange/machine-to-machine.html, with the pages "Prerequisites", "M2M data exchange architecture", "Message exchange", "Request the use of a new AP", "How to configure your AP", "Generate your security key" and "Annex 3 – AP statuses".
- European Commission, *PMSV reporting forms*, https://health.ec.europa.eu/medical-devices-sector/new-regulations/guidance-mdcg-endorsed-documents-and-other-guidance/pmsv-reporting-forms_en.
- MDCG 2022-21, *Guidance on Periodic Safety Update Report (PSUR)*, https://health.ec.europa.eu/document/download/a7df24c3-d4a3-4218-a8e0-726febfa01c2_en?filename=mdcg_2022-21_en.pdf.
- MDCG 2021-1 rev.1, *Guidance on harmonised administrative practices and alternative technical solutions until EUDAMED is fully functional*, https://health.ec.europa.eu/system/files/2021-05/2021-1_guidance-administrative-practices_en_0.pdf.
- MDCG 2019-9 rev.1, *Summary of safety and clinical performance*. *PENDING*: not retrieved.

## Related

- [EUDAMED gateway](eudamed-gateway.md)
- [ADR-006: EUDAMED integration](../decisions/ADR-006-eudamed-integration.md)
- [ADR-007: deadline clock](../decisions/ADR-007-deadline-clock.md)
- [Configuration reference](installation/configuration-reference.md#eudamed-gateway-and-simulator)
- [Deployment guide](installation/README.md)
- [Connectors: FSN, EUDAMED, literature](connectors.md)
