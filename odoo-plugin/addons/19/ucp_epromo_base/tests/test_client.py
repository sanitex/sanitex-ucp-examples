# -*- coding: utf-8 -*-
import base64
import hashlib
import json
import time
from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged

from odoo.addons.ucp_epromo_base.models import ucp_utils
from odoo.addons.ucp_epromo_base.services import constants, oauth
from odoo.addons.ucp_epromo_base.services.client import UcpClient
from odoo.addons.ucp_epromo_base.services.errors import UcpError


class FakeResponse:
    def __init__(self, status_code=200, body=None):
        self.status_code = status_code
        self._body = {} if body is None else body
        self.text = json.dumps(self._body)

    def json(self):
        return self._body


class FakeSession:
    def __init__(self, response):
        self.response = response
        self.calls = []

    def request(self, method, url, data=None, headers=None, timeout=None, allow_redirects=True):
        self.calls.append({
            "method": method, "url": url, "data": data,
            "headers": headers, "allow_redirects": allow_redirects,
        })
        return self.response


class RoutingSession:
    """Answers each request from the first route whose (method, url suffix) matches."""
    def __init__(self, routes):
        self.routes = routes
        self.calls = []

    def request(self, method, url, data=None, headers=None, timeout=None, allow_redirects=True):
        self.calls.append({"method": method, "url": url,
                           "body": json.loads(data) if data else None})
        for (m, suffix), response in self.routes.items():
            if m == method and url.split("?")[0].endswith(suffix):
                return response
        raise AssertionError("unexpected request %s %s" % (method, url))


@tagged("post_install", "-at_install")
class TestUcpClient(TransactionCase):

    def _client(self, response):
        sess = FakeSession(response)
        client = UcpClient(
            endpoint="https://ucp.epromo.lt",
            profile_url="http://localhost:8069/.well-known/ucp",
            epromo_root="https://ucp.epromo.lt",
            access_token="tok123",
            session=sess,
        )
        return client, sess

    # ---- headers -------------------------------------------------------- #
    def test_required_headers_on_search(self):
        resp = FakeResponse(200, {"ucp": {"version": constants.UCP_VERSION, "status": "success"},
                                  "products": []})
        client, sess = self._client(resp)
        client.catalog_search(query="sugar")
        h = sess.calls[0]["headers"]
        self.assertEqual(h[constants.HDR_UCP_AGENT],
                         'profile="http://localhost:8069/.well-known/ucp"')
        self.assertIn(constants.HDR_REQUEST_ID, h)
        self.assertEqual(h[constants.HDR_AUTHORIZATION], "Bearer tok123")
        # search is not a mutation -> no idempotency key
        self.assertNotIn(constants.HDR_IDEMPOTENCY, h)

    def test_lookup_of_many_ids_goes_in_batches_and_merges(self):
        n = constants.CATALOG_LOOKUP_MAX_IDS * 2 + 5
        ids = ["TEST-%d" % i for i in range(n)] + ["TEST-0"]   # a repeat is sent once
        batches = []

        class BatchSession:
            def request(self, method, url, data=None, headers=None, timeout=None, allow_redirects=True):
                sent = json.loads(data)["ids"]
                batches.append(sent)
                return FakeResponse(200, {"ucp": {"version": constants.UCP_VERSION, "status": "success"},
                                          "products": [{"id": i} for i in sent]})

        client = UcpClient(endpoint="https://ucp.epromo.lt", profile_url="http://localhost:8069/.well-known/ucp",
                           epromo_root="https://ucp.epromo.lt", access_token="tok123", session=BatchSession())
        data = client.catalog_lookup(ids)

        self.assertEqual([len(b) for b in batches],
                         [constants.CATALOG_LOOKUP_MAX_IDS, constants.CATALOG_LOOKUP_MAX_IDS, 5])
        self.assertEqual([p["id"] for p in data["products"]], ids[:-1])

    def test_idempotency_key_on_mutations(self):
        resp = FakeResponse(200, {"ucp": {"version": constants.UCP_VERSION},
                                  "id": "cart_1", "line_items": [], "currency": "EUR", "totals": []})
        client, sess = self._client(resp)
        client.create_cart([{"item": {"id": "SKU1"}, "quantity": 2}])
        self.assertIn(constants.HDR_IDEMPOTENCY, sess.calls[0]["headers"])
        self.assertEqual(sess.calls[0]["headers"]["Content-Type"], "application/json")

    # ---- envelope / errors --------------------------------------------- #
    def test_error_envelope_raises(self):
        resp = FakeResponse(200, {"ucp": {"version": constants.UCP_VERSION, "status": "error"},
                                  "messages": [{"type": "error", "content": "boom"}]})
        client, _ = self._client(resp)
        with self.assertRaises(UcpError):
            client.catalog_search(query="x")

    def test_http_error_carries_status(self):
        resp = FakeResponse(422, {"messages": [{"type": "error", "content": "version_unsupported"}]})
        client, _ = self._client(resp)
        with self.assertRaises(UcpError) as cm:
            client.get_order("o1")
        self.assertEqual(cm.exception.status, 422)

    def test_a_firewall_page_is_said_plainly_not_shown(self):
        class Page:
            status_code = 403
            headers = {"Content-Type": "text/html; charset=UTF-8", "CF-RAY": "a59c37206dd93ed8-BCN"}
            text = "<!doctype html><html><title>Prieiga uždrausta</title></html>"

            def json(self):
                raise ValueError("not JSON")
        client, _ = self._client(Page())
        with self.assertRaises(UcpError) as cm:
            client.get_order("o1")
        message = str(cm.exception)
        self.assertIn("a firewall in front of ePromo refused", message)
        self.assertIn("Cloudflare Ray ID a59c37206dd93ed8-BCN", message)
        self.assertNotIn("<", message)
        self.assertEqual(cm.exception.status, 403)
        with patch("requests.post", lambda *a, **kw: Page()), self.assertRaises(UcpError) as cm:
            oauth.refresh_access_token("https://ucp.test/oauth/token", "rt", "client")
        self.assertIn("Token request (refresh_token): ePromo's address answered HTTP 403 with a web page", str(cm.exception))
        self.assertNotIn("invalid_grant", str(cm.exception), "the session is kept: it was not ePromo that refused")

    # ---- PKCE ----------------------------------------------------------- #
    def test_pkce_s256_challenge(self):
        verifier, challenge = oauth.generate_pkce()
        expected = base64.urlsafe_b64encode(
            hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")
        self.assertEqual(challenge, expected)
        self.assertNotIn("=", challenge)  # base64url, unpadded

    # ---- credit payment ------------------------------------------------- #
    def test_credit_payment_payload(self):
        checkout = {"payment": {"instruments": [
            {"id": "inst_credit", "handler_id": "epromo-credit-account", "type": "credit_account"}]}}
        payment = self.env["ucp.epromo.context"]._credit_payment(checkout)
        inst = payment["instruments"][0]
        self.assertEqual(inst["id"], "inst_credit")
        self.assertEqual(inst["handler_id"], constants.CREDIT_HANDLER_ID)
        self.assertEqual(inst["type"], constants.CREDIT_INSTRUMENT_TYPE)
        self.assertTrue(inst["selected"])

    # ---- fulfillment / delivery-date selection ------------------------- #
    def test_select_earliest_fulfillment_option(self):
        Ctx = self.env["ucp.epromo.context"]
        checkout = {"fulfillment": {"methods": [{
            "id": "m1",
            "destinations": [{"id": "d1"}],
            "groups": [{"id": "g1", "options": [
                {"id": "o_late", "earliest_fulfillment_time": "2026-07-10T09:00:00Z"},
                {"id": "o_early", "earliest_fulfillment_time": "2026-07-05T09:00:00Z"},
            ]}],
        }]}}
        chosen = Ctx._select_fulfillment(checkout, pick_earliest=True)
        method = chosen["patch"]["fulfillment"]["methods"][0]
        self.assertEqual(method["groups"][0]["selected_option_id"], "o_early")
        self.assertEqual(method["selected_destination_id"], "d1")
        self.assertTrue(chosen["earliest"])

    # ---- context switch 303 -------------------------------------------- #
    def test_switch_context_303_not_followed(self):
        resp = FakeResponse(303, {"redirect_to": "https://ucp.epromo.lt/consent"})
        client, sess = self._client(resp)
        payload, status = client.switch_context("ctx_chan_1")
        self.assertEqual(status, 303)
        self.assertEqual(payload["redirect_to"], "https://ucp.epromo.lt/consent")
        self.assertFalse(sess.calls[0]["allow_redirects"])

    def test_buyer_slot_overrides_preselected(self):
        # ePromo pre-selects a slot on every group; the buyer's choice must still be sent.
        Ctx = self.env["ucp.epromo.context"]
        checkout = {"fulfillment": {"methods": [{
            "id": "m1",
            "groups": [{"id": "g1", "selected_option_id": "o_early", "options": [
                {"id": "o_early", "earliest_fulfillment_time": "2026-07-05T09:00:00Z"},
                {"id": "o_late", "earliest_fulfillment_time": "2026-07-10T09:00:00Z"},
            ]}],
        }]}}
        chosen = Ctx._select_fulfillment(checkout, target_time="2026-07-10T09:00:00Z")
        group = chosen["patch"]["fulfillment"]["methods"][0]["groups"][0]
        self.assertEqual(group["selected_option_id"], "o_late")
        self.assertEqual(chosen["earliest"].day, 10)

    def test_preselected_slot_kept_without_choice(self):
        Ctx = self.env["ucp.epromo.context"]
        checkout = {"fulfillment": {"methods": [{
            "id": "m1",
            "groups": [{"id": "g1", "selected_option_id": "o_late", "options": [
                {"id": "o_early", "earliest_fulfillment_time": "2026-07-05T09:00:00Z"},
                {"id": "o_late", "earliest_fulfillment_time": "2026-07-10T09:00:00Z",
                 "description": "Cutoff 14:00"},
            ]}],
        }]}}
        chosen = Ctx._select_fulfillment(checkout)
        self.assertIsNone(chosen["patch"])
        self.assertEqual(chosen["earliest"].day, 10)
        self.assertEqual(chosen["desc"], "Cutoff 14:00")

    # ---- one token chain per login -------------------------------------- #
    def _account_with_contexts(self):
        account = self.env["ucp.epromo.account"].create({"name": "acc"})
        account.sudo().write({"access_token": "acc_at", "refresh_token": "acc_rt",
                              "token_expires_epoch": int(time.time()) + 3600})
        Ctx = self.env["ucp.epromo.context"]
        ctx1 = Ctx.create({"account_id": account.id, "context_id": "c1",
                           "context_type": "b2b", "is_current": True})
        ctx2 = Ctx.create({"account_id": account.id, "context_id": "c2", "context_type": "b2b"})
        return account, ctx1, ctx2

    def _patch_client(self, session):
        def get_client(cfg, access_token=None):
            return UcpClient(endpoint="https://ucp.epromo.lt",
                             profile_url="http://localhost:8069/.well-known/ucp",
                             epromo_root="https://ucp.epromo.lt",
                             access_token=access_token, session=session)
        return patch.object(type(self.env["ucp.epromo.config"]), "get_client", get_client)

    def test_switch_moves_the_account_chain(self):
        # switch-context spends the account's refresh token; the rotated set must replace
        # it on the account, or the next refresh is a replay that revokes the chain.
        account, ctx1, ctx2 = self._account_with_contexts()
        sess = RoutingSession({("POST", constants.PATH_SWITCH_CONTEXT): FakeResponse(200, {
            "access_token": "c2_at", "refresh_token": "c2_rt", "expires_in": 3600})})
        with self._patch_client(sess):
            ctx2.switch_to()
            self.assertEqual(account.sudo().refresh_token, "c2_rt")
            self.assertEqual(account.sudo().access_token, "c2_at")
            self.assertTrue(ctx2.is_current)
            self.assertFalse(ctx1.is_current)
            self.assertEqual(sess.calls[0]["body"], {"context_id": "c2"})
            # Already current: no second switch, and the client carries the account token.
            client = ctx2.get_client()
        self.assertEqual(len(sess.calls), 1)
        self.assertEqual(client.access_token, "c2_at")

    def test_switch_consent_url_is_absolute(self):
        account, ctx1, ctx2 = self._account_with_contexts()
        sess = RoutingSession({("POST", constants.PATH_SWITCH_CONTEXT): FakeResponse(
            303, {"redirect_to": "/Identity/ConsentContext?token=t"})})
        with self._patch_client(sess):
            res = ctx2.switch_to()
        self.assertTrue(res["consent_required"])
        self.assertEqual(res["redirect_to"],
                         "https://ucp.epromo.lt/Identity/ConsentContext?token=t")
        self.assertEqual(account.sudo().refresh_token, "acc_rt")
        self.assertTrue(ctx1.is_current)

    # ---- credit --------------------------------------------------------- #
    def _order_routes(self, credit, ordered_qty=1, cart_messages=None, order_totals=None):
        checkout = {"id": "chk_1", "currency": "EUR",
                    "line_items": [{"id": "li_SKU1", "item": {"id": "SKU1"}, "quantity": ordered_qty}],
                    "totals": [{"type": "total", "amount": 5000}],
                    "payment": {"instruments": [{"id": "inst_credit",
                                                 "handler_id": "epromo-credit-account"}]}}
        return RoutingSession({
            ("POST", "/carts"): FakeResponse(200, {"id": "cart_1"}),
            ("PUT", "/carts/cart_1"): FakeResponse(200, {"id": "cart_1", "messages": cart_messages or []}),
            ("POST", "/checkout-sessions"): FakeResponse(200, checkout),
            ("GET", constants.PATH_ACCOUNT_CREDIT): FakeResponse(200, credit),
            ("POST", "/checkout-sessions/chk_1/complete"): FakeResponse(200, {
                "id": "chk_1", "status": "completed", "order": {"id": "ord_1"}}),
            ("GET", "/orders/ord_1"): FakeResponse(200, {"id": "ord_1",
                                                         "totals": order_totals or []}),
        })

    def test_debt_cover_fee_read_from_order_not_percent(self):
        # A debt-cover percent alone charges nothing; only the fee ePromo booked counts.
        _, ctx1, _ = self._account_with_contexts()
        credit = {"credit_remaining": {"amount": 100000, "currency": "EUR"},
                  "credit_blocked": False, "debt_cover_percent": 30.0}
        sess = self._order_routes(credit, order_totals=[{"type": "total", "amount": 5000}])
        with self._patch_client(sess):
            result = ctx1.place_credit_order([{"item": {"id": "SKU1"}, "quantity": 1}])
        self.assertEqual(result["debt_cover_cents"], 0)

        sess = self._order_routes(credit, order_totals=[
            {"type": "lt.epromo.debt_cover_fee", "amount": 1500},
            {"type": "total", "amount": 6500}])
        with self._patch_client(sess):
            result = ctx1.place_credit_order([{"item": {"id": "SKU1"}, "quantity": 1}])
        self.assertEqual(result["debt_cover_cents"], 1500)

    def test_unlimited_credit_places_order(self):
        # No ERP limit reads as 0/0 with credit_unlimited — it must not block the order.
        _, ctx1, _ = self._account_with_contexts()
        zero = {"amount": 0, "currency": "EUR"}
        sess = self._order_routes({
            "credit_limit": zero, "credit_balance": zero, "credit_remaining": zero,
            "credit_blocked": False, "credit_unlimited": True, "debt_cover_percent": 0})
        with self._patch_client(sess):
            result = ctx1.place_credit_order([{"item": {"id": "SKU1"}, "quantity": 1}])
        self.assertEqual(result["order_id"], "ord_1")

    def test_vat_rate_is_read_from_lines_and_variants(self):
        self.assertEqual(ucp_utils.vat_rate({"lt.epromo.vat_rate": 9.0}), 9.0)
        self.assertEqual(ucp_utils.vat_rate({"lt.officeday.vat_rate": 21}), 21.0)
        self.assertEqual(ucp_utils.vat_rate({"lt.epromo.vat_rate": 0}), 0.0)
        self.assertEqual(ucp_utils.vat_rate({"metadata": {"vat_rate": 25.5}}), 25.5)
        self.assertIsNone(ucp_utils.vat_rate({"metadata": {}}))

    def test_order_number_comes_from_the_order_or_the_confirmation(self):
        _, ctx1, _ = self._account_with_contexts()
        sess = self._order_routes(self._UNLIMITED)
        sess.routes[("GET", "/orders/ord_1")] = FakeResponse(
            200, {"id": "ord_1", "lt.epromo.order_number": "ULT00020642"})
        with self._patch_client(sess):
            result = ctx1.place_credit_order([{"item": {"id": "SKU1"}, "quantity": 1}])
        self.assertEqual(result["order_number"], "ULT00020642")

        sess = self._order_routes(self._UNLIMITED)
        sess.routes[("POST", "/checkout-sessions/chk_1/complete")] = FakeResponse(200, {
            "id": "chk_1", "status": "completed",
            "order": {"id": "ord_1", "lt.epromo.order_number": "ULT00020643"}})
        sess.routes[("GET", "/orders/ord_1")] = FakeResponse(404, {})
        with self._patch_client(sess):
            result = ctx1.place_credit_order([{"item": {"id": "SKU1"}, "quantity": 1}])
        self.assertEqual(result["order_number"], "ULT00020643")

    def test_limited_credit_still_blocks(self):
        _, ctx1, _ = self._account_with_contexts()
        sess = self._order_routes({
            "credit_remaining": {"amount": 1000, "currency": "EUR"},
            "credit_blocked": False, "credit_unlimited": False})
        with self._patch_client(sess), self.assertRaises(UserError):
            ctx1.place_credit_order([{"item": {"id": "SKU1"}, "quantity": 1}])
        self.assertFalse(any(c["url"].endswith("/complete") for c in sess.calls))

    # ---- quantities the merchant changed are never placed silently ---- #
    _UNLIMITED = {"credit_blocked": False, "credit_unlimited": True,
                  "credit_remaining": {"amount": 0, "currency": "EUR"}}
    _RAISED = [{"type": "warning", "code": "quantity_adjusted",
                "path": "$.line_items[?(@.id=='li_SKU1')].quantity",
                "content": "Quantity adjusted: \"Cola\" (SKU1) is sold (in a minimum quantity of 24, "
                           "in multiples of 24); requested 12, set to 24."}]

    def test_changed_quantity_blocks_placement(self):
        _, ctx1, _ = self._account_with_contexts()
        sess = self._order_routes(self._UNLIMITED, ordered_qty=24, cart_messages=self._RAISED)
        with self._patch_client(sess), self.assertRaises(UserError) as err:
            ctx1.place_credit_order([{"item": {"id": "SKU1"}, "quantity": 12}])
        self.assertIn("SKU1: 12 → 24", str(err.exception))
        self.assertIn("multiples of 24", str(err.exception))
        self.assertFalse(any(c["url"].endswith("/complete") for c in sess.calls))

    def test_accepted_adjustments_place_the_order(self):
        _, ctx1, _ = self._account_with_contexts()
        sess = self._order_routes(self._UNLIMITED, ordered_qty=24, cart_messages=self._RAISED)
        with self._patch_client(sess):
            result = ctx1.place_credit_order([{"item": {"id": "SKU1"}, "quantity": 12}],
                                             accept_adjustments=True)
        self.assertEqual(result["order_id"], "ord_1")

    def test_quote_reports_adjustments_with_the_merchants_note(self):
        _, ctx1, _ = self._account_with_contexts()
        sess = self._order_routes(self._UNLIMITED, ordered_qty=24, cart_messages=self._RAISED)
        with self._patch_client(sess):
            quote = ctx1.quote_credit_order([{"item": {"id": "SKU1"}, "quantity": 12}])
        [adj] = quote["adjustments"]
        self.assertEqual((adj["requested"], adj["quantity"]), (12, 24))
        self.assertIn("minimum quantity of 24", adj["note"])

    def test_a_dropped_line_is_an_adjustment_to_zero(self):
        adj = type(self.env["ucp.epromo.context"])._line_adjustments(
            [{"item": {"id": "A"}, "quantity": 12}, {"item": {"id": "B"}, "quantity": 2}],
            {"line_items": [{"item": {"id": "B"}, "quantity": 2}]},
            [{"type": "error", "code": "out_of_stock", "content": "\"Cola\" (A) cannot be ordered: only 1 left"}])
        self.assertEqual([(a["item_id"], a["quantity"]) for a in adj], [("A", 0)])
        self.assertIn("only 1 left", adj[0]["note"])

    def test_buyable_quantity_rounds_up_to_the_selling_rule(self):
        pm = self.env["ucp.epromo.product"].new({"minimum_quantity": 24, "quantity_increment": 24})
        self.assertEqual([pm.buyable_quantity(q) for q in (1, 12, 24, 25, 49)], [24, 24, 24, 48, 72])
        nines = self.env["ucp.epromo.product"].new({"quantity_increment": 9})
        self.assertEqual(nines.buyable_quantity(15), 18)

    def test_a_minimum_off_its_step_is_bought_from_the_minimum(self):
        # ePromo sells 3 by 2 as 3, 5, 7 and refuses 4.
        pm = self.env["ucp.epromo.product"].new({"minimum_quantity": 3, "quantity_increment": 2})
        self.assertEqual(pm.ordering_minimum(), 3)
        self.assertEqual([pm.buyable_quantity(q) for q in (1, 3, 4, 5, 6)], [3, 3, 5, 5, 7])
        self.assertEqual(pm.rule_text(), "from 3 in steps of 2")
        on_step = self.env["ucp.epromo.product"].new({"minimum_quantity": 6, "quantity_increment": 3})
        self.assertEqual([on_step.buyable_quantity(q) for q in (1, 7)], [6, 9])
        below_step = self.env["ucp.epromo.product"].new({"minimum_quantity": 2, "quantity_increment": 3})
        self.assertEqual(below_step.buyable_quantity(1), 3)
        self.assertEqual(ucp_utils.step_offset(7.5, 2.5), 0)

    def test_an_error_shows_epromos_messages_not_the_raw_reply(self):
        exc = UcpError('UCP call failed (HTTP 422): {"ucp":{"status":"error"},"messages":[...]}', status=422,
                       messages=[{"code": "lt.epromo.stale_checkout", "content": "U1 is gone."},
                                 {"content": "U1 is gone."}])
        self.assertEqual(ucp_utils.fmt_error(exc), "U1 is gone.")
        self.assertEqual(ucp_utils.fmt_error(UcpError("Connection timed out")), "Connection timed out")

    def test_a_fractional_step_is_bought_in_its_smallest_whole_multiple(self):
        bag = self.env["ucp.epromo.product"].new({"minimum_quantity": 2.5, "quantity_increment": 2.5})
        self.assertEqual([bag.buyable_quantity(q) for q in (1, 5, 6, 7.5, 10)], [5, 5, 10, 10, 10])
        third = self.env["ucp.epromo.product"].new({"quantity_increment": 0.25})
        self.assertEqual((third.ordering_step(), third.buyable_quantity(1.1)), (1, 2))
        loose = self.env["ucp.epromo.product"].new({})
        self.assertEqual((loose.buyable_quantity(2.5), loose.rule_text()), (3, "in whole units"))

    # ---- catalogue unit price ------------------------------------------- #
    def test_unit_price_reference_reads_per_kg(self):
        label = self.env["ucp.epromo.catalog.search"]._reference_label
        self.assertEqual(label({"value": 1000, "unit": "GRM", "display_text": "g"}), "kg")
        self.assertEqual(label({"value": 1000, "unit": "MLT", "display_text": "ml"}), "l")
        self.assertEqual(label({"value": 1, "unit": "KGM", "display_text": "kg"}), "kg")
        self.assertEqual(label({"value": 1, "unit": "C62", "display_text": "vnt"}), "vnt")
        self.assertEqual(label({"value": 100, "unit": "GRM", "display_text": "g"}), "100 g")

    def test_quote_reads_slot_fee_from_option_total(self):
        checkout = {"id": "chk_1", "totals": [], "fulfillment": {"methods": [{"id": "m1", "groups": [
            {"id": "g1", "options": [{"id": "o1", "earliest_fulfillment_time": "2026-07-05T09:00:00Z",
                                      "totals": [{"type": "total", "amount": 450}]}]}]}]}}
        quote = self.env["ucp.epromo.context"]._summarize_checkout(checkout)
        self.assertEqual(quote["delivery_options"][0]["shipping_cents"], 450)

    def test_quote_says_whether_epromo_offers_credit_and_why_not(self):
        summarize = self.env["ucp.epromo.context"]._summarize_checkout
        bank = {"id": "inst_banklink", "handler_id": "epromo-seb-banklink", "type": "bank_link"}
        credit = {"id": "inst_credit", "handler_id": constants.CREDIT_HANDLER_ID, "type": "credit_account"}
        note = {"code": "lt.epromo.credit_insufficient", "content": "0.00 EUR remaining does not cover this order."}
        withheld = summarize({"payment": {"instruments": [bank]}, "messages": [note]})["credit"]
        self.assertEqual(withheld, {"offered": False, "note": "0.00 EUR remaining does not cover this order."})
        offered = summarize({"payment": {"instruments": [bank, credit]}, "messages": []})["credit"]
        self.assertEqual(offered, {"offered": True, "note": None})
        self.assertTrue(summarize({})["credit"]["offered"], "no payment section is not a refusal")

    def test_a_channel_is_found_by_the_warehouse_it_is_bound_to(self):
        account, ctx1, ctx2 = self._account_with_contexts()
        warehouse = self.env["stock.warehouse"].search([], limit=1)
        ctx1.warehouse_id = warehouse
        found = self.env["ucp.epromo.context"].name_search(warehouse.name[:6])
        self.assertIn(ctx1.id, [rid for rid, _name in found])

    # ---- access rights -------------------------------------------------- #
    def test_procurement_user_can_act_for_a_channel(self):
        # The token is manager-only; a plain procurement user still searches and orders,
        # the token being used server-side and never shown.
        account, ctx1, ctx2 = self._account_with_contexts()
        user = self.env["res.users"].create({
            "name": "Buyer", "login": "buyer_ucp_test",
            "group_ids": [(6, 0, [self.env.ref("base.group_user").id,
                                  self.env.ref("ucp_epromo_base.group_ucp_user").id])]})
        sess = RoutingSession({("POST", constants.PATH_SWITCH_CONTEXT): FakeResponse(200, {
            "access_token": "c2_at", "refresh_token": "c2_rt", "expires_in": 3600})})
        with self._patch_client(sess):
            client = ctx2.with_user(user).get_client()
        self.assertEqual(client.access_token, "c2_at")
        self.assertTrue(ctx2.is_current)

    def test_procurement_user_can_search_the_catalogue(self):
        account, ctx1, _ = self._account_with_contexts()
        ctx1.warehouse_id = self.env["stock.warehouse"].search([], limit=1)
        user = self.env["res.users"].create({
            "name": "Buyer", "login": "buyer_ucp_search",
            "group_ids": [(6, 0, [self.env.ref("base.group_user").id,
                                  self.env.ref("ucp_epromo_base.group_ucp_user").id])]})
        sess = RoutingSession({("POST", constants.PATH_CATALOG_SEARCH): FakeResponse(200, {
            "products": [{"id": "p1", "title": "Flour", "variants": [
                {"id": "v1", "sku": "SKU1", "price": {"amount": 173, "currency": "EUR"}}]}]})})
        search = self.env["ucp.epromo.catalog.search"].with_user(user).create(
            {"context_id": ctx1.id, "query": "flour"})
        with self._patch_client(sess):
            search.action_search()
        self.assertEqual(search.result_ids.mapped("item_id"), ["SKU1"])
