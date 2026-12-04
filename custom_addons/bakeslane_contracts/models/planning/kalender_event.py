from odoo import fields, models


class CalendarEvent(models.Model):
    _name = "bakeslane.kalender.event"
    _description = "Kalender Event"
    kode = fields.Char(required=True)
    versi = fields.Integer(required=True)
    nama = fields.Char(required=True)
    kategori = fields.Char(required=True)
    mulai = fields.Date(required=True)
    sampai = fields.Date(required=True)
    sumber = fields.Char(required=True)
    catatan = fields.Text()
    hari_tutup = fields.Boolean()
    aktif = fields.Boolean(default=True)
    pengguna_id = fields.Many2one("res.users", required=True, ondelete="restrict")
    _sql_constraints = [
        ('period_valid', 'CHECK (sampai >= mulai)', 'Tanggal akhir event harus setelah tanggal mulai.'),
    ]
