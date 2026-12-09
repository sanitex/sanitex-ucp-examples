# -*- coding: utf-8 -*-
"""The few things the web client and the HTTP layer do differently between Odoo versions.
The plugin goes through these alone; the Odoo 13 modules have their own version of this file."""
import contextlib

import odoo
from odoo.http import request


def notification(env, title, message, kind="info", sticky=False, links=None, reload_after=False):
    """A notification. links are {"label", "url"} shown where message has %s; reload_after refreshes the
    view under it in place."""
    params = {"title": title, "message": message, "type": kind, "sticky": sticky}
    if links:
        params["links"] = links
    if reload_after:
        params["next"] = reload_view()
    return {"type": "ir.actions.client", "tag": "display_notification", "params": params}


def reload_view():
    """Reload the current view in place, without a new breadcrumb."""
    return {"type": "ir.actions.client", "tag": "soft_reload"}


def record_url(record):
    """The backend URL that opens a record."""
    return "/web#id=%d&model=%s&view_type=form" % (record.id, record._name)


def json_response(data, status=200):
    return request.make_json_response(data, status=status)


def create_bill(order):
    """The vendor bill of a confirmed purchase order, as its Create Bill button makes it."""
    order.action_create_invoice()
    return order.invoice_ids


def bigger_uom(env, name, reference, ratio):
    """A unit `ratio` times `reference` (a box of 12 units, a 25 kg bag), as an Odoo user adds one."""
    if "relative_uom_id" in env["uom.uom"]._fields:  # Odoo 19: units are relative to another one
        return env["uom.uom"].create({"name": name, "relative_uom_id": reference.id, "relative_factor": ratio})
    return env["uom.uom"].create({"name": name, "category_id": reference.category_id.id, "uom_type": "bigger",
                                  "factor_inv": ratio})


# The vendor on a product.supplierinfo.
SUPPLIER_PARTNER = "partner_id"


def invalidate(records, fnames):
    """Drop cached values of fnames on records, to re-read them from the database."""
    records.invalidate_recordset(fnames)


@contextlib.contextmanager
def own_cursor(env):
    """env on a database cursor of its own, committed when the block ends. A commit empties the cache of the
    cursor it runs on, and the values of a form being edited live only there."""
    test = odoo.modules.module.current_test
    if test and not env.registry.in_test_mode():
        # A test is one transaction that is never committed (UcpTokenHolder._commit), and a cursor of its own
        # would not see the test's records: the test's cursor, unless the test shares it (share_test_cursor).
        yield env
        return
    with env.registry.cursor() as cr:
        yield env(cr=cr)


def share_test_cursor(case):
    """For the rest of the test, a new cursor wraps the test's own, so it sees the test's records."""
    case.registry.enter_test_mode(case.cr)
    case.addCleanup(case.registry.leave_test_mode)


def forget_unsaved(env):
    """What a commit does to the cache of its cursor: pending changes are written, then the cache is emptied.
    A test stands in for the commit with it."""
    env.flush_all()
    env.cr.clear()


def company_domain(model, company):
    """Records of model that company may use (its own and the shared ones)."""
    return [("company_id", "in", [company.id, False])]


def test_url(case):
    """The address an HttpCase reaches this Odoo at."""
    return case.base_url()


# Values that make an account.tax included in the price.
TAX_INCLUDED_IN_PRICE = {"price_include": True}


def form_arch(model, view_id=False):
    """The arch of model's form view (view_id, or the default one) as the web client gets it."""
    return view_arch(model, view_id, "form")


def view_arch(model, view_id, view_type):
    """The arch of model's view of view_type (view_id, or the default one) as the web client gets it."""
    view_type = "tree" if view_type == "list" else view_type
    return model.get_views([(view_id, view_type)])["views"][view_type]["arch"]
