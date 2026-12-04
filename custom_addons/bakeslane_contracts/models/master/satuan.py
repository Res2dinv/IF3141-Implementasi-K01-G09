from odoo import fields, models


class Unit(models.Model):
    _name = "bakeslane.satuan"
    _description = "Satuan"
    kode = fields.Char(required=True, index=True)
    nama = fields.Char(required=True)
    dimensi = fields.Char(required=True)
    aktif = fields.Boolean(default=True)


    _sql_constraints = [
        ('contract_unique', 'unique(kode)', 'Kode satuan harus unik.'),
    ]
