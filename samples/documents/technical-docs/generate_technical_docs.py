"""Generate FICTIONAL technical documentation (MDR Annex II/III style) for the Cohors seed products.

Per product (samples/documents/technical-docs/<product>/):
  TD-<P>-01 Technische Spezifikation, TD-<P>-02 Design-Verifizierungsbericht, TD-<P>-03 Risikomanagement-Auszug (ISO 14971),
  TD-<P>-04 PMS-/PMCF-Plan-Auszug, TD-<P>-05 IFU-Auszug, TD-<P>-06 Konstruktion/Stückliste (Zeichnung, BOM, Fügefolge,
  Schnittstellen, Komponente-Gefährdung-Prüfung), plus LR-<lot>_Chargenfreigabe.pdf for every seed lot.
Additionally writes technical-docs.jsonl (product-knowledge index schema) which samples/knowledge/build_knowledge.py merges,
and backend/app/seed_data/technical_data.json (seed for the product database tables, backend/app/technical/).

Identifiers come from backend/app/seed_data; dates are fixed so the output is deterministic.

    python samples/documents/technical-docs/generate_technical_docs.py
"""
from __future__ import annotations

import hashlib
import json
import sys
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import re  # noqa: E402

from pdfkit_min import Doc, clean  # noqa: E402
from product_construction import CONSTRUCTION  # noqa: E402
from product_data import BIOCOMP_COMMON, PRODUCTS  # noqa: E402

ROOT = HERE.parents[2]
SEED = ROOT / "backend" / "app" / "seed_data"
MANUFACTURER = "Example Cardio-Ortho Ltd (SRN IE-MF-000012345, fiktiv)"
BANNER = "FIKTIV – NUR FÜR DEMO/TEST. Keine realen Hersteller-, Produkt- oder Patientendaten."
FOOTER = "FIKTIV – NUR FÜR DEMO/TEST | Example Cardio-Ortho Ltd (fiktiv) | Vertraulich (Demo)"
MARKETS = ["EU", "IE", "GB", "NI"]
DOC_DATES = {"01": ("2025-01-20", "C"), "02": ("2024-11-15", "B"), "03": ("2025-10-30", "F"), "04": ("2025-09-01", "D"),
             "05": ("2025-02-01", "E"), "06": ("2025-01-20", "C")}
DOC_KINDS = {"01": ("Technische_Spezifikation", "Technische Spezifikation / Produktdatenblatt", "TECH_SPEC"),
             "02": ("Design-Verifizierungsbericht", "Design-Verifizierungsbericht (Testreihendokumentation)", "DESIGN_VERIFICATION"),
             "03": ("Risikomanagement-Auszug", "Auszug Risikomanagementakte (ISO 14971:2019)", "RMF"),
             "04": ("PMS-PMCF-Plan-Auszug", "Auszug PMS-Plan und PMCF-Plan (MDR Anhang III, Anhang XIV Teil B)", "PMS_PLAN"),
             "05": ("IFU-Auszug", "Auszug Gebrauchsanweisung (IFU)", "IFU"),
             "06": ("Konstruktion-Stueckliste", "Konstruktions- und Aufbaubeschreibung (Stückliste, Zeichnung, Fügefolge, Schnittstellen)",
                    "DESIGN_DESCRIPTION")}
REF_RX = re.compile(r"\b(?:CAPA-\d{4}-\d+|NCR-[A-Z0-9-]+\d|CR-[A-Z]+-\d{4}-\d+|CN-[A-Z]+-\d{4}-\d+)\b")
COMP_LOT_RX = re.compile(r"\b[A-Z]{2,4}\d?-\d{2,4}-\d{2,3}\b|\b[A-Z]{2}-\d{4}\b")
# structured export (seed for the product database tables, see backend/app/technical)
structured: dict[str, dict] = {}
ROLES = "Erstellt: R&D Engineering | Geprüft: Regulatory Affairs | Freigegeben: Head of Quality (alle Rollen fiktiv)"

devices = json.loads((SEED / "devices.json").read_text(encoding="utf-8"))
certs = {c["certificate_number"]: c for c in json.loads((SEED / "certificates.json").read_text(encoding="utf-8"))}
indicators = json.loads((SEED / "pms_plan_indicators.json").read_text(encoding="utf-8"))
by_model = {d["model"]: d for d in devices}
knowledge: list[dict] = []
manifest: list[tuple[str, str, str, str, str, str]] = []


def de(x: float, dec: int) -> str:
    return f"{x:,.{dec}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def jitter(lot: str, key: str, amp: float) -> float:
    h = int(hashlib.sha256(f"{lot}/{key}".encode()).hexdigest()[:8], 16) / 0xFFFFFFFF
    return (h * 2 - 1) * amp


def spec_txt(lo, hi, unit, dec) -> str:
    if lo is not None and hi is not None:
        return f"{de(lo, dec)} – {de(hi, dec)} {unit}"
    return f">= {de(lo, dec)} {unit}" if lo is not None else f"<= {de(hi, dec)} {unit}"


def status(v, lo, hi, nominal) -> str:
    if (lo is not None and v < lo) or (hi is not None and v > hi):
        return "n.i.O."
    if lo is not None and hi is not None:
        near = min(v - lo, hi - v) < 0.12 * (hi - lo)
    else:
        lim = lo if lo is not None else hi
        near = abs(v - lim) < 0.25 * abs(nominal - lim)
    return "i.O. (grenzwertnah)" if near else "i.O."


_NUM = r"-?\d{1,3}(?:\.\d{3})+(?:,\d+)?|-?\d+(?:,\d+)?"


def num(s: str) -> float:
    return float(s.replace(".", "").replace(",", "."))


def dv_stats(test_id: str, feature: str, measured: str) -> dict:
    """min/mean/max/SD from the measured text ("1,862 ± 0,014 Ah (min. 1,824)"); missing extremes are derived
    deterministically from mean ± ~2 SD (fictional data). Non-numeric results (e.g. "keiner") return {}."""
    m = re.search(rf"({_NUM})\s*±\s*({_NUM})", measured)
    nums = [num(x) for x in re.findall(_NUM, measured)]
    if not nums or "^" in measured or not re.match(r"\s*-?\d", measured) or ("/" in measured.split("(")[0] and not m):
        return {}
    mn = re.search(rf"min\.?\s*({_NUM})", measured)
    mx = re.search(rf"max\.?\s*({_NUM})", measured)
    dec = max(len(x.split(",")[1]) if "," in x else 0 for x in re.findall(_NUM, measured))
    if not m and re.search(r"\((min|max)\.\)", measured):
        return {("min" if "(min.)" in measured else "max"): nums[0], "decimals": dec}
    if m:
        mean, sd = num(m.group(1)), num(m.group(2))
    elif len(nums) == 1 and not (mn or mx):
        return {"mean": nums[0], "decimals": dec}
    else:
        mean, sd = nums[0], None
    out = {"mean": mean}
    if sd is not None:
        out["sd"] = sd
        out["min"] = num(mn.group(1)) if mn else round(mean - (2.0 + abs(jitter(test_id, feature + "lo", 0.4))) * sd, dec)
        if mean >= 0 and out["min"] < 0:
            out["min"] = 0.0
        out["max"] = num(mx.group(1)) if mx else round(mean + (2.0 + abs(jitter(test_id, feature + "hi", 0.4))) * sd, dec)
    else:
        if mn:
            out["min"] = num(mn.group(1))
        if mx:
            out["max"] = num(mx.group(1))
    out["decimals"] = dec
    return out


def comp_lots(p: dict, info: dict) -> list[dict]:
    """Resolve the supplier/component lots of a production lot to BOM items (lot_key prefix match)."""
    rows = []
    for s in info["comp"]:
        item = next((b for b in CONSTRUCTION[p["code"]]["bom"] if b["lot_key"] and s.startswith(b["lot_key"])), None)
        lot = COMP_LOT_RX.findall(s)
        rows.append({"entry": s, "component_lot": lot[-1] if lot else s.split()[-1], "item": item["item"] if item else None,
                     "component": item["name"] if item else None, "supplier": item["supplier"] if item else None})
    return rows


def header_block(doc: Doc, docno: str, rev: str, dt: str, dev: dict, extra: list[tuple[str, str]] | None = None) -> None:
    cert = certs.get(dev["certificate"], {})
    doc.banner(BANNER)
    doc.kv([("Dokument-Nr. / Revision", f"{docno} / Rev. {rev}"), ("Status / Datum", f"Freigegeben / {dt}"),
            ("Hersteller", MANUFACTURER), ("Produkt / Modell", f"{dev['trade_name']} / {dev['model']}"),
            ("Basic UDI-DI / UDI-DI", f"{dev['basic_udi_di']} / {dev['udi_di']}"),
            ("EMDN / Produktfamilie", f"{dev['emdn_code']} / {dev['device_family']}"),
            ("Zertifikat (Benannte Stelle 9901, fiktiv)", f"{dev['certificate']} – {cert.get('certificate_type', '')} – Status {cert.get('status', '?')}"),
            *(extra or []), ("Freigabe", ROLES)])


def save(doc: Doc, folder: str, fname: str, docno: str, title: str, dtype: str, dev: dict, dt: str, lot: str = "") -> None:
    path = HERE / folder / fname
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(doc.render())
    rel = path.relative_to(ROOT).as_posix()
    manifest.append((rel, dev["trade_name"], lot, dtype, docno, title))
    text, chunks, cur = doc.text(), [], ""
    for line in text.split("\n"):
        if cur and len(cur) + len(line) > 4000:
            chunks.append(cur)
            cur = ""
        cur += line + "\n"
    chunks.append(cur)
    for i, c in enumerate(chunks):
        knowledge.append({
            "id": f"td-{docno.lower()}" + (f"-p{i + 1}" if len(chunks) > 1 else ""),
            "title": f"{title} – {dev['trade_name']} ({docno})" + (f" Teil {i + 1}/{len(chunks)}" if len(chunks) > 1 else ""),
            "content": c.strip(), "source": "Technische Dokumentation (fiktiv)", "url": rel, "language": "de", "markets": MARKETS,
            "lastUpdated": f"{dt}T00:00:00Z", "deviceFamily": dev["device_family"], "basicUdiDi": dev["basic_udi_di"],
            "documentType": dtype})


def new_doc(docno: str, rev: str, title: str) -> Doc:
    return Doc(f"{docno} {title}", "Example Cardio-Ortho Ltd – Technische Dokumentation (fiktiv)", f"{docno} Rev. {rev}", FOOTER)


# ====================================================================================================== documents
def tech_spec(p: dict, dev: dict) -> None:
    docno, (dt, rev) = f"TD-{p['code']}-01", DOC_DATES["01"]
    s = p["spec"]
    d = new_doc(docno, rev, "Technische Spezifikation")
    d.title_block(f"Technische Spezifikation / Produktdatenblatt – {dev['trade_name']} ({dev['model']})",
                  "Teil der Technischen Dokumentation nach MDR (EU) 2017/745 Anhang II Abschn. 1 und 3")
    header_block(d, docno, rev, dt, dev, [("Haltbarkeit (Shelf Life)", s["shelf"]), ("Risikoklasse", "III (MDR Anhang VIII)")])
    d.h("1 Produktbeschreibung")
    d.p(s["summary"])
    d.h("2 Werkstoffe und Komponenten")
    d.table(["Komponente", "Werkstoff / Ausführung", "Norm / Spezifikation"], s["components"], [0.25, 0.42, 0.33])
    c = CONSTRUCTION[p["code"]]
    d.p(f"Aufbau-Übersicht (vollständige Stückliste, Fügefolge und Schnittstellen siehe TD-{p['code']}-06):", 9)
    d.table(["Pos.", "Komponente", "Werkstoff", "Lieferant (fiktiv)"],
            [[b["item"], b["name"], b["material"], b["supplier"]] for b in c["bom"]], [0.08, 0.3, 0.37, 0.25], size=7.6)
    dr = c["drawing"]
    d.drawing(dr["shapes"], dr["height"], dr["caption"], dr.get("scale", 1.0))
    d.h("3 Abmessungen und Leistungsmerkmale (Modell " + dev["model"] + ")")
    d.table(["Merkmal", "Nennwert", "Toleranz / Akzeptanz"], s["dims"], [0.45, 0.3, 0.25])
    d.h("4 Varianten / Bestellnummern (REF)")
    d.table(["REF", "Beschreibung"], s["variants"], [0.4, 0.6])
    d.p(f"Hinweis: Im Pilot-Stammdatensatz ist nur {dev['model']} mit UDI-DI {dev['udi_di']} angelegt.", 8.5)
    d.h("5 Zweckbestimmung")
    d.p(s["purpose"])
    d.h("6 Kontraindikationen")
    d.bullets(s["contra"])
    d.h("7 Sterilisation, Lagerung, Haltbarkeit, Lebensdauer")
    d.kv([("Sterilisation", s["sterile"]), ("Lagerung", s["storage"]), ("Haltbarkeit", s["shelf"]),
          ("Lebensdauer / Auslegung", s["lifetime"]), ("MRT-Sicherheit", s["mr"])])
    d.h("8 Angewandte Normen und Leitfäden")
    d.bullets(s["standards"])
    d.h("9 Chargen im Pilot-Datensatz")
    lots = [[l["lot_number"], l["manufacturing_date"], f"LR-{l['lot_number']}"] for l in dev["lots"]]
    if p.get("legacy_model"):
        ld = by_model[p["legacy_model"]]
        lots += [[l["lot_number"], l["manufacturing_date"], f"LR-{l['lot_number']} (Legacy, {ld['model']})"] for l in ld["lots"]]
    d.table(["Los", "Herstelldatum", "Chargenfreigabe"], lots, [0.3, 0.3, 0.4])
    if s.get("cert_note"):
        d.p(s["cert_note"].format(cert=dev["certificate"]))
    if s.get("legacy_note"):
        ld = by_model[p["legacy_model"]]
        lc = certs.get(ld["certificate"], {})
        d.h("10 Legacy-Variante (MDD)")
        d.p(s["legacy_note"].format(legacy_udi=ld["udi_di"], legacy_budi=ld["basic_udi_di"], legacy_cert=ld["certificate"],
                                    legacy_status=lc.get("status", "?"), legacy_valid=lc.get("valid_until", "?")))
    d.h("11 Zusammenfassung klinischer Daten (fiktiv, SSED/SSCP-Struktur)")
    d.table(["Studie / Quelle", "Design", "n", "Nachbeobachtung", "Endpunkt", "Ergebnis"], [list(r) for r in c["clinical"]],
            [0.2, 0.2, 0.08, 0.12, 0.2, 0.2], size=7.6)
    d.p("Die klinischen Daten sind frei erfunden und dienen ausschließlich dem Test der Signal- und Korrelationsagenten. "
        "Struktur angelehnt an FDA SSED (Abschnitt X Summary of Clinical Studies) und MDCG 2019-9 (SSCP Abschnitt 5).", 8)
    structured.setdefault(p["code"], {})["spec"] = [
        {"attribute": r[0], "value": r[1], "tolerance": r[2], "source": docno} for r in s["dims"]] + [
        {"attribute": k, "value": s[v], "tolerance": None, "source": docno} for k, v in
        (("Sterilisation", "sterile"), ("Haltbarkeit", "shelf"), ("Lagerung", "storage"), ("Lebensdauer", "lifetime"), ("MRT", "mr"))]
    structured[p["code"]]["clinical"] = [dict(zip(("study", "design", "n", "follow_up", "endpoint", "result"), r)) for r in c["clinical"]]
    structured[p["code"]]["summary"] = s["summary"]
    save(d, p["slug"], f"{docno}_{DOC_KINDS['01'][0]}.pdf", docno, DOC_KINDS["01"][1], "TECH_SPEC", dev, dt)


def dvr(p: dict, dev: dict) -> None:
    docno, (dt, rev) = f"TD-{p['code']}-02", DOC_DATES["02"]
    d = new_doc(docno, rev, "Design-Verifizierungsbericht")
    d.title_block(f"Design-Verifizierungsbericht – {dev['trade_name']} ({dev['model']})",
                  "Zusammenfassung der Verifizierungstests (MDR Anhang II Abschn. 6.1 b, GSPR Anhang I)")
    header_block(d, docno, rev, dt, dev)
    d.h("1 Zweck und Umfang")
    d.p("Dieser Bericht fasst die Design-Verifizierung der Serienkonfiguration zusammen. Prüfmuster stammen aus Validierungslosen, die nach "
        "dem freigegebenen Serienprozess gefertigt wurden. Alle Prüfungen erfolgten in einem nach ISO/IEC 17025 akkreditierten Labor (fiktiv). "
        "Akzeptanzkriterien sind aus der zitierten Norm bzw. aus den Design-Inputs abgeleitet.")
    d.h("2 Übersicht")
    d.table(["Prüfung", "Titel", "Norm / Methode", "Ergebnis"],
            [[t["id"], t["title"], t["std"], "bestanden"] for t in p["dv"]] + [[f"DV-{p['code']}-BIO", "Biologische Beurteilung", "ISO 10993-1:2018", "bestanden"]],
            [0.16, 0.36, 0.34, 0.14])
    for i, t in enumerate(p["dv"], 3):
        d.h(f"{i} {t['id']}: {t['title']}")
        d.kv([("Norm / Methode", t["std"]), ("Stichprobe (n)", t["n"]), ("Prüfaufbau", t["setup"])])
        rows = []
        for feat, crit, meas, res in t["rows"]:
            st = dv_stats(t["id"], feat, meas)
            f = (lambda k: de(st[k], st.get("decimals", 2)) if k in st else "-")
            rows.append([feat, crit, meas, f("min"), f("mean"), f("max"), f("sd"), res])
            n_m = re.search(r"\d+", str(t["n"]))
            structured.setdefault(p["code"], {}).setdefault("tests", []).append({
                "test_id": t["id"], "title": t["title"], "standard": t["std"], "n": int(n_m.group()) if n_m else None,
                "n_text": t["n"], "feature": feat, "criterion": crit, "measured": meas, "min": st.get("min"), "mean": st.get("mean"),
                "max": st.get("max"), "sd": st.get("sd"), "result": res, "report_ref": docno, "conclusion": t["concl"]})
        d.table(["Merkmal", "Akzeptanzkriterium", "Messergebnis", "Min", "Mittel", "Max", "SD", "Bewertung"], rows,
                [0.2, 0.16, 0.2, 0.08, 0.08, 0.08, 0.07, 0.13], size=7.2)
        d.p("Schlussfolgerung: " + t["concl"])
    n = len(p["dv"]) + 3
    d.h(f"{n} Biologische Beurteilung (ISO 10993-1:2018)")
    d.p(f"Kategorisierung: {p['bio_cat']}. Prüfungen am sterilen Endprodukt bzw. an repräsentativen Extrakten.")
    d.table(["Endpunkt", "Norm", "Methode", "Akzeptanz", "Ergebnis", "Bewertung"],
            [list(r) for r in BIOCOMP_COMMON + p["bio_extra"]], [0.2, 0.14, 0.22, 0.18, 0.13, 0.13], size=7.6)
    for r in BIOCOMP_COMMON + p["bio_extra"]:
        structured.setdefault(p["code"], {}).setdefault("tests", []).append({
            "test_id": f"DV-{p['code']}-BIO", "title": "Biologische Beurteilung", "standard": r[1], "n": None, "n_text": r[2],
            "feature": r[0], "criterion": r[3], "measured": r[4], "min": None, "mean": None, "max": None, "sd": None,
            "result": r[5], "report_ref": docno, "conclusion": None})
    d.h(f"{n + 1} Gesamtbewertung")
    d.p("Alle Verifizierungsprüfungen haben die Akzeptanzkriterien erfüllt. Die in den Schlussfolgerungen genannten kritischen Parameter sind als "
        "Prüfmerkmale in die Chargenfreigabe (LR-Dokumente) übernommen und im Risikomanagement (TD-" + p["code"] + "-03) verknüpft.")
    save(d, p["slug"], f"{docno}_{DOC_KINDS['02'][0]}.pdf", docno, DOC_KINDS["02"][1], "DESIGN_VERIFICATION", dev, dt)


def lot_record(p: dict, dev: dict, lot: dict, info: dict, legacy: bool = False) -> None:
    ln = lot["lot_number"]
    mfg = date.fromisoformat(lot["manufacturing_date"])
    rel = (mfg + timedelta(days=12)).isoformat()
    docno = f"LR-{ln}"
    d = new_doc(docno, "A", "Chargenfreigabe")
    d.title_block(f"Chargenprotokoll und Freigabezertifikat – Los {ln}",
                  f"{dev['trade_name']} ({dev['model']}) – Device History Record, Auszug Prüfergebnisse"
                  + (" – Legacy-Produkt (MDD)" if legacy else ""))
    header_block(d, docno, "A", rel, dev, [("Los / Menge", f"{ln} / {info['qty']} Stück"),
                                           ("Herstelldatum / Freigabedatum", f"{lot['manufacturing_date']} / {rel}"),
                                           ("Verfallsdatum", (mfg + timedelta(days=_shelf_days(p))).isoformat())])
    d.h("1 Eingesetzte Material- und Komponentenchargen")
    cl = comp_lots(p, info)
    d.table(["Eintrag DHR", "Komponentenlos", "BOM-Pos.", "Komponente", "Lieferant (fiktiv)"],
            [[r["entry"], r["component_lot"], r["item"] or "-", r["component"] or "-", r["supplier"] or "-"] for r in cl],
            [0.27, 0.14, 0.08, 0.26, 0.25], size=7.6)
    d.h("2 Prüfergebnisse (Freigabeprüfung)")
    rows = []
    qa = []
    over = info.get("over", {})
    for key, test, method, lo, hi, unit, n, nominal, amp, dec in p["lot_params"]:
        if legacy and key == "iso":
            lo, nominal = info.get("iso_lo", lo), info.get("iso_lo", lo) * 1.5
        v = over.get(key, round(nominal + jitter(ln, key, amp), dec))
        st = status(v, lo, hi, nominal)
        rows.append([test, method, n, spec_txt(lo, hi, unit, dec), f"{de(v, dec)} {unit}", st])
        qa.append({"key": key, "test": test, "method": method, "n": str(n), "value": v, "lower": lo, "upper": hi, "unit": unit,
                   "nominal": nominal, "status": "NEAR_LIMIT" if "grenzwertnah" in st else "OOS" if st == "n.i.O." else "PASS"})
    for t, m, r, s in p["lot_text"]:
        rows.append([t, m, "-", "-", r.format(udi=dev["udi_di"]), s])
        qa.append({"key": None, "test": t, "method": m, "n": "-", "value": None, "lower": None, "upper": None, "unit": None,
                   "nominal": None, "status": "PASS" if s.startswith("i.O") else "INFO", "text": r.format(udi=dev["udi_di"])})
    d.table(["Prüfmerkmal", "Methode / Umfang", "n", "Spezifikation", "Ergebnis", "Bewertung"], rows, [0.27, 0.22, 0.07, 0.17, 0.14, 0.13], size=7.6)
    near = [r[0] for r in rows if "grenzwertnah" in r[5]]
    d.p("Legende: i.O. = in Ordnung; i.O. (grenzwertnah) = innerhalb der Spezifikation, Abstand zur Grenze < 12 % der Toleranzbreite bzw. "
        "< 25 % des Abstands Nennwert-Grenzwert (Trendmerkmal); n.i.O. = nicht in Ordnung.", 8)
    d.h("3 Bemerkungen / Abweichungen")
    if near:
        d.p("Grenzwertnahe Merkmale: " + "; ".join(near) + ".")
    d.bullets(info["remarks"])
    d.h("4 Freigabeentscheidung")
    d.kv([("Entscheidung", "FREIGEGEBEN"), ("Freigabe durch", "Qualified Person / Head of Quality (fiktiv)"), ("Datum", rel),
          ("Regulatorischer Rahmen", "MDD 93/42/EWG bzw. 90/385/EWG (Legacy, Art. 120 MDR)" if legacy else "MDR (EU) 2017/745, ISO 13485:2016")])
    refs = sorted(set(REF_RX.findall(" ".join(info["remarks"]))))
    structured.setdefault(p["code"], {}).setdefault("lots", {})[ln] = {
        "model": dev["model"], "legacy": legacy, "qty": info["qty"], "manufacturing_date": lot["manufacturing_date"], "release_date": rel,
        "record_ref": docno, "components": cl, "results": qa, "remarks": info["remarks"], "refs": refs}
    save(d, p["slug"], f"{docno}_Chargenfreigabe.pdf", docno, "Chargenprotokoll / Freigabezertifikat Los " + ln, "BATCH_RECORD", dev, rel, ln)


def _shelf_days(p: dict) -> int:
    s = p["spec"]["shelf"]
    n = int(s.split()[0])
    return n * 365 if "Jahr" in s else n * 30


def rmf(p: dict, dev: dict) -> None:
    docno, (dt, rev) = f"TD-{p['code']}-03", DOC_DATES["03"]
    d = new_doc(docno, rev, "Risikomanagement-Auszug")
    d.title_block(f"Auszug Risikomanagementakte (ISO 14971:2019) – {dev['trade_name']}",
                  "Gefährdungsanalyse, Risikobewertung, Risikobeherrschung, Restrisiko (MDR Anhang I Abschn. 3, Anhang II Abschn. 5)")
    header_block(d, docno, rev, dt, dev)
    d.h("A Geltungsbereich und Bewertungsschema")
    d.p("Schweregrad S: 1 vernachlässigbar, 2 gering, 3 ernst, 4 kritisch, 5 katastrophal. Wahrscheinlichkeit P: 1 unwahrscheinlich (< 10^-6) "
        "bis 5 häufig (> 10^-2) je Implantat und Jahr. Risikoindex R = S x P; R <= 4 akzeptabel, 5-12 ALARP (Nutzen-Risiko-Bewertung "
        "erforderlich), >= 15 nicht akzeptabel. Die dokumentierte Rate je 1000 Implantate und Quartal ist die Referenz für die "
        "Trendbewertung im PMS (Art. 88 MDR) und für die Bewertung neuer Vigilanzfälle.")
    d.h("B Gefährdungsübersicht")
    d.table(["ID", "Gefährdung", "IMDRF", "S", "P vor", "P nach", "R nach", "Erwartete NW (IFU)", "Rate /1000 /Quartal", "Abschn."],
            [[h["id"], h["hazard"], h["imdrf"], h["S"], h["P0"], h["P1"], h["S"] * h["P1"], "ja" if h["expected"] else "nein",
              de(h["rate"], 2), h["sec"]] for h in p["hazards"]],
            [0.12, 0.25, 0.09, 0.04, 0.05, 0.06, 0.06, 0.1, 0.12, 0.07], size=7.4)
    bom = CONSTRUCTION[p["code"]]["bom"]
    for h in p["hazards"]:
        comps = [b for b in bom if h["id"] in b["hazards"]]
        structured.setdefault(p["code"], {}).setdefault("hazards", []).append({
            **{k: h[k] for k in ("id", "hazard", "imdrf", "S", "P0", "P1", "expected", "rate", "seq", "harm", "controls", "verif", "residual")},
            "components": [b["item"] for b in comps], "report_ref": docno})
        d.h(f"{h['sec']} {h['id']} – {h['hazard']}", 2)
        d.kv([("Abfolge von Ereignissen", h["seq"]), ("Schaden", h["harm"]), ("IMDRF-Code (Anhang A/E)", h["imdrf"]),
              ("Betroffene Komponenten (TD-06)", "; ".join(f"{b['item']} {b['name']}" for b in comps) or "-"),
              ("Risikobeherrschung", h["controls"]), ("Verifizierung der Wirksamkeit", h["verif"]),
              ("Erwartete Nebenwirkung laut IFU", "ja" if h["expected"] else "nein – Häufung ist als Signal zu bewerten"),
              ("Dokumentierte Rate", f"{de(h['rate'], 2)} je 1000 Implantate und Quartal"), ("Restrisiko", h["residual"])])
    d.h("C Gesamtrestrisiko")
    d.p("Das Gesamtrestrisiko ist unter Berücksichtigung des klinischen Nutzens akzeptabel. Die Risikomanagementakte wird bei neuen PMS-Daten, "
        "Vigilanzfällen, Trendmeldungen und relevanten Änderungen von Lieferanten/Prozessen (siehe Chargenfreigaben) aktualisiert.")
    save(d, p["slug"], f"{docno}_{DOC_KINDS['03'][0]}.pdf", docno, DOC_KINDS["03"][1], "RMF", dev, dt)


def construction(p: dict, dev: dict) -> None:
    docno, (dt, rev) = f"TD-{p['code']}-06", DOC_DATES["06"]
    c = CONSTRUCTION[p["code"]]
    d = new_doc(docno, rev, "Konstruktionsbeschreibung / Stückliste")
    d.title_block(f"Konstruktions- und Aufbaubeschreibung – {dev['trade_name']} ({dev['model']})",
                  "MDR Anhang II Abschn. 1.1 (Produktbeschreibung) und 3 (Auslegung und Herstellung); Struktur angelehnt an FDA SSED Abschn. IV")
    header_block(d, docno, rev, dt, dev)
    d.h("1 Schematische Zeichnung (nicht maßstäblich)")
    dr = c["drawing"]
    d.drawing(dr["shapes"], dr["height"], dr["caption"], dr.get("scale", 1.0))
    d.p("Maße in mm, sofern nicht anders angegeben. Positionsnummern entsprechen der Stückliste (Abschnitt 2).", 8)
    d.h("2 Stückliste / Komponentenbaum")
    d.table(["Pos.", "Über-Pos.", "Komponente", "Werkstoff", "Norm", "Abmessungen / Toleranzen"],
            [[b["item"], b["parent"] or "-", b["name"], b["material"], b["standard"], b["dims"]] for b in c["bom"]],
            [0.06, 0.07, 0.2, 0.25, 0.17, 0.25], size=7.2)
    d.h("3 Lieferanten und Herstellprozesse")
    d.table(["Pos.", "Komponente", "Lieferant (fiktiv)", "Herstellprozess", "Losbezug im DHR"],
            [[b["item"], b["name"], b["supplier"], b["process"], b["lot_key"] or "-"] for b in c["bom"]],
            [0.06, 0.2, 0.2, 0.39, 0.15], size=7.2)
    d.h("4 Montage- und Fügefolge")
    d.table(["Schritt", "Arbeitsgang", "Parameter", "Prüfung / Inspektion"], [list(a) for a in c["assembly"]],
            [0.08, 0.26, 0.36, 0.3], size=7.4)
    d.h("5 Schnittstellen")
    d.table(["Schnittstelle", "Beteiligte Teile", "Spezifikation", "Zugehörige Gefährdung"], [list(i) for i in c["interfaces"]],
            [0.2, 0.25, 0.3, 0.25], size=7.4)
    d.h("6 Rückverfolgbarkeit Komponente – Gefährdung – Prüfung")
    hz = {h["id"]: h["hazard"] for h in p["hazards"]}
    d.table(["Pos.", "Komponente", "Gefährdungen (TD-03)", "Verifizierung (TD-02) / Losprüfung (LR)"],
            [[b["item"], b["name"], "; ".join(f"{h} {hz.get(h, '')}" for h in b["hazards"]) or "-", ", ".join(b["tests"]) or "-"]
             for b in c["bom"]], [0.06, 0.24, 0.4, 0.3], size=7.2)
    d.p("Diese Matrix ist die Grundlage für die technische Korrelation eingehender Signale: Ein Vorkommnis wird über den IMDRF-Code der "
        "Gefährdung zugeordnet, von dort auf die beteiligten Komponenten und deren Prüfungen sowie – über das Chargenprotokoll – auf die "
        "eingesetzten Komponentenlose und Lieferanten.", 8)
    s = structured.setdefault(p["code"], {})
    s["components"] = c["bom"]
    s["assembly"] = [dict(zip(("step", "operation", "parameters", "inspection"), a)) for a in c["assembly"]]
    s["interfaces"] = [dict(zip(("name", "parts", "spec", "hazard"), i)) for i in c["interfaces"]]
    s["construction_ref"] = docno
    save(d, p["slug"], f"{docno}_{DOC_KINDS['06'][0]}.pdf", docno, DOC_KINDS["06"][1], "DESIGN_DESCRIPTION", dev, dt)


def pms(p: dict, dev: dict) -> None:
    docno, (dt, rev) = f"TD-{p['code']}-04", DOC_DATES["04"]
    d = new_doc(docno, rev, "PMS-/PMCF-Plan-Auszug")
    d.title_block(f"Auszug PMS-Plan und PMCF-Plan – {dev['trade_name']}", "MDR Art. 84, Anhang III Abschn. 1.1; Anhang XIV Teil B")
    header_block(d, docno, rev, dt, dev)
    d.h("1 Datenquellen")
    d.bullets(["Reklamationen und Vigilanzmeldungen (MIR) inkl. Rückmeldungen von Behörden (HPRA, MHRA, BfArM u. a.)",
               "Literatur, Register: " + p["registries"], "Rückläufer-/Explantatanalysen, Servicedaten",
               "Wettbewerber-FSN/FSCA und Behördenveröffentlichungen ähnlicher Produkte", "Chargenfreigabedaten (grenzwertnahe Merkmale, Trendvermerke)"])
    d.h("2 Indikatoren und Schwellen (Trendmeldung Art. 88)")
    inds = [i for i in indicators if i.get("device_family") == dev["device_family"]]
    d.table(["Code", "Indikator", "Methode", "Schwelle", "alpha", "IMDRF", "nur schwerw."],
            [[i["code"], i["name"], i["method"], i["threshold"], i.get("alpha"), i.get("imdrf_code") or "-", "ja" if i.get("serious_only") else "nein"]
             for i in inds] or [["-", "kein Indikator im Pilot-Datensatz", "-", "-", "-", "-", "-"]],
            [0.17, 0.35, 0.11, 0.09, 0.07, 0.1, 0.11], size=7.6)
    d.h("3 Bewertung und Berichterstattung")
    d.bullets(["Klasse III: PSUR jährlich (Art. 86), Upload in EUDAMED zur Bewertung durch die Benannte Stelle",
               "Vigilanzfristen Art. 87: 2 Tage (schwerwiegende Gefahr für die öffentliche Gesundheit), 10 Tage (Tod/schwerwiegende Verschlechterung), 15 Tage (sonstige schwerwiegende Vorkommnisse)",
               "GB: Meldung an MHRA (MORE) nach UK MDR 2002 / PMS-Verordnung 2024; NI: EU-MDR, Meldung über EUDAMED/HPRA bzw. MHRA je nach Marktzugang",
               "Statistische Signale werden gegen die Raten der Risikomanagementakte (TD-" + p["code"] + "-03) bewertet"])
    d.h("4 PMCF-Aktivitäten")
    d.bullets(p["pmcf"])
    save(d, p["slug"], f"{docno}_{DOC_KINDS['04'][0]}.pdf", docno, DOC_KINDS["04"][1], "PMS_PLAN", dev, dt)


def ifu(p: dict, dev: dict) -> None:
    docno, (dt, rev) = f"TD-{p['code']}-05", DOC_DATES["05"]
    s = p["spec"]
    d = new_doc(docno, rev, "IFU-Auszug")
    d.title_block(f"Gebrauchsanweisung (Auszug) – {dev['trade_name']} ({dev['model']})", "MDR Anhang I Kapitel III Abschn. 23.4")
    header_block(d, docno, rev, dt, dev)
    d.h("1 Produktbeschreibung")
    d.p(s["summary"])
    d.h("2 Zweckbestimmung")
    d.p(s["purpose"])
    d.h("3 Kontraindikationen")
    d.bullets(s["contra"])
    for sec, title, txt in p["ifu"]:
        d.h(f"{sec} {title}")
        d.p(txt)
    d.p(f"Sterilisation: {s['sterile']} Haltbarkeit: {s['shelf']}. MRT: {s['mr']}. Schwerwiegende Vorkommnisse sind dem Hersteller "
        "und der zuständigen Behörde des Mitgliedstaats zu melden.", 8.5)
    save(d, p["slug"], f"{docno}_{DOC_KINDS['05'][0]}.pdf", docno, DOC_KINDS["05"][1], "IFU", dev, dt)


def main() -> None:
    for p in PRODUCTS:
        dev = by_model[p["model"]]
        seed_lots = {l["lot_number"]: l for l in dev["lots"]}
        assert set(p["lots"]) == set(seed_lots), (p["model"], set(p["lots"]) ^ set(seed_lots))
        tech_spec(p, dev)
        dvr(p, dev)
        rmf(p, dev)
        pms(p, dev)
        ifu(p, dev)
        construction(p, dev)
        for ln, info in p["lots"].items():
            lot_record(p, dev, seed_lots[ln], info)
        if p.get("legacy_model"):
            ldev = by_model[p["legacy_model"]]
            llots = {l["lot_number"]: l for l in ldev["lots"]}
            for ln, info in p.get("legacy_lots", {}).items():
                assert ln in llots, ln
                lot_record(p, ldev, llots[ln], info, legacy=True)
    out = HERE / "technical-docs.jsonl"
    out.write_text("\n".join(json.dumps(k, ensure_ascii=False) for k in knowledge) + "\n", encoding="utf-8")
    export = {"_note": "FIKTIV – nur für Demo/Test. Generiert von samples/documents/technical-docs/generate_technical_docs.py",
              "products": [], "documents": [{"path": rel, "product": prod, "lot": lot or None, "type": dtype,
                                             "docno": docno, "title": title}
                                            for rel, prod, lot, dtype, docno, title in manifest]}
    for p in PRODUCTS:
        s = structured[p["code"]]
        models = [p["model"]] + ([p["legacy_model"]] if p.get("legacy_model") else [])
        export["products"].append({"code": p["code"], "slug": p["slug"], "models": models,
                                   "udi_dis": [by_model[m]["udi_di"] for m in models], **s})
    (SEED / "technical_data.json").write_text(json.dumps(export, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{len(manifest)} PDFs, {len(knowledge)} knowledge chunks -> {out.relative_to(ROOT).as_posix()}; seed -> technical_data.json")
    for rel, prod, lot, dtype, *_ in manifest:
        print(f"  {dtype:20s} {lot:14s} {rel}")


if __name__ == "__main__":
    main()
