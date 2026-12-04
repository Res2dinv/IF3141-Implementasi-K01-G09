from odoo import fields, models


class Discrepancy(models.Model):
    _name = "bakeslane.temuan.selisih"
    _description = "Temuan Selisih"
    catatan_sistem_id = fields.Many2one("bakeslane.catatan.sistem", ondelete="restrict")
    transaksi_pos_id = fields.Many2one("bakeslane.transaksi.pos", ondelete="restrict")
    item_id = fields.Many2one("bakeslane.item.persediaan", ondelete="restrict")
    lokasi_id = fields.Many2one("bakeslane.lokasi", ondelete="restrict")
    catatan_reject_id = fields.Many2one("bakeslane.catatan.reject", ondelete="restrict")
    waktu_acuan = fields.Datetime(required=True)
    nilai_sumber = fields.Float()
    nilai_pembanding = fields.Float()
    selisih = fields.Float()
    jenis = fields.Char(required=True)
    status = fields.Char(required=True)
    uraian = fields.Text(required=True)
