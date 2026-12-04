from odoo import fields, models


class ReceiptLine(models.Model):
    _name = "bakeslane.detail.penerimaan"
    _description = "Detail Penerimaan"
    penerimaan_id = fields.Many2one("bakeslane.penerimaan.bahan", required=True, ondelete="restrict")
    nomor_baris = fields.Integer(required=True)
    item_id = fields.Many2one("bakeslane.item.persediaan", required=True, ondelete="restrict")
    lokasi_id = fields.Many2one("bakeslane.lokasi", required=True, ondelete="restrict")
    satuan_id = fields.Many2one("bakeslane.satuan", required=True, ondelete="restrict")
    jumlah_dipesan = fields.Float(required=True)
    jumlah_tiba = fields.Float(required=True)
    jumlah_layak = fields.Float(required=True)
    jumlah_ditolak = fields.Float(required=True)
    harga_satuan = fields.Float()
    faktor_dasar_snapshot = fields.Float(required=True)
    alasan = fields.Text()


    _sql_constraints = [
        ('contract_unique', 'unique(penerimaan_id, nomor_baris)', 'Nomor baris penerimaan harus unik.'),
    ]
