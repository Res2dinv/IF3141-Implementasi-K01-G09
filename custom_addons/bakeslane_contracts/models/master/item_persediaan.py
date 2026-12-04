from odoo import fields, models


class InventoryItem(models.Model):
    _name = "bakeslane.item.persediaan"
    _description = "Item Persediaan"
    kode = fields.Char(required=True, index=True)
    nama = fields.Char(required=True)
    jenis = fields.Char(required=True)
    satuan_id = fields.Many2one("bakeslane.satuan", required=True, ondelete="restrict")
    aktif = fields.Boolean(default=True)
    batas_minimum = fields.Float()
    kelipatan_produksi = fields.Float()
    catatan = fields.Text()
    kelompok_id = fields.Many2one("bakeslane.kelompok.produk", ondelete="restrict")
    layak_ramalan = fields.Boolean(default=False)


    _sql_constraints = [
        ('contract_unique', 'unique(kode)', 'Kode item harus unik.'),
    ]
