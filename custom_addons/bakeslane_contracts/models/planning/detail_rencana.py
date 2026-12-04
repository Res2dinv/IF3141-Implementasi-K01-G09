from odoo import fields, models


class PlanLine(models.Model):
    _name = "bakeslane.detail.rencana"
    _description = "Detail Rencana"
    rencana_id = fields.Many2one("bakeslane.rencana.produksi", required=True, ondelete="restrict")
    item_id = fields.Many2one("bakeslane.item.persediaan", required=True, ondelete="restrict")
    resep_id = fields.Many2one("bakeslane.resep", ondelete="restrict")
    jumlah_final = fields.Float()
    sumber_keputusan = fields.Char()
    ramalan_id = fields.Many2one("bakeslane.ramalan", ondelete="restrict")
    proporsi_id = fields.Many2one("bakeslane.proporsi.produk", ondelete="restrict")
    proporsi_snapshot = fields.Float()
    ramalan_produk = fields.Float()
    stok_layak_snapshot = fields.Float()
    waktu_stok_snapshot = fields.Datetime()
    reject_rate_snapshot = fields.Float()
    kelipatan_snapshot = fields.Float()
    jumlah_usulan = fields.Float()
    basis_reject = fields.Json(required=True)
    alasan = fields.Text()
    status_usulan = fields.Char(required=True)
