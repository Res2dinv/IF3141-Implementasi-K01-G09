from odoo import api, fields, models

from ..services.calc import BELUM, label_metrik


class CatatanSistemAnalytics(models.Model):
    """Label hasil evaluasi: Float Odoo membaca NULL sebagai 0.0, sehingga status
    'tidak terdefinisi'/'belum dapat dihitung' disimpan di payload, bukan di field mape/mae."""
    _inherit = 'bakeslane.catatan.sistem'

    mape_label = fields.Char(string='MAPE', compute='_compute_label_evaluasi')
    mae_label = fields.Char(string='MAE', compute='_compute_label_evaluasi')
    ringkasan_impor = fields.Char(string='Ringkasan Impor', compute='_compute_ringkasan_impor')

    @api.depends('jenis', 'payload')
    def _compute_ringkasan_impor(self):
        for r in self:
            p = r.payload if isinstance(r.payload, dict) else {}
            r.ringkasan_impor = (
                f"{p.get('nama_berkas') or 'Berkas'}: valid {p.get('valid', 0)}, duplikat {p.get('duplikat', 0)}, "
                f"ditolak {p.get('ditolak', 0)}, ditandai {p.get('ditandai', 0)}"
            ) if r.jenis == 'impor_ulasan' else False

    @api.depends('jenis', 'mape', 'mae', 'payload')
    def _compute_label_evaluasi(self):
        for r in self:
            payload = r.payload if isinstance(r.payload, dict) else {}
            if r.jenis != 'evaluasi_ramalan':
                r.mape_label = r.mae_label = False
                continue
            r.mape_label = label_metrik(r.mape, payload.get('status_mape', BELUM), 1, '%')
            r.mae_label = label_metrik(r.mae, payload.get('status_mae', BELUM), 2)
