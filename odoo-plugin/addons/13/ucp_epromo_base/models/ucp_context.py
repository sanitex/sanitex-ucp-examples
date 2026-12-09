# -*- coding: utf-8 -*-
import contextlib
import logging

from odoo import api, fields, models
from odoo.exceptions import UserError

from .. import compat
from ..services import constants, oauth
from ..services.errors import UcpError
from . import ucp_utils

_logger = logging.getLogger(__name__)

# ePromo's notes on why credit isn't offered (blocked account, credit not covering the order).
CREDIT_MESSAGE_CODES = (".credit_unavailable", ".credit_insufficient")


class UcpContext(models.Model):
    _name = "ucp.epromo.context"
    _description = "ePromo Ordering Context"
    _rec_name = "label"
    # A channel is found by its company, address or the warehouse it is bound to, as it is displayed.
    _rec_names_search = ["label", "company_name", "address", "warehouse_id.name"]

    @api.model
    def _name_search(self, name="", args=None, operator="ilike", limit=100, name_get_uid=None):
        args = list(args or [])
        if name or operator != "ilike":
            names = self._rec_names_search
            args += ["|"] * (len(names) - 1) + [(f, operator, name) for f in names]
        ids = self._search(args, limit=limit, access_rights_uid=name_get_uid)
        return models.lazy_name_get(self.browse(ids).with_user(name_get_uid))
    # B2B before B2C, then grouped by company, then address.
    _order = "context_type, company_name, address, id"

    account_id = fields.Many2one("ucp.epromo.account", required=True, ondelete="cascade", index=True)
    context_id = fields.Char(required=True, index=True, help="Opaque ePromo context id.")
    context_type = fields.Selection([("b2b", "Company channel (B2B)"),
                                     ("b2c", "Personal address (B2C)")], string="Type")
    label = fields.Char()
    company_name = fields.Char(string="Company", compute="_compute_parsed_label", store=True)
    channel_label = fields.Char(string="Channel", compute="_compute_parsed_label", store=True)
    address = fields.Char()
    is_current = fields.Boolean(string="Active")
    is_consented = fields.Boolean(string="Consented")
    is_available = fields.Boolean(
        string="Offered by ePromo", default=True, readonly=True,
        help="Off when ePromo's latest channel list for the linked login no longer has this channel "
             "(removed on ePromo, an invite that expired, or another ePromo login linked since). "
             "ePromo refuses orders for it; bind its warehouse to a channel ePromo still lists.")

    # Odoo warehouse this ordering context ships to / reorders for.
    warehouse_id = fields.Many2one(
        "stock.warehouse", string="Warehouse",
        help="Bind this company channel to an Odoo warehouse so the nightly job reorders for it.")
    warehouse_code = fields.Char(string="Code", related="warehouse_id.code", readonly=True)
    # Choosing a warehouse switches the link on; switching it off keeps the warehouse, so it comes back
    # with one click. Only a channel with a warehouse AND the link on is used for ePromo orders.
    is_bound = fields.Boolean(
        string="Linked to Odoo", compute="_compute_is_bound", store=True, readonly=False,
        help="On: orders for the warehouse go to ePromo through this channel, and the nightly job "
             "reorders for it. Off: the warehouse stays filled in, but nothing is ordered through this "
             "channel until the link is switched back on.")

    @api.depends("warehouse_id")
    def _compute_is_bound(self):
        for rec in self:
            rec.is_bound = bool(rec.warehouse_id)

    @api.constrains("is_bound", "warehouse_id")
    def _check_is_bound(self):
        if self.filtered(lambda c: c.is_bound and not c.warehouse_id):
            raise UserError("Choose a warehouse before linking the channel to Odoo.")

    _sql_constraints = [
        ("account_context_uniq", "unique(account_id, context_id)",
         "A context appears once per account."),
    ]

    @api.depends("label", "context_type", "address")
    def _compute_parsed_label(self):
        """ePromo labels read 'Company — channel' (B2B) or 'delivery address — …' (B2C).
        Split them so B2B rows can be grouped by company."""
        for rec in self:
            lbl = (rec.label or "").strip()
            if rec.context_type == "b2b":
                if "—" in lbl:
                    company, channel = lbl.split("—", 1)
                    rec.company_name = company.strip()
                    rec.channel_label = channel.strip()
                else:
                    rec.company_name = lbl or rec.context_id
                    rec.channel_label = ""
            else:
                rec.company_name = "Delivery addresses"
                rec.channel_label = rec.address or lbl

    @api.depends("label", "context_id", "warehouse_id", "is_bound")
    def _compute_display_name(self):
        for rec in self:
            label = rec.label or rec.context_id or ""
            if rec.is_bound and rec.warehouse_id:
                label = "%s → %s" % (label, rec.warehouse_id.name)
            rec.display_name = label

    def name_get(self):
        return [(rec.id, rec.display_name) for rec in self]

    @contextlib.contextmanager
    def own_transaction(self):
        """This channel on a database cursor of its own, committed when the block ends.

        For ePromo calls made while a form is being edited (onchange, a computed field of an unsaved
        record): acting for a channel may refresh the token or switch the token chain to it, and both
        commit at once. Committed on the form's own cursor, that commit also empties Odoo's cache, and an
        edited form's values live nowhere else: the user's Vendor and Deliver To would be lost."""
        self.ensure_one()
        with compat.own_cursor(self.env) as env:
            yield self.with_env(env)

    def get_client(self):
        """A UcpClient acting for this channel.

        ePromo gives a login ONE live token chain, and switch-context moves that
        chain to the target context (rotating its refresh token). So the token set
        lives on the account alone and follows whichever context is current;
        acting for another channel first switches the account's chain to it."""
        self.ensure_one()
        res = self.switch_to()
        if res.get("consent_required"):
            raise UserError(
                "This company channel needs a one-time consent on ePromo before you can "
                "order for it. Open the ePromo account, use the channel's “Set active” "
                "action to grant it, then try again.")
        # The token is manager-only; it is used here, server-side, and never shown.
        return self.account_id.sudo().get_client()

    # ------------------------------------------------------------------ #
    def action_switch_here(self):
        """Make this the active context (one-tap consent if needed)."""
        self.ensure_one()
        res = self.switch_to()
        if res.get("consent_required") and res.get("redirect_to"):
            return {"type": "ir.actions.act_url", "url": res["redirect_to"], "target": "new"}
        # Reload, so the form's Active box and the list's active row show the switch.
        return compat.notification(self.env, "Active context", "Now acting as %s" % (self.label or ""),
                                   kind="success", reload_after=True)

    def switch_to(self):
        """Move the account's token chain to this context via POST
        /ucp/identity/switch-context. A no-op when it is already there.

        On a 200 the rotated token set replaces the account's (the old refresh
        token is now spent — keeping it would be a replay that revokes the chain)
        and is committed at once. On a 303 returns the absolute consent URL.
        Must be called from a controller/cron transaction (it commits tokens).
        """
        self.ensure_one()
        account = self.account_id.sudo()  # token fields are manager-only; used, never shown
        # Refresh first (it commits on its own), then hold the account row so a
        # concurrent switch or refresh waits and re-reads what this one stores.
        account.valid_access_token()
        account.lock_token_row()
        if self.is_current:
            return {"consent_required": False}
        cfg = account._config()
        client = cfg.get_client(access_token=account.access_token)
        try:
            payload, status = client.switch_context(self.context_id)
        except UcpError as exc:
            if exc.status == 403 and (exc.code or "").endswith(".context_unavailable"):
                raise UserError(self.unavailable_text())
            raise UserError("Context switch failed: %s" % exc)
        if status == 200:
            account.store_token_set(oauth.normalize_token_response(payload))
            # Exactly one active context per account: the one the token is bound to.
            (account.context_ids - self).filtered("is_current").write({"is_current": False})
            self.sudo().write({"is_current": True, "is_consented": True})
            account._commit()
            return {"consent_required": False}
        # 303 — consent needed. ePromo sends a host-relative path.
        redirect_to = (payload or {}).get("redirect_to")
        if redirect_to and redirect_to.startswith("/"):
            redirect_to = cfg.base_url.rstrip("/") + redirect_to
        return {"consent_required": True, "redirect_to": redirect_to}

    def switched_off_text(self):
        """Why an order for this channel's warehouse is not an ePromo order while its link is off."""
        self.ensure_one()
        return ("Not an ePromo order: the link of the warehouse %s to the ePromo channel “%s” is switched off. "
                "Switch “Linked to Odoo” back on in ePromo ▸ Configuration ▸ Ordering Contexts to order "
                "it from ePromo." % (self.warehouse_id.name, self.label or self.context_id))

    def unavailable_text(self):
        """Why ePromo refuses this channel and what to do, in the user's words."""
        self.ensure_one()
        me = self.sudo()  # the account is manager-only; its login name is shown, nothing else
        text = ("ePromo no longer offers the channel “%s” to %s: it was removed on ePromo, the invite "
                "expired, or another ePromo login was linked since. On the ePromo account click "
                "“Sync contexts”, then bind %s to a channel from ePromo's list "
                "(ePromo ▸ Configuration ▸ Ordering Contexts)."
                % (me.label or me.context_id, me.account_id.identity_label or "the linked login",
                   ("the warehouse %s" % me.warehouse_id.name) if me.warehouse_id else "your warehouse"))
        return text

    def context_payload(self):
        """Build the UCP `context` object for this delivery target (localization
        hints the merchant uses for pricing/availability)."""
        self.ensure_one()
        ctx = {"address_country": "LT"}
        return ctx

    # ================================================================== #
    # The shared credit-checkout primitive — both procurement plugins build
    # on this. Runs the full UCP flow and returns a plain dict; it does NOT
    # persist any Odoo order (each plugin does that its own way).
    # Call only from a controller/cron transaction (tokens rotate + commit).
    # ================================================================== #
    def quote_credit_order(self, line_items, idempotency_key=None):
        """Create (but do NOT complete) a checkout and return a structured quote:
        delivery options, delivery fee, minimum-order + free-delivery standing, and
        any warnings — everything the buyer needs to review before confirming.
        Idempotency-keyed, so a later place_credit_order with the same key completes
        this very checkout. Returns the dict from `_summarize_checkout`."""
        self.ensure_one()
        if self.context_type != "b2b":
            raise UserError("Credit orders require a B2B company-channel context.")
        if not line_items:
            raise UserError("No line items to order.")
        client = self.get_client()
        try:
            checkout, adjustments = self._create_isolated_checkout(client, line_items, self.context_payload())
        except UcpError as exc:
            raise UserError("Checkout creation failed: %s" % ucp_utils.fmt_error(exc))
        summary = self._summarize_checkout(checkout)
        summary["adjustments"] = adjustments
        return summary

    @staticmethod
    def _create_isolated_checkout(client, line_items, ctx_payload):
        """Check out a cart containing EXACTLY `line_items`. ePromo keeps a single
        standing cart per channel and create_cart merges into it, so we PUT the cart
        back to exactly our lines — dropping any leftover storefront/quote items —
        before checking out. Otherwise the order sweeps in unrelated cart contents.
        Always fresh: checkouts go stale as ePromo revalidates stock, so one is
        created and consumed within a single flow, never replayed later."""
        cart = client.create_cart(line_items=line_items, context=ctx_payload)
        cart_id = cart.get("id")
        # Normalise the cart to exactly our lines (remove anything already in it).
        cart = client.update_cart(cart_id, line_items=line_items, context=ctx_payload)
        checkout = client.create_checkout(
            cart_id=cart_id, context=ctx_payload, idempotency_key=None)
        # A checkout built from cart_id carries no quantity messages: the cart write
        # reported them, so read the change notes from both.
        notes = (cart or {}).get("messages", []) + (checkout.get("messages") or [])
        return checkout, UcpContext._line_adjustments(line_items, checkout, notes)

    @staticmethod
    def _line_adjustments(requested, checkout, messages):
        """Lines the merchant changed (minimum, sold-by multiple, stock):
        [{item_id, requested, quantity, note}], quantity 0 = dropped. A 200 response
        does not mean every line was accepted as asked."""
        if not checkout.get("line_items"):
            return []  # nothing to compare against
        got = {}
        for li in checkout.get("line_items") or []:
            iid = (li.get("item") or {}).get("id")
            qty = li.get("quantity")
            if isinstance(qty, dict):
                qty = qty.get("total") or qty.get("original")
            if iid:
                got[iid] = qty or 0
        out = []
        for req in requested:
            iid = req["item"]["id"]
            asked = req["quantity"]
            qty = got.get(iid, 0)
            if qty == asked:
                continue
            note = next((m.get("content") for m in messages
                         if iid in (m.get("path") or "") or iid in (m.get("content") or "")), "")
            out.append({"item_id": iid, "requested": asked, "quantity": qty, "note": note})
        return out

    @staticmethod
    def describe_adjustments(adjustments):
        return "\n".join(
            "• %s: %s → %s%s" % (a["item_id"], a["requested"],
                                  a["quantity"] or "not accepted",
                                  (" — %s" % a["note"]) if a.get("note") else "")
            for a in adjustments)

    def place_credit_order(self, line_items, idempotency_key=None, pick_earliest=True,
                           target_time=None, accept_adjustments=False):
        """Create checkout → select delivery (a specific slot by `target_time`, else
        earliest) → enforce ePromo minimum-order → credit-check → complete on the B2B
        credit account → fetch the order. Returns:
        {order_id, checkout_id, permalink_url, currency, total_cents, tax_cents,
         order_number, delivery_cents,
         line_items, delivery_earliest, delivery_latest, delivery_desc,
         debt_cover_percent, debt_cover_cents, min_order, status, credit, raw}."""
        self.ensure_one()
        if self.context_type != "b2b":
            raise UserError("Credit orders require a B2B company-channel context.")
        if not line_items:
            raise UserError("No line items to order.")

        client = self.get_client()
        ctx_payload = self.context_payload()

        # Dedicated cart → checkout, so the order contains exactly this PO's lines and
        # never the channel's standing cart. Fresh each time (checkouts go stale).
        try:
            checkout, adjustments = self._create_isolated_checkout(client, line_items, ctx_payload)
        except UcpError as exc:
            raise UserError("Checkout creation failed: %s" % ucp_utils.fmt_error(exc))
        checkout_id = checkout.get("id")
        if adjustments and not accept_adjustments:
            raise UserError(
                "ePromo changed quantities on this order — not placed. Review them "
                "(Get ePromo delivery & totals updates the lines) and confirm again:\n%s"
                % self.describe_adjustments(adjustments))

        self._enforce_min_order(checkout)

        chosen = self._select_fulfillment(
            checkout, pick_earliest=pick_earliest, target_time=target_time)
        if chosen.get("patch"):
            try:
                checkout = client.update_checkout(checkout_id, chosen["patch"])
            except UcpError as exc:
                raise UserError("Selecting delivery option failed: %s" % ucp_utils.fmt_error(exc))

        try:
            credit = client.get_credit()
        except UcpError as exc:
            raise UserError("Credit check failed: %s" % ucp_utils.fmt_error(exc))
        total_cents = ucp_utils.find_total(checkout.get("totals") or [])
        remaining = (credit.get("credit_remaining") or {}).get("amount", 0)
        if credit.get("credit_blocked"):
            raise UserError("ePromo has blocked this channel's credit — order not placed.")
        # No ERP limit reads as credit_unlimited with 0/0 amounts — not as zero credit.
        if not credit.get("credit_unlimited") and total_cents > remaining:
            raise UserError("Order total %.2f exceeds remaining credit %.2f — not placed." % (
                ucp_utils.cents_to_float(total_cents), ucp_utils.cents_to_float(remaining)))

        payment = self._credit_payment(checkout)
        # Distinct key per operation: the base key is already bound to create_checkout
        # (reused by the quote), so completing with it would be a 409 idempotency clash.
        complete_key = ("%s-complete" % idempotency_key) if idempotency_key else None
        try:
            completed = client.complete_checkout(checkout_id, payment, idempotency_key=complete_key)
        except UcpError as exc:
            raise UserError("ePromo did not place the order; nothing was ordered.\n%s"
                            % ucp_utils.fmt_error(exc))

        confirmation = completed.get("order") or {}
        order_id = confirmation.get("id")
        order_json = None
        if order_id:
            try:
                order_json = client.get_order(order_id)
            except UcpError:
                order_json = None
        src = order_json or {}
        totals = src.get("totals") or completed.get("totals") or []
        return {
            "order_id": confirmation.get("id") or src.get("id"),
            "checkout_id": checkout_id,
            "permalink_url": confirmation.get("permalink_url") or src.get("permalink_url"),
            "currency": src.get("currency") or completed.get("currency"),
            "total_cents": ucp_utils.find_total(totals),
            "tax_cents": ucp_utils.find_total(totals, "tax"),
            "order_number": src.get("lt.epromo.order_number")
            or confirmation.get("lt.epromo.order_number"),
            "delivery_cents": ucp_utils.find_total(totals, "fulfillment")
            or ucp_utils.find_total(totals, "shipping"),
            "line_items": src.get("line_items") or completed.get("line_items") or line_items,
            "delivery_earliest": chosen.get("earliest"),
            "delivery_latest": chosen.get("latest"),
            "delivery_desc": chosen.get("desc"),
            "debt_cover_percent": (credit or {}).get("debt_cover_percent") or 0.0,
            # The fee ePromo actually charged (only on a credit-blocked company); it is
            # already inside total_cents — never recompute it from the percentage.
            "debt_cover_cents": ucp_utils.find_total(totals, "lt.epromo.debt_cover_fee"),
            "status": (src.get("ucp") or {}).get("status") or completed.get("status") or "completed",
            "credit": credit,
            "raw": order_json or completed,
        }

    def _enforce_min_order(self, checkout):
        """Hard-block when any ePromo transport group is under its minimum order."""
        oc = checkout.get("lt.epromo.order_constraints") or {}
        groups = oc.get("transport_groups") or []
        unmet = [g for g in groups if not g.get("satisfied", True)]
        if not unmet and oc.get("satisfied", True):
            return
        if not unmet:
            raise UserError("This order is below ePromo's minimum — add more items.")
        g = unmet[0]
        minimum = (g.get("minimum_order_amount") or {})
        remaining = (g.get("amount_remaining") or {})
        raise UserError(
            "Below ePromo's minimum order of %.2f %s — add %.2f %s more to place it." % (
                ucp_utils.cents_to_float(minimum.get("amount", 0)), minimum.get("currency", ""),
                ucp_utils.cents_to_float(remaining.get("amount", 0)),
                remaining.get("currency") or minimum.get("currency", "")))

    @staticmethod
    def _summarize_checkout(checkout):
        """Flatten a checkout into a plain quote dict for the UI (see quote_credit_order)."""
        totals = checkout.get("totals") or []
        oc = checkout.get("lt.epromo.order_constraints") or {}
        dc = checkout.get("lt.epromo.delivery_constraints") or {}
        min_groups = oc.get("transport_groups") or []
        mo = next((g for g in min_groups if not g.get("satisfied", True)),
                  min_groups[0] if min_groups else {})
        fd = next((g for g in (dc.get("transport_groups") or []) if not g.get("free")),
                  (dc.get("transport_groups") or [{}])[0])
        options, seen = [], set()
        for m in (checkout.get("fulfillment") or {}).get("methods", []):
            for grp in (m.get("groups") or []):
                for o in (grp.get("options") or []):
                    key = o.get("earliest_fulfillment_time") or o.get("id")
                    if key in seen:
                        continue
                    seen.add(key)
                    options.append({
                        "option_id": o.get("id"),
                        "group_id": grp.get("id"),
                        "method_id": m.get("id"),
                        "title": o.get("title"),
                        "description": o.get("description"),
                        "earliest": o.get("earliest_fulfillment_time"),
                        "latest": o.get("latest_fulfillment_time"),
                        # An option's fee is its "total" (older releases called it "shipping").
                        "shipping_cents": ucp_utils.find_total(o.get("totals") or [], "total")
                        or ucp_utils.find_total(o.get("totals") or [], "shipping"),
                    })
        return {
            "checkout_id": checkout.get("id"),
            "currency": checkout.get("currency"),
            # ePromo's exact net per line, so a draft can carry its unit prices.
            "line_items": checkout.get("line_items") or [],
            "subtotal_cents": ucp_utils.find_total(totals, "subtotal"),
            "delivery_cents": ucp_utils.find_total(totals, "fulfillment")
            or ucp_utils.find_total(totals, "shipping"),
            "tax_cents": ucp_utils.find_total(totals, "tax"),
            "total_cents": ucp_utils.find_total(totals, "total"),
            "delivery_options": options,
            "min_order": {
                "satisfied": bool(oc.get("satisfied", True)) and all(
                    g.get("satisfied", True) for g in min_groups),
                "minimum_cents": (mo.get("minimum_order_amount") or {}).get("amount", 0),
                "current_cents": (mo.get("current_amount") or {}).get("amount", 0),
                "remaining_cents": (mo.get("amount_remaining") or {}).get("amount", 0),
                "currency": (mo.get("minimum_order_amount") or {}).get("currency")
                or checkout.get("currency"),
            },
            "free_delivery": {
                "free": bool((fd or {}).get("free")),
                "threshold_cents": ((fd or {}).get("free_delivery_threshold") or {}).get("amount", 0),
                "remaining_cents": ((fd or {}).get("amount_remaining") or {}).get("amount", 0),
                "currency": ((fd or {}).get("free_delivery_threshold") or {}).get("currency")
                or checkout.get("currency"),
            },
            "messages": [{"severity": mm.get("severity"), "code": mm.get("code"),
                          "content": mm.get("content")}
                         for mm in (checkout.get("messages") or [])],
            "credit": UcpContext._credit_offer(checkout),
        }

    @staticmethod
    def _credit_offer(checkout):
        """Whether ePromo offers credit-account payment on this checkout, and its reason when not.
        ePromo decides (blocked account, limit used up, a user without credit rights) and withholds
        the instrument, so the order can't be placed on credit. No payment section → not known, so offered."""
        instruments = (checkout.get("payment") or {}).get("instruments")
        if instruments is None:
            return {"offered": True, "note": None}
        offered = any(i.get("handler_id") == constants.CREDIT_HANDLER_ID
                      or i.get("type") == constants.CREDIT_INSTRUMENT_TYPE for i in instruments)
        note = next((m.get("content") for m in (checkout.get("messages") or [])
                     if (m.get("code") or "").endswith(CREDIT_MESSAGE_CODES) and m.get("content")), None)
        return {"offered": offered, "note": None if offered else note}

    def _select_fulfillment(self, checkout, pick_earliest=True, target_time=None):
        """Pick a delivery option per fulfillment group — the slot whose delivery
        time matches `target_time` (the buyer's chosen date), else the one ePromo
        already selected, else earliest/latest. ePromo pre-selects a slot on every
        group, so a pre-selection must not stop the buyer's choice from being sent.
        Matching by time (not option id) keeps multi-group orders on one date.
        Returns {"patch": <update body or None>, "earliest":dt, "latest":dt, "desc":str}."""
        fulfillment = checkout.get("fulfillment") or {}
        methods = fulfillment.get("methods") or []
        patch_methods = []
        best = {"earliest": None, "latest": None, "desc": None}
        for m in methods:
            groups = m.get("groups") or []
            patch_groups = []
            for g in groups:
                options = g.get("options") or []
                if not options:
                    continue
                selected_id = g.get("selected_option_id")
                option = None
                if target_time:
                    option = next(
                        (o for o in options
                         if o.get("earliest_fulfillment_time") == target_time), None)
                if not option and selected_id:
                    option = next((o for o in options if o.get("id") == selected_id), None)
                if not option:
                    option = self._pick_option(options, pick_earliest)
                if not option:
                    continue
                if option.get("id") != selected_id:
                    patch_groups.append(
                        {"id": g.get("id"), "selected_option_id": option.get("id")})
                e = ucp_utils.parse_dt(option.get("earliest_fulfillment_time"))
                if e and (best["earliest"] is None or e < best["earliest"]):
                    best["earliest"] = e
                    best["latest"] = ucp_utils.parse_dt(option.get("latest_fulfillment_time"))
                    best["desc"] = option.get("description") or option.get("title")
            if patch_groups:
                mp = {"id": m.get("id"), "groups": patch_groups}
                if m.get("selected_destination_id") is None and m.get("destinations"):
                    mp["selected_destination_id"] = m["destinations"][0].get("id")
                patch_methods.append(mp)
        patch = {"fulfillment": {"methods": patch_methods}} if patch_methods else None
        return {"patch": patch, **best}

    @staticmethod
    def _pick_option(options, pick_earliest):
        def key(o):
            return o.get("earliest_fulfillment_time") or o.get("latest_fulfillment_time") or ""
        ordered = sorted(options, key=key)
        return ordered[0] if pick_earliest else ordered[-1]

    @staticmethod
    def _credit_payment(checkout):
        """Echo the advertised credit instrument by its platform-assigned id."""
        instruments = ((checkout.get("payment") or {}).get("instruments")) or []
        inst_id = "inst_credit"
        for inst in instruments:
            if inst.get("handler_id") == constants.CREDIT_HANDLER_ID or \
                    inst.get("type") == constants.CREDIT_INSTRUMENT_TYPE:
                inst_id = inst.get("id") or inst_id
                break
        return {"instruments": [{
            "id": inst_id,
            "handler_id": constants.CREDIT_HANDLER_ID,
            "type": constants.CREDIT_INSTRUMENT_TYPE,
            "selected": True,
        }]}

    # ------------------------------------------------------------------ #
    def get_credit(self):
        """GET /ucp/account/credit for this B2B context. Returns the raw dict."""
        self.ensure_one()
        if self.context_type != "b2b":
            raise UserError("Credit is only available on B2B company channels.")
        try:
            return self.get_client().get_credit()
        except UcpError as exc:
            raise UserError("Could not read credit: %s" % exc)

    def action_check_credit(self):
        self.ensure_one()
        data = self.get_credit()
        rem = data.get("credit_remaining", {})
        if data.get("credit_unlimited"):
            remaining = "no limit"
        else:
            remaining = "%.2f %s" % ((rem.get("amount", 0) / 100.0), rem.get("currency", ""))
        msg = "Remaining: %s · %s" % (
            remaining, "credit blocked by ePromo" if data.get("credit_blocked") else "credit not blocked")
        if data.get("debt_cover_percent"):
            msg += " · debt-cover fee %g%%" % data["debt_cover_percent"]
        return compat.notification(self.env, "ePromo credit", msg)
