from odoo import fields, models


class Forecast(models.Model):
    _name = "bakeslane.ramalan"
    _description = "Ramalan"
    kelompok_id = fields.Many2one("bakeslane.kelompok.produk", required=True, ondelete="restrict")
    nilai_ramalan = fields.Float()
    jumlah_observasi = fields.Integer(required=True)
    status = fields.Char(required=True)
    keterbatasan = fields.Text()
    jenis = fields.Char(required=True)
    tanggal_target = fields.Date(required=True)
    n = fields.Integer(required=True)
    cutoff_data = fields.Datetime(required=True)
    dibuat_pada = fields.Datetime(required=True)
    pembuat_id = fields.Many2one("res.users", required=True, ondelete="restrict")
    hash_dataset = fields.Char(required=True)
    diterbitkan_pada = fields.Datetime()
    penerbit_id = fields.Many2one("res.users", ondelete="restrict")
    basis_observasi = fields.Json(required=True)
    anggota_kelompok = fields.Json(required=True)
    konteks_event = fields.Json(required=True)
    status_proses = fields.Char(required=True)


    def dapat_diterbitkan(self):
        'Kontrak M4: dapatDiterbitkan(): boolean'
        raise NotImplementedError("Metode dapat_diterbitkan belum diimplementasikan oleh pemilik domain.")
