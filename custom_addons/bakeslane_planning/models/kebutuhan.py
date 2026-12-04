from odoo import api, fields, models
from odoo.exceptions import AccessError

from ..services import calc_plan as calc
from ..services.common import internal

STATUS_KEBUTUHAN = [(calc.CUKUP, 'Cukup'), (calc.KURANG, 'Kurang'), (calc.PERLU_DIPERIKSA, 'Perlu diperiksa')]


class KebutuhanBahan(models.Model):
    _inherit = 'bakeslane.kebutuhan.bahan'
    _order = 'rencana_id desc, versi_hitung desc, status, item_id, id'
    _rec_name = 'item_id'

    item_id = fields.Many2one(string='Bahan')
    satuan_id = fields.Many2one(string='Satuan Dasar')
    kebutuhan_total = fields.Float(string='Kebutuhan')
    stok_layak_snapshot = fields.Float(string='Stok Tersedia')
    kekurangan = fields.Float(string='Kekurangan')
    minimum_snapshot = fields.Float(string='Batas Minimum')
    status = fields.Selection(STATUS_KEBUTUHAN, string='Status')
    peringatan = fields.Text(string='Peringatan')
    rencana_id = fields.Many2one(string='Rencana Produksi')
    versi_hitung = fields.Integer(string='Versi Hitung')
    dihitung_pada = fields.Datetime(string='Dihitung Pada')
    cutoff_stok = fields.Datetime(string='Cutoff Stok')
    catatan = fields.Text(string='Catatan')
    terbaru = fields.Boolean(string='Hasil Terbaru', default=True, readonly=True)
    tanggal_target = fields.Date(related='rencana_id.tanggal_target', string='Tanggal Produksi', store=True)

    @api.model_create_multi
    def create(self, vals_list):
        if not internal(self.env):
            raise AccessError('Kebutuhan bahan dihitung oleh sistem.')
        return super().create(vals_list)

    def write(self, vals):
        if not internal(self.env):
            raise AccessError('Kebutuhan bahan hasil hitung sistem tidak dapat diubah.')
        return super().write(vals)

    def unlink(self):
        if not internal(self.env):
            raise AccessError('Kebutuhan bahan hasil hitung sistem tidak dapat dihapus.')
        return super().unlink()
