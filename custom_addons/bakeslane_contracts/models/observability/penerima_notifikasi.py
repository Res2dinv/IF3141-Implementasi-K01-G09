from odoo import fields, models


class NotificationRecipient(models.Model):
    _name = "bakeslane.penerima.notifikasi"
    _description = "Penerima notifikasi"
    _order = "diperbarui_pada desc, id desc"
    notifikasi_id = fields.Many2one("bakeslane.notifikasi", required=True, ondelete="restrict", index=True)
    pengguna_id = fields.Many2one("res.users", required=True, ondelete="restrict", index=True)
    dibaca_pada = fields.Datetime()
    status_tindak_lanjut = fields.Char(required=True)
    diperbarui_pada = fields.Datetime(required=True)
    _sql_constraints = [
        ('recipient_unique', 'UNIQUE(notifikasi_id, pengguna_id)', 'Penerima hanya boleh muncul sekali per notifikasi.'),
    ]
