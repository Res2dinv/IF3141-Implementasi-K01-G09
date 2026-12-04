from odoo import api, models

from ..services.common import MANAJEMEN, wajib_peran


class AksiAnalitik(models.AbstractModel):
    _name = 'bakeslane.analytics.aksi'
    _description = 'Aksi Dashboard dan Laporan Penjualan'

    def _aksi_penjualan(self, nama, views, context):
        wajib_peran(self.env, MANAJEMEN)
        return {'type': 'ir.actions.act_window', 'name': nama, 'res_model': 'bakeslane.analytics.penjualan',
                'views': [(False, v) for v in views],
                'context': dict(context, create=False, edit=False, delete=False)}

    @api.model
    def action_tren_penjualan(self):
        """L-21: tren jumlah dan nilai penjualan valid per tanggal/jam/kanal/produk."""
        return self._aksi_penjualan('Tren Penjualan', ['graph', 'pivot', 'list'], {
            'graph_measure': 'qty_bersih', 'graph_mode': 'line', 'graph_groupbys': ['tanggal:day'],
            'pivot_measures': ['qty_bersih', 'nilai_bersih'], 'pivot_row_groupby': ['tanggal:day'],
            'pivot_column_groupby': ['kanal']})

    @api.model
    def action_laporan_penjualan(self):
        return self._aksi_penjualan('Laporan Penjualan', ['pivot', 'list', 'graph'], {
            'pivot_measures': ['qty_bersih', 'nilai_bersih'], 'pivot_row_groupby': ['kelompok_id', 'item_id'],
            'pivot_column_groupby': ['tanggal:month']})
