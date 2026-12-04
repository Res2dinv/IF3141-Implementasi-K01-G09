from odoo import fields, models


class PosProduct(models.Model):
    _name = "bakeslane.produk.sumber.pos"
    _description = "Produk Sumber POS"
    sumber_id = fields.Many2one("bakeslane.sumber.integrasi", required=True, ondelete="restrict")
    id_produk_eksternal = fields.Char(required=True)
    nama_sumber = fields.Char(required=True)
    data_sumber = fields.Json(required=True)
    catatan_sistem_id = fields.Many2one("bakeslane.catatan.sistem", required=True, ondelete="restrict")
    waktu_sumber = fields.Datetime()
    versi = fields.Integer(required=True)
    item_id = fields.Many2one("bakeslane.item.persediaan", ondelete="restrict")
    berlaku_mulai = fields.Datetime(required=True)
    berlaku_sampai = fields.Datetime()
    pengguna_id = fields.Many2one("res.users", ondelete="restrict")
    _sql_constraints = [
        ('period_valid', 'CHECK (berlaku_sampai IS NULL OR berlaku_sampai >= berlaku_mulai)', 'Waktu akhir pemetaan harus setelah waktu mulai.'),
    ]
