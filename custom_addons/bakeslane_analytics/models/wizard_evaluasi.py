from datetime import timedelta

from odoo import fields, models

from ..services.calc import BELUM, label_metrik
from ..services.common import MANAJEMEN, akhir_bulan, awal_bulan, hari_ini_lokal, wajib_peran


def _bulan_lalu():
    return awal_bulan(awal_bulan(hari_ini_lokal()) - timedelta(days=1))


class EvaluasiWizard(models.TransientModel):
    """L-17 Evaluasi akurasi peramalan bulanan (MAPE/MAE).

    Hasil disalin ke wizard agar Owner dapat melihatnya tanpa membaca catatan sistem secara langsung.
    """
    _name = 'bakeslane.analytics.evaluasi.wizard'
    _description = 'Evaluasi Akurasi Peramalan'

    def _compute_display_name(self):
        for r in self:
            r.display_name = 'Evaluasi Akurasi'

    bulan_target = fields.Date(string='Bulan Evaluasi', required=True, default=lambda s: _bulan_lalu(),
                               help='Pilih tanggal mana pun di bulan yang dievaluasi.')
    n = fields.Integer(string='n (hari, bila ramalan perlu dihitung)', default=7, required=True)
    sudah_dihitung = fields.Boolean(readonly=True)
    catatan_sistem_ref = fields.Integer(string='ID Catatan Evaluasi', readonly=True)
    periode = fields.Char(string='Periode', readonly=True)
    mape_label = fields.Char(string='MAPE', readonly=True)
    mae_label = fields.Char(string='MAE', readonly=True)
    pasangan_lengkap = fields.Integer(string='Pasangan Lengkap', readonly=True)
    pengecualian_nol = fields.Integer(string='Pengecualian Aktual 0 (MAPE)', readonly=True)
    data_tidak_lengkap = fields.Integer(string='Pasangan Tidak Lengkap', readonly=True)
    keterbatasan = fields.Text(string='Keterbatasan', readonly=True)
    status_evaluasi = fields.Selection([('success', 'Lengkap'), ('partial', 'Sebagian (ada data tidak lengkap)')],
                                       string='Status', readonly=True)
    detail_ids = fields.Many2many('bakeslane.detail.evaluasi', 'bakeslane_eval_wizard_detail_rel',
                                  'wizard_id', 'detail_id', string='Perbandingan Ramalan vs Aktual', readonly=True)

    def action_evaluasi(self):
        self.ensure_one()
        wajib_peran(self.env, MANAJEMEN)
        catatan = self.env['bakeslane.service.analytics'].evaluasi_ramalan(
            {'bulan_target': self.bulan_target, 'n': self.n})
        payload = catatan.payload or {}
        detail = self.env['bakeslane.detail.evaluasi'].sudo().search([('catatan_sistem_id', '=', catatan.id)])
        mulai = awal_bulan(self.bulan_target)
        akhir = min(akhir_bulan(mulai), hari_ini_lokal() - timedelta(days=1))
        self.write({
            'sudah_dihitung': True, 'catatan_sistem_ref': catatan.id,
            'periode': f'{mulai:%d-%m-%Y} s.d. {akhir:%d-%m-%Y}',
            'mape_label': label_metrik(catatan.mape, payload.get('status_mape', BELUM), 1, '%'),
            'mae_label': label_metrik(catatan.mae, payload.get('status_mae', BELUM), 2),
            'pasangan_lengkap': catatan.pasangan_lengkap, 'pengecualian_nol': catatan.pengecualian_nol,
            'data_tidak_lengkap': catatan.data_tidak_lengkap, 'status_evaluasi': catatan.status,
            'keterbatasan': '\n'.join(f'• {k}' for k in payload.get('keterbatasan', [])),
            'detail_ids': [(6, 0, detail.ids)],
        })
        return True

    def action_buka_detail(self):
        self.ensure_one()
        action = self.env.ref('bakeslane_analytics.action_detail_evaluasi').sudo().read()[0]
        action['domain'] = [('id', 'in', self.detail_ids.ids)]
        return action
