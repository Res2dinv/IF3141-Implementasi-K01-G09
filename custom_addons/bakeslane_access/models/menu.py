from odoo import models


class BakeslaneMenu(models.Model):
    _inherit = "ir.ui.menu"

    def _visible_menu_ids(self, debug=False):
        visible = super()._visible_menu_ids(debug=debug)
        if self.env.su or self.env.user.has_group("base.group_system"):
            return visible
        root = self.env.ref("bakeslane_contracts.menu_root", raise_if_not_found=False)
        if not root:
            return frozenset()
        allowed = self.sudo().search([("id", "child_of", root.id)]).ids
        return frozenset(set(visible) & set(allowed))
