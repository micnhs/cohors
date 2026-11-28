"""Live literature / registry sources via their official APIs (no scraping).

Every source implements ``search(client, query, since, max_results) -> list[record]``. A record is a plain dict:
``source, source_id, pmid, pmcid, doi, nct_id, title, authors, journal, publication_date (date), publication_type,
abstract, url, open_access, raw (bytes), content_type`` – ``raw`` is the original API record (stored as the source
document of the hit, so the reviewer sees what the API returned).

Terms of use (checked; see docs/connectors-fsn-eudamed-literature.md):
* PubMed / NCBI E-utilities: max. 3 requests/s without, 10/s with ``api_key``; ``tool`` and ``email`` parameters;
  abstracts may be subject to publisher copyright (internal PMS use, attribution "Source: PubMed/NLM").
* Europe PMC REST: free; open-access full text only for the OA subset (licence per article, attribution).
* Crossref REST: metadata CC0; "polite pool" with ``mailto``; abstracts only where deposited.
* ClinicalTrials.gov API v2: public domain data (NLM), attribution requested; ~50 requests/min.
* openFDA: CC0, 240 requests/min, 1,000/day without key; disclaimer: reports are not proof of causality.
"""
from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import date

from .http import PoliteClient
from .settings import connector_settings

EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
EPMC = "https://www.ebi.ac.uk/europepmc/webservices/rest"
CROSSREF = "https://api.crossref.org/works"
CTGOV = "https://clinicaltrials.gov/api/v2/studies"
OPENFDA = "https://api.fda.gov/device"

_TAG = re.compile(r"<[^>]+>")
_WS = re.compile(r"\s+")


def _clean(text: str | None) -> str:
    return _WS.sub(" ", _TAG.sub(" ", text or "")).strip()


def _date(v: str | None) -> date | None:
    if not v:
        return None
    v = v.strip()
    for pat in (r"^(\d{4})-(\d{2})-(\d{2})", r"^(\d{4})(\d{2})(\d{2})$", r"^(\d{4})-(\d{2})$", r"^(\d{4})$"):
        m = re.match(pat, v)
        if m:
            g = [int(x) for x in m.groups()] + [1, 1]
            try:
                return date(g[0], g[1], g[2])
            except ValueError:
                return None
    return None


@dataclass
class Query:
    """Boolean search: any of ``terms`` AND (if given) any of ``hazards``."""
    terms: list[str]
    hazards: list[str] | None = None
    kind: str = "CLASS"  # OWN (trade names / manufacturer) | CLASS (device type + hazards)

    def boolean(self, field: str = "") -> str:
        def group(xs):
            return "(" + " OR ".join(f'"{x}"{field}' for x in xs) + ")"

        q = group(self.terms)
        return f"{q} AND {group(self.hazards)}" if self.hazards else q

    def text(self) -> str:
        return " ".join(self.terms + (self.hazards or []))


class Source:
    code = ""
    name = ""
    host = ""
    interval = 1.0
    attribution = ""

    def search(self, client: PoliteClient, query: Query, since: date, max_results: int) -> list[dict]:
        raise NotImplementedError


class PubMed(Source):
    code, name, host = "PUBMED", "PubMed (NCBI E-utilities)", "eutils.ncbi.nlm.nih.gov"
    attribution = "Quelle: PubMed, U.S. National Library of Medicine (NCBI E-utilities)"

    @property
    def interval(self) -> float:  # type: ignore[override]
        return 0.11 if connector_settings().ncbi_api_key else 0.34

    def _common(self) -> dict:
        s = connector_settings()
        p = {"tool": s.ncbi_tool, "email": s.contact_email}
        if s.ncbi_api_key:
            p["api_key"] = s.ncbi_api_key
        return p

    def search(self, client, query, since, max_results):
        q = query.boolean("[tiab]")
        r = client.get(f"{EUTILS}/esearch.fcgi", params={
            "db": "pubmed", "term": q, "retmode": "json", "retmax": max_results, "sort": "pub_date",
            "datetype": "edat", "mindate": since.strftime("%Y/%m/%d"), "maxdate": "3000", **self._common()})
        r.raise_for_status()
        ids = r.json().get("esearchresult", {}).get("idlist", [])
        return self.fetch(client, ids) if ids else []

    def fetch(self, client, pmids: list[str]) -> list[dict]:
        r = client.get(f"{EUTILS}/efetch.fcgi", params={"db": "pubmed", "id": ",".join(pmids), "retmode": "xml",
                                                        **self._common()})
        r.raise_for_status()
        out = []
        root = ET.fromstring(r.content)
        for art in root.findall(".//PubmedArticle"):
            pmid = art.findtext(".//MedlineCitation/PMID")
            a = art.find(".//MedlineCitation/Article")
            if a is None or not pmid:
                continue
            abstract = " ".join(
                (f"{t.get('Label')}: " if t.get("Label") else "") + "".join(t.itertext()) for t in a.findall(".//Abstract/AbstractText"))
            ids = {i.get("IdType"): (i.text or "").strip() for i in art.findall(".//PubmedData/ArticleIdList/ArticleId")}
            authors = [f"{x.findtext('LastName') or x.findtext('CollectiveName') or ''} {x.findtext('Initials') or ''}".strip()
                       for x in a.findall(".//AuthorList/Author")]
            ad = a.find(".//ArticleDate")
            pd = a.find(".//Journal/JournalIssue/PubDate")
            pub = None
            if ad is not None:
                pub = _date(f"{ad.findtext('Year')}-{int(ad.findtext('Month') or 1):02d}-{int(ad.findtext('Day') or 1):02d}")
            elif pd is not None and pd.findtext("Year"):
                pub = _date(pd.findtext("Year"))
            raw = ET.tostring(art, encoding="utf-8")
            out.append({
                "source": self.code, "source_id": f"PMID:{pmid}", "pmid": pmid, "pmcid": ids.get("pmc"),
                "doi": (ids.get("doi") or "").lower() or None, "nct_id": None,
                "title": _clean("".join(a.find("ArticleTitle").itertext()) if a.find("ArticleTitle") is not None else ""),
                "authors": ", ".join(authors[:6]) + (" et al." if len(authors) > 6 else ""),
                "journal": a.findtext(".//Journal/Title"), "publication_date": pub,
                "publication_type": "; ".join(t.text or "" for t in a.findall(".//PublicationTypeList/PublicationType")),
                "abstract": _clean(abstract), "url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
                "open_access": bool(ids.get("pmc")), "raw": raw, "content_type": "application/xml"})
        return out


class EuropePmc(Source):
    code, name, host, interval = "EUROPEPMC", "Europe PMC REST", "www.ebi.ac.uk", 0.5
    attribution = "Quelle: Europe PMC (EMBL-EBI); Open-Access-Volltexte unter der jeweiligen Artikellizenz"

    def search(self, client, query, since, max_results):
        q = f"({query.boolean()}) AND FIRST_IDATE:[{since.isoformat()} TO 3000-01-01]"
        r = client.get(f"{EPMC}/search", params={"query": q, "format": "json", "resultType": "core",
                                                 "pageSize": max_results, "sort": "FIRST_IDATE_D desc"})
        r.raise_for_status()
        out = []
        for x in r.json().get("resultList", {}).get("result", []):
            pmid, pmcid, doi = x.get("pmid"), x.get("pmcid"), (x.get("doi") or "").lower() or None
            sid = f"PMID:{pmid}" if pmid else f"{x.get('source')}:{x.get('id')}"
            out.append({
                "source": self.code, "source_id": sid, "pmid": pmid, "pmcid": pmcid, "doi": doi, "nct_id": None,
                "title": _clean(x.get("title")), "authors": x.get("authorString"),
                "journal": ((x.get("journalInfo") or {}).get("journal") or {}).get("title") or x.get("bookOrReportDetails", {}).get("publisher"),
                "publication_date": _date(x.get("firstPublicationDate")),
                "publication_type": "; ".join((x.get("pubTypeList") or {}).get("pubType", [])),
                "abstract": _clean(x.get("abstractText")),
                "url": f"https://europepmc.org/article/{x.get('source')}/{x.get('id')}",
                "open_access": x.get("isOpenAccess") == "Y" and bool(pmcid),
                "raw": json.dumps(x, ensure_ascii=False, indent=1).encode("utf-8"), "content_type": "application/json"})
        return out

    def fulltext(self, client, pmcid: str) -> tuple[str, bytes] | None:
        """Open-access full text (JATS XML) – only exists for the OA subset."""
        r = client.get(f"{EPMC}/{pmcid}/fullTextXML", accept="application/xml")
        if r.status_code != 200 or not r.content:
            return None
        try:
            root = ET.fromstring(r.content)
        except ET.ParseError:
            return None
        body = root.find(".//body")
        text = _clean(" ".join(body.itertext())) if body is not None else ""
        return text, r.content


class Crossref(Source):
    code, name, host, interval = "CROSSREF", "Crossref REST", "api.crossref.org", 0.2
    attribution = "Metadaten: Crossref (CC0)"

    def search(self, client, query, since, max_results):
        r = client.get(CROSSREF, params={
            "query.bibliographic": query.text(), "rows": max_results, "sort": "indexed", "order": "desc",
            "filter": f"from-index-date:{since.isoformat()},type:journal-article",
            "select": "DOI,title,author,container-title,published,abstract,type,URL,subject",
            "mailto": connector_settings().contact_email})
        r.raise_for_status()
        out = []
        for x in r.json().get("message", {}).get("items", []):
            doi = (x.get("DOI") or "").lower()
            parts = ((x.get("published") or {}).get("date-parts") or [[None]])[0]
            pub = date(parts[0], (parts[1] if len(parts) > 1 else 1), (parts[2] if len(parts) > 2 else 1)) if parts and parts[0] else None
            authors = [f"{a.get('family', '')} {a.get('given', '')[:1]}".strip() for a in x.get("author", [])]
            out.append({
                "source": self.code, "source_id": f"DOI:{doi}", "pmid": None, "pmcid": None, "doi": doi or None, "nct_id": None,
                "title": _clean((x.get("title") or [""])[0]), "authors": ", ".join(authors[:6]) + (" et al." if len(authors) > 6 else ""),
                "journal": (x.get("container-title") or [None])[0], "publication_date": pub, "publication_type": x.get("type"),
                "abstract": _clean(x.get("abstract")), "url": x.get("URL") or f"https://doi.org/{doi}", "open_access": False,
                "raw": json.dumps(x, ensure_ascii=False, indent=1).encode("utf-8"), "content_type": "application/json"})
        return out


class ClinicalTrials(Source):
    code, name, host, interval = "CTGOV", "ClinicalTrials.gov API v2", "clinicaltrials.gov", 1.3
    attribution = "Quelle: ClinicalTrials.gov (U.S. National Library of Medicine)"

    def search(self, client, query, since, max_results):
        r = client.get(CTGOV, params={
            "query.term": f"{query.boolean()} AND AREA[LastUpdatePostDate]RANGE[{since.isoformat()},MAX]",
            "pageSize": max_results, "format": "json", "sort": "LastUpdatePostDate:desc"})
        r.raise_for_status()
        out = []
        for s in r.json().get("studies", []):
            p = s.get("protocolSection", {})
            ident, status = p.get("identificationModule", {}), p.get("statusModule", {})
            nct = ident.get("nctId")
            overall, why = status.get("overallStatus"), status.get("whyStopped")
            summary = (p.get("descriptionModule") or {}).get("briefSummary") or ""
            sponsor = ((p.get("sponsorCollaboratorsModule") or {}).get("leadSponsor") or {}).get("name")
            abstract = " ".join(x for x in (f"Status: {overall}." if overall else "", f"Grund des Abbruchs: {why}." if why else "",
                                            f"Ergebnisse veröffentlicht." if s.get("hasResults") else "", summary) if x)
            out.append({
                "source": self.code, "source_id": f"NCT:{nct}", "pmid": None, "pmcid": None, "doi": None, "nct_id": nct,
                "title": _clean(ident.get("officialTitle") or ident.get("briefTitle")), "authors": sponsor,
                "journal": "ClinicalTrials.gov", "publication_date": _date((status.get("lastUpdatePostDateStruct") or {}).get("date")),
                "publication_type": f"Clinical study ({overall})", "abstract": _clean(abstract),
                "url": f"https://clinicaltrials.gov/study/{nct}", "open_access": True,
                "raw": json.dumps(s, ensure_ascii=False, indent=1).encode("utf-8"), "content_type": "application/json",
                "study_status": overall})
        return out


class OpenFda(Source):
    code, name, host, interval = "OPENFDA", "openFDA Device (MAUDE, Recalls)", "api.fda.gov", 0.5
    attribution = "Quelle: openFDA (U.S. FDA), CC0 – Meldungen belegen keinen Kausalzusammenhang"

    def _params(self, search: str, max_results: int) -> dict:
        p = {"search": search, "limit": max_results}
        key = connector_settings().openfda_api_key
        if key:
            p["api_key"] = key
        return p

    def search(self, client, query, since, max_results):
        field = "device.brand_name" if query.kind == "OWN" else "device.generic_name"
        terms = " OR ".join(f'{field}:"{t}"' for t in query.terms)
        rng = f"[{since.strftime('%Y%m%d')} TO 29991231]"
        out = []
        r = client.get(f"{OPENFDA}/event.json", params=self._params(f"({terms}) AND date_received:{rng}", max_results))
        if r.status_code == 404:  # openFDA: 404 = no matches
            events = []
        else:
            r.raise_for_status()
            events = r.json().get("results", [])
        for e in events:
            key = e.get("mdr_report_key")
            dev = (e.get("device") or [{}])[0]
            text = " ".join(t.get("text", "") for t in e.get("mdr_text", []))
            out.append({
                "source": self.code, "source_id": f"MAUDE:{key}", "pmid": None, "pmcid": None, "doi": None, "nct_id": None,
                "title": _clean(f"MAUDE {e.get('event_type') or ''}: {dev.get('brand_name') or ''} ({dev.get('generic_name') or ''})"),
                "authors": dev.get("manufacturer_d_name"), "journal": "FDA MAUDE", "publication_date": _date(e.get("date_received")),
                "publication_type": f"Adverse event report ({e.get('event_type')})", "abstract": _clean(text)[:6000],
                "url": f"https://www.accessdata.fda.gov/scripts/cdrh/cfdocs/cfmaude/detail.cfm?mdrfoi__id={key}",
                "open_access": True, "raw": json.dumps(e, ensure_ascii=False, indent=1).encode("utf-8"),
                "content_type": "application/json"})
        rterms = " OR ".join(f'product_description:"{t}"' for t in query.terms)
        r = client.get(f"{OPENFDA}/recall.json", params=self._params(f"({rterms}) AND event_date_initiated:{rng}", max_results))
        if r.status_code != 404:
            r.raise_for_status()
            for x in r.json().get("results", []):
                rid = x.get("product_res_number") or x.get("res_event_number")
                out.append({
                    "source": self.code, "source_id": f"FDARECALL:{rid}", "pmid": None, "pmcid": None, "doi": None, "nct_id": None,
                    "title": _clean(f"FDA Recall: {x.get('product_description') or ''}")[:500], "authors": x.get("recalling_firm"),
                    "journal": "FDA Device Recalls", "publication_date": _date(x.get("event_date_initiated")),
                    "publication_type": f"Recall ({x.get('recall_status') or ''})",
                    "abstract": _clean(f"Grund: {x.get('reason_for_recall') or ''} Maßnahme: {x.get('action') or ''}"),
                    "url": f"https://www.accessdata.fda.gov/scripts/cdrh/cfdocs/cfRES/res.cfm?id={x.get('cfres_id') or ''}",
                    "open_access": True, "raw": json.dumps(x, ensure_ascii=False, indent=1).encode("utf-8"),
                    "content_type": "application/json"})
        return out


SOURCES: dict[str, Source] = {s.code: s for s in (PubMed(), EuropePmc(), Crossref(), ClinicalTrials(), OpenFda())}

# Default cadence per source (minutes) for the continuous background run; override with LITERATURE_CADENCE_<CODE>.
DEFAULT_CADENCE_MINUTES = {"PUBMED": 60, "EUROPEPMC": 60, "CROSSREF": 240, "CTGOV": 360, "OPENFDA": 360}


def cadence_minutes(code: str) -> int:
    import os

    try:
        return int(os.environ.get(f"LITERATURE_CADENCE_{code}") or DEFAULT_CADENCE_MINUTES.get(code, 240))
    except ValueError:
        return DEFAULT_CADENCE_MINUTES.get(code, 240)


def make_client() -> PoliteClient:
    return PoliteClient(host_intervals={s.host: s.interval for s in SOURCES.values()})
