from odoo import fields, models


class IntegrationSource(models.Model):
    _name = "bakeslane.sumber.integrasi"
    _description = "Sumber Integrasi"
    kode = fields.Char(required=True, index=True)
    nama = fields.Char(required=True)
    identitas_outlet = fields.Char(required=True)
    jenis_akses = fields.Char(required=True)
    aktif = fields.Boolean(default=True)
    konfigurasi_referensi = fields.Char()


    _sql_constraints = [
        ('contract_unique', 'unique(kode)', 'Kode sumber harus unik.'),
    ]
