from odoo import fields, models


class StockPosting(models.Model):
    _name = "bakeslane.posting.stok"
    _description = "Posting Stok"
    detail_penerimaan_id = fields.Many2one("bakeslane.detail.penerimaan", ondelete="restrict")
    pemakaian_bahan_id = fields.Many2one("bakeslane.pemakaian.bahan", ondelete="restrict")
    batch_id = fields.Many2one("bakeslane.batch.produksi", ondelete="restrict")
    detail_dokumen_id = fields.Many2one("bakeslane.detail.dokumen.stok", ondelete="restrict")
    catatan_reject_id = fields.Many2one("bakeslane.catatan.reject", ondelete="restrict")
    revisi_pos_id = fields.Many2one("bakeslane.revisi.transaksi.pos", ondelete="restrict")
    detail_pengembalian_id = fields.Many2one("bakeslane.detail.pengembalian.pos", ondelete="restrict")
    posting_dikoreksi_id = fields.Many2one("bakeslane.posting.stok", ondelete="restrict")
    waktu_pembukuan = fields.Datetime(required=True)
    pengguna_id = fields.Many2one("res.users", required=True, ondelete="restrict")
    basis_perubahan_pos = fields.Json()
    baris_ids = fields.One2many("bakeslane.baris.mutasi", "posting_id")
