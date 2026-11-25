"""External PMS data connectors (additive module, own tables in schema ``pms``).

* ``fsn``         – Field Safety Notices of competent authorities (BfArM, HPRA, MHRA, ANSM)
* ``eudamed``     – EUDAMED master data via the official public data API (delta review, no silent overwrite)
* ``literature``  – literature / registry monitoring (PubMed, Europe PMC, Crossref, ClinicalTrials.gov, openFDA)
  screened by the Foundry agent ``pms-literature-screening``

Shared infrastructure: ``models`` (own SQLAlchemy metadata, created idempotently by ``ensure_tables`` – also on an
existing Azure SQL database), ``http`` (polite client: User-Agent, robots.txt, rate limit, injectable transport),
``storage`` (raw source documents), ``runs`` (run log, incremental cursors, ledger).
"""
