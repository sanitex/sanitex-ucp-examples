# -*- coding: utf-8 -*-
"""Odoo 13's side of the version seams (addons/18/ucp_epromo_base/compat.py is the source's).
Odoo 13's web client has no notification action and no in-place reload: a notification is a small dialog."""
import contextlib
import json

from odoo.http import request


def notification(env, title, message, kind="info", sticky=False, links=None, reload_after=False):
    """A dialog saying it, with a button for the first link. The action also carries the notification's
    params, as the other versions' do, so callers and tests read it the same way."""
    params = {"title": title, "message": message, "type": kind, "sticky": sticky}
    if links:
        params["links"] = links
    if reload_after:
        params["next"] = reload_view()
    link = (links or [{}])[0]
    dialog = env["ucp.epromo.message"].create({
        "title": title,
        "message": message.replace("%s", "").strip(),
        "kind": kind,
        "link_label": link.get("label"),
        "link_url": link.get("url"),
        "reload_after": reload_after,
    })
    return {
        "type": "ir.actions.act_window",
        "name": title,
        "res_model": "ucp.epromo.message",
        "res_id": dialog.id,
        "view_mode": "form",
        "views": [(False, "form")],
        "target": "new",
        "params": params,
    }


def reload_view():
    """Reload the current view (Odoo 13 reloads the page)."""
    return {"type": "ir.actions.client", "tag": "reload"}


def record_url(record):
    """The backend URL that opens a record."""
    return "/web#id=%d&model=%s&view_type=form" % (record.id, record._name)


def json_response(data, status=200):
    response = request.make_response(json.dumps(data), headers=[("Content-Type", "application/json")])
    response.status_code = status
    return response


def create_bill(order):
    """The vendor bill of a confirmed purchase order, as its Create Bill button makes it (a new bill with
    the order filled in)."""
    from odoo.tests import Form
    bill = Form(order.env["account.move"].with_context(default_type="in_invoice"))
    bill.partner_id = order.partner_id
    bill.purchase_id = order
    return bill.save()


def bigger_uom(env, name, reference, ratio):
    """A unit `ratio` times `reference` (a box of 12 units, a 25 kg bag), as an Odoo user adds one."""
    return env["uom.uom"].create({"name": name, "category_id": reference.category_id.id, "uom_type": "bigger",
                                  "factor_inv": ratio})


# The vendor on a product.supplierinfo.
SUPPLIER_PARTNER = "name"


def invalidate(records, fnames):
    """Drop cached values of fnames on records, to re-read them from the database."""
    records.invalidate_cache(fnames=fnames, ids=records.ids)


@contextlib.contextmanager
def own_cursor(env):
    """Odoo 13 keeps the cache through a commit, so a form being edited survives one: env as it is."""
    yield env


def share_test_cursor(case):
    """own_cursor keeps the test's cursor on Odoo 13: nothing to share."""


def forget_unsaved(env):
    """A commit on Odoo 13 keeps the cache: nothing is forgotten."""


def company_domain(model, company):
    """Records of model that company may use (its own and the shared ones)."""
    return [("company_id", "in", [company.id, False])]


def test_url(case):
    """The address an HttpCase reaches this Odoo at."""
    from odoo.tests.common import HOST
    from odoo.tools import config
    return "http://%s:%s" % (HOST, config["http_port"])


# Values that make an account.tax included in the price.
TAX_INCLUDED_IN_PRICE = {"price_include": True}


def form_arch(model, view_id=False):
    """The arch of model's form view (view_id, or the default one) as the web client gets it."""
    return view_arch(model, view_id, "form")


def view_arch(model, view_id, view_type):
    """The arch of model's view of view_type (view_id, or the default one) as the web client gets it."""
    view_type = "tree" if view_type == "list" else view_type
    return model.fields_view_get(view_id=view_id, view_type=view_type)["arch"]


# ePromo posts its order webhooks as application/json, which Odoo 13 takes for JSON-RPC and refuses on an
# http route. Only the webhook path is dispatched as a plain HTTP request, so it answers with real status codes.
from odoo import http as _http  # noqa: E402

WEBHOOK_PATH = "/ucp/epromo/webhook"
_get_request = _http.Root.get_request


def _webhook_as_http(self, httprequest):
    if httprequest.path == WEBHOOK_PATH:
        return _http.HttpRequest(httprequest)
    return _get_request(self, httprequest)


if getattr(_http.Root.get_request, "__name__", "") != "_webhook_as_http":
    _http.Root.get_request = _webhook_as_http
