from odoo import fields, models


class StockMovementLine(models.Model):
    _name = "bakeslane.baris.mutasi"
    _description = "Baris Mutasi"
    posting_id = fields.Many2one("bakeslane.posting.stok", required=True, ondelete="restrict")
    nomor_baris = fields.Integer(required=True)
    item_id = fields.Many2one("bakeslane.item.persediaan", required=True, ondelete="restrict")
    lokasi_id = fields.Many2one("bakeslane.lokasi", required=True, ondelete="restrict")
    lot_id = fields.Many2one("bakeslane.lot.produk", ondelete="restrict")
    jumlah_bertanda = fields.Float(required=True)
    waktu_kejadian = fields.Datetime(required=True)
    metode_alokasi = fields.Char()


    _sql_constraints = [
        ('contract_unique', 'unique(posting_id, nomor_baris)', 'Nomor baris mutasi harus unik.'),
    ]
