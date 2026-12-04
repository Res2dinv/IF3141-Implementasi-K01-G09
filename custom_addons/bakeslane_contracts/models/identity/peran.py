from odoo import fields, models


class BakeslaneRoleMetadata(models.Model):
    _inherit = "res.groups"

    bakeslane_aktif = fields.Boolean(default=True, string="Peran Bakeslane Aktif")
    bakeslane_matriks_izin = fields.Json(string="Dokumentasi Matriks Izin", groups="base.group_system",
        help="Dokumentasi saja; hak akses tetap ditentukan oleh ACL dan record rule Odoo.")
