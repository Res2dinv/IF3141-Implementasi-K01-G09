from odoo import fields, models


class Supplier(models.Model):
    _name = "bakeslane.penyuplai"
    _description = "Penyuplai"
    kode = fields.Char(required=True, index=True)
    nama = fields.Char(required=True)
    kontak = fields.Char()
    alamat = fields.Text()
    aktif = fields.Boolean(default=True)


    _sql_constraints = [
        ('contract_unique', 'unique(kode)', 'Kode penyuplai harus unik.'),
    ]
