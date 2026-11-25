"""Recorded-fixture transport for connector tests (no live calls in CI) + a tiny PDF writer for synthetic letters.

The real manufacturer PDFs are not committed (copyright); ``make_pdf`` writes short synthetic letters: a FICTIONAL stent
recall (Beispielstent TBY), a FICTIONAL own-product FSN (Dunvoral) and a content-free placeholder for the PDF that the
ANSM detail page links to. Provenance and terms of every fixture file: ``fixtures/connectors/README.md``.
"""
from __future__ import annotations

import json
import pathlib
import re

import httpx

FIX = pathlib.Path(__file__).parent / "fixtures" / "connectors"


def make_pdf(lines: list[str]) -> bytes:
    """Single/multi-page PDF (Helvetica, WinAnsiEncoding) whose text pypdf can extract."""
    pages, chunk = [], 45
    for i in range(0, max(len(lines), 1), chunk):
        ops = ["BT", "/F1 10 Tf", "13 TL", "50 800 Td"]
        for line in lines[i:i + chunk]:
            esc = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
            ops.append(f"({esc}) Tj T*")
        ops.append("ET")
        pages.append("\n".join(ops).encode("cp1252", errors="replace"))
    objs: list[bytes] = [b"<< /Type /Catalog /Pages 2 0 R >>", b"",
                         b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"]
    kids = []
    for content in pages:
        objs.append(b"<< /Length %d >>\nstream\n" % len(content) + content + b"\nendstream")
        objs.append(b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 3 0 R >> >> "
                    b"/Contents %d 0 R >>" % len(objs))
        kids.append(len(objs))
    objs[1] = b"<< /Type /Pages /Kids [%s] /Count %d >>" % (b" ".join(b"%d 0 R" % k for k in kids), len(kids))
    out, offsets = bytearray(b"%PDF-1.4\n"), []
    for n, body in enumerate(objs, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % n + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref)
    return bytes(out)


STENT_LINES = [
    "Beispiel Stenttechnik GmbH (fiktiv) - Dringende Sicherheitsinformation (synthetische Testkopie)",
    "Rueckruf / Rückruf Beispielstent TBY Trachea-Bronchial-Stent",
    "UDI-DI: 9520001BSTENTR6",
    "REF LOT",
    "902-18-040 990152",
    "902-18-060 990177",
    "Beschreibung des Problems:",
    "Bei einzelnen Einführsystemen wurde eine Materialtoleranz festgestellt, die die Freisetzung des Stents erschweren kann.",
    "Risiko:",
    "Verzögerte Freisetzung mit möglicher Verlängerung des Eingriffs.",
    "Bereits implantierte Stents sind von dieser Maßnahme nicht betroffen.",
    "Erforderliche Maßnahmen:",
    "Bitte prüfen Sie Ihren Bestand, stellen Sie betroffene Produkte unter Quarantäne und senden Sie diese zurück.",
    "Senden Sie das Antwortformular bis spätestens zum 18.November 2026 zurück.",
    "Kontakt: Qualitätsmanagement",
]
DUNVORAL_LINES = [
    "Example Cardio-Ortho Ltd - Field Safety Notice (FICTIONAL TEST DATA)",
    "Dunvoral ICD - software upgrade of the device firmware",
    "UDI-DI: 05391234500062",
    "Serial numbers / LOT: DVL-2504-012, DVL-2505-033",
    "Description of the problem:",
    "A firmware anomaly may cause premature battery depletion indicators in a small number of devices.",
    "Risk to health:",
    "Unnecessary early device replacement; no loss of therapy has been reported.",
    "Patients with an implanted Dunvoral ICD should be followed up at the next routine visit.",
    "Actions to be taken by the user:",
    "Apply software update 4.2.1 at the next follow-up and return the acknowledgement form within 30 days.",
]
ANSM_PLACEHOLDER_LINES = [
    "Synthetic test document (placeholder) - not the manufacturer's letter and not ANSM content.",
    "Stands in for the PDF linked from the ANSM detail page; the original letter is not part of this repository.",
]


class FixtureRouter:
    """Maps request URLs to recorded fixtures; unknown URLs -> 404. ``calls`` records every URL."""

    def __init__(self):
        self.calls: list[str] = []
        self.routes: list[tuple[re.Pattern, callable]] = []
        self.fsn()

    def add(self, pattern: str, fn) -> None:
        self.routes.insert(0, (re.compile(pattern), fn))

    def handler(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        self.calls.append(url)
        for rx, fn in self.routes:
            if rx.search(url):
                return fn(request)
        return httpx.Response(404, text="not found")

    @staticmethod
    def file(path: str, ctype: str):
        data = (FIX / path).read_bytes()
        return lambda _r: httpx.Response(200, content=data, headers={"content-type": ctype})

    @staticmethod
    def pdf(lines: list[str]):
        return lambda _r: httpx.Response(200, content=make_pdf(lines), headers={"content-type": "application/pdf"})

    def fsn(self) -> None:
        f = "fsn/"
        self.add(r"/robots\.txt$", lambda r: httpx.Response(404) if "bfarm" in str(r.url) else
                 httpx.Response(200, text="User-agent: *\nDisallow: /admin\n"))
        self.add(r"gov\.uk/api/search\.json", self.file(f + "mhra_search.json", "application/json"))
        self.add(r"gov\.uk/api/content/drug-device-alerts/field-safety-notices-9-to-13-november-2026",
                 self.file(f + "mhra_week.json", "application/json"))
        self.add(r"bfarm\.de/.*RSSNewsfeed\.xml", self.file(f + "bfarm_rss.xml", "application/rss+xml; charset=UTF-8"))
        self.add(r"bfarm\.de/.*/99904-26_kundeninfo_de\.html", self.file(f + "bfarm_detail_99904-26.html", "text/html; charset=UTF-8"))
        self.add(r"bfarm\.de/.*/99904-26_kundeninfo_de\.pdf", self.pdf(STENT_LINES))
        self.add(r"summary-of-field-safety-notices-october-2026", self.file(f + "hpra_october-2026.html", "text/html; charset=utf-8"))
        self.add(r"summary-of-field-safety-notices-september-2026", self.file(f + "hpra_september-2026.html", "text/html; charset=utf-8"))
        # HPRA fixture links point to the reserved domain example.invalid (fictional entries only)
        self.add(r"fsn-docs\.example\.invalid/.*\.pdf", self.pdf(["Field Safety Notice", "Advice regarding the use of the device"]))  # generic first: later routes take precedence
        self.add(r"fsn-docs\.example\.invalid/.*/beispielstent", self.pdf(STENT_LINES))
        self.add(r"fsn-docs\.example\.invalid/.*/dunvoral-icd", self.pdf(DUNVORAL_LINES))
        self.add(r"ansm\.sante\.fr/informations-de-securite/$", self.file(f + "ansm_list.html", "text/html; charset=UTF-8"))
        self.add(r"ansm\.sante\.fr/informations-de-securite/endoprotheses-thoraciques",
                 self.file(f + "ansm_detail_relay.html", "text/html; charset=UTF-8"))
        self.add(r"ansm\.sante\.fr/uploads/.*relay", self.pdf(ANSM_PLACEHOLDER_LINES))
        self.eudamed()

    def eudamed(self) -> None:
        def actors(r: httpx.Request):
            if set(r.url.params.keys()) - {"api-version", "format", "ACTOR_ID", "$after"}:
                return httpx.Response(400, json={"error": "unknown parameter"})
            if r.url.params.get("ACTOR_ID") == "IE-MF-000012345":
                return httpx.Response(200, json=load_json("eudamed/actors_own.json"))
            return httpx.Response(200, json={"value": []})

        def udi(r: httpx.Request):
            if r.url.params.get("format") != "json":
                return httpx.Response(400, json={"error": "format required"})
            if r.url.params.get("MF_SRN") == "IE-MF-000012345":
                return httpx.Response(200, json=load_json("eudamed/udi_own.json"))
            return httpx.Response(200, json=load_json("eudamed/udi_tst_sample.json"))

        self.add(r"//api\.datalake\.sante\.service\.ec\.europa\.eu/eudamed/actors", actors)
        self.add(r"//api\.datalake\.sante\.service\.ec\.europa\.eu/eudamed/udi", lambda r: httpx.Response(404, json={"error": "not found"}))
        self.add(r"//tst-api\.datalake\.sante\.service\.ec\.europa\.eu/eudamed/udi", udi)
        self.literature()

    def literature(self) -> None:
        """PubMed/Europe PMC/Crossref/CT.gov/openFDA – fictional records; responses depend on the query terms."""
        f = "literature/"

        def raw(path: str) -> bytes:
            return (FIX / path).read_bytes().removeprefix(b"\xef\xbb\xbf")

        def pick(term: str) -> list[str]:
            t = term.lower()
            ids = []
            if "gelvaro" in t:
                ids.append("99000001")
            if "hip arthroplasty" in t or "femoral stem" in t:
                ids += ["99000002", "99000003", "99000004"]
            if "lorvinta" in t:
                ids.append("99000005")
            return ids

        def esearch(r: httpx.Request):
            if not r.url.params.get("tool") or not r.url.params.get("email"):
                return httpx.Response(400, json={"error": "tool/email required"})
            ids = pick(r.url.params.get("term", ""))
            return httpx.Response(200, json={"esearchresult": {"count": str(len(ids)), "idlist": ids}})

        def efetch(r: httpx.Request):
            want = set(r.url.params.get("id", "").split(","))
            xml = raw(f + "pubmed_efetch.xml").decode("utf-8")
            arts = re.findall(r"<PubmedArticle>.*?</PubmedArticle>", xml, re.S)
            keep = [a for a in arts if re.search(r"<PMID[^>]*>(\d+)</PMID>", a).group(1) in want]
            return httpx.Response(200, content=("<PubmedArticleSet>" + "".join(keep) + "</PubmedArticleSet>").encode(),
                                  headers={"content-type": "text/xml"})

        def epmc(r: httpx.Request):
            q = r.url.params.get("query", "").lower()
            data = json.loads(raw(f + "europepmc_search.json"))
            res = data["resultList"]["result"]
            keep = [x for x in res if ("gelvaro" in q and x["id"] == "99000001")
                    or ("drug-eluting stent" in q and x["id"] == "PPR99000001")]
            return httpx.Response(200, json={"hitCount": len(keep), "resultList": {"result": keep}})

        def crossref(r: httpx.Request):
            if "gelvaro" in r.url.params.get("query.bibliographic", "").lower():
                return httpx.Response(200, content=raw(f + "crossref_works.json"), headers={"content-type": "application/json"})
            return httpx.Response(200, json={"message": {"items": []}})

        def ctgov(r: httpx.Request):
            if "cervical disc" in r.url.params.get("query.term", "").lower():
                return httpx.Response(200, content=raw(f + "ctgov_studies.json"), headers={"content-type": "application/json"})
            return httpx.Response(200, json={"studies": []})

        def fda_event(r: httpx.Request):
            if "defibrillator" in r.url.params.get("search", "").lower():
                return httpx.Response(200, content=raw(f + "openfda_event.json"), headers={"content-type": "application/json"})
            return httpx.Response(404, json={"error": {"code": "NOT_FOUND", "message": "No matches found!"}})

        self.add(r"eutils\.ncbi\.nlm\.nih\.gov/entrez/eutils/esearch\.fcgi", esearch)
        self.add(r"eutils\.ncbi\.nlm\.nih\.gov/entrez/eutils/efetch\.fcgi", efetch)
        self.add(r"ebi\.ac\.uk/europepmc/webservices/rest/search", epmc)
        self.add(r"ebi\.ac\.uk/europepmc/webservices/rest/PMC99000001/fullTextXML",
                 lambda _r: httpx.Response(200, content=raw(f + "europepmc_fulltext_PMC99000001.xml"),
                                           headers={"content-type": "application/xml"}))
        self.add(r"api\.crossref\.org/works", crossref)
        self.add(r"clinicaltrials\.gov/api/v2/studies", ctgov)
        self.add(r"api\.fda\.gov/device/event\.json", fda_event)
        self.add(r"api\.fda\.gov/device/recall\.json",
                 lambda _r: httpx.Response(404, json={"error": {"code": "NOT_FOUND", "message": "No matches found!"}}))


def install(router: FixtureRouter | None = None) -> FixtureRouter:
    from app.connectors import http

    router = router or FixtureRouter()
    http.set_transport(httpx.MockTransport(router.handler))
    return router


def use_fixtures(monkeypatch, tmp_path) -> FixtureRouter:
    """Test setup: recorded fixtures as transport, no rate-limit sleeps, raw documents in tmp_path."""
    from app import config
    from app.connectors import http

    monkeypatch.setenv("CONNECTOR_MIN_INTERVAL_SECONDS", "0")
    monkeypatch.setenv("LOCAL_STORAGE_DIR", str(tmp_path))
    config._settings = None
    monkeypatch.setattr(http, "_transport", None)  # teardown restores "no transport"
    return install()


def load_json(path: str):
    return json.loads((FIX / path).read_text(encoding="utf-8"))
