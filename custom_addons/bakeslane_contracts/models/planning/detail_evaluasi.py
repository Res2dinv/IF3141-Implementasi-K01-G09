from odoo import fields, models


class EvaluationLine(models.Model):
    _name = "bakeslane.detail.evaluasi"
    _description = "Detail Evaluasi"
    catatan_sistem_id = fields.Many2one("bakeslane.catatan.sistem", required=True, ondelete="restrict")
    ramalan_snapshot = fields.Float(required=True)
    aktual_snapshot = fields.Float()
    lengkap = fields.Boolean()
    produk_habis = fields.Boolean()
    galat_absolut = fields.Float()
    galat_persen = fields.Float()
    catatan = fields.Text()
    bukti_dataset = fields.Json(required=True)
    ramalan_id = fields.Many2one("bakeslane.ramalan", required=True, ondelete="restrict")
    kelompok_id = fields.Many2one("bakeslane.kelompok.produk", required=True, ondelete="restrict")
    tanggal_target = fields.Date(required=True)
