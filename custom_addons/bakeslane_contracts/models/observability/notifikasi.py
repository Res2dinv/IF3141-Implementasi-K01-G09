from odoo import fields, models


class Notification(models.Model):
    _name = "bakeslane.notifikasi"
    _description = "Episode notifikasi"
    _order = "waktu desc, id desc"
    kunci_kondisi = fields.Char(required=True, index=True)
    nomor_episode = fields.Integer(required=True)
    jenis = fields.Char(required=True)
    item_id = fields.Many2one("bakeslane.item.persediaan", ondelete="restrict")
    temuan_id = fields.Many2one("bakeslane.temuan.selisih", ondelete="restrict")
    waktu = fields.Datetime(required=True)
    pesan = fields.Text(required=True)
    aktif = fields.Boolean(default=True, index=True)
    penerima_ids = fields.One2many("bakeslane.penerima.notifikasi", "notifikasi_id")
    _sql_constraints = [
        ('episode_unique', 'UNIQUE(kunci_kondisi, nomor_episode)', 'Nomor episode harus unik untuk setiap kondisi.'),
        ('episode_positive', 'CHECK (nomor_episode > 0)', 'Nomor episode harus positif.'),
    ]
