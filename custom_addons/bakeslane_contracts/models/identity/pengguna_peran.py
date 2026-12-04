from odoo import fields, models


class RoleAssignment(models.Model):
    _name = "bakeslane.pengguna.peran"
    _description = "Penugasan peran pengguna"
    user_id = fields.Many2one("res.users", required=True, ondelete="restrict", index=True)
    group_id = fields.Many2one("res.groups", required=True, ondelete="restrict", index=True)
    mulai = fields.Datetime(required=True, index=True)
    selesai = fields.Datetime(index=True)
    pemberi_id = fields.Many2one("res.users", required=True, ondelete="restrict")
    dibatalkan = fields.Boolean(default=False, help="Penugasan mendatang dibatalkan tanpa menghapus riwayat.")
    _sql_constraints = [
        ('period_valid', 'CHECK (selesai IS NULL OR selesai > mulai)', 'Waktu berakhir harus setelah waktu mulai.'),
    ]
