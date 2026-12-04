from odoo import fields, models


class ReturnAllocation(models.Model):
    _name = "bakeslane.alokasi.pengembalian"
    _description = "Alokasi Pengembalian"
    detail_pengembalian_id = fields.Many2one("bakeslane.detail.pengembalian.pos", required=True, ondelete="restrict")
    baris_mutasi_id = fields.Many2one("bakeslane.baris.mutasi", required=True, ondelete="restrict")
    jumlah_diterima = fields.Float(required=True)
    jumlah_layak = fields.Float(required=True)
