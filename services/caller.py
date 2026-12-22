"""Who is calling, from the Cognito login the web app sends (#273).

This reads the person's role from verified Cognito claims, the same way for
every service that asks: the navbar search (claims from API Gateway's Cognito
authorizer), and Generate Answer when someone asks about a request that isn't
theirs (claims from services/cognito_token.py).

It imports nothing heavy, so a service can use it without loading the search.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Mapping, Optional

from services.id_handling import ADMIN, BENEFICIARY, STEWARD, SUPER_ADMIN, VOLUNTEER

# The web app's Cognito groups (src/utils/rbac.js) and the access levels
# 1 to 5 from the user_categories table.
ROLE_BY_GROUP = {
    "Beneficiaries": BENEFICIARY,
    "Volunteers": VOLUNTEER,
    "Stewards": STEWARD,
    "Admins": ADMIN,
    "SuperAdmins": SUPER_ADMIN,
}
ACCESS_LEVEL = {BENEFICIARY: 1, VOLUNTEER: 2, STEWARD: 3, ADMIN: 4, SUPER_ADMIN: 5}


@dataclass(frozen=True)
class Caller:
    """The signed-in person, from the login's claims."""

    role: str
    email: Optional[str] = None
    groups: tuple = ()


def parse_groups(value: Any) -> tuple:
    """Cognito groups as a tuple. ID tokens carry a list; one string,
    "[Admins Volunteers]" or "Admins,Volunteers", is read the same way."""
    if value is None:
        return ()
    items = value if isinstance(value, (list, tuple)) else re.split(r"[\s,]+", str(value).strip().strip("[]"))
    cleaned = (str(item).strip().strip('"') for item in items)
    return tuple(item for item in cleaned if item)


def role_from_groups(groups) -> str:
    roles = [ROLE_BY_GROUP[g] for g in groups if g in ROLE_BY_GROUP]
    return max(roles, key=ACCESS_LEVEL.__getitem__) if roles else BENEFICIARY


def caller_from_claims(claims: Mapping[str, Any]) -> Caller:
    """The caller from verified Cognito claims.

    Claims must come from a verified sign-in: API Gateway's Cognito authorizer
    on a proxy route, or the token check in services/cognito_token.py. The
    email finds the caller's own records, so it is used only once Cognito has
    verified it.
    """
    groups = parse_groups(claims.get("cognito:groups"))
    email = claims.get("email")
    verified = claims.get("email_verified") in (True, "true")
    email = email.strip().lower() if verified and isinstance(email, str) and "@" in email else None
    return Caller(role=role_from_groups(groups), email=email, groups=groups)
