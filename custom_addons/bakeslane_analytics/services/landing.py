from odoo import api, models
from odoo.addons.bakeslane_contracts.services.role_guard import has_effective_role


class AnalyticsLanding(models.AbstractModel):
    """Halaman awal Owner/CEO: Dashboard Tren Penjualan (F-13).

    Prioritas halaman awal: Admin (notifikasi) > Owner (ini) > Staf (batch produksi)
    > Pengembang (log). Admin dan Staf ditangani modul masing-masing.
    """
    _inherit = 'bakeslane.access.service'

    @api.model
    def _sync_user(self, user):
        super()._sync_user(user)
        action = self.env.ref('bakeslane_analytics.action_tren_penjualan', raise_if_not_found=False)
        if not action:
            return
        user_env = self.with_user(user).env
        owner_only = (has_effective_role(user_env, 'bakeslane_contracts.group_owner')
                      and not has_effective_role(user_env, 'bakeslane_contracts.group_admin'))
        if owner_only and user.action_id != action:
            user.sudo().write({'action_id': action.id})
        elif not owner_only and user.action_id == action:
            user.sudo().write({'action_id': False})
