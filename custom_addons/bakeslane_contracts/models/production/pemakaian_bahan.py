from odoo import fields, models


class MaterialConsumption(models.Model):
    _name = "bakeslane.pemakaian.bahan"
    _description = "Pemakaian Bahan"
    batch_id = fields.Many2one("bakeslane.batch.produksi", required=True, ondelete="restrict")
    item_id = fields.Many2one("bakeslane.item.persediaan", required=True, ondelete="restrict")
    lokasi_id = fields.Many2one("bakeslane.lokasi", required=True, ondelete="restrict")
    jumlah = fields.Float(required=True)
    satuan_id = fields.Many2one("bakeslane.satuan", required=True, ondelete="restrict")
    faktor_dasar_snapshot = fields.Float(required=True)
    waktu = fields.Datetime(required=True)
    pengguna_id = fields.Many2one("res.users", required=True, ondelete="restrict")
