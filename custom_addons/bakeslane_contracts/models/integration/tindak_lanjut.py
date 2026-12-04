from odoo import fields, models


class FollowUp(models.Model):
    _name = "bakeslane.tindak.lanjut"
    _description = "Tindak Lanjut"
    temuan_id = fields.Many2one("bakeslane.temuan.selisih", required=True, ondelete="restrict")
    pengguna_id = fields.Many2one("res.users", required=True, ondelete="restrict")
    waktu = fields.Datetime(required=True)
    penyebab = fields.Text(required=True)
    tindakan = fields.Text(required=True)
    detail_dokumen_id = fields.Many2one("bakeslane.detail.dokumen.stok", ondelete="restrict")
    status_sesudah = fields.Char(required=True)
