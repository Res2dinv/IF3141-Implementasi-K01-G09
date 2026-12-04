from odoo import fields, models


class ProductGroup(models.Model):
    _name = "bakeslane.kelompok.produk"
    _description = "Kelompok Produk"
    kode = fields.Char(required=True, index=True)
    nama = fields.Char(required=True)
    aktif = fields.Boolean(default=True)


    _sql_constraints = [
        ('contract_unique', 'unique(kode)', 'Kode kelompok harus unik.'),
    ]
