from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.addons.bakeslane_contracts.services.role_guard import require_effective_role


class RoleAssignment(models.Model):
    _inherit = "bakeslane.pengguna.peran"

    status_efektif = fields.Selection(
        [("terjadwal", "Terjadwal"), ("berlaku", "Berlaku"), ("berakhir", "Berakhir"), ("dibatalkan", "Dibatalkan")],
        string="Status", compute="_compute_status_efektif")

    def _compute_status_efektif(self):
        now = fields.Datetime.now()
        for record in self:
            if record.dibatalkan:
                record.status_efektif = "dibatalkan"
            elif record.selesai and record.selesai <= now:
                record.status_efektif = "berakhir"
            elif record.mulai > now:
                record.status_efektif = "terjadwal"
            else:
                record.status_efektif = "berlaku"

    def _search(self, *args, **kwargs):
        require_effective_role(self.env, ("bakeslane_contracts.group_admin",))
        return super()._search(*args, **kwargs)

    def read(self, *args, **kwargs):
        require_effective_role(self.env, ("bakeslane_contracts.group_admin",))
        return super().read(*args, **kwargs)

    def _read_format(self, fnames, load="_classic_read"):
        require_effective_role(self.env, ("bakeslane_contracts.group_admin",))
        return super()._read_format(fnames, load=load)

    @api.constrains("mulai", "selesai")
    def _check_interval(self):
        for record in self:
            if record.selesai and record.selesai <= record.mulai:
                raise ValidationError("Waktu berakhir harus setelah waktu mulai.")

    def action_revoke(self):
        self.ensure_one()
        self.env["bakeslane.access.service"].revoke_role(self.id)
        return {"type": "ir.actions.client", "tag": "reload"}
