from odoo import fields, models


class ProductProportion(models.Model):
    _name = "bakeslane.proporsi.produk"
    _description = "Proporsi Produk"
    item_id = fields.Many2one("bakeslane.item.persediaan", required=True, ondelete="restrict")
    proporsi = fields.Float(required=True)
    kelompok_id = fields.Many2one("bakeslane.kelompok.produk", required=True, ondelete="restrict")
    nomor_versi = fields.Integer(required=True)
    berlaku_mulai = fields.Date(required=True)
    berlaku_sampai = fields.Date()
    pengguna_id = fields.Many2one("res.users", ondelete="restrict")
    waktu_persetujuan = fields.Datetime()
    status = fields.Char(required=True)
    _sql_constraints = [
        ('period_valid', 'CHECK (berlaku_sampai IS NULL OR berlaku_sampai >= berlaku_mulai)', 'Tanggal akhir proporsi harus setelah tanggal mulai.'),
    ]
