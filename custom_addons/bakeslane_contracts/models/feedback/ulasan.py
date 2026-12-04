from odoo import fields, models


class Review(models.Model):
    _name = "bakeslane.ulasan"
    _description = "Ulasan"
    sumber = fields.Char(required=True)
    referensi_sumber = fields.Char(required=True)
    tanggal = fields.Date(required=True)
    kategori = fields.Char(required=True)
    ringkasan = fields.Text(required=True)
    rating = fields.Float()
    skala_min = fields.Float()
    skala_max = fields.Float()
    catatan_sistem_id = fields.Many2one("bakeslane.catatan.sistem", ondelete="restrict")
    pengguna_id = fields.Many2one("res.users", required=True, ondelete="restrict")
    status = fields.Char(required=True)
