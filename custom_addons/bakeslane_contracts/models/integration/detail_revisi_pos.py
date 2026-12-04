from odoo import fields, models


class PosRevisionLine(models.Model):
    _name = "bakeslane.detail.revisi.pos"
    _description = "Detail Revisi POS"
    revisi_id = fields.Many2one("bakeslane.revisi.transaksi.pos", required=True, ondelete="restrict")
    nomor_baris = fields.Integer(required=True)
    id_baris_sumber = fields.Char()
    produk_sumber_id = fields.Many2one("bakeslane.produk.sumber.pos", ondelete="restrict")
    jumlah = fields.Float(required=True)
    nilai_baris = fields.Float()
    status_data = fields.Char(required=True)
    data_sumber = fields.Json(required=True)


    _sql_constraints = [
        ('contract_unique', 'unique(revisi_id, nomor_baris)', 'Nomor detail harus unik per revisi.'),
    ]
