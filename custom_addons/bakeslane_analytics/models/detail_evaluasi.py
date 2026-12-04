from odoo import fields, models


class DetailEvaluasi(models.Model):
    _inherit = 'bakeslane.detail.evaluasi'
    _order = 'tanggal_target desc, kelompok_id, id'

    tanggal_target = fields.Date(string='Tanggal')
    kelompok_id = fields.Many2one(string='Kelompok Produk')
    ramalan_id = fields.Many2one(string='Ramalan Dasar')
    ramalan_snapshot = fields.Float(string='Ramalan (F)', digits=(16, 2), group_operator='sum')
    aktual_snapshot = fields.Float(string='Aktual (A)', digits=(16, 2), group_operator='sum')
    lengkap = fields.Boolean(string='Pasangan Lengkap')
    produk_habis = fields.Boolean(string='Produk Habis')
    # Rata-rata galat absolut atas pasangan lengkap = MAE per kelompok di pivot.
    galat_absolut = fields.Float(string='Galat Absolut |A−F|', digits=(16, 2), group_operator='avg')
    # Tidak diagregasi: rata-rata pivot akan ikut menghitung A = 0 yang dikecualikan dari MAPE.
    galat_persen = fields.Float(string='Galat Persen (%)', digits=(16, 1), group_operator=None)
    catatan = fields.Text(string='Catatan')
