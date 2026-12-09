# -*- coding: utf-8 -*-
import base64
import datetime
import hashlib
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

from odoo.exceptions import UserError
from odoo.tests import HttpCase, TransactionCase, tagged

from odoo.addons.ucp_epromo_base import compat
from odoo.addons.ucp_epromo_base.services import oauth
from odoo.addons.ucp_epromo_base.services.errors import UcpError

META = {"issuer": "https://ucp.test", "authorization_endpoint": "https://ucp.test/oauth/authorize",
        "token_endpoint": "https://ucp.test/oauth/token", "revocation_endpoint": "https://ucp.test/oauth/revoke",
        "userinfo_endpoint": "https://ucp.test/oauth/userinfo"}


def discovered(meta=META, shopping="https://ucp.test/ucp/v1"):
    """ePromo's discovery documents, without the network."""
    return [patch.object(oauth, "discover_oauth_metadata", lambda base_url: dict(meta)),
            patch.object(oauth, "discover_shopping_endpoint", lambda base_url: shopping)]


class Patched:
    def __init__(self, patches):
        self.patches = patches

    def __enter__(self):
        for p in self.patches:
            p.start()

    def __exit__(self, *exc):
        for p in reversed(self.patches):
            p.stop()


@tagged("post_install", "-at_install")
class TestSettings(TransactionCase):
    """Settings ▸ ePromo: Save, Validate, Connect, and the job that clears old sign-in requests."""

    def setUp(self):
        super().setUp()
        self.cfg = self.env["ucp.epromo.config"].get_singleton()
        self.cfg.write({"issuer": False, "authorization_endpoint": False, "token_endpoint": False,
                        "shopping_endpoint": False})

    def _settings(self, **vals):
        values = {"ucp_base_url": "https://ucp.test", "ucp_external_base_url": "https://odoo.test",
                  "ucp_client_id": "client-1"}
        values.update(vals)
        return self.env["res.config.settings"].create(values)

    def test_save_writes_the_epromo_settings(self):
        vendor = self.env["res.partner"].create({"name": "ePromo (test)"})
        self._settings(ucp_auto_vendor_bill=True, ucp_vendor_partner_id=vendor.id).execute()
        self.assertEqual((self.cfg.base_url, self.cfg.client_id, self.cfg.auto_create_vendor_bill,
                          self.cfg.vendor_partner_id), ("https://ucp.test", "client-1", True, vendor))
        self.assertEqual(self.cfg.redirect_uri, "https://odoo.test/ucp/epromo/callback")
        self.assertEqual(self.env["res.config.settings"].create({}).ucp_client_id, "client-1",
                         "the settings page shows what was saved")

    def test_connect_sends_the_browser_to_epromo_s_sign_in(self):
        with Patched(discovered()):
            action = self._settings().action_ucp_connect()
        self.assertEqual(action["type"], "ir.actions.act_url")
        url = urlparse(action["url"])
        query = {k: v[0] for k, v in parse_qs(url.query).items()}
        self.assertEqual("%s://%s%s" % (url.scheme, url.netloc, url.path), META["authorization_endpoint"])
        self.assertEqual((query["client_id"], query["redirect_uri"], query["code_challenge_method"], query["response_type"]),
                         ("client-1", "https://odoo.test/ucp/epromo/callback", "S256", "code"))
        flow = self.env["ucp.epromo.oauth.flow"].search([("state", "=", query["state"])])
        self.assertEqual(len(flow), 1, "the request is remembered for the callback")
        challenge = base64.urlsafe_b64encode(hashlib.sha256(flow.code_verifier.encode()).digest()).rstrip(b"=")
        self.assertEqual(challenge.decode(), query["code_challenge"], "PKCE: the challenge is the remembered verifier's")
        self.assertEqual(self.cfg.token_endpoint, META["token_endpoint"], "Connect discovers ePromo first")

    def test_connect_without_a_client_id_says_what_to_do(self):
        with Patched(discovered()), self.assertRaisesRegex(UserError, "client_id"):
            self._settings(ucp_client_id=False).action_ucp_connect()

    def test_a_second_connect_reuses_the_account(self):
        with Patched(discovered()):
            self._settings().action_ucp_connect()
            self._settings().action_ucp_connect()
        self.assertEqual(self.env["ucp.epromo.account"].search_count([]), 1)

    def test_validate_reports_each_check(self):
        class Served:
            status_code = 200

            def json(self):
                return {"ucp": {}}
        with Patched(discovered()), patch("requests.get", lambda *a, **kw: Served()):
            action = self._settings().action_ucp_validate()
        params = action["params"]
        self.assertEqual((params["title"], params["type"]), ("ePromo settings OK", "success"))
        self.assertEqual(params["message"].count("✓"), 3)

    def test_validate_names_what_fails(self):
        def refused(base_url):
            raise UcpError("HTTP 404")
        with patch.object(oauth, "discover_oauth_metadata", refused), \
                patch("requests.get", lambda *a, **kw: (_ for _ in ()).throw(OSError("refused"))):
            action = self._settings(ucp_client_id=False).action_ucp_validate()
        params = action["params"]
        self.assertEqual((params["title"], params["type"]), ("ePromo settings need attention", "warning"))
        self.assertIn("✗ client_id is missing", params["message"])
        self.assertIn("✗ ePromo discovery failed", params["message"])
        self.assertIn("✗ /.well-known/ucp is not being served", params["message"])

    def test_discovery_failure_is_said_plainly(self):
        def refused(base_url):
            raise UcpError("HTTP 404")
        with patch.object(oauth, "discover_oauth_metadata", refused), \
                self.assertRaisesRegex(UserError, "Discovery failed: HTTP 404"):
            self.cfg.action_discover()

    def test_old_and_used_sign_in_requests_are_cleared(self):
        Flow = self.env["ucp.epromo.oauth.flow"]
        account = self.env["ucp.epromo.account"].create({"name": "acc"})
        fresh = Flow.create({"state": "s1", "code_verifier": "v", "account_id": account.id})
        used = Flow.create({"state": "s2", "code_verifier": "v", "account_id": account.id, "used": True})
        old = Flow.create({"state": "s3", "code_verifier": "v", "account_id": account.id})
        self.env.cr.execute("UPDATE ucp_epromo_oauth_flow SET create_date = %s WHERE id = %s",
                            (datetime.datetime.now() - datetime.timedelta(hours=2), old.id))
        compat.invalidate(old, ["create_date"])
        cron = self.env.ref("ucp_epromo_base.ir_cron_ucp_gc_flows")
        self.assertTrue(cron.active)
        cron.ir_actions_server_id.run()
        self.assertEqual((Flow.search([("id", "in", (fresh | used | old).ids)])), fresh)


@tagged("post_install", "-at_install")
class TestSignInCallback(HttpCase):
    """/ucp/epromo/callback: where ePromo sends the browser back after sign-in."""

    def setUp(self):
        super().setUp()
        cfg = self.env["ucp.epromo.config"].get_singleton()
        cfg.write(dict(client_id="client-1", base_url="https://ucp.test", external_base_url="https://odoo.test",
                       shopping_endpoint="https://ucp.test/ucp/v1",
                       **{k: v for k, v in META.items() if k != "revocation_endpoint"}))
        self.account = self.env["ucp.epromo.account"].create({"name": "acc"})
        self.flow = self.env["ucp.epromo.oauth.flow"].create(
            {"state": "state-1", "code_verifier": "verifier-1", "account_id": self.account.id})
        self.exchanged = []
        tokens = {"access_token": "at-1", "refresh_token": "rt-1", "expires_at": 1900000000, "scope": "ucp"}

        def exchange(token_endpoint, code, verifier, client_id, redirect_uri):
            self.exchanged.append((token_endpoint, code, verifier, client_id, redirect_uri))
            return tokens
        for p in (patch.object(oauth, "exchange_code", exchange),
                  patch.object(type(self.account), "sync_contexts", lambda *a, **kw: None)):
            p.start()
            self.addCleanup(p.stop)

    def _get(self, **params):
        query = "&".join("%s=%s" % kv for kv in params.items())
        return self.opener.get(compat.test_url(self) + "/ucp/epromo/callback?" + query,
                               allow_redirects=False, timeout=30)

    def test_a_signed_in_manager_comes_back_linked(self):
        self.authenticate("admin", "admin")
        response = self._get(state="state-1", code="code-1", iss="https://ucp.test")
        self.assertIn(response.status_code, (302, 303))
        self.assertIn("model=ucp.epromo.account", response.headers["Location"])
        self.assertEqual(self.exchanged, [("https://ucp.test/oauth/token", "code-1", "verifier-1", "client-1",
                                           "https://odoo.test/ucp/epromo/callback")])
        compat.invalidate(self.account, None)
        compat.invalidate(self.flow, None)
        self.assertTrue(self.account.linked)
        self.assertTrue(self.flow.used)

    def test_the_same_answer_is_not_used_twice(self):
        self.authenticate("admin", "admin")
        self._get(state="state-1", code="code-1")
        response = self._get(state="state-1", code="code-1")
        self.assertIn("Unknown or expired request", response.text)
        self.assertEqual(len(self.exchanged), 1)

    def test_an_answer_from_another_issuer_is_refused(self):
        self.authenticate("admin", "admin")
        response = self._get(state="state-1", code="code-1", iss="https://evil.test")
        self.assertIn("Issuer mismatch", response.text)
        self.assertEqual(self.exchanged, [])

    def test_a_refused_sign_in_is_shown(self):
        self.authenticate("admin", "admin")
        response = self._get(error="access_denied", error_description="The user said no")
        self.assertIn("Linking failed", response.text)
        self.assertIn("The user said no", response.text)

    def test_someone_not_signed_in_to_odoo_is_sent_to_the_login(self):
        response = self._get(state="state-1", code="code-1")
        self.assertIn(response.status_code, (302, 303))
        self.assertIn("/web/login", response.headers["Location"])
        self.assertEqual(self.exchanged, [])
