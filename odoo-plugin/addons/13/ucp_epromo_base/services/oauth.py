# -*- coding: utf-8 -*-
"""OAuth 2.0 (public/PKCE) + RFC 7591 dynamic client registration for ePromo UCP.

Pure functions over `requests`; no Odoo imports so this stays unit-testable.
"""
import base64
import hashlib
import logging
import secrets
import time
from urllib.parse import urlencode

import requests

from . import constants
from .errors import UcpError, page_instead_of_epromo

_logger = logging.getLogger(__name__)

TIMEOUT = 30


# --------------------------------------------------------------------------- #
# PKCE
# --------------------------------------------------------------------------- #
def generate_pkce():
    """Return (code_verifier, code_challenge) for PKCE S256 (RFC 7636)."""
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(64)).rstrip(b"=").decode("ascii")
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


def random_state():
    return secrets.token_urlsafe(32)


# --------------------------------------------------------------------------- #
# Discovery
# --------------------------------------------------------------------------- #
def discover_oauth_metadata(base_url):
    """GET the RFC 8414 authorization-server metadata."""
    url = base_url.rstrip("/") + constants.WELL_KNOWN_OAUTH
    return _get_json(url, "OAuth server metadata")


def discover_shopping_endpoint(base_url):
    """Resolve the REST base URL from the merchant's /.well-known/ucp profile.

    Per the UCP overview, the base URL MUST come from
    services["dev.ucp.shopping"][transport=rest].endpoint.
    """
    url = base_url.rstrip("/") + constants.WELL_KNOWN_UCP
    doc = _get_json(url, "UCP profile")
    services = (doc.get("ucp") or {}).get("services") or {}
    entries = services.get(constants.SHOPPING_SERVICE) or []
    for entry in entries:
        if entry.get("transport") == "rest" and entry.get("endpoint"):
            return entry["endpoint"].rstrip("/")
    raise UcpError("No dev.ucp.shopping REST endpoint in merchant profile", payload=doc)


# --------------------------------------------------------------------------- #
# Authorization code flow
#
# Note: this addon is a pure UCP *consumer*. It does NOT register clients.
# The `client_id` is provisioned out-of-band and entered in Settings; the flow
# below uses it as a public/PKCE client (no secret).
# --------------------------------------------------------------------------- #
def build_authorize_url(authorization_endpoint, client_id, redirect_uri, scope, code_challenge, state):
    params = {
        "response_type": "code",
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "scope": scope,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
        "state": state,
    }
    return authorization_endpoint + "?" + urlencode(params)


def exchange_code(token_endpoint, code, code_verifier, client_id, redirect_uri):
    data = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": redirect_uri,
        "code_verifier": code_verifier,
        "client_id": client_id,
    }
    return _token_request(token_endpoint, data, "authorization_code exchange")


def refresh_access_token(token_endpoint, refresh_token, client_id):
    data = {
        "grant_type": "refresh_token",
        "refresh_token": refresh_token,
        "client_id": client_id,
    }
    return _token_request(token_endpoint, data, "refresh_token")


def get_userinfo(userinfo_endpoint, access_token):
    """Fetch OIDC-style userinfo claims (sub, email, name, …)."""
    try:
        resp = requests.get(
            userinfo_endpoint,
            headers={"Authorization": "Bearer %s" % access_token, "Accept": "application/json"},
            timeout=TIMEOUT,
        )
    except requests.RequestException as exc:
        raise UcpError("userinfo request failed: %s" % exc)
    if resp.status_code != 200:
        raise UcpError("userinfo returned HTTP %s" % resp.status_code, status=resp.status_code)
    return resp.json()


def normalize_token_response(tok):
    """Add an absolute `expires_at` (unix seconds) alongside `expires_in`."""
    out = dict(tok)
    if tok.get("expires_in") is not None:
        out["expires_at"] = int(time.time()) + int(tok["expires_in"])
    return out


# --------------------------------------------------------------------------- #
# Internals
# --------------------------------------------------------------------------- #
def _token_request(token_endpoint, data, what):
    try:
        resp = requests.post(
            token_endpoint,
            data=data,  # application/x-www-form-urlencoded
            headers={"Accept": "application/json"},
            timeout=TIMEOUT,
        )
    except requests.RequestException as exc:
        raise UcpError("Token request (%s) failed: %s" % (what, exc))
    refused = page_instead_of_epromo(resp, "Token request (%s)" % what)
    if refused:
        raise refused
    if resp.status_code != 200:
        raise UcpError(
            "Token endpoint rejected %s (HTTP %s): %s" % (what, resp.status_code, resp.text[:500]),
            status=resp.status_code,
            payload=_safe_json(resp),
        )
    tok = resp.json()
    if not tok.get("access_token"):
        raise UcpError("Token response missing access_token", payload=tok)
    return normalize_token_response(tok)


def _get_json(url, what):
    try:
        resp = requests.get(url, headers={"Accept": "application/json"}, timeout=TIMEOUT)
    except requests.RequestException as exc:
        raise UcpError("Could not fetch %s: %s" % (what, exc))
    refused = page_instead_of_epromo(resp, what)
    if refused:
        raise refused
    if resp.status_code != 200:
        raise UcpError("%s unavailable (HTTP %s)" % (what, resp.status_code), status=resp.status_code)
    return resp.json()


def _safe_json(resp):
    try:
        return resp.json()
    except ValueError:
        return None
