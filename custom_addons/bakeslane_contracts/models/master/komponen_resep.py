from odoo import fields, models


class RecipeComponent(models.Model):
    _name = "bakeslane.komponen.resep"
    _description = "Komponen Resep"
    resep_id = fields.Many2one("bakeslane.resep", required=True, ondelete="restrict")
    item_id = fields.Many2one("bakeslane.item.persediaan", required=True, ondelete="restrict")
    jumlah = fields.Float(required=True)
    satuan_id = fields.Many2one("bakeslane.satuan", required=True, ondelete="restrict")
