import math
from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError
from .guards import internal


class Consumption(models.Model):
    _name = 'bakeslane.pemakaian.bahan'
    _inherit = ['bakeslane.pemakaian.bahan', 'bakeslane.production.child.guard']
    item_id = fields.Many2one(string='Bahan Baku')
    lokasi_id = fields.Many2one(string='Lokasi Bahan')
    jumlah = fields.Float(string='Pemakaian Aktual')
    satuan_id = fields.Many2one(string='Satuan')
    faktor_dasar_snapshot = fields.Float(string='Faktor Saat Pembukuan', default=1, readonly=True)
    waktu = fields.Datetime(string='Waktu Pencatatan', default=fields.Datetime.now, readonly=True)
    pengguna_id = fields.Many2one(string='Petugas', default=lambda s: s.env.user, readonly=True)
    identitas_snapshot = fields.Json(readonly=True)
    saldo_tersedia = fields.Float(string='Saldo (Satuan Dasar)', compute='_compute_saldo')

    @api.depends('item_id', 'lokasi_id')
    def _compute_saldo(self):
        for r in self:
            r.saldo_tersedia = self.env['bakeslane.production.stock']._balance(r.item_id, r.lokasi_id) if r.item_id and r.lokasi_id else 0

    @api.constrains('jumlah', 'item_id', 'satuan_id')
    def _check_amount(self):
        for r in self:
            if not math.isfinite(r.jumlah) or r.jumlah < 0:
                raise ValidationError('Pemakaian aktual tidak boleh negatif atau tidak terhingga.')
            if r.item_id.jenis != 'bahan_baku' or r.satuan_id.dimensi != r.item_id.satuan_id.dimensi:
                raise ValidationError('Pilih bahan baku dan satuan yang kompatibel.')

    @api.model_create_multi
    def create(self, vals_list):
        if not internal(self.env) and any(set(v) & {'faktor_dasar_snapshot', 'identitas_snapshot', 'waktu', 'pengguna_id'} for v in vals_list):
            raise AccessError('Snapshot pemakaian diisi oleh sistem.')
        return super().create(vals_list)

    def write(self, vals):
        if not internal(self.env) and set(vals) & {'faktor_dasar_snapshot', 'identitas_snapshot', 'waktu', 'pengguna_id'}:
            raise AccessError('Snapshot pemakaian diisi oleh sistem.')
        return super().write(vals)
