from odoo import fields, models


class StockDocumentLine(models.Model):
    _name = "bakeslane.detail.dokumen.stok"
    _description = "Detail Dokumen Stok"
    item_id = fields.Many2one("bakeslane.item.persediaan", required=True, ondelete="restrict")
    lokasi_id = fields.Many2one("bakeslane.lokasi", ondelete="restrict")
    lot_id = fields.Many2one("bakeslane.lot.produk", ondelete="restrict")
    stok_tercatat = fields.Float()
    stok_fisik = fields.Float()
    delta = fields.Float()
    temuan_id = fields.Many2one("bakeslane.temuan.selisih", ondelete="restrict")
    dokumen_id = fields.Many2one("bakeslane.dokumen.stok", required=True, ondelete="restrict")
    lokasi_asal_id = fields.Many2one("bakeslane.lokasi", ondelete="restrict")
    lokasi_tujuan_id = fields.Many2one("bakeslane.lokasi", ondelete="restrict")
    jumlah_dasar = fields.Float()
