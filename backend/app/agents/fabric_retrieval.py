"""Fabric Data Agent / PMS analytics as audited, backend-executed agent tool (``FABRIC_DATA_AGENT_ENABLED``).

* Agents: correlation + risk_criticality (``FABRIC_TOOL_AGENTS``). Never the Medical Verifier (blind second opinion).
* The pipeline's ``shared_statistics`` stay the mandatory context (same numbers for agents 3 and 4); this tool is
  supplementary: drill-down into PMS-plan indicators, family rates and free questions to the Fabric Data Agent.
* Engines (``FABRIC_DATA_AGENT_RETRIEVAL``): ``data_agent`` (published Data Agent endpoint, OpenAI-Assistants compatible)
  -> ``views`` (pms_analytics views on the SQL analytics endpoint) -> ``local`` (Azure SQL, same formulas). The numbers
  are always taken from the deterministic views/SQL; the Data Agent answer is narrative and only quoted.
* Identity: background agent runs have no user token. The backend therefore calls the Data Agent with an app identity
  (Entra app registration ``FABRIC_DATA_AGENT_CLIENT_ID`` with a federated credential on the container app's managed
  identity - no secret). The hosted ``fabric_dataagent`` tool (identity passthrough / OBO) is only for interactive use.
* Every call is recorded (question, engine, calc source, citation ids ``FABRIC:<view>/<key>``); citations in the
  answer are resolved against the retrieved items (``fabric_retrieval`` in the agent run's ledger payload).
* Hard rules first: rates/trends never change reportability, MDR category or deadlines (rules.py).
"""
from __future__ import annotations

import json
import logging
import re
import time
from typing import Any

from ..config import get_settings
from .function_schemas import FABRIC_TOOL_AGENTS

log = logging.getLogger(__name__)

CITATION = re.compile(r"\[FABRIC:([^\]\s]+)\]")
FABRIC_SCOPE = "https://api.fabric.microsoft.com/.default"
DATA_AGENT_API_VERSION = "2024-05-01-preview"
INSTRUCTION = {
    "agent_tool": ("\nSupplementary PMS analytics (Fabric): With the tool query_pms_analytics(device_family, imdrf_code, "
                   "question) you can retrieve PMS plan indicators and quarterly rates and ask the Fabric Data Agent questions. "
                   "'shared_statistics' in the input remains the binding numerical basis (same calculation basis). "
                   "Cite values you use as [FABRIC:<id>]. Reportability, MDR category and deadlines are determined by "
                   "the backend rule set."),
    "backend_preretrieval": ("\nSupplementary PMS analytics (Fabric, queried by the backend) is provided under 'fabric_analytics'. "
                             "'shared_statistics' remains the binding numerical basis. Cite values you use as "
                             "[FABRIC:<id>]. Reportability, MDR category and deadlines are determined by the backend rule set."),
}


def enabled_for(agent_name: str) -> bool:
    return get_settings().fabric_data_agent_enabled and agent_name in FABRIC_TOOL_AGENTS


class FabricToolbox:
    """Per agent run: executes PMS-analytics queries and records them for the audit."""

    def __init__(self, agent_name: str, mode: str = "agent_tool", db_tools=None) -> None:
        self.agent_name, self.mode, self.db_tools = agent_name, mode, db_tools
        self.calls: list[dict] = []
        self.items: dict[str, dict] = {}

    # ---------------------------------------------------------------- engines
    def _engine(self) -> str:
        s = get_settings()
        mode = s.fabric_data_agent_retrieval
        if mode == "auto":
            return "data_agent" if s.fabric_data_agent_endpoint else ("views" if s.fabric_analytics_enabled else "local")
        if mode == "data_agent" and not s.fabric_data_agent_endpoint:
            return "views"
        return mode if mode in ("data_agent", "views", "local") else "local"

    @staticmethod
    def _credential():
        from azure.identity import DefaultAzureCredential

        s = get_settings()
        if not s.fabric_data_agent_client_id:
            return DefaultAzureCredential()
        # app registration with a federated identity credential on the managed identity (no client secret)
        from azure.identity import ClientAssertionCredential, ManagedIdentityCredential

        mi = ManagedIdentityCredential(client_id=s.azure_client_id) if s.azure_client_id else ManagedIdentityCredential()
        tenant = s.entra_tenant_id or "organizations"
        return ClientAssertionCredential(
            tenant_id=tenant, client_id=s.fabric_data_agent_client_id,
            func=lambda: mi.get_token("api://AzureADTokenExchange/.default").token)

    def _ask_data_agent(self, question: str) -> dict:
        """Published Fabric Data Agent (Assistants-compatible): thread -> message -> run -> answer."""
        import httpx

        s = get_settings()
        base = s.fabric_data_agent_endpoint.rstrip("/")
        token = self._credential().get_token(FABRIC_SCOPE).token
        h = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
        q = {"api-version": DATA_AGENT_API_VERSION}
        with httpx.Client(timeout=60, headers=h, params=q) as c:
            assistant = c.post(f"{base}/assistants", json={"model": "not used"}).raise_for_status().json()
            thread = c.post(f"{base}/threads", json={}).raise_for_status().json()
            c.post(f"{base}/threads/{thread['id']}/messages", json={"role": "user", "content": question}).raise_for_status()
            run = c.post(f"{base}/threads/{thread['id']}/runs", json={"assistant_id": assistant["id"]}).raise_for_status().json()
            deadline = time.monotonic() + 90
            while run.get("status") in ("queued", "in_progress") and time.monotonic() < deadline:
                time.sleep(1.5)
                run = c.get(f"{base}/threads/{thread['id']}/runs/{run['id']}").raise_for_status().json()
            if run.get("status") != "completed":
                raise RuntimeError(f"data agent run {run.get('status')}")
            msgs = c.get(f"{base}/threads/{thread['id']}/messages", params={**q, "order": "desc"}).raise_for_status().json()
            try:
                c.delete(f"{base}/threads/{thread['id']}")
            except Exception:  # noqa: BLE001 - cleanup only
                pass
        for msg in msgs.get("data") or []:
            if msg.get("role") == "assistant":
                text = " ".join(p.get("text", {}).get("value", "") for p in msg.get("content") or [] if p.get("type") == "text")
                return {"answer": text.strip()[:2000], "run_id": run.get("id")}
        return {"answer": "", "run_id": run.get("id")}

    def _views(self, family: str, code: str | None) -> dict:
        from .. import fabric_analytics

        db = self.db_tools.db if self.db_tools is not None else None
        inds = fabric_analytics.call("indicators", family, code, source_db=db)
        rates = fabric_analytics.call("family_rates", family, source_db=db)
        return {"indicators": inds, "family_rates": rates, "calc_source": fabric_analytics.CALC_FABRIC}

    def _local(self, family: str, code: str | None) -> dict:
        from sqlalchemy import or_, select

        from ..models import PmsPlanIndicator
        from ..services import trend

        if self.db_tools is None:
            raise RuntimeError("no database tools for local analytics")
        db = self.db_tools.db
        stmt = select(PmsPlanIndicator).where(PmsPlanIndicator.device_family == family)
        if code:
            stmt = stmt.where(or_(PmsPlanIndicator.imdrf_code == code, PmsPlanIndicator.imdrf_code.is_(None)))
        inds = []
        for ind in db.scalars(stmt.order_by(PmsPlanIndicator.code)):
            r = trend._local_indicator(db, ind, self.db_tools)
            inds.append({"indicator": ind.code, "name": ind.name, "method": ind.method, "device_family": family,
                         "imdrf_code": ind.imdrf_code, "market": ind.market, "current_period": r["series"][-1]["period"],
                         "current_events": r["current_events"], "current_exposure": r["current_exposure"],
                         "current_rate_per_1000": r["current_rate_per_1000"],
                         "baseline_rate_per_1000": r["baseline_rate_per_1000"], "expected": r["expected"],
                         "p_value": r["p_value"], "cusum_last": (r["cusum"] or {}).get("path", [None])[-1],
                         "threshold": ind.threshold, "breach": int(bool(r["breach"]))})
        series = self.db_tools.event_series(family, None, None, use_fabric=False)
        rates = [{**p, "rate_per_1000": round(p["events"] / p["exposure"] * 1000, 4) if p["exposure"] else None}
                 for p in series]
        return {"indicators": inds, "family_rates": rates, "calc_source": "sql"}

    # ---------------------------------------------------------------- tool
    def query(self, device_family: str, imdrf_code: str | None = None, question: str | None = None) -> dict:
        family = (device_family or "").strip()
        code = (imdrf_code or "").strip().upper() or None
        call: dict[str, Any] = {"device_family": family, "imdrf_code": code, "question": (question or "")[:500] or None,
                                "mode": self.mode}
        started = time.perf_counter()
        engine = self._engine()
        data: dict | None = None
        for eng in dict.fromkeys(("views" if engine == "data_agent" else engine, "local")):
            try:
                data = self._views(family, code) if eng == "views" else self._local(family, code)
                call["engine"] = eng
                break
            except Exception as exc:  # noqa: BLE001 - degrade, audited
                call.setdefault("fallbacks", []).append({"engine": eng, "error": str(exc)[:200],
                                                         **({"reason": exc.reason} if getattr(exc, "reason", None) else {})})
                log.warning("Fabric analytics via %s failed: %s", eng, exc)
        data = data or {"indicators": [], "family_rates": [], "calc_source": None}
        answer = None
        if question and engine == "data_agent":
            try:
                answer = self._ask_data_agent(f"{question} (device family {family}"
                                              + (f", IMDRF {code}" if code else "") + ")")
                call["data_agent"] = {"run_id": answer.get("run_id"), "answer_chars": len(answer.get("answer") or "")}
            except Exception as exc:  # noqa: BLE001
                call.setdefault("fallbacks", []).append({"engine": "data_agent", "error": str(exc)[:200]})
                log.warning("Fabric Data Agent failed: %s", exc)
        call["calc_source"] = data["calc_source"]
        call["duration_ms"] = int((time.perf_counter() - started) * 1000)
        result: dict[str, Any] = {"device_family": family, "imdrf_code": code, "calc_source": data["calc_source"],
                                  "indicators": [], "family_rates": None, "data_agent": None,
                                  "note": "informative; shared_statistics + backend rule set stay authoritative"}
        for ind in data["indicators"]:
            cid = f"FABRIC:v_trend_indicator_result/{ind['indicator']}"
            item = {"citation": cid, **{k: ind.get(k) for k in (
                "indicator", "name", "method", "imdrf_code", "market", "current_period", "current_events",
                "current_exposure", "current_rate_per_1000", "baseline_rate_per_1000", "expected", "p_value",
                "cusum_last", "threshold")}, "breach": bool(ind.get("breach"))}
            self.items[cid] = item
            result["indicators"].append(item)
        if data["family_rates"]:
            cid = f"FABRIC:v_family_rate_quarter/{family}"
            item = {"citation": cid, "series": [{k: r.get(k) for k in ("period", "events", "exposure", "rate_per_1000")}
                                                for r in data["family_rates"]]}
            self.items[cid] = item
            result["family_rates"] = item
        if answer and answer.get("answer"):
            cid = f"FABRIC:data_agent/{answer.get('run_id') or len(self.calls)}"
            item = {"citation": cid, "question": question, "answer": answer["answer"]}
            self.items[cid] = item
            result["data_agent"] = item
        call["items"] = sorted(k for k in self.items if k not in {c for p in self.calls for c in p.get("items", [])})
        self.calls.append(call)
        return result

    def as_function(self):
        def query_pms_analytics(device_family: str, imdrf_code: str = "", question: str = "") -> str:
            return json.dumps(self.query(device_family, imdrf_code or None, question or None), ensure_ascii=False, default=str)

        return query_pms_analytics

    def instruction(self) -> str:
        return INSTRUCTION[self.mode]

    def preretrieve(self, ctx: dict) -> dict | None:
        """Deterministic query from the case context for chat-completions models without tool calling (astra)."""
        device = ctx.get("device") or {}
        family = device.get("device_family")
        if not family:
            return None
        code = (ctx.get("shared_statistics") or {}).get("imdrf_code")
        if not code and isinstance(ctx.get("medical"), dict):
            annex_a = (ctx["medical"].get("imdrf") or {}).get("annex_a")
            code = annex_a[0] if isinstance(annex_a, list) and annex_a else annex_a
        return self.query(family, code if isinstance(code, str) else None, None)

    # ---------------------------------------------------------------- audit
    def summary(self, output: dict) -> dict:
        cited = sorted(set(CITATION.findall(json.dumps(output, ensure_ascii=False, default=str))))
        resolved = [c for c in cited if f"FABRIC:{c}" in self.items]
        return {"mode": self.mode, "queries": self.calls, "retrieved": len(self.items),
                "cited": [f"FABRIC:{c}" for c in cited], "citations_resolved": [f"FABRIC:{c}" for c in resolved],
                "citations_unresolved": [f"FABRIC:{c}" for c in cited if c not in resolved],
                "citation_precision": round(len(resolved) / len(cited), 3) if cited else None}

    def evidence(self, output: dict) -> list[dict]:
        cited = set(CITATION.findall(json.dumps(output, ensure_ascii=False, default=str)))
        out = []
        for cid, it in self.items.items():
            if cid[7:] not in cited:
                continue
            if "indicator" in it:
                quote = (f"{it['indicator']}: {it['current_events']}/{it['current_exposure']} = "
                         f"{it['current_rate_per_1000']} /1000 (baseline {it['baseline_rate_per_1000']}, "
                         f"p={it['p_value']}, breach={it['breach']})")
                claim = it.get("name") or it["indicator"]
            elif "series" in it:
                quote = "; ".join(f"{r['period']}: {r['rate_per_1000']}" for r in it["series"][-4:])
                claim = "Quarterly incident rate per 1,000 implants"
            else:
                quote, claim = it["answer"][:400], it["question"]
            out.append({"claim": claim, "quote": quote, "source": "Fabric PMS analytics", "citation": cid})
        return out
