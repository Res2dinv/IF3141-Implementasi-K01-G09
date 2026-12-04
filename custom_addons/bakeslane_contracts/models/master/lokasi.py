from odoo import fields, models


class Location(models.Model):
    _name = "bakeslane.lokasi"
    _description = "Lokasi"
    kode = fields.Char(required=True, index=True)
    nama = fields.Char(required=True)
    aktif = fields.Boolean(default=True)


    _sql_constraints = [
        ('contract_unique', 'unique(kode)', 'Kode lokasi harus unik.'),
    ]
