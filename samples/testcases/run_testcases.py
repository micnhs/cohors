#!/usr/bin/env python3
"""Run the generated test cases TC-15…TC-26 end to end against a running stack and measure actual vs. expected.

Standard library only. Fictional data. Drives the documented review/report workflow through the public API
(demo users via ``X-Demo-User``) and the EUDAMED simulator fault injection (``/sim/admin``). Writes
``results.json`` next to this script without environment identifiers (no case UUIDs, hosts or timestamps
beyond relative day offsets).

Examples::

    python samples/testcases/run_testcases.py --base-url http://localhost:8000/api --gateway http://localhost:8100
    python samples/testcases/run_testcases.py --only TC-15 TC-20
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
MED, MED2, RA, RA2, PRRC = "dr.mueller", "dr.fischer", "s.schmidt", "j.keller", "dr.weber"
# --variant gateway-fix: TC-15 submits the initial MIR before the UDI-DI is known, and gateway faults are
# resent without editing the report (needs the gateway build with incomplete-MIR pre-check and NACK retry)
VARIANT: str = "default"
SIM_ADMIN_HINT = ("simulator admin API answered 404 - start the gateway with SIM_ADMIN_ENABLED=true "
                  "(see docs/implementation/deployment-guide.md#eudamed-mailbox-page-for-demos)")


class Http:
    def __init__(self, base: str, timeout: float = 90, headers: dict[str, str] | None = None) -> None:
        self.base, self.timeout = base.rstrip("/"), timeout
        self.extra = dict(headers or {})

    def call(self, method: str, path: str, user: str | None = None, body: dict | None = None,
             raw: bytes | None = None, ctype: str | None = None) -> tuple[int, dict]:
        headers = {"Accept": "application/json", **self.extra}
        if user:
            headers["X-Demo-User"] = user
        data = raw
        if body is not None:
            data, ctype = json.dumps(body).encode(), "application/json"
        if ctype:
            headers["Content-Type"] = ctype
        req = urllib.request.Request(self.base + path, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                txt = r.read()
                return r.status, (json.loads(txt) if txt else {})
        except urllib.error.HTTPError as exc:
            txt = exc.read()
            try:
                return exc.code, json.loads(txt)
            except ValueError:
                return exc.code, {"detail": txt.decode(errors="replace")[:300]}

    def upload_doc(self, path: str, file: Path, user: str, fields: dict[str, str]) -> tuple[int, dict]:
        boundary = uuid.uuid4().hex
        parts = [f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
                 for k, v in fields.items() if v]
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{file.name}"\r\n'
                     f"Content-Type: text/plain\r\n\r\n".encode() + file.read_bytes() + b"\r\n")
        parts.append(f"--{boundary}--\r\n".encode())
        return self.call("POST", path, user, raw=b"".join(parts), ctype=f"multipart/form-data; boundary={boundary}")


def err_code(res: dict) -> str | None:
    if not isinstance(res, dict):
        return None
    d = res.get("detail")
    if isinstance(d, dict):
        return d.get("code") or d.get("message")
    code, msg = res.get("code"), res.get("detailEn") or res.get("message") or d
    return f"{code}: {str(msg)[:140]}" if code and msg else (code or (str(msg)[:160] if msg else None))


class Runner:
    def __init__(self, api: Http, gw: Http, today: date) -> None:
        self.api, self.gw, self.today = api, gw, today
        self.steps: list[dict] = []

    # ------------------------------------------------------------------ helpers
    def step(self, name: str, status: int, res: dict, ok: bool | None = None, **extra) -> dict:
        entry = {"step": name, "http": status, **({"error": err_code(res)} if status >= 400 else {}), **extra}
        if ok is not None:
            entry["ok"] = ok
        self.steps.append(entry)
        return res

    def case(self, cid: str) -> dict:
        return self.api.call("GET", f"/cases/{cid}", MED)[1]

    def due(self, c: dict, kind: str | None = None) -> str | None:
        for d in c.get("deadlines") or []:
            if d.get("type") == "VIGILANCE_REPORT" and (kind is None or d.get("deadlineType") == kind):
                return d.get("dueDate")
        return None

    def days_from_today(self, iso: str | None) -> float | None:
        if not iso:
            return None
        dt = datetime.fromisoformat(iso.replace("Z", "+00:00"))
        return round((dt.date() - self.today).days, 1)

    def inject(self, sample: dict) -> tuple[dict, dict]:
        sig = dict(sample["signal"])
        sig["awarenessDate"] = (self.today - timedelta(days=sample.get("awarenessDaysAgo") or 0)).isoformat()
        if sample.get("eventDaysAgo") is not None:
            sig["eventDate"] = (self.today - timedelta(days=sample["eventDaysAgo"])).isoformat()
        st, res = self.api.call("POST", "/signals", MED, sig)
        deadline = time.monotonic() + 180
        while res.get("status") in ("RECEIVED", "PROCESSING") and time.monotonic() < deadline:
            time.sleep(3)
            st, res = self.api.call("GET", f"/signals/{res['id']}", MED)
        self.step("inject", st, res, signalStatus=res.get("status"), duplicate=bool(res.get("duplicateOf")))
        return res, (self.case(res["caseId"]) if res.get("caseId") else {})

    def snapshot(self, c: dict) -> dict:
        prop = (c.get("reportability") or {}).get("proposal") or {}
        ma = c.get("medicalAssessment") or {}
        sims = [i for i in (c.get("correlations") or {}).get("items") or [] if i.get("kind") == "SIMILAR_CASE"]
        tech = (c.get("correlations") or {}).get("technical") or (c.get("correlations") or {}).get("technicalCorrelation")
        dl = [d for d in c.get("deadlines") or [] if d.get("type") == "VIGILANCE_REPORT"]
        return {
            "status": c.get("status"), "criticality": c.get("criticality"), "serious": c.get("serious"),
            "deadlineType": dl[0]["deadlineType"] if dl else None, "deadlineDays": dl[0]["days"] if dl else None,
            "channel": prop.get("channel"), "reportType": prop.get("reportType"),
            "udiDi": c.get("udiDi"), "lot": c.get("lot"), "device": c.get("deviceName"),
            "imdrf": sorted({x.get("code") if isinstance(x, dict) else x
                             for k in ("imdrfAnnexA", "imdrfAnnexE", "imdrfCodes", "annexA", "annexE")
                             for x in (ma.get(k) or [])} - {None}),
            "sourceReliability": (c.get("sourceAssessment") or {}).get("reliability"),
            "informationStatus": c.get("informationStatus"),
            "awarenessClarification": (c.get("awarenessClarification") or {}).get("status"),
            "similarCases": [{"title": s.get("title", "")[:80], "similarity": s.get("similarity")} for s in sims[:3]],
            "technicalCorrelation": bool(tech) or "Technical correlation" in ((c.get("correlations") or {}).get("summary") or ""),
            "spht": c.get("sphtReviewRequired"),
        }

    def reports(self, cid: str) -> list[dict]:
        st, res = self.api.call("GET", f"/cases/{cid}/reports", RA)
        return res if isinstance(res, list) else res.get("items") or res.get("reports") or []

    def medical(self, cid: str, action: str = "ACCEPT", user: str = MED, **kw) -> tuple[int, dict]:
        body = {"action": action, "justification": f"Testfall: {action} (fiktiv)", **kw}
        st, res = self.api.call("POST", f"/cases/{cid}/medical-review", user, body)
        c = self.case(cid)
        if st == 422 and action.startswith("ACCEPT"):  # verifier dissent / SPHT decision required
            extra = {}
            if (c.get("dissentResolutionPending")):
                extra["dissentResolution"] = "KEEP_PRIMARY"
            if c.get("sphtReviewRequired"):
                extra["sphtDecision"] = "CONFIRM"
            if extra:
                st, res = self.api.call("POST", f"/cases/{cid}/medical-review", user, {**body, **extra})
        self.step(f"medical:{action}", st, res)
        return st, res

    def ra(self, cid: str, decision: str = "REPORTABLE", report_type: str | None = "MIR_INITIAL",
           user: str = RA2, name: str | None = None) -> tuple[int, dict]:
        body = {"decision": decision, "justification": f"Testfall: {decision} (fiktiv)"}
        if report_type:
            body["reportType"] = report_type
        if decision == "NOT_REPORTABLE":
            body["reasonCode"] = "REPORTABILITY_WRONG"
        st, res = self.api.call("POST", f"/cases/{cid}/ra-review", user, body)
        if st == 422 and "Korrekturgrund" in json.dumps(res, ensure_ascii=False) + str(res.get("detailDe")):
            # overriding the AI proposal requires a catalogue reason (learning/catalog.py)
            body["reasonCode"] = body.get("reasonCode") or "NEW_INFORMATION"
            st, res = self.api.call("POST", f"/cases/{cid}/ra-review", user, body)
        if st == 422 and "confirm" in json.dumps(res).lower():
            st, res = self.api.call("POST", f"/cases/{cid}/ra-review", user, {**body, "confirmDeadlineChange": True})
        self.step(name or f"ra:{decision}:{report_type}", st, res)
        return st, res

    def approve(self, cid: str, rid: str) -> tuple[int, dict]:
        st, res = self.api.call("POST", f"/cases/{cid}/reports/{rid}/approve", PRRC, {"comment": "Freigabe (fiktiv)"})
        incomplete = False
        if st == 422 and "REPORT_INCOMPLETE_ACK_REQUIRED" in (err_code(res) or ""):
            incomplete = True
            det = res.get("detail") if isinstance(res.get("detail"), dict) else {}
            missing = [f.get("key") for f in (det.get("missingFields") or res.get("missingFields") or [])
                       if isinstance(f, dict)]
            st, res = self.api.call("POST", f"/cases/{cid}/reports/{rid}/approve", PRRC,
                                    {"acknowledgeIncomplete": True,
                                     "incompleteJustification": "Fristgerechte unvollständige Erstmeldung (Art. 87 MDR); "
                                                                "fehlende Angaben werden nachgereicht."})
            self.step("approve(incomplete)", st, res, missingFields=missing)
        else:
            self.step("approve", st, res)
        return st, {**res, "_incomplete": incomplete}

    def submit(self, cid: str, rid: str, name: str = "submit") -> tuple[int, dict]:
        st, res = self.api.call("POST", f"/cases/{cid}/reports/{rid}/submit", RA, None)
        rep = res if st < 400 else {}
        self.step(name, st, res, reportStatus=rep.get("status"),
                  precheck=[f"{i.get('status')}:{i.get('code') or i.get('check')}"
                            for i in ((rep.get("precheck") or {}).get("items") or []) if i.get("status") != "OK"] or None)
        return st, res

    def settle(self, cid: str, rid: str, wait: float = 60) -> dict:
        """Poll the gateway until the report leaves SUBMITTED (callback or poll fallback)."""
        end = time.monotonic() + wait
        rep: dict = {}
        while time.monotonic() < end:
            self.api.call("POST", "/integration/eudamed/poll", RA, None)
            rep = self.api.call("GET", f"/cases/{cid}/reports/{rid}", RA)[1]
            if rep.get("status") in ("ACKNOWLEDGED", "FAILED"):
                break
            time.sleep(2)
        subs = rep.get("submissions") or []
        last = max(subs, key=lambda s: s.get("submittedAt") or "") if subs else {}
        self.step("ack", 200, {}, reportStatus=rep.get("status"), ackCode=last.get("ackCode"),
                  submissionStatus=last.get("status"), caseStatus=self.case(cid).get("status"))
        return rep

    def faults(self, scenario: str | None = None, cfg: dict | None = None) -> None:
        if scenario:
            st, res = self.gw.call("POST", "/sim/admin/faults/scenario", body={"scenario": scenario})
        elif cfg:
            self.gw.call("DELETE", "/sim/admin/faults")
            st, res = self.gw.call("PUT", "/sim/admin/faults", body=cfg)
        else:
            st, res = self.gw.call("DELETE", "/sim/admin/faults")
        if st == 404:
            raise SystemExit(SIM_ADMIN_HINT)
        self.step(f"sim:faults:{scenario or ('custom' if cfg else 'clear')}", st, res,
                  active=res.get("active"), remaining=res.get("remaining"))

    def to_approved_report(self, cid: str, report_type: str = "MIR_INITIAL") -> tuple[str | None, bool]:
        self.medical(cid)
        self.ra(cid, "REPORTABLE", report_type)
        reps = [r for r in self.reports(cid) if r.get("status") == "DRAFT"]
        if not reps:
            self.step("draft-report", 404, {"detail": "no DRAFT report"})
            return None, False
        rid = reps[-1]["id"]
        st, res = self.approve(cid, rid)
        return rid, res.get("_incomplete", False)


# ---------------------------------------------------------------------- flows
def flow_submit(r: Runner, c: dict, case: dict, sample: dict) -> dict:
    cid = c["id"]
    rid, incomplete = r.to_approved_report(cid)
    out: dict = {"incompleteApproval": incomplete}
    if rid:
        st, res = r.submit(cid, rid)
        out["submitHttp"] = st
        if st < 400:
            rep = r.settle(cid, rid)
            out["reportStatus"] = rep.get("status")
            out["precheck"] = [f"{i.get('status')}: {i.get('message')}" for i in ((rep.get("precheck") or {}).get("items") or [])
                               if i.get("status") != "OK"]
        else:
            out["submitError"] = err_code(res)
    out["caseStatus"] = r.case(cid).get("status")
    return out


def flow_observe(r: Runner, c: dict, case: dict, sample: dict) -> dict:
    links = r.api.call("GET", f"/cases/{c['id']}/links", MED)[1]
    items = links if isinstance(links, list) else links.get("items") or links.get("links") or []
    return {"links": [{"type": i.get("linkType") or i.get("type"), "score": i.get("score") or i.get("similarity"),
                       "status": i.get("status")} for i in items][:5],
            "duplicate": bool(r.steps and r.steps[0].get("duplicate"))}


def flow_fsca(r: Runner, c: dict, case: dict, sample: dict) -> dict:
    cid = c["id"]
    r.medical(cid)
    st, res = r.ra(cid, "REPORTABLE", "FSCA")
    reps = r.reports(cid)
    out = {"raHttp": st, "raError": err_code(res) if st >= 400 else None,
           "reports": [{"type": x.get("type"), "status": x.get("status"), "channels": x.get("channels")} for x in reps]}
    draft = next((x for x in reps if x.get("type") == "FSCA" and x.get("status") == "DRAFT"), None)
    if draft:
        st, res = r.approve(cid, draft["id"])
        out["approveHttp"] = st
        if st < 400:
            st, res = r.submit(cid, draft["id"])
            out["submitHttp"] = st
            if st < 400:
                out["reportStatus"] = r.settle(cid, draft["id"]).get("status")
            else:
                out["submitError"] = err_code(res)
    out["caseStatus"] = r.case(cid).get("status")
    return out


def flow_vague(r: Runner, c: dict, case: dict, sample: dict) -> dict:
    cid = c["id"]
    tl: dict = {"receipt": "day 0 (injection)", "awarenessDaysAgo": sample.get("awarenessDaysAgo")}
    due0 = r.due(case)
    tl["dueInitial"] = r.days_from_today(due0)
    tl["clarificationAtReceipt"] = (case.get("awarenessClarification") or {}).get("status")
    tl["missingAtReceipt"] = [m.get("key") for m in case.get("missingInformationItems") or [] if m.get("status") != "RECEIVED"]
    st, res = r.api.call("POST", f"/cases/{cid}/awareness-clarification", RA,
                         {"outcome": "IN_DOUBT", "justification": "Hotline-Anruf ohne Produktangabe; Zweifel an der "
                                                                  "Meldepflicht bleibt – fristgerechte Erstmeldung (fiktiv)."})
    r.step("awareness-clarification:IN_DOUBT", st, res)
    tl["clarification"] = (r.case(cid).get("awarenessClarification") or {}).get("outcome")
    req_items = sample["expected"]["informationRequest"]
    r.medical(cid, "REQUEST_INFO", requestedItems=req_items, recipient="Anruferin (Rückruf vereinbart)")
    c1 = r.case(cid)
    tl["afterRequestInfo"] = {"status": c1.get("status"), "informationStatus": c1.get("informationStatus"),
                              "dueUnchanged": r.due(c1) == due0}
    docs = {Path(d["file"]).name: d for d in sample.get("_documents") or []}
    d1 = next((d for n, d in docs.items() if "followup1" in n), None)
    tl["variant"] = VARIANT
    if d1:
        st, res = r.api.upload_doc(f"/cases/{cid}/documents", ROOT / d1["file"], MED,
                                   {"justification": "Implantatausweis per Post (fiktiv)", "sourceType": "PATIENT",
                                    "fulfillsItems": ",".join(d1["fulfillsItems"])})
        r.step("document:followup1", st, res)
    if d1 and VARIANT != "gateway-fix":  # variant: the UDI-DI is only added in the follow-up report
        prod = json.loads((ROOT / sample["_productFile"]).read_text(encoding="utf-8"))
        udi = (prod.get("product") or {}).get("udiDi") or prod.get("udiDi")
        body = {"changes": {"udiDi": udi}, "reasonCode": "NEW_INFORMATION",
                "justification": "UDI-DI laut Implantatausweis (fiktiv)"}
        st, res = r.api.call("PATCH", f"/cases/{cid}/fields", MED, body)
        if st == 422 and "confirm" in json.dumps(res).lower():
            st, res = r.api.call("PATCH", f"/cases/{cid}/fields", MED, {**body, "confirmDeadlineChange": False})
        r.step("fields:udiDi", st, res, deadlineImpact=res.get("deadlineImpact") if st < 400 else None)
    c2 = r.case(cid)
    tl["afterFollowup1"] = {"status": c2.get("status"), "udiDi": c2.get("udiDi"), "device": c2.get("deviceName"),
                            "dueUnchanged": r.due(c2) == due0}
    # RA tries to close as not reportable while in doubt -> blocked
    if c2.get("status") == "MEDICAL_REVIEW":
        r.medical(cid)
    st, res = r.ra(cid, "NOT_REPORTABLE", None, user=RA2, name="ra:NOT_REPORTABLE(in doubt)")
    tl["notReportableBlocked"] = f"{st} {err_code(res)}" if st >= 400 else f"{st} (not blocked)"
    st, res = r.ra(cid, "REPORTABLE", "MIR_INITIAL")
    reps = [x for x in r.reports(cid) if x.get("status") == "DRAFT"]
    if not reps:
        tl["error"] = "no draft MIR"
        return tl
    rid = reps[-1]["id"]
    st, res = r.approve(cid, rid)
    tl["initialIncomplete"] = res.get("_incomplete")
    st, res = r.submit(cid, rid, "submit:MIR_INITIAL")
    if st >= 400:
        tl["initialSubmitError"] = err_code(res)
        return tl
    tl["initialPrecheck"] = [f"{i.get('status')}:{i.get('entity')}"
                             for i in ((res.get("precheck") or {}).get("items") or []) if i.get("status") != "OK"]
    rep = r.settle(cid, rid)
    c3 = r.case(cid)
    tl["initialReport"] = rep.get("status")
    tl["initialAck"] = [s.get("ackCode") for s in rep.get("submissions") or []]
    tl["afterInitial"] = {"status": c3.get("status"), "dueOriginal": r.days_from_today(due0),
                          "openDeadlines": sorted({d.get("deadlineType") for d in c3.get("deadlines") or []
                                                   if d.get("status") == "OPEN"})}
    d2 = next((d for n, d in docs.items() if "followup2" in n), None)
    if d2:
        # documents can only be attached during review; record the attempt after ACK as measured behaviour
        st, res = r.api.upload_doc(f"/cases/{cid}/documents", ROOT / d2["file"], RA,
                                   {"justification": "Arztbrief der Klinik (fiktiv)", "sourceType": "HOSPITAL",
                                    "fulfillsItems": ",".join(d2["fulfillsItems"])})
        r.step("document:followup2", st, res)
        tl["followup2Upload"] = st
    st, res = r.api.call("POST", f"/cases/{cid}/reports/{rid}/follow-up", RA,
                         {"reportType": "MIR_FOLLOWUP", "reason": "Arztbrief mit Charge, Ereignisdatum und klinischer "
                                                                  "Dokumentation eingegangen (fiktiv)"})
    r.step("follow-up:MIR_FOLLOWUP", st, res)
    if st >= 400:
        tl["followupError"] = err_code(res)
        return tl
    fid = res.get("id")
    prod = json.loads((ROOT / sample["_productFile"]).read_text(encoding="utf-8"))
    lot = (prod.get("lot") or {}).get("lotNumber") if isinstance(prod.get("lot"), dict) else prod.get("lot")
    if lot:
        payload = {"lotNumber": lot}
        if VARIANT == "gateway-fix":
            # the MIR payload is nested and PUT merges top-level keys only, so send the merged device block
            device = dict((res.get("payload") or {}).get("device") or {})
            device.update({"udiDi": (prod.get("product") or {}).get("udiDi"), "lotNumber": lot,
                           "tradeName": (prod.get("product") or {}).get("tradeName")})
            payload = {"device": device}
        st, res2 = r.api.call("PUT", f"/cases/{cid}/reports/{fid}", RA,
                              {"payload": payload, "justification": "Charge laut Arztbrief (fiktiv)"})
        r.step("report-edit:lot", st, res2)
    st, res = r.approve(cid, fid)
    tl["followupIncomplete"] = res.get("_incomplete")
    st, res = r.submit(cid, fid, "submit:MIR_FOLLOWUP")
    if st < 400:
        rep = r.settle(cid, fid)
        tl["followupReport"] = rep.get("status")
    c4 = r.case(cid)
    tl["final"] = {"status": c4.get("status"), "dueOriginalUnchanged": r.due(c4) == due0,
                   "metAt": next((d.get("metAt") is not None for d in c4.get("deadlines") or []
                                  if d.get("type") == "VIGILANCE_REPORT"), None)}
    return tl


def flow_gateway(r: Runner, c: dict, case: dict, sample: dict, fault: str) -> dict:
    cid = c["id"]
    out: dict = {"fault": fault}
    rid, _ = r.to_approved_report(cid)
    if not rid:
        return out
    if fault == "auth":
        out["note"] = "Requires the gateway API-key build; see test-cases.md#gateway-cases (expected only)."
        st, res = r.submit(cid, rid)
        if st < 400:
            r.settle(cid, rid)
        r.faults()
        return out
    if fault == "schemaError":
        r.faults(cfg={"schemaError": True, "remaining": 1})
    elif fault != "duplicate":
        r.faults(fault)
    st, res = r.submit(cid, rid, "submit#1")
    out["submit1"] = {"http": st, "error": err_code(res) if st >= 400 else None}
    rep = r.settle(cid, rid, wait=90) if st < 400 else r.api.call("GET", f"/cases/{cid}/reports/{rid}", RA)[1]
    out["afterFirst"] = {"report": rep.get("status"), "case": r.case(cid).get("status"),
                         "submissions": [{"status": s.get("status"), "ackCode": s.get("ackCode")}
                                         for s in rep.get("submissions") or []]}
    r.faults()
    if fault == "duplicate":
        st, res = r.submit(cid, rid, "submit#2(duplicate)")
        out["submit2"] = {"http": st, "error": err_code(res) if st >= 400 else None}
        gw = r.gw.call("GET", "/sim/admin/inbox?limit=200")[1]
        out["simInboxForCorrelation"] = sum(1 for m in gw.get("items") or gw.get("messages") or []
                                            if cid in json.dumps(m))
    elif rep.get("status") == "FAILED" or (st >= 400):
        if rep.get("status") == "FAILED" and VARIANT == "gateway-fix":
            # unchanged report: no edit, so reportVersion and the gateway idempotency key stay the same
            st2, res2 = r.approve(cid, rid)
            out["reapproveUnchanged"] = {"http": st2, "error": err_code(res2) if st2 >= 400 else None}
        elif rep.get("status") == "FAILED":
            # an unchanged resubmission would reuse the gateway idempotency key (correlation|type|...|reportVersion)
            # and replay the failed submission; the RA corrects the report first, which bumps reportVersion
            st_e, res_e = r.api.call("PUT", f"/cases/{cid}/reports/{rid}", RA,
                                     {"payload": {"generalComments": f"Resubmission after gateway fault '{fault}' (fictional)."},
                                      "justification": "Korrektur nach Gateway-Fehler (fiktiv)"})
            r.step("report-edit:after-fault", st_e, res_e, reportVersion=(res_e.get("payload") or {}).get("reportVersion")
                   if st_e < 400 else None)
            out["editAfterFault"] = {"http": st_e, "reportVersion": (res_e.get("payload") or {}).get("reportVersion")
                                     if st_e < 400 else None, "case": r.case(cid).get("status")}
            st2, res2 = r.approve(cid, rid)
            out["reapprove"] = st2
        st, res = r.submit(cid, rid, "submit#2(retry)")
        out["submit2"] = {"http": st, "error": err_code(res) if st >= 400 else None}
        if st < 400:
            rep = r.settle(cid, rid, wait=90)
    rep = r.api.call("GET", f"/cases/{cid}/reports/{rid}", RA)[1]
    out["final"] = {"report": rep.get("status"), "case": r.case(cid).get("status"),
                    "submissions": [{"status": s.get("status"), "ackCode": s.get("ackCode")}
                                    for s in rep.get("submissions") or []]}
    if VARIANT == "gateway-fix":
        st, gw = r.gw.call("GET", f"/gateway/submissions?correlationId={cid}")
        if st in (401, 503):
            print(f"  gateway answered {st} on /gateway/submissions - set --gateway-api-key or GATEWAY_API_KEY",
                  file=sys.stderr)
        out["gatewayAttempts"] = [{"attempt": s.get("attempt"), "status": s.get("status"), "ackCode": s.get("ackCode"),
                                   "linksPrevious": s.get("previousSubmissionId") is not None,
                                   "replay": s.get("idempotentReplay")}
                                  for s in (gw.get("items") or gw.get("submissions") or [])]
    audit = r.api.call("GET", f"/cases/{cid}/audit", RA)[1]
    events = audit if isinstance(audit, list) else audit.get("items") or audit.get("events") or []
    out["auditEvents"] = [e.get("eventType") or e.get("type") for e in events
                          if (e.get("eventType") or e.get("type") or "").startswith(("SUBMI", "GATEWAY"))]
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base-url", default="http://localhost:8000/api")
    ap.add_argument("--gateway", default="http://localhost:8100", help="gateway base URL (simulator admin)")
    ap.add_argument("--only", nargs="*", help="case ids, e.g. TC-15 TC-20")
    ap.add_argument("--out", default=str(HERE / "results.json"))
    ap.add_argument("--variant", choices=["default", "gateway-fix"], default="default",
                    help="gateway-fix: initial MIR without UDI-DI (TC-15) and unchanged resend after a gateway fault")
    ap.add_argument("--gateway-api-key", default=os.environ.get("GATEWAY_API_KEY"),
                    help="X-API-Key for protected gateway routes (default: env GATEWAY_API_KEY); sent to the gateway only")
    args = ap.parse_args(argv)
    global VARIANT
    VARIANT = args.variant
    manifest = json.loads((HERE / "manifest.json").read_text(encoding="utf-8"))
    api = Http(args.base_url)
    gw = Http(args.gateway, headers={"X-API-Key": args.gateway_api_key} if args.gateway_api_key else None)
    if gw.call("GET", "/sim/admin/faults")[0] == 404:
        print(SIM_ADMIN_HINT, file=sys.stderr)
        return 2
    today = date.today()
    results = []
    for tc in manifest["cases"]:
        if tc["kind"] != "generated" or (args.only and tc["id"] not in args.only):
            continue
        sample = json.loads((ROOT / tc["signalFile"]).read_text(encoding="utf-8"))
        sample["_documents"], sample["_productFile"] = tc.get("documents") or [], tc["productFile"]
        r = Runner(api, gw, today)
        print(f"== {tc['id']} [{tc['flow']}]", flush=True)
        res, case = r.inject(sample)
        measured = {"atIntake": r.snapshot(case) if case else None}
        if case:
            due = r.due(case)
            measured["atIntake"]["dueInDays"] = r.days_from_today(due)
            flow = tc["flow"]
            if res.get("duplicateOf") and flow != "observe":
                measured["flowSkipped"] = f"signal merged as DUPLICATE of {res.get('duplicateOf')} (re-run without DB reset?)"
                flow = "skip"
            try:
                if flow == "vague":
                    measured["flow"] = flow_vague(r, res | {"id": res["caseId"]}, case, sample)
                elif flow == "submit":
                    measured["flow"] = flow_submit(r, {"id": res["caseId"]}, case, sample)
                elif flow == "observe":
                    measured["flow"] = flow_observe(r, {"id": res["caseId"]}, case, sample)
                elif flow == "fsca":
                    measured["flow"] = flow_fsca(r, {"id": res["caseId"]}, case, sample)
                elif flow.startswith("gateway:"):
                    measured["flow"] = flow_gateway(r, {"id": res["caseId"]}, case, sample, flow.split(":", 1)[1])
            except Exception as exc:  # keep going; record the failure as measured
                import traceback
                traceback.print_exc()
                measured["flowError"] = f"{type(exc).__name__}: {exc}"
                r.faults()
        results.append({"id": tc["id"], "flow": tc["flow"], "expected": tc["expected"], "measured": measured,
                        "steps": r.steps})
        print(json.dumps(measured, ensure_ascii=False)[:1500], flush=True)
    out = {"description": "Measured run of the generated test cases (fictional data, mock provider).",
           "runner": "samples/testcases/run_testcases.py", "dateBasis": "relative to run day", "results": results}
    Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"-> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
