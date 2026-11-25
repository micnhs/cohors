"""Language handling: UI/API language (Accept-Language, user preference), agent output language
(system/tenant setting → per-case override) and report template language.

Regulatory identifiers (MDR article references, IMDRF codes, report types, enum values, ledger event types) are
language-neutral and never translated.
"""
from __future__ import annotations

import os
from datetime import datetime, timezone

from sqlalchemy.orm import Session

LANGUAGES = ("en", "de")
DEFAULT_LANG = "en"
SETTING_AGENT_LANG = "agent_output_language"
SETTING_REPORT_LANG = "report_language"

LANGUAGE_NAMES = {"en": "English", "de": "German (Deutsch)"}


def normalize(value: str | None) -> str | None:
    if not value:
        return None
    v = str(value).strip().lower()[:2]
    return v if v in LANGUAGES else None


def parse_accept_language(header: str | None) -> str | None:
    """Best supported language from an ``Accept-Language`` header (q-values respected)."""
    if not header:
        return None
    ranked = []
    for i, part in enumerate(header.split(",")):
        bits = part.strip().split(";")
        q = 1.0
        for b in bits[1:]:
            b = b.strip()
            if b.startswith("q="):
                try:
                    q = float(b[2:])
                except ValueError:
                    q = 0.0
        ranked.append((-q, i, bits[0]))
    for _, _, tag in sorted(ranked):
        n = normalize(tag)
        if n:
            return n
    return None


def request_lang(request) -> str:
    """API message language: explicit ``lang`` query → Accept-Language → default (en)."""
    try:
        q = normalize(request.query_params.get("lang"))
        return q or parse_accept_language(request.headers.get("accept-language")) or DEFAULT_LANG
    except Exception:  # noqa: BLE001
        return DEFAULT_LANG


# ------------------------------------------------------------------ settings (system / tenant)
def get_setting(db: Session, key: str) -> str | None:
    from .models import AppSetting

    row = db.get(AppSetting, key)
    return row.value if row else None


def set_setting(db: Session, key: str, value: str, actor: str) -> None:
    from .models import AppSetting

    row = db.get(AppSetting, key)
    if row is None:
        db.add(AppSetting(key=key, value=value, updated_by=actor, updated_at=datetime.now(timezone.utc)))
    else:
        row.value, row.updated_by, row.updated_at = value, actor, datetime.now(timezone.utc)


def system_agent_language(db: Session | None) -> str:
    v = None
    if db is not None:
        try:
            v = normalize(get_setting(db, SETTING_AGENT_LANG))
        except Exception:  # noqa: BLE001 - table not yet migrated
            v = None
    return v or normalize(os.environ.get("AGENT_OUTPUT_LANGUAGE")) or DEFAULT_LANG


def system_report_language(db: Session | None) -> str:
    v = None
    if db is not None:
        try:
            v = normalize(get_setting(db, SETTING_REPORT_LANG))
        except Exception:  # noqa: BLE001
            v = None
    return v or normalize(os.environ.get("REPORT_LANGUAGE")) or DEFAULT_LANG


def case_output_language(db: Session | None, case) -> str:
    """Agent output language for a case: per-case override → system/tenant setting → env → en."""
    return normalize(getattr(case, "output_language", None)) or system_agent_language(db)


def output_language_instruction(lang: str) -> str:
    """Appended to every agent request (Foundry) – the baked agent instructions stay language-neutral."""
    name = LANGUAGE_NAMES.get(lang, "English")
    return (f"\nOutput language: write ALL free-text fields (rationale, summaries, notes, justifications, narrative, "
            f"recommendations) and all Markdown headings/section titles in {name}. This overrides the language of the "
            f"instructions and of any example values in the output schema - examples only illustrate structure. Keep JSON keys, enum values, IMDRF codes, MDR/MDCG article references, "
            f"report types (MIR, FSCA, PSR, PSUR, MTR) and quoted source passages unchanged (quotes stay verbatim "
            f"in the source language).")


# ------------------------------------------------------------------ user preference
def get_user_language(db: Session, user_id: str) -> str | None:
    from .models import UserPreference

    row = db.get(UserPreference, user_id)
    return normalize(row.language) if row else None


def set_user_language(db: Session, user_id: str, lang: str) -> None:
    from .models import UserPreference

    row = db.get(UserPreference, user_id)
    if row is None:
        db.add(UserPreference(user_id=user_id, language=lang, updated_at=datetime.now(timezone.utc)))
    else:
        row.language, row.updated_at = lang, datetime.now(timezone.utc)


def remember_user(db: Session, user) -> None:
    """Keep the display name of a signed-in user (Entra object IDs are shown as names in decisions/reports)."""
    from .models import UserPreference

    if not getattr(user, "user_id", None) or not getattr(user, "name", None):
        return
    row = db.get(UserPreference, user.user_id)
    if row is None:
        db.add(UserPreference(user_id=user.user_id, display_name=user.name, email=user.email, updated_at=datetime.now(timezone.utc)))
    elif row.display_name != user.name or row.email != user.email:
        row.display_name, row.email = user.name, user.email


def user_names(db: Session | None, ids) -> dict[str, str]:
    """user_id -> display name (demo users, remembered Entra users); unknown ids map to themselves."""
    from .auth import DEMO_USERS
    from .models import UserPreference

    ids = {i for i in ids if i}
    out = {i: DEMO_USERS[i].name for i in ids if i in DEMO_USERS}
    rest = [i for i in ids if i not in out]
    if rest and db is not None:
        from sqlalchemy import select

        for row in db.scalars(select(UserPreference).where(UserPreference.user_id.in_(rest))):
            if row.display_name:
                out[row.user_id] = row.display_name
    for i in ids:
        out.setdefault(i, {"system": "System", "deadline_watch": "Deadline Watch"}.get(i, i))
    return out


def L(lang: str | None, de: str, en: str) -> str:
    """Pick the German or English variant of a generated text."""
    return de if normalize(lang) == "de" else en
