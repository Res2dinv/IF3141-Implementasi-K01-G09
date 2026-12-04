from odoo import fields, models


class MaterialRequirement(models.Model):
    _name = "bakeslane.kebutuhan.bahan"
    _description = "Kebutuhan Bahan"
    item_id = fields.Many2one("bakeslane.item.persediaan", required=True, ondelete="restrict")
    satuan_id = fields.Many2one("bakeslane.satuan", required=True, ondelete="restrict")
    kebutuhan_total = fields.Float()
    stok_layak_snapshot = fields.Float(required=True)
    kekurangan = fields.Float()
    minimum_snapshot = fields.Float(required=True)
    status = fields.Char(required=True)
    peringatan = fields.Text()
    rencana_id = fields.Many2one("bakeslane.rencana.produksi", required=True, ondelete="restrict")
    versi_hitung = fields.Integer(required=True)
    dihitung_pada = fields.Datetime(required=True)
    cutoff_stok = fields.Datetime(required=True)
    catatan = fields.Text()
