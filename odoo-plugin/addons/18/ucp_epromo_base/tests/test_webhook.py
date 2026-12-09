# -*- coding: utf-8 -*-
import base64
import json
import time
from unittest.mock import patch
from urllib.parse import urlparse

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature

from odoo.tests import HttpCase, TransactionCase, tagged

from odoo.addons.ucp_epromo_base import compat
from odoo.addons.ucp_epromo_base.services import webhook_verify
from odoo.addons.ucp_epromo_base.services.webhook_verify import WebhookRejected

EPROMO = "https://ucp.epromo.lt"
AGENT = 'profile="%s/.well-known/ucp"' % EPROMO
COMPONENTS = '"@method" "@authority" "@path" "content-digest" "content-type" "ucp-agent" "idempotency-key"'


def _b64url(n):
    return base64.urlsafe_b64encode(n.to_bytes(32, "big")).rstrip(b"=").decode()


class Signer:
    """Signs a webhook the way ePromo does (RFC 9421, ES256, raw r||s)."""

    def __init__(self, kid="epromo-test"):
        self.kid = kid
        self.key = ec.generate_private_key(ec.SECP256R1())
        nums = self.key.public_key().public_numbers()
        self.jwk = {"kid": kid, "kty": "EC", "crv": "P-256", "alg": "ES256", "x": _b64url(nums.x), "y": _b64url(nums.y)}

    def headers(self, body, authority, path, event_id="evt_1", created=None, components=COMPONENTS, agent=AGENT):
        h = {
            "content-type": "application/json",
            "content-digest": webhook_verify.content_digest(body),
            "ucp-agent": agent,
            "idempotency-key": event_id,
            "webhook-id": event_id,
            "webhook-timestamp": str(int(time.time())),
        }
        params = '(%s);created=%d;keyid="%s"' % (components, created or int(time.time()), self.kid)
        names = [c.strip('"') for c in components.split()]
        base = webhook_verify.signature_base(names, params, "POST", authority, path, h)
        r, s = decode_dss_signature(self.key.sign(base.encode(), ec.ECDSA(hashes.SHA256())))
        h["signature-input"] = "sig1=" + params
        h["signature"] = "sig1=:%s:" % base64.b64encode(r.to_bytes(32, "big") + s.to_bytes(32, "big")).decode()
        return h


@tagged("post_install", "-at_install")
class TestWebhookVerify(TransactionCase):
    """Signature checks, independent of Odoo's HTTP layer."""

    def setUp(self):
        super().setUp()
        self.signer = Signer()
        self.body = json.dumps({"id": "o1", "event_id": "evt_1"}).encode()
        self.headers = self.signer.headers(self.body, "odoo.example", "/ucp/epromo/webhook")

    def _verify(self, body=None, headers=None, authority="odoo.example", path="/ucp/epromo/webhook", keys=None):
        return webhook_verify.verify("POST", authority, path, headers or self.headers, self.body if body is None else body,
                                     keys if keys is not None else [self.signer.jwk])

    def test_a_signed_webhook_verifies(self):
        self.assertEqual(self._verify(), "epromo-test")

    def test_a_changed_body_is_refused(self):
        with self.assertRaisesRegex(WebhookRejected, "Content-Digest"):
            self._verify(body=self.body.replace(b"o1", b"o2"))

    def test_a_changed_body_with_a_matching_digest_is_refused(self):
        body = self.body.replace(b"o1", b"o2")
        headers = dict(self.headers, **{"content-digest": webhook_verify.content_digest(body)})
        with self.assertRaisesRegex(WebhookRejected, "does not verify"):
            self._verify(body=body, headers=headers)

    def test_a_request_relayed_to_another_host_or_path_is_refused(self):
        with self.assertRaisesRegex(WebhookRejected, "does not verify"):
            self._verify(authority="evil.example")
        with self.assertRaisesRegex(WebhookRejected, "does not verify"):
            self._verify(path="/other")

    def test_a_signature_by_another_key_is_refused(self):
        other = Signer(kid="epromo-test")
        with self.assertRaisesRegex(WebhookRejected, "does not verify"):
            self._verify(keys=[other.jwk])

    def test_an_unknown_key_is_named(self):
        with self.assertRaisesRegex(WebhookRejected, "unknown key"):
            self._verify(keys=[])

    def test_a_stale_signature_is_refused(self):
        headers = self.signer.headers(self.body, "odoo.example", "/ucp/epromo/webhook", created=int(time.time()) - 3600)
        with self.assertRaisesRegex(WebhookRejected, "not fresh"):
            self._verify(headers=headers)

    def test_a_signature_that_skips_the_body_is_refused(self):
        headers = self.signer.headers(self.body, "odoo.example", "/ucp/epromo/webhook",
                                      components='"@method" "@authority" "@path" "ucp-agent"')
        with self.assertRaisesRegex(WebhookRejected, "does not cover"):
            self._verify(headers=headers)

    def test_an_unsigned_request_is_refused(self):
        headers = {k: v for k, v in self.headers.items() if not k.startswith("signature")}
        with self.assertRaisesRegex(WebhookRejected, "not signed"):
            self._verify(headers=headers)

    def test_the_agent_profile_is_read_from_ucp_agent(self):
        self.assertEqual(webhook_verify.agent_profile(AGENT), EPROMO + "/.well-known/ucp")
        self.assertIsNone(webhook_verify.agent_profile("nonsense"))


@tagged("post_install", "-at_install")
class TestWebhookEndpoint(HttpCase):
    """The endpoint end to end: only ePromo's signed requests get in, each event once."""

    def setUp(self):
        super().setUp()
        self.cfg = self.env["ucp.epromo.config"].get_singleton()
        self.cfg.base_url = EPROMO
        self.signer = Signer()
        Events = type(self.env["ucp.epromo.webhook.event"])
        patcher = patch.object(Events, "_business_keys", lambda *a, **kw: [self.signer.jwk])
        patcher.start()
        self.addCleanup(patcher.stop)

    def _post(self, order, event_id="evt_1", headers=None, body=None):
        body = body if body is not None else json.dumps(dict(order, event_id=event_id)).encode()
        url = compat.test_url(self) + "/ucp/epromo/webhook"
        h = headers or self.signer.headers(body, urlparse(url).netloc, "/ucp/epromo/webhook", event_id=event_id)
        return self.url_open(url, data=body, headers=h)

    def _events(self, event_id="evt_1"):
        return self.env["ucp.epromo.webhook.event"].search([("event_id", "=", event_id)])

    def test_a_signed_event_is_recorded_once(self):
        order = {"id": "o-1", "lt.epromo.order_number": "ULT1", "created_time": "2026-10-14T10:00:00Z"}
        self.assertEqual(self._post(order).status_code, 200)
        self.assertEqual(self._post(order).status_code, 200, "a redelivery is acknowledged")
        event = self._events()
        self.assertEqual(len(event), 1, "and applied once")
        self.assertEqual((event.order_id, event.order_number, event.state), ("o-1", "ULT1", "unknown"))

    def test_an_unsigned_or_tampered_request_is_refused(self):
        body = json.dumps({"id": "o-1", "event_id": "evt_1"}).encode()
        headers = self.signer.headers(body, urlparse(compat.test_url(self)).netloc, "/ucp/epromo/webhook")
        tampered = body.replace(b"o-1", b"o-2")
        self.assertEqual(self._post({}, body=tampered, headers=headers).status_code, 401)
        unsigned = {k: v for k, v in headers.items() if not k.startswith("signature")}
        self.assertEqual(self._post({}, body=body, headers=unsigned).status_code, 401)
        self.assertFalse(self._events())

    def test_a_sender_that_is_not_the_connected_epromo_is_refused(self):
        body = json.dumps({"id": "o-1", "event_id": "evt_1"}).encode()
        headers = self.signer.headers(body, urlparse(compat.test_url(self)).netloc, "/ucp/epromo/webhook",
                                      agent='profile="https://evil.example/.well-known/ucp"')
        self.assertEqual(self._post({}, body=body, headers=headers).status_code, 403)
        self.assertFalse(self._events())

    def test_the_event_id_must_match_webhook_id(self):
        body = json.dumps({"id": "o-1", "event_id": "evt_other"}).encode()
        headers = self.signer.headers(body, urlparse(compat.test_url(self)).netloc, "/ucp/epromo/webhook")
        self.assertEqual(self._post({}, body=body, headers=headers).status_code, 400)

    def test_the_profile_publishes_the_webhook_url_only_on_https(self):
        self.cfg.external_base_url = "http://localhost:8070"
        caps = self.url_open("/.well-known/ucp").json()["ucp"]["capabilities"]
        self.assertNotIn("config", caps["dev.ucp.shopping.order"][0])
        self.cfg.external_base_url = "https://odoo.example"
        caps = self.url_open("/.well-known/ucp").json()["ucp"]["capabilities"]
        self.assertEqual(caps["dev.ucp.shopping.order"][0]["config"]["webhook_url"],
                         "https://odoo.example/ucp/epromo/webhook")
