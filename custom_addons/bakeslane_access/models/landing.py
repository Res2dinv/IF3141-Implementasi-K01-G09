from odoo import api, fields, models
from odoo.exceptions import AccessError
from odoo.addons.bakeslane_contracts.services.role_guard import has_effective_role


class RoleLanding(models.TransientModel):
    _name = "bakeslane.role.landing"
    _description = "Beranda peran Bakeslane"

    judul = fields.Char(compute="_compute_content")
    keterangan = fields.Text(compute="_compute_content")
    tujuan = fields.Selection([("analytics", "Analitik"), ("forecast", "Peramalan"),
        ("planning", "Perencanaan"), ("reports", "Laporan"), ("kitchen", "Dapur"),
        ("production", "Produksi"), ("reject", "Reject"), ("inventory", "Persediaan")])

    @api.depends_context("uid")
    @api.depends("tujuan")
    def _compute_content(self):
        owner = has_effective_role(self.env, "bakeslane_contracts.group_owner")
        staff = has_effective_role(self.env, "bakeslane_contracts.group_staff")
        admin = has_effective_role(self.env, "bakeslane_contracts.group_admin")
        if not owner and not staff and not admin:
            raise AccessError("Tidak ada peran aktif yang mengizinkan halaman ini.")
        labels = dict(self._fields["tujuan"].selection)
        allowed = (set(("analytics", "forecast", "planning", "reports")) if owner else set()) | (
            set(("kitchen", "production", "reject", "inventory")) if staff else set())
        for record in self:
            if record.tujuan and record.tujuan not in allowed:
                raise AccessError("Halaman ini tidak tersedia untuk peran Anda.")
            record.judul = labels[record.tujuan] if record.tujuan else ("Dashboard Analitik" if owner else "Ringkasan Dapur")
            record.keterangan = "Fitur ini sedang dalam pengembangan oleh anggota tim terkait."
