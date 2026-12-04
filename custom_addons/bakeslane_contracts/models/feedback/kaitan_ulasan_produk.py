from odoo import fields, models


class ReviewProductLink(models.Model):
    _name = "bakeslane.kaitan.ulasan.produk"
    _description = "Kaitan Ulasan Produk"
    ulasan_id = fields.Many2one("bakeslane.ulasan", required=True, ondelete="restrict")
    item_id = fields.Many2one("bakeslane.item.persediaan", required=True, ondelete="restrict")
    catatan = fields.Text()


    _sql_constraints = [
        ('contract_unique', 'unique(ulasan_id, item_id)', 'Kaitan ulasan dan produk harus unik.'),
    ]
