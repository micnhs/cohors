"""Authentication & role checks.

* ``AUTH_MODE=demo`` (local): the user is selected with header ``X-Demo-User`` (see ``DEMO_USERS``).
* ``AUTH_MODE=entra``: Bearer JWT validated against Entra ID JWKS (issuer = tenant, audience = ENTRA_API_AUDIENCE);
  roles from the ``roles`` claim (app roles MedicalReviewer, RAReviewer, PRRC, Auditor, QA, Admin).
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from functools import lru_cache

from fastapi import Depends, Header, HTTPException, Request, status

from .config import get_settings

log = logging.getLogger(__name__)

ROLES = ("MedicalReviewer", "RAReviewer", "PRRC", "Auditor", "QA", "Admin")


@dataclass
class User:
    user_id: str
    name: str
    roles: list[str] = field(default_factory=list)
    email: str | None = None
    auth_mode: str = "demo"

    def has(self, *roles: str) -> bool:
        return any(r in self.roles for r in roles)

    def primary_role(self, *preferred: str) -> str:
        for r in preferred:
            if r in self.roles:
                return r
        return self.roles[0] if self.roles else "None"

    def as_dict(self) -> dict:
        return {"user_id": self.user_id, "name": self.name, "roles": self.roles, "email": self.email, "auth_mode": self.auth_mode}


DEMO_USERS: dict[str, User] = {
    u.user_id: u
    for u in (
        # ids aligned with frontend/src/auth/demoUsers.ts
        User("dr.mueller", "Dr. Anna Müller", ["MedicalReviewer"], "anna.mueller@cardio-ortho-demo.example"),
        User("dr.fischer", "Dr. Tobias Fischer", ["MedicalReviewer"], "tobias.fischer@cardio-ortho-demo.example"),
        User("s.schmidt", "Sabine Schmidt", ["RAReviewer"], "sabine.schmidt@cardio-ortho-demo.example"),
        User("j.keller", "Jonas Keller", ["RAReviewer", "PRRC"], "jonas.keller@cardio-ortho-demo.example"),
        User("dr.weber", "Dr. Petra Weber", ["PRRC"], "petra.weber@cardio-ortho-demo.example"),
        User("k.becker", "Klaus Becker", ["Auditor"], "klaus.becker@cardio-ortho-demo.example"),
        # additional demo users
        User("dr.oconnor", "Dr. Sean O'Connor (Medical Reviewer)", ["MedicalReviewer"], "sean.oconnor@cardio-ortho-demo.example"),
        User("ra.schmidt", "Laura Schmidt (RA Reviewer)", ["RAReviewer"], "laura.schmidt@cardio-ortho-demo.example"),
        User("ra.byrne", "Ciara Byrne (RA Reviewer)", ["RAReviewer"], "ciara.byrne@cardio-ortho-demo.example"),
        User("prrc.walsh", "Dr. Niamh Walsh (PRRC)", ["PRRC"], "niamh.walsh@cardio-ortho-demo.example"),
        User("auditor.klein", "Thomas Klein (Auditor)", ["Auditor"], "thomas.klein@cardio-ortho-demo.example"),
        User("qa.horgan", "Maria Horgan (QA / Lernkreislauf)", ["QA"], "maria.horgan@cardio-ortho-demo.example"),
        User("admin", "Pilot Admin", ["Admin"], "admin@cardio-ortho-demo.example"),
    )
}
DEFAULT_DEMO_USER = "dr.mueller"


@lru_cache(maxsize=1)
def _jwks_client():
    import jwt

    s = get_settings()
    return jwt.PyJWKClient(f"https://login.microsoftonline.com/{s.entra_tenant_id}/discovery/v2.0/keys", cache_keys=True)


def _validate_jwt(token: str) -> User:
    import jwt

    s = get_settings()
    audiences = [a for a in (s.entra_api_audience, s.entra_client_id) if a]
    try:
        key = _jwks_client().get_signing_key_from_jwt(token).key
        claims = jwt.decode(token, key, algorithms=["RS256"], audience=audiences or None,
                            issuer=[f"https://login.microsoftonline.com/{s.entra_tenant_id}/v2.0",
                                    f"https://sts.windows.net/{s.entra_tenant_id}/"],
                            options={"verify_aud": bool(audiences)})
    except Exception as exc:  # noqa: BLE001
        log.info("JWT rejected: %s", exc)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid token") from exc
    roles = [r for r in claims.get("roles", []) if r in ROLES]
    return User(user_id=claims.get("oid") or claims.get("sub"), name=claims.get("name") or claims.get("preferred_username") or "user",
                roles=roles, email=claims.get("preferred_username") or claims.get("upn"), auth_mode="entra")


def current_user(request: Request, x_demo_user: str | None = Header(default=None, alias="X-Demo-User"),
                 authorization: str | None = Header(default=None)) -> User:
    s = get_settings()
    if s.auth_mode == "entra":
        if not authorization or not authorization.lower().startswith("bearer "):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "bearer token required", headers={"WWW-Authenticate": "Bearer"})
        user = _validate_jwt(authorization.split(" ", 1)[1])
    else:
        uid = x_demo_user or DEFAULT_DEMO_USER
        user = DEMO_USERS.get(uid)
        if user is None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, f"unknown demo user '{uid}' (see GET /api/me/demo-users)")
    request.state.user = user
    return user


def require_roles(*roles: str):
    def dep(user: User = Depends(current_user)) -> User:
        if not user.has(*roles):
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"requires role {' or '.join(roles)}")
        return user

    return dep


READ_ROLES = ROLES  # every authenticated pilot role may read
