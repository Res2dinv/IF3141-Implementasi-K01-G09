from odoo import api, fields, models
from odoo.addons.bakeslane_contracts.services.role_guard import require_effective_role


class OperationalDashboard(models.TransientModel):
    _name = "bakeslane.operational.dashboard"
    _description = "Dashboard Operasional"

    stok_aktif = fields.Integer(compute="_compute_counts")
    selisih_aktif = fields.Integer(compute="_compute_counts")
    belum_dibaca = fields.Integer(compute="_compute_counts")
    notifikasi_ids = fields.Many2many("bakeslane.penerima.notifikasi", compute="_compute_counts", string="Notifikasi")

    def _compute_display_name(self):
        for record in self:
            record.display_name = self._description

    @api.depends_context("uid")
    def _compute_counts(self):
        require_effective_role(self.env, ("bakeslane_contracts.group_admin",))
        recipients = self.env["bakeslane.penerima.notifikasi"]
        own = [("pengguna_id", "=", self.env.uid)]
        stock = recipients.search_count(own + [("notifikasi_id.aktif", "=", True), ("notifikasi_id.jenis", "=", "MINIMUM_STOCK")])
        discrepancy = recipients.search_count(own + [("notifikasi_id.aktif", "=", True), ("notifikasi_id.jenis", "=", "RECONCILIATION_DISCREPANCY")])
        unread = recipients.search_count(own + [("dibaca_pada", "=", False)])
        entries = recipients.search(own, limit=50, order="diperbarui_pada desc, id desc")
        for record in self:
            record.stok_aktif = stock
            record.selisih_aktif = discrepancy
            record.belum_dibaca = unread
            record.notifikasi_ids = entries

    def action_notifications(self):
        require_effective_role(self.env, ("bakeslane_contracts.group_admin",))
        return self.env.ref("bakeslane_notifications.recipient_action").read()[0]
