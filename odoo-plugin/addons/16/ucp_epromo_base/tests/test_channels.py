# -*- coding: utf-8 -*-
import datetime
import warnings
from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged

from odoo.addons.ucp_epromo_base import compat
from odoo.addons.ucp_epromo_base.services.client import UcpClient
from odoo.addons.ucp_epromo_base.services.errors import UcpError

from .test_client import FakeResponse, FakeSession

UNAVAILABLE = {"ucp": {"status": "error"}, "messages": [
    {"type": "error", "code": "epromo.context_unavailable", "content": "epromo.context_unavailable"}]}


class Listing:
    """A client whose channel list is `contexts`."""
    def __init__(self, contexts):
        self.contexts = contexts

    def list_contexts(self):
        return {"contexts": [{"id": c, "type": "b2b", "label": "Company — %s" % c} for c in self.contexts]}


@tagged("post_install", "-at_install")
class TestChannels(TransactionCase):
    """A channel ePromo stops listing for the login: flagged on sync, named when ePromo refuses it."""

    def setUp(self):
        super().setUp()
        self.account = self.env["ucp.epromo.account"].create({"name": "acc", "email": "buyer@example.com"})
        self.warehouse = self.env["stock.warehouse"].search([], limit=1)
        patcher = patch.object(type(self.account), "fetch_identity", lambda *a, **kw: {})
        patcher.start()
        self.addCleanup(patcher.stop)

    def _sync(self, *contexts):
        with patch.object(type(self.account), "get_client", lambda *a, **kw: Listing(contexts)):
            self.account.sync_contexts()
        return {c.context_id: c for c in self.account.context_ids}

    def test_a_403_names_the_reason_epromo_gave(self):
        client = UcpClient(endpoint="https://ucp.test", profile_url="https://odoo.test/.well-known/ucp",
                           epromo_root="https://ucp.test", access_token="t",
                           session=FakeSession(FakeResponse(403, UNAVAILABLE)))
        with self.assertRaises(UcpError) as cm:
            client.switch_context("b2b_1")
        self.assertEqual(cm.exception.status, 403)
        self.assertEqual(cm.exception.code, "epromo.context_unavailable")
        self.assertEqual(str(cm.exception), "Forbidden (403) — epromo.context_unavailable")

    def test_a_403_without_a_code_is_still_scope(self):
        client = UcpClient(endpoint="https://ucp.test", profile_url="https://odoo.test/.well-known/ucp",
                           epromo_root="https://ucp.test", access_token="t",
                           session=FakeSession(FakeResponse(403, {})))
        with self.assertRaises(UcpError) as cm:
            client.get_credit()
        self.assertEqual(str(cm.exception), "Forbidden (403) — insufficient scope")

    def test_a_channel_no_longer_listed_keeps_its_warehouse_and_is_flagged(self):
        ctx = self._sync("b2b_1", "b2b_2")
        ctx["b2b_1"].warehouse_id = self.warehouse
        self.assertTrue(all(c.is_available for c in ctx.values()))
        self.assertFalse(self.account.stale_binding_text)

        ctx = self._sync("b2b_2", "b2b_3")
        self.assertFalse(ctx["b2b_1"].is_available)
        self.assertEqual(ctx["b2b_1"].warehouse_id, self.warehouse)
        self.assertTrue(ctx["b2b_2"].is_available and ctx["b2b_3"].is_available)
        self.assertIn("Company — b2b_1", self.account.stale_binding_text)
        self.assertIn(self.warehouse.name, self.account.stale_binding_text)

        ctx = self._sync("b2b_1")
        self.assertTrue(ctx["b2b_1"].is_available)
        self.assertFalse(self.account.stale_binding_text)

    def test_settings_warn_about_a_warehouse_bound_to_an_unlisted_channel(self):
        ctx = self._sync("b2b_1")
        ctx["b2b_1"].warehouse_id = self.warehouse
        self._sync("b2b_2")
        self.account.write({"access_token": "t"})
        detail = self.env["res.config.settings"]._account_detail(self.account)
        self.assertIn("⚠ ePromo no longer offers “Company — b2b_1”", detail)

    def test_a_refused_switch_says_why_and_what_to_do(self):
        ctx = self._sync("b2b_1")["b2b_1"]
        ctx.warehouse_id = self.warehouse
        self.account.write({"access_token": "t", "token_expires_epoch": 2100000000})

        class Refusing:
            def switch_context(self, context_id):
                raise UcpError("Forbidden (403) — epromo.context_unavailable", status=403,
                               messages=UNAVAILABLE["messages"])
        cfg = self.env["ucp.epromo.config"].get_singleton()
        with patch.object(type(cfg), "get_client", lambda *a, **kw: Refusing()), \
                self.assertRaises(UserError) as cm:
            ctx.switch_to()
        msg = str(cm.exception)
        self.assertIn("ePromo no longer offers the channel “Company — b2b_1” to buyer@example.com", msg)
        self.assertIn("Sync contexts", msg)
        self.assertIn("the warehouse %s" % self.warehouse.name, msg)

    def test_token_expiry_reads_as_utc_without_a_deprecation_warning(self):
        self.account.token_expires_epoch = 1900000000
        with warnings.catch_warnings():
            warnings.simplefilter("error", DeprecationWarning)
            compat.invalidate(self.account, ["token_expires_at"])
            expires = self.account.token_expires_at
        self.assertEqual(expires, datetime.datetime(2030, 3, 17, 17, 46, 40))
