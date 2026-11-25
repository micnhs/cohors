"""Released learning-loop artefacts (change control) applied at runtime.

Nothing becomes active automatically: only change proposals in status RELEASED (four-eyes approval + passed evaluation
gate) are loaded. Rules may only tighten (they enter ``resolve_conservative`` as an additional candidate, so the
stricter category / shorter deadline wins, never a laxer one). Prompt snippets are appended to the agent's system prompt
(and therefore change its prompt hash). Evaluation-gate and shadow runs set a candidate overlay via a context variable,
production traffic is unaffected.
"""
from __future__ import annotations

import contextlib
import contextvars
import hashlib
import json
import logging
import threading
from typing import Any, Iterator

log = logging.getLogger(__name__)

_EMPTY: dict = {"rules": [], "prompts": {}, "version": 0, "label": "production"}
_active: dict = dict(_EMPTY)
_lock = threading.Lock()
_override: contextvars.ContextVar[dict | None] = contextvars.ContextVar("learning_overlay", default=None)


def current() -> dict:
    return _override.get() or _active


def build(proposals: list[dict], label: str = "production") -> dict:
    """Overlay from proposal dicts ({key, kind, target_agent, change}); kind RULE -> change.rule, PROMPT -> change.snippet."""
    rules, prompts = [], {}
    for p in proposals:
        ch = p.get("change") or {}
        if p.get("kind") == "RULE" and isinstance(ch.get("rule"), dict):
            rules.append({"id": p["key"], **ch["rule"]})
        elif p.get("kind") == "PROMPT" and ch.get("snippet"):
            prompts.setdefault(p.get("target_agent") or "medical_assessment", []).append(
                {"id": p["key"], "snippet": str(ch["snippet"])})
    return {"rules": rules, "prompts": prompts, "version": len(proposals), "label": label,
            "keys": [p["key"] for p in proposals]}


def load(db) -> dict:
    """(Re)load the RELEASED proposals into the production overlay."""
    from sqlalchemy import select

    from ..models import ChangeProposal

    rows = list(db.scalars(select(ChangeProposal).where(ChangeProposal.status == "RELEASED")
                           .order_by(ChangeProposal.released_at)))
    ov = build([{"key": r.proposal_key, "kind": r.kind, "target_agent": r.target_agent, "change": r.change} for r in rows])
    global _active
    with _lock:
        _active = ov
    return ov


@contextlib.contextmanager
def use(overlay: dict | None) -> Iterator[None]:
    tok = _override.set(overlay)
    try:
        yield
    finally:
        _override.reset(tok)


def prompt_snippets(agent: str) -> list[str]:
    return [x["snippet"] for x in (current().get("prompts") or {}).get(agent) or []]


def prompt_suffix(agent: str) -> str:
    items = (current().get("prompts") or {}).get(agent) or []
    if not items:
        return ""
    lines = "\n".join(f"- [{x['id']}] {x['snippet']}" for x in items)
    return ("\n\n## Freigegebene Lernhinweise (Change Control, Lernkreislauf)\n"
            "Die folgenden Hinweise wurden aus geprüften Korrekturmustern abgeleitet und per Vier-Augen-Freigabe und "
            "Evaluation-Gate freigegeben. Sie ergänzen die obigen Regeln, heben harte Regeln (MDR Art. 87, Regelwerk) "
            f"aber nie auf.\n{lines}\n")


def ruleset_suffix() -> str:
    ov = current()
    rules = ov.get("rules") or []
    if not rules:
        return ""
    h = hashlib.sha256(json.dumps([r["id"] for r in rules]).encode()).hexdigest()[:6]
    return f"+learn.{len(rules)}.{h}"


def _match(cond: Any, value: Any) -> bool:
    if cond is None:
        return True
    if isinstance(cond, list):
        if isinstance(value, (list, set, tuple)):
            return bool(set(cond) & set(value))
        return value in cond
    return cond == value


def learned_candidates(facts: dict) -> dict[str, str]:
    """Categories demanded by released learned rules for this case; only tightening (min_category)."""
    out: dict[str, str] = {}
    for r in current().get("rules") or []:
        when, then = r.get("when") or {}, r.get("then") or {}
        ok = (_match(when.get("device_family"), facts.get("device_family"))
              and _match(when.get("jurisdiction"), facts.get("jurisdiction"))
              and _match(when.get("outcomes_any"), facts.get("outcomes") or [])
              and _match(when.get("imdrf_any"), facts.get("imdrf_codes") or [])
              and _match(when.get("category_in"), facts.get("category"))
              and (when.get("loss_of_therapy") is None or bool(when["loss_of_therapy"]) == bool(facts.get("loss_of_therapy")))
              and (when.get("device_related") is None or facts.get("device_related") is not False))
        if ok and then.get("min_category"):
            out[f"learned_rule:{r['id']}"] = then["min_category"]
    return out
