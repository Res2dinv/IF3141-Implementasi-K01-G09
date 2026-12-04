from odoo import fields, models


class RejectionDetail(models.Model):
    _name = "bakeslane.detail.reject"
    _description = "Detail Reject"
    catatan_id = fields.Many2one("bakeslane.catatan.reject", required=True, ondelete="restrict")
    lot_id = fields.Many2one("bakeslane.lot.produk", required=True, ondelete="restrict")
    jumlah_dasar = fields.Float(required=True)
    jumlah_ditahan = fields.Float(required=True)
    jumlah_dikonfirmasi = fields.Float()
