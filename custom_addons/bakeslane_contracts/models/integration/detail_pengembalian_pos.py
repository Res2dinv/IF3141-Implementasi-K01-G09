from odoo import fields, models


class PosReturnLine(models.Model):
    _name = "bakeslane.detail.pengembalian.pos"
    _description = "Detail Pengembalian POS"
    dokumen_id = fields.Many2one("bakeslane.dokumen.stok", required=True, ondelete="restrict")
    nomor_baris = fields.Integer(required=True)
    item_id = fields.Many2one("bakeslane.item.persediaan", required=True, ondelete="restrict")
    lokasi_id = fields.Many2one("bakeslane.lokasi", required=True, ondelete="restrict")
    jumlah_diterima = fields.Float(required=True)
    jumlah_layak = fields.Float(required=True)
    jumlah_tidak_layak = fields.Float(required=True)
    alasan = fields.Text()


    _sql_constraints = [
        ('contract_unique', 'unique(dokumen_id, nomor_baris)', 'Nomor detail pengembalian harus unik.'),
    ]
