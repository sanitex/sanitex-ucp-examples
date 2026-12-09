# -*- coding: utf-8 -*-
"""Verifying ePromo's order webhooks (UCP order.md "Webhook Signature Verification").

ePromo signs every webhook with RFC 9421 HTTP Message Signatures (ES256) and a Content-Digest
(RFC 9530). A platform checks that the body matches its digest, that the signature covers the parts
that matter, that it is fresh, and that it verifies with a key ePromo publishes in the ``keys`` of its
own ``/.well-known/ucp``. Odoo-free so it can be tested on its own.
"""
import base64
import hashlib
import re
import time

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature

# What a webhook signature must cover: the request line and the body (order.md / signatures.md).
REQUIRED_COMPONENTS = ("@method", "@authority", "@path", "content-digest", "content-type")
MAX_SKEW_SECONDS = 300


class WebhookRejected(Exception):
    """The request is not a valid ePromo webhook; the message says why (safe to log)."""


def content_digest(body):
    return "sha-256=:%s:" % base64.b64encode(hashlib.sha256(body).digest()).decode()


def _member(header, label="sig1"):
    """The value of one member of an RFC 8941 dictionary header (``sig1=...``)."""
    match = re.search(r'(?:^|,\s*)%s=(.*?)(?=,\s*[a-z0-9*_-]+=|$)' % re.escape(label), header or "")
    return match.group(1).strip() if match else None


def parse_signature_input(value):
    """``("@method" "@path" ...);created=1;keyid="k"`` → (components, raw params, keyid, created)."""
    if not value or not value.startswith("("):
        raise WebhookRejected("Signature-Input is missing or malformed")
    close = value.index(")")
    components = re.findall(r'"([^"]+)"', value[1:close])
    keyid = re.search(r'keyid="([^"]+)"', value[close:])
    created = re.search(r";created=(\d+)", value[close:])
    if not keyid:
        raise WebhookRejected("Signature-Input has no keyid")
    return components, value, keyid.group(1), int(created.group(1)) if created else None


def signature_base(components, params, method, authority, path, headers):
    lines = []
    for name in components:
        if name == "@method":
            value = method.upper()
        elif name == "@authority":
            value = authority
        elif name == "@path":
            value = path
        elif name.startswith("@"):
            raise WebhookRejected("unsupported component %s" % name)
        else:
            value = headers.get(name.lower())
            if value is None:
                raise WebhookRejected("covered header %s is missing" % name)
        lines.append('"%s": %s' % (name, value))
    lines.append('"@signature-params": %s' % params)
    return "\n".join(lines)


def _b64url(value):
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def _public_key(jwk):
    if jwk.get("kty") != "EC" or jwk.get("crv") != "P-256":
        raise WebhookRejected("key %s is not an EC P-256 key" % jwk.get("kid"))
    numbers = ec.EllipticCurvePublicNumbers(
        int.from_bytes(_b64url(jwk["x"]), "big"), int.from_bytes(_b64url(jwk["y"]), "big"), ec.SECP256R1())
    return numbers.public_key()


def verify(method, authority, path, headers, body, keys, now=None, max_skew=MAX_SKEW_SECONDS):
    """Checks one webhook request. ``headers`` maps lower-case names to values, ``body`` is the raw
    bytes, ``keys`` the JWKs from ePromo's profile. Returns the key id it verified with, or raises
    :class:`WebhookRejected`."""
    if headers.get("content-digest") != content_digest(body):
        raise WebhookRejected("Content-Digest does not match the body")
    params = _member(headers.get("signature-input"))
    signature = _member(headers.get("signature"))
    if not params or not signature or not signature.startswith(":") or not signature.endswith(":"):
        raise WebhookRejected("the request is not signed")
    components, params, kid, created = parse_signature_input(params)
    missing = [c for c in REQUIRED_COMPONENTS if c not in components]
    if missing:
        raise WebhookRejected("the signature does not cover %s" % ", ".join(missing))
    if headers.get("ucp-agent") is not None and "ucp-agent" not in components:
        raise WebhookRejected("the signature does not cover ucp-agent")
    if created is None or abs((now or time.time()) - created) > max_skew:
        raise WebhookRejected("the signature is not fresh")
    jwk = next((k for k in keys or [] if k.get("kid") == kid), None)
    if jwk is None:
        raise WebhookRejected("unknown key %s" % kid)

    raw = base64.b64decode(signature[1:-1])
    if len(raw) != 64:
        raise WebhookRejected("not an ES256 signature")
    der = encode_dss_signature(int.from_bytes(raw[:32], "big"), int.from_bytes(raw[32:], "big"))
    base = signature_base(components, params, method, authority, path, headers)
    try:
        _public_key(jwk).verify(der, base.encode(), ec.ECDSA(hashes.SHA256()))
    except InvalidSignature:
        raise WebhookRejected("the signature does not verify")
    return kid


def agent_profile(ucp_agent):
    """The profile URL in a ``UCP-Agent: profile="..."`` header."""
    match = re.search(r'profile="([^"]+)"', ucp_agent or "")
    return match.group(1) if match else None
