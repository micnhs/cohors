"""Correlation link strength (API contract Eval2 §6, M5/E5) and the medical view of the similarity search.

* ``SIMILAR_CASE`` links below ``CORRELATION_SIMILARITY_THRESHOLD`` (default 0.80, E5 decided on 23.11.; Eval2 A6.2:
  5/83 correct links below 0.80) are not shown in ``correlations.items`` and not counted in the MIR
  ``similarIncidentsCount``. The stored agent output stays unchanged and is filtered on read, so a changed threshold
  applies to every case without a rerun. Literature, authority notices, same-lot links and deterministic duplicate
  links are not affected.
* Medical agents get similar signals without decisions or categories of other cases (seriousness, IMDRF code) and
  without the signals of precedent source cases (CANDIDATE or APPROVED): precedent knowledge reaches them only through
  the QA-approved precedent path after the blind first assessment (``precedentReconciliation``, Eval2 A10.5).
"""
from __future__ import annotations

from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings

KIND_BY_SOURCE = {"LITERATURE": "LITERATURE", "AUTHORITY": "AUTHORITY_NOTICE"}
# fields of another case's AI/human assessment that a medical agent must not see in the similarity search
DECISION_FIELDS = ("is_serious", "imdrf_code")


def similar_kind(item: dict) -> str:
    return KIND_BY_SOURCE.get(item.get("source"), "SIMILAR_CASE")


def similarity_threshold() -> float:
    return float(get_settings().correlation_similarity_threshold)


def is_weak(item: dict, threshold: float | None = None) -> bool:
    """A ``SIMILAR_CASE`` link with a similarity below the threshold (3 decimals, as scored by ``find_similar``)."""
    thr = similarity_threshold() if threshold is None else threshold
    sim = item.get("similarity")
    return similar_kind(item) == "SIMILAR_CASE" and sim is not None and round(float(sim), 3) < round(thr, 3)


def strong_links(items: Iterable[dict] | None, threshold: float | None = None) -> tuple[list[dict], list[dict]]:
    """``(kept, weak)`` of the ``similar_signals`` of a correlation output."""
    thr = similarity_threshold() if threshold is None else threshold
    kept, weak = [], []
    for i in items or []:
        (weak if is_weak(i, thr) else kept).append(i)
    return kept, weak


def precedent_source_signals(db: Session) -> set[str]:
    """Signals of cases that are the source of a precedent candidate or an approved precedent (not retired)."""
    from ..models import CaseSignal, Precedent

    return {str(i) for i in db.scalars(select(CaseSignal.signal_id).join(Precedent, Precedent.case_id == CaseSignal.case_id)
                                       .where(Precedent.status != "RETIRED"))}


def medical_view(rows: Iterable[dict] | None, excluded: set[str]) -> list[dict]:
    return [{k: v for k, v in r.items() if k not in DECISION_FIELDS}
            for r in rows or [] if str(r.get("signal_id")) not in excluded]


def medical_find_similar(find_similar, db: Session | None):
    """``find_similar`` as a medical agent sees it (``AgentToolsView``): precedent source signals removed, no
    seriousness or IMDRF code of other cases. Similarity and reasons stay (the IMDRF reason only repeats query codes)."""
    def call(query: dict, limit: int = 10) -> list[dict]:
        excluded = precedent_source_signals(db) if db is not None else set()
        return medical_view(find_similar(query, limit=limit + len(excluded)), excluded)[:limit]

    return call
