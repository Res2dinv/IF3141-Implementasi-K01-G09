from odoo import fields, models


class ProductLot(models.Model):
    _name = "bakeslane.lot.produk"
    _description = "Lot Produk"
    kode = fields.Char(required=True, index=True)
    item_id = fields.Many2one("bakeslane.item.persediaan", required=True, ondelete="restrict")
    asal = fields.Char(required=True)
    batch_id = fields.Many2one("bakeslane.batch.produksi", ondelete="restrict")
    detail_dokumen_id = fields.Many2one("bakeslane.detail.dokumen.stok", ondelete="restrict")
    waktu_masuk = fields.Datetime(required=True)
    asal_terverifikasi = fields.Boolean()


    _sql_constraints = [
        ('contract_unique', 'unique(kode)', 'Kode lot harus unik.'),
    ]
