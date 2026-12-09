# -*- coding: utf-8 -*-
import re

from lxml import etree

from odoo.tests import TransactionCase, tagged

from odoo.addons.ucp_epromo_base import compat

MODULES = ("ucp_epromo_base", "ucp_epromo_purchase")


@tagged("post_install", "-at_install")
class TestEveryScreenLoads(TransactionCase):
    """Every view, window action, menu and scheduled job of the plugin opens as the web client asks for it,
    and every button on them reaches a method that exists. The Odoo 13 and 19 views are generated, so this
    is where a generated view that installs but doesn't work shows up."""

    def _own(self, model):
        data = self.env["ir.model.data"].search([("module", "in", MODULES), ("model", "=", model)])
        return self.env[model].browse(data.mapped("res_id")).exists()

    def _model_at(self, model, node):
        """The model a node of a view belongs to: a field's own subview is its comodel's."""
        for ancestor in reversed(list(node.iterancestors())):
            if ancestor.tag == "field" and ancestor.get("name") in model._fields:
                comodel = model._fields[ancestor.get("name")].comodel_name
                if comodel:
                    model = self.env[comodel]
        return model

    def _own_buttons(self):
        """The buttons the plugin's own views add (a combined view also has those of Odoo and other apps)."""
        names = set()
        for view in self._own("ir.ui.view"):
            names.update(b.get("name") for b in etree.fromstring(view.arch_db.encode()).iter("button"))
        return names

    def _check_arch(self, model, arch, where):
        root = etree.fromstring(arch)
        own = self._own_buttons()
        for button in root.iter("button"):
            name, kind = button.get("name"), button.get("type")
            if name not in own and not ("%%(%s)d" % name) in own and kind == "action":
                continue
            if kind == "object":
                owner = self._model_at(model, button)
                self.assertTrue(callable(getattr(owner, name, None)),
                                "%s: button %s has no method on %s" % (where, name, owner._name))
            elif kind == "action":
                action = self.env["ir.actions.actions"].browse(int(name)) if name.isdigit() else                     self.env.ref(name.strip("%()d"), raise_if_not_found=False)
                self.assertTrue(action and action.exists(), "%s: button opens a missing action %s" % (where, name))
        for field in root.iter("field"):
            owner = self._model_at(model, field)
            self.assertIn(field.get("name"), owner._fields, "%s: no field %s on %s" % (where, field.get("name"), owner._name))

    def test_every_view_loads_with_its_buttons(self):
        views = self._own("ir.ui.view").filtered(lambda v: v.type not in ("qweb",))
        self.assertTrue(views)
        for view in views:
            root = view
            while root.inherit_id and root.mode == "extension":
                root = root.inherit_id
            model = self.env[view.model]
            arch = compat.view_arch(model, root.id, root.type)
            self._check_arch(model, arch, view.xml_id or view.name)

    def test_every_window_action_opens_each_of_its_views(self):
        actions = self._own("ir.actions.act_window")
        self.assertTrue(actions)
        for action in actions:
            model = self.env[action.res_model]
            for mode in action.view_mode.split(","):
                types = {mode, {"list": "tree", "tree": "list"}.get(mode, mode)}
                view_id = next((v.view_id.id for v in action.view_ids if v.view_mode in types), False)                     or (action.view_id.id if action.view_id.type in types else False)
                self._check_arch(model, compat.view_arch(model, view_id, mode), "%s (%s)" % (action.name, mode))
            compat.view_arch(model, action.search_view_id.id, "search")

    def test_every_menu_opens_something(self):
        for menu in self._own("ir.ui.menu").with_context(**{"ir.ui.menu.full_list": True}):
            if menu.action:
                self.assertTrue(menu.action.exists(), "menu %s: its action is gone" % menu.complete_name)
            else:
                self.assertTrue(menu.child_id, "menu %s opens nothing" % menu.complete_name)

    def test_every_scheduled_job_calls_a_method_that_exists(self):
        crons = self._own("ir.cron")
        self.assertTrue(crons)
        for cron in crons:
            model = self.env[cron.model_id.model]
            for name in re.findall(r"model\.(\w+)\(", cron.code or ""):
                self.assertTrue(callable(getattr(model, name, None)), "job %s: no %s on %s" % (cron.name, name, model._name))

    def test_every_field_on_the_screens_can_be_computed(self):
        """A new record of each of the plugin's own models computes every field its views show."""
        for view in self._own("ir.ui.view").filtered(lambda v: (v.model or "").startswith("ucp.") and not v.inherit_id):
            model = self.env[view.model]
            record = model.new({})
            for field in etree.fromstring(compat.view_arch(model, view.id, view.type)).iter("field"):
                if self._model_at(model, field)._name == model._name:
                    getattr(record, field.get("name"))
