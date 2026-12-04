from odoo import fields, models


class Recipe(models.Model):
    _name = "bakeslane.resep"
    _description = "Resep"
    item_id = fields.Many2one("bakeslane.item.persediaan", required=True, ondelete="restrict")
    nomor_versi = fields.Integer(required=True)
    hasil_acuan = fields.Float(required=True)
    satuan_id = fields.Many2one("bakeslane.satuan", required=True, ondelete="restrict")
    berlaku_mulai = fields.Date(required=True)
    berlaku_sampai = fields.Date()
    status = fields.Char(required=True)
    komponen_ids = fields.One2many("bakeslane.komponen.resep", "resep_id")
    _sql_constraints = [
        ('period_valid', 'CHECK (berlaku_sampai IS NULL OR berlaku_sampai >= berlaku_mulai)', 'Tanggal akhir resep harus setelah tanggal mulai.'),
        ('contract_unique', 'unique(item_id, nomor_versi)', 'Versi resep harus unik per item.'),
    ]
