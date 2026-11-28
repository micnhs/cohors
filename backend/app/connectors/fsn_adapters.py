"""Authority adapters: list new FSNs, enrich them from detail pages and fetch the original document.

Every adapter returns plain ``entry`` dicts (listing hints) and never interprets them – normalisation and matching
happen in ``fsn_service``. Terms of use / robots findings are documented in docs/connectors-fsn-eudamed-literature.md.

MHRA   gov.uk Search + Content API (JSON, OGL v3). Weekly "Field Safety Notices: <dates>" pages list each FSN.
       The manufacturer letters live on mhra-gov.filecamp.com whose robots.txt disallows everything -> link only.
BFARM  RSS feed "Kundeninfo" + detail page (Produktgruppe, Referenznummer) + manufacturer PDF.
HPRA   monthly "Summary of Field Safety Notices <month> <year>" page with PDF links (assets.hpra.ie).
ANSM   "Informations de sécurité" listing (medical devices only) + detail page (Rappel n° R...) + letter PDF.
"""
from __future__ import annotations

import html
import re
from datetime import date, datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urljoin

from .fsn_normalize import MONTHS, clean_html, parse_date
from .http import PoliteClient

MONTH_NAMES = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
               "november", "december"]


def _txt(fragment: str | None) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", fragment or ""))).strip()


class Adapter:
    authority = ""
    country = ""
    jurisdiction = "EU"
    listing_url = ""
    terms = ""

    def list_entries(self, client: PoliteClient, cursor: str | None, since: date, today: date) -> tuple[list[dict], str | None]:
        raise NotImplementedError

    def enrich(self, client: PoliteClient, entry: dict) -> dict:
        return entry

    def fetch_document(self, client: PoliteClient, entry: dict) -> tuple[str, str, bytes] | None:
        url = entry.get("document_url")
        if not url:
            return None
        r = client.get(url)
        if r.status_code != 200 or not r.content:
            return None
        ctype = (r.headers.get("content-type") or "application/pdf").split(";")[0].strip()
        name = re.sub(r"[?#].*$", "", url.rsplit("/", 1)[-1]) or f"{self.authority.lower()}.pdf"
        if ctype == "application/octet-stream" and name.lower().endswith(".pdf"):
            ctype = "application/pdf"
        return name, ctype, r.content

    def base(self, **kw) -> dict:
        return {"authority": self.authority, "country": self.country, "jurisdiction": self.jurisdiction, **kw}


# --------------------------------------------------------------------------------------------- MHRA
class MhraAdapter(Adapter):
    authority, country, jurisdiction = "MHRA", "GB", "GB"
    search_url = "https://www.gov.uk/api/search.json"
    content_url = "https://www.gov.uk/api/content"
    listing_url = "https://www.gov.uk/drug-device-alerts"
    terms = ("Open Government Licence v3.0 (gov.uk); attribution: 'Contains public sector information licensed under the "
             "Open Government Licence v3.0.'; FSN letters on filecamp: robots.txt Disallow – link only")

    def list_entries(self, client, cursor, since, today):
        r = client.get(self.search_url, params={"filter_format": "medical_safety_alert", "order": "-public_timestamp",
                                                "count": "40", "fields": "title,link,public_timestamp,description"})
        r.raise_for_status()
        threshold = cursor or datetime(since.year, since.month, since.day, tzinfo=timezone.utc).isoformat()
        weeks = [x for x in r.json().get("results", []) if (x.get("title") or "").lower().startswith("field safety notices")
                 and (x.get("public_timestamp") or "") > threshold]
        newest = max([w["public_timestamp"] for w in weeks], default=cursor)
        entries: list[dict] = []
        for w in sorted(weeks, key=lambda x: x["public_timestamp"]):
            page = client.get(self.content_url + w["link"])
            if page.status_code == 404:  # withdrawn/renamed page
                continue
            page.raise_for_status()
            entries += self.parse_week(page.json(), w)
        return entries, newest

    def parse_week(self, doc: dict, week: dict) -> list[dict]:
        body = (doc.get("details") or {}).get("body") or ""
        page_url = "https://www.gov.uk" + (doc.get("base_path") or week.get("link") or "")
        published = parse_date((doc.get("public_updated_at") or week.get("public_timestamp") or "")[:10])
        out = []
        parts = re.split(r"(?=<h3 id=\")", body)
        for part in parts:
            m = re.match(r'<h3 id="([^"]+)">(.*?)</h3>', part, re.S)
            if not m:
                continue
            anchor, heading = m.group(1), _txt(m.group(2))
            manufacturer, _, device = heading.partition(":")
            paras = [_txt(p) for p in re.findall(r"<p>(.*?)</p>", part, re.S)]
            ref_m = re.search(r"MHRA reference:.*?</a>\s*([\d/]+)", part, re.S)
            letter = re.search(r'href="(https://mhra-gov\.filecamp\.com[^"]+)"', part)
            if not ref_m:
                continue
            fsn_date, mfr_ref, device_type, models = None, None, None, []
            for p in paras:
                if p.startswith("MHRA reference"):
                    continue
                if p.lower().startswith("model"):
                    models = [x.strip() for x in p.split(":", 1)[-1].split(",") if x.strip()]
                elif re.search(r"\bRef\b", p) or parse_date(p):
                    fsn_date = fsn_date or parse_date(p)
                    rm = re.search(r"\bRef\.?\s*(\S+)", p)
                    mfr_ref = mfr_ref or (rm.group(1) if rm else None)
                else:
                    device_type = device_type or p
            out.append(self.base(
                authority_ref=ref_m.group(1).strip(), title=heading, manufacturer=manufacturer.strip() or None,
                device_name=device.strip() or heading, device_type=device_type, models=models,
                published=published, fsn_date=fsn_date, manufacturer_ref=mfr_ref, url=f"{page_url}#{anchor}",
                document_url=None, letter_url=letter.group(1) if letter else None,
                raw_snippet=f"<h3>{html.escape(heading)}</h3>" + part[m.end():].strip(),
                note="FSN-Schreiben auf mhra-gov.filecamp.com (robots.txt: Disallow) – nur verlinkt",
                filecamp_id=_txt(re.search(r"MHRA reference:\s*<a[^>]*>(.*?)</a>", part, re.S).group(1))
                if re.search(r"MHRA reference:\s*<a", part) else None))
        return out

    def fetch_document(self, client, entry):
        return None  # letters only on filecamp (robots.txt Disallow: /); the gov.uk section is stored instead


# --------------------------------------------------------------------------------------------- BfArM
class BfarmAdapter(Adapter):
    authority, country, jurisdiction = "BFARM", "DE", "EU"
    rss_url = "https://www.bfarm.de/SiteGlobals/Functions/RSSFeed/DE/Medizinprodukte/Kundeninfo/RSSNewsfeed.xml"
    listing_url = "https://www.bfarm.de/DE/Medizinprodukte/Antraege-und-Meldungen/Kundeninfos/_node.html"
    terms = "Copyright BfArM, alle Rechte vorbehalten – interne Nutzung, Quelle/Link angeben; robots.txt nicht vorhanden"

    def list_entries(self, client, cursor, since, today):
        r = client.get(self.rss_url, accept="application/rss+xml, application/xml")
        r.raise_for_status()
        threshold = cursor or datetime(since.year, since.month, since.day, tzinfo=timezone.utc).isoformat()
        entries, newest = [], cursor
        for item in re.findall(r"<item>(.*?)</item>", r.text, re.S):
            title = html.unescape(_tag(item, "title"))
            link = html.unescape(_tag(item, "link")).strip()
            try:
                pub = parsedate_to_datetime(_tag(item, "pubDate")).astimezone(timezone.utc)
            except (TypeError, ValueError):
                continue
            if pub.isoformat() <= threshold:
                continue
            newest = max(newest or "", pub.isoformat())
            subject = re.sub(r"^(?:Dringende )?(?:Sicherheitsinformation|Kundeninformation|Rückrufinformation)\s+(?:zu|zum|zur)\s+",
                             "", title, flags=re.I)
            device, _, manufacturer = subject.rpartition(" von ") if " von " in subject else (subject, "", "")
            refm = re.search(r"/(\d+)-(\d{2})_kundeninfo", link)
            entries.append(self.base(
                authority_ref=f"{refm.group(1)}/{refm.group(2)}" if refm else link, title=title,
                manufacturer=manufacturer.strip() or None, device_name=device.strip(), url=link, published=pub.date(),
                summary=_txt(_tag(item, "description")), category="Dringende Sicherheitsinformation"))
        return entries, newest

    def enrich(self, client, entry):
        r = client.get(entry["url"])
        if r.status_code != 200:
            return entry
        page = r.text
        labels = dict((_txt(k), _txt(v)) for k, v in re.findall(
            r'<span class="label">(.*?)</span>\s*<span class="value">(.*?)</span>', page, re.S))
        pdf = re.search(r'href="([^"]+?_kundeninfo[^"]*?\.pdf[^"]*)"', page)
        intro = re.search(r'<div class="c-intro-content">(.*?)</p>\s*</div>', page, re.S)
        return {**entry, "device_type": labels.get("Produktgruppe") or entry.get("device_type"),
                "authority_ref": labels.get("Referenznummer") or entry["authority_ref"],
                "document_url": urljoin(entry["url"], html.unescape(pdf.group(1))) if pdf else None,
                "raw_snippet": (intro.group(0) if intro else "") + "".join(re.findall(r'<p class="docData publication">.*?</p>', page, re.S))}


def _tag(xml: str, name: str) -> str:
    m = re.search(rf"<{name}>(.*?)</{name}>", xml, re.S)
    v = m.group(1) if m else ""
    return re.sub(r"^<!\[CDATA\[(.*)\]\]>$", r"\1", v.strip(), flags=re.S)


# --------------------------------------------------------------------------------------------- HPRA
class HpraAdapter(Adapter):
    authority, country, jurisdiction = "HPRA", "IE", "IE"
    page_url = "https://www.hpra.ie/safety-information/safety-notices/article/summary-of-field-safety-notices-{month}-{year}"
    listing_url = "https://www.hpra.ie/safety-information/safety-notices"
    terms = ("HPRA website terms (hpra.ie/terms-of-use): no reproduction or redistribution without written permission; "
             "PSI re-use by application only (CC BY 4.0 if approved); robots.txt allows /safety-information and assets "
             "(crawl permission is not a licence)")
    ACTIONS = [("device removal", "Device removal"), ("instructions for use", "Updates to instructions for use"),
               ("software", "Software upgrade"), ("modification", "Device modification"), ("use of the device", "Advice regarding the use of the device")]

    def months(self, cursor: str | None, since: date, today: date, lookback: int) -> list[tuple[int, int]]:
        start = parse_date(cursor) if cursor else since
        y, m = today.year, today.month
        out = []
        for _ in range(max(lookback, 1) + 12):
            out.append((y, m))
            if (y, m) <= (start.year, start.month) or len(out) > lookback:
                break
            y, m = (y - 1, 12) if m == 1 else (y, m - 1)
        return list(reversed(out))

    def list_entries(self, client, cursor, since, today):
        from .settings import connector_settings

        entries, newest = [], cursor
        for y, m in self.months(cursor, since, today, connector_settings().hpra_lookback_months):
            url = self.page_url.format(month=MONTH_NAMES[m - 1], year=y)
            r = client.get(url)
            if r.status_code == 404:  # summary of the month not yet published
                continue
            r.raise_for_status()
            for e in self.parse_month(r.text, url):
                if cursor and e["published"] and e["published"].isoformat() < cursor:
                    continue
                if not cursor and e["published"] and e["published"] < since:
                    continue
                entries.append(e)
                if e["published"]:
                    newest = max(newest or "", e["published"].isoformat())
        return entries, newest

    def parse_month(self, page: str, page_url: str) -> list[dict]:
        out = []
        for href, title, info in re.findall(
                r'<a href="([^"]+\.pdf[^"]*)"[^>]*class="download-link safety-notice-download[^"]*"[^>]*>.*?'
                r'<span class="title">(.*?)</span>\s*<span class="info">(.*?)</span>', page, re.S):
            title = _txt(title)
            href = html.unescape(href)
            slug = re.sub(r"\.pdf.*$", "", href.rsplit("/", 1)[-1])
            parts = re.split(r"\s*(?:-|_|–)\s*(?:Field Safety Notice|FSN)\s*(?:-|_|–)?\s*", title, maxsplit=1, flags=re.I)
            head, tail = parts[0], parts[1] if len(parts) > 1 else ""
            hp = [p.strip() for p in re.split(r"\s+(?:-|–|_)\s+|\s*_\s*", head) if p.strip()]
            device, manufacturer = (" - ".join(hp[:-1]), hp[-1]) if len(hp) > 1 else (head.strip(), None)
            fsn_date = parse_date(tail)
            action = next((label for key, label in self.ACTIONS if key in tail.lower()), None)
            info_date = re.search(r"(\d{2}/\d{2}/\d{4})", info)
            out.append(self.base(
                authority_ref=slug[:120], title=title, manufacturer=manufacturer, device_name=device, url=href,
                document_url=href, published=parse_date(info_date.group(1)) if info_date else fsn_date, fsn_date=fsn_date,
                action_hint=action or tail, listing_url=page_url,
                raw_snippet=f'<p><a href="{html.escape(href)}">{html.escape(title)}</a> {html.escape(_txt(info))}</p>'))
        return out


# --------------------------------------------------------------------------------------------- ANSM
class AnsmAdapter(Adapter):
    authority, country, jurisdiction = "ANSM", "FR", "EU"
    listing_url = "https://ansm.sante.fr/informations-de-securite/"
    origin = "https://ansm.sante.fr"
    terms = ("Réutilisation selon CRPA L. 321-1 ff./L. 322-1 : sans altération, sens non dénaturé, source et date de dernière "
             "mise à jour mentionnées ; logo ANSM exclu ; documents de tiers exclus (L. 321-2) ; pas de framing")

    def list_entries(self, client, cursor, since, today):
        r = client.get(self.listing_url)
        r.raise_for_status()
        entries, newest = [], cursor
        for e in self.parse_listing(r.text):
            if not e["published"]:
                continue
            if (cursor and e["published"].isoformat() < cursor) or (not cursor and e["published"] < since):
                continue
            entries.append(e)
            newest = max(newest or "", e["published"].isoformat())
        return entries, newest

    def parse_listing(self, page: str) -> list[dict]:
        out = []
        for art in re.findall(r'<article class="article-item article-security"[^>]*>(.*?)</article>', page, re.S):
            href = re.search(r'<a href="([^"]+)"', art)
            product = _txt(_span(art, "article-health-product"))
            if not href or not product.lower().startswith("dispositifs médicaux"):
                continue  # medicines etc.
            title = _txt(_span(art, "article-title h5"))
            sep = " – " if " – " in title else (" - " if " - " in title else None)
            device, _, manufacturer = title.rpartition(sep) if sep else (title, "", "")
            content = _txt(_span(art, "article-content"))
            ref = re.search(r"\b([RM]\d{6,})\b", content)
            slug = href.group(1).rstrip("/").rsplit("/", 1)[-1]
            out.append(self.base(
                authority_ref=ref.group(1) if ref else slug[:120], title=title, device_name=device.strip(),
                manufacturer=manufacturer.strip() or None, url=urljoin(self.origin, href.group(1)),
                published=parse_date(_txt(_span(art, "article-date"))), category=_txt(_span(art, "article-category")),
                device_type=product, summary=content, action_hint=_txt(_span(art, "article-category"))))
        return out

    def enrich(self, client, entry):
        r = client.get(entry["url"])
        if r.status_code != 200:
            return entry
        page = r.text
        headline = _txt(re.search(r'<div class="article-card-headline[^"]*">(.*?)</div>', page, re.S).group(1)) \
            if re.search(r'<div class="article-card-headline', page) else ""
        ref = re.search(r"\b([RM]\d{6,})\b", headline)
        body = re.search(r'<div class="wysiwyg-content[^"]*">(.*?)</div>', page, re.S)
        pdf = re.search(r'<a href="([^"]+\.pdf)"[^>]*class="btn-media', page)
        snippet = (f"<h1>{html.escape(entry['title'])}</h1><p>{html.escape(headline)}</p>" + (body.group(0) if body else "")
                   + f"<p>Source : ANSM, {entry['url']} ({entry['published']})</p>")
        return {**entry, "authority_ref": ref.group(1) if ref else entry["authority_ref"],
                "summary": " ".join(x for x in (headline, clean_html(body.group(1)) if body else "") if x) or entry.get("summary"),
                "document_url": urljoin(self.origin, pdf.group(1)) if pdf else None, "raw_snippet": snippet}


def _span(fragment: str, cls: str) -> str:
    m = re.search(rf'<span class="{re.escape(cls)}">(.*?)</span>', fragment, re.S)
    return m.group(1) if m else ""


ADAPTERS: dict[str, type[Adapter]] = {"MHRA": MhraAdapter, "BFARM": BfarmAdapter, "HPRA": HpraAdapter, "ANSM": AnsmAdapter}
AUTHORITY_INFO = {k: {"authority": k, "country": v.country, "jurisdiction": v.jurisdiction, "listing_url": v.listing_url,
                      "terms": v.terms} for k, v in ADAPTERS.items()}
__all__ = ["ADAPTERS", "AUTHORITY_INFO", "MONTHS"]
