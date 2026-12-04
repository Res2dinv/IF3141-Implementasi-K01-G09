from odoo import fields, models


class SystemRecord(models.Model):
    _name = "bakeslane.catatan.sistem"
    _description = "Catatan Sistem"
    _order = "mulai desc, id desc"
    jenis = fields.Char(required=True, index=True)
    status = fields.Char(required=True, index=True)
    pengguna_id = fields.Many2one("res.users", ondelete="restrict", index=True)
    sumber_integrasi_id = fields.Many2one("bakeslane.sumber.integrasi", ondelete="restrict")
    mulai = fields.Datetime(required=True, index=True)
    selesai = fields.Datetime()
    periode_mulai = fields.Datetime()
    periode_sampai = fields.Datetime()
    cutoff = fields.Datetime()
    payload = fields.Json(required=True)
    bulan_target = fields.Date()
    versi = fields.Integer()
    cutoff_aktual = fields.Datetime()
    resmi = fields.Boolean()
    mape = fields.Float()
    mae = fields.Float()
    pasangan_lengkap = fields.Integer()
    pengecualian_nol = fields.Integer()
    data_tidak_lengkap = fields.Integer()
    kode_seri = fields.Char()
    jenis_evaluasi = fields.Char()
    konfigurasi = fields.Json()
    dataset_referensi = fields.Text()
