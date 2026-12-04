from odoo import fields, models


class UnitConversion(models.Model):
    _name = "bakeslane.konversi.satuan"
    _description = "Konversi Satuan"
    item_id = fields.Many2one("bakeslane.item.persediaan", required=True, ondelete="restrict")
    satuan_asal_id = fields.Many2one("bakeslane.satuan", required=True, ondelete="restrict")
    satuan_tujuan_id = fields.Many2one("bakeslane.satuan", required=True, ondelete="restrict")
    faktor = fields.Float(required=True)
    berlaku_mulai = fields.Date(required=True)
    berlaku_sampai = fields.Date()
    _sql_constraints = [
        ('period_valid', 'CHECK (berlaku_sampai IS NULL OR berlaku_sampai >= berlaku_mulai)', 'Tanggal akhir konversi harus setelah tanggal mulai.'),
        ('factor_positive', 'CHECK (faktor > 0)', 'Faktor konversi harus positif.'),
    ]
