"""Authenticated runtime registry for A2A tenant configuration.

The orchestrator owns registry writes and storage. The shared A2A server receives a
separate read credential and never connects to PostgreSQL. Registration identity is
verified from the configured OIDC issuer; request-body identity is never trusted.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
from functools import lru_cache
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import jwt
from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from jsonschema import Draft202012Validator
from jsonschema.validators import RefResolver

try:
    from .database import get_db_connection
except ImportError:  # pragma: no cover - direct module execution in the image
    from database import get_db_connection

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/a2a/tenants", tags=["a2a-registry"])
SCHEMA_DIR = Path(__file__).parent / "contracts" / "a2a" / "v1" / "schema"


@lru_cache(maxsize=1)
def _schemas() -> tuple[Draft202012Validator, Draft202012Validator, Draft202012Validator]:
    def load(name: str) -> dict:
        return json.loads((SCHEMA_DIR / name).read_text(encoding="utf-8"))

    all_schemas = [load(p.name) for p in SCHEMA_DIR.glob("*.json")]
    store = {s["$id"]: s for s in all_schemas if "$id" in s}
    base = SCHEMA_DIR.as_uri() + "/"
    card = load("agent-card.schema.json")
    profile = load("fuze-profile.schema.json")
    registration = load("tenant-registration.schema.json")
    validators = [
        Draft202012Validator(s, resolver=RefResolver(base, s, store=store))
        for s in (card, profile)
    ]
    request_ref = {"$ref": "#/$defs/RegisterTenantRequest"}
    validators.append(
        Draft202012Validator(
            request_ref,
            resolver=RefResolver(base, registration, store=store),
        )
    )
    return tuple(validators)  # type: ignore[return-value]


def _validate_card(card: Any) -> None:
    errors = [e for validator in _schemas()[:2] for e in validator.iter_errors(card)]
    if errors:
        raise HTTPException(
            status_code=422,
            detail={"error": "invalid_agent_card", "message": errors[0].message},
        )


def _token_from_request(request: Request) -> str | None:
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    return token.strip() if scheme.lower() == "bearer" and token.strip() else None


def _jwks_url() -> str:
    direct = (os.getenv("A2A_REGISTRY_OIDC_JWKS_URL") or "").strip()
    if direct:
        url = direct
    else:
        discovery_url = (os.getenv("A2A_REGISTRY_OIDC_DISCOVERY_URL") or "").strip()
        if not discovery_url:
            raise HTTPException(503, "A2A registry OIDC verification is not configured")
        if urlparse(discovery_url).scheme not in {"http", "https"}:
            raise HTTPException(503, "A2A registry OIDC discovery URL must use HTTP(S)")
        import httpx

        try:
            response = httpx.get(discovery_url, timeout=5)
            response.raise_for_status()
            discovery = response.json()
            issuer = (os.getenv("A2A_REGISTRY_OIDC_ISSUER") or "").strip()
            if discovery.get("issuer") != issuer:
                raise ValueError("OIDC discovery issuer does not match configured issuer")
            url = discovery.get("jwks_uri", "")
        except Exception as exc:
            logger.warning("A2A registry OIDC discovery failed: %s", type(exc).__name__)
            raise HTTPException(503, "A2A registry identity provider is unavailable") from exc
    if urlparse(url).scheme not in {"http", "https"}:
        raise HTTPException(503, "A2A registry JWKS URL must use HTTP(S)")
    return url


@lru_cache(maxsize=4)
def _jwk_client(url: str):
    from jwt import PyJWKClient

    return PyJWKClient(url, cache_keys=True)


def _verify_registration_token(token: str) -> dict:
    issuer = (os.getenv("A2A_REGISTRY_OIDC_ISSUER") or "").strip()
    audience = (os.getenv("A2A_REGISTRY_OIDC_AUDIENCE") or "").strip()
    if not issuer or not audience:
        raise HTTPException(503, "A2A registry OIDC verification is not configured")
    try:
        key = _jwk_client(_jwks_url()).get_signing_key_from_jwt(token).key
        claims = jwt.decode(
            token,
            key,
            algorithms=["RS256", "ES256"],
            audience=audience,
            issuer=issuer,
            options={"require": ["exp"]},
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=401,
            detail="Missing or invalid bearer token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    claim_name = os.getenv("A2A_REGISTRY_CALLER_CLAIM", "repo")
    if not isinstance(claims.get(claim_name), str) or not claims[claim_name]:
        raise HTTPException(status_code=401, detail="Token has no repository identity claim")
    return claims


def _require_service_token(request: Request) -> None:
    expected = (os.getenv("A2A_REGISTRY_SERVICE_TOKEN") or "").strip()
    if not expected:
        raise HTTPException(503, "A2A registry read credential is not configured")
    presented = _token_from_request(request) or ""
    left = hashlib.sha256(presented.encode()).digest()
    right = hashlib.sha256(expected.encode()).digest()
    if not hmac.compare_digest(left, right):
        raise HTTPException(
            status_code=401,
            detail="Missing or invalid bearer token",
            headers={"WWW-Authenticate": "Bearer"},
        )


def _identity_matches(caller: str, tenant: str, repo: str) -> bool:
    """Bind registration to the token repo claim, accepting full or bare repo claims.

    Existing A2A claims use a bare repository name (e.g. ``FuzePlan``), while the
    registration schema carries ``owner/name`` for provenance. When the issuer emits
    the full owner/name form we require an exact match; with a bare claim we require
    both the tenant and repository basename to match it.
    """
    repo_name = repo.rsplit("/", 1)[-1]
    caller_name = caller.rsplit("/", 1)[-1]
    if tenant.casefold() != caller_name.casefold() or repo_name.casefold() != caller_name.casefold():
        return False
    return "/" not in caller or repo.casefold() == caller.casefold()


def _registration_error(body: dict) -> str | None:
    if not isinstance(body, dict):
        return "registration body must be an object"
    schema_errors = list(_schemas()[2].iter_errors(body))
    if schema_errors:
        return f"registration schema: {schema_errors[0].message}"
    tenant = body.get("tenant")
    serving = body.get("servingRoles")
    roles = body.get("roleDefinitions")
    authz = body.get("authz")
    if not isinstance(roles, dict) or not isinstance(authz, dict):
        return "roleDefinitions and authz are required"
    if not isinstance(serving, list) or not serving:
        return "servingRoles must be a non-empty array"
    if not set(serving).issubset(roles) or body.get("entryRole") not in roles:
        return "roleDefinitions must include entryRole and every serving role"
    policy_roles = authz.get("roles")
    if not isinstance(policy_roles, dict) or not set(serving).issubset(policy_roles):
        return "authz.roles must include every serving role"
    card = body.get("card")
    _validate_card(card)
    interfaces = card.get("supportedInterfaces", []) if isinstance(card, dict) else []
    if len(interfaces) != 1 or interfaces[0].get("tenant") != tenant:
        return "card interface tenant must equal registration tenant"
    interface_url = urlparse(interfaces[0].get("url", ""))
    interface_host = interface_url.hostname or ""
    if body.get("external", False):
        if interface_url.scheme != "https":
            return "external card interface must use HTTPS"
    elif interface_url.scheme not in {"http", "https"} or not (
        interface_host == "localhost"
        or interface_host.endswith(".svc")
        or interface_host.endswith(".svc.cluster.local")
    ):
        return "non-external card interface must be an in-cluster URL"
    if set(skill.get("id") for skill in card.get("skills", [])) != set(serving):
        return "card skills must match servingRoles"
    return None


def _json_value(value: Any) -> Any:
    if isinstance(value, str):
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return value
    return value


def _record(row: Any) -> dict:
    return {
        "tenant": row["tenant"],
        "repo": row["repo"],
        "ref": row["ref"],
        "entryRole": row["entry_role"],
        "servingRoles": list(row["serving_roles"]),
        "roleDefinitions": _json_value(row["role_definitions"]),
        "authz": _json_value(row["authz"]),
        "external": row["external"],
        "provider": _json_value(row["provider"]),
        "card": _json_value(row["card"]),
        "enabled": row["enabled"],
        "createdAt": row["created_at"].isoformat().replace("+00:00", "Z"),
        "updatedAt": row["updated_at"].isoformat().replace("+00:00", "Z"),
    }


@router.post("/register")
async def register_tenant(request: Request):
    token = _token_from_request(request)
    if not token:
        raise HTTPException(401, "Missing bearer token", headers={"WWW-Authenticate": "Bearer"})
    claims = _verify_registration_token(token)
    caller = claims[os.getenv("A2A_REGISTRY_CALLER_CLAIM", "repo")]
    try:
        body = await request.json()
    except Exception as exc:
        raise HTTPException(400, "Request body must be JSON") from exc
    if not isinstance(body, dict):
        raise HTTPException(422, "Registration body must be an object")
    if not _identity_matches(str(caller), str(body.get("tenant", "")), str(body.get("repo", ""))):
        raise HTTPException(403, "A consumer may register only its own tenant and repository")
    error = _registration_error(body)
    if error:
        raise HTTPException(422, error)

    provider = body.get("provider") or {}
    async with get_db_connection() as conn:
        row = await conn.fetchrow(
            """INSERT INTO a2a_tenants
                 (tenant, repo, ref, entry_role, serving_roles, role_definitions,
                  authz, external, provider, card, enabled)
               VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11)
               ON CONFLICT (tenant) DO UPDATE SET
                 repo = EXCLUDED.repo, ref = EXCLUDED.ref,
                 entry_role = EXCLUDED.entry_role, serving_roles = EXCLUDED.serving_roles,
                 role_definitions = EXCLUDED.role_definitions, authz = EXCLUDED.authz,
                 external = EXCLUDED.external, provider = EXCLUDED.provider,
                 card = EXCLUDED.card, enabled = EXCLUDED.enabled, updated_at = NOW()
               RETURNING *, (xmax = 0) AS created""",
            body["tenant"], body["repo"], body.get("ref", "main"), body["entryRole"],
            body["servingRoles"], body["roleDefinitions"], body["authz"],
            body.get("external", False), provider, body["card"], body.get("enabled", True),
        )
    created = bool(row["created"])
    return JSONResponse(
        status_code=201 if created else 200,
        content={"created": created, "record": _record(row)},
    )


@router.get("")
async def list_tenants(request: Request, enabled: bool | None = Query(default=None)):
    _require_service_token(request)
    where = "WHERE enabled = TRUE" if enabled is True else ""
    async with get_db_connection() as conn:
        rows = await conn.fetch(f"SELECT * FROM a2a_tenants {where} ORDER BY tenant")
    tenants = [_record(row) for row in rows]
    return {"tenants": tenants, "count": len(tenants)}


@router.get("/{tenant}")
async def get_tenant(tenant: str, request: Request):
    _require_service_token(request)
    async with get_db_connection() as conn:
        row = await conn.fetchrow("SELECT * FROM a2a_tenants WHERE tenant = $1", tenant)
    if row is None:
        raise HTTPException(404, "Unknown tenant")
    return _record(row)
