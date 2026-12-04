from odoo import api, models
from ..models.guards import authorize
from odoo.addons.bakeslane_contracts.services.role_guard import has_effective_role


class ProductionService(models.AbstractModel):
    _inherit = 'bakeslane.service.production'

    @api.model
    def catat_batch(self, data):
        authorize(self.env)
        return self.env['bakeslane.batch.produksi'].create(data)

    def catat_pemakaian_aktual(self, batch, data):
        authorize(self.env)
        batch = self.env['bakeslane.batch.produksi'].browse(batch) if isinstance(batch, int) else batch
        batch.ensure_one()
        return self.env['bakeslane.pemakaian.bahan'].create(dict(data, batch_id=batch.id))

    def selesaikan_qc(self, batch, data):
        authorize(self.env)
        batch = self.env['bakeslane.batch.produksi'].browse(batch) if isinstance(batch, int) else batch
        with self.env.cr.savepoint():
            batch.write(data)
            return batch.action_bukukan()

    @api.model
    def catat_reject(self, data):
        authorize(self.env)
        return self.env['bakeslane.catatan.reject'].create(data)


class ProductionLanding(models.AbstractModel):
    _inherit = 'bakeslane.access.service'

    @api.model
    def _sync_user(self, user):
        super()._sync_user(user)
        user_env = self.with_user(user).env
        if (has_effective_role(user_env, 'bakeslane_contracts.group_staff')
                and not has_effective_role(user_env, 'bakeslane_contracts.group_admin')
                and not has_effective_role(user_env, 'bakeslane_contracts.group_owner')):
            action = self.env.ref('bakeslane_production.action_batch', raise_if_not_found=False)
            if action and user.action_id != action:
                user.sudo().write({'action_id': action.id})
