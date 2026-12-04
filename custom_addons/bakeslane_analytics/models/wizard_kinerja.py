from odoo import api, fields, models

from ..services.common import MANAJEMEN, awal_bulan, hari_ini_lokal, wajib_peran

MODE = [('internal', 'Ringkasan Kinerja (internal)'), ('investor', 'Ringkasan Investor')]


class KinerjaWizard(models.TransientModel):
    """Laporan Ringkasan Kinerja dan Ringkasan Investor (FR-14).

    Mode Investor hanya berisi angka agregat bulanan: tanpa transaksi, pengguna, atau penyuplai.
    """
    _name = 'bakeslane.analytics.kinerja.wizard'
    _description = 'Ringkasan Kinerja Bulanan'

    @api.depends('mode')
    def _compute_display_name(self):
        for r in self:
            r.display_name = dict(MODE).get(r.mode, 'Ringkasan Kinerja')

    mode = fields.Selection(MODE, string='Jenis Ringkasan', default='internal', required=True)
    tanggal_mulai = fields.Date(string='Periode Mulai', required=True,
                                default=lambda s: awal_bulan(hari_ini_lokal()).replace(month=1))
    tanggal_akhir = fields.Date(string='Periode Akhir', required=True, default=lambda s: hari_ini_lokal())
    info_sinkronisasi = fields.Char(string='Data Penjualan Diperbarui', readonly=True)
    catatan = fields.Char(string='Catatan', readonly=True)
    sudah_dihitung = fields.Boolean(readonly=True)
    baris_ids = fields.One2many('bakeslane.analytics.kinerja.baris', 'wizard_id', string='Ringkasan Bulanan',
                                readonly=True)

    def action_tampilkan(self):
        self.ensure_one()
        wajib_peran(self.env, MANAJEMEN)
        hasil = self.env['bakeslane.service.analytics'].susun_ringkasan_kinerja(
            {'tanggal_mulai': self.tanggal_mulai, 'tanggal_akhir': self.tanggal_akhir})
        kolom = ('bulan', 'qty_penjualan', 'nilai_penjualan', 'total_produksi', 'gagal_awal',
                 'reject_rate', 'reject_rate_label', 'reject_persediaan')
        self.write({
            'sudah_dihitung': True, 'info_sinkronisasi': hasil['info_sinkronisasi'],
            'catatan': False if hasil['penjualan_tersedia'] else
                       'Data penjualan Majoo belum tersedia; kolom penjualan bernilai 0.',
            'baris_ids': [(5, 0, 0)] + [(0, 0, {k: b[k] for k in kolom}) for b in hasil['baris']],
        })
        return True

    def action_tabel_ekspor(self):
        """Buka baris sebagai list agar dapat diunduh dengan Export bawaan (CSV/XLSX)."""
        self.ensure_one()
        wajib_peran(self.env, MANAJEMEN)
        view = 'view_kinerja_baris_investor_list' if self.mode == 'investor' else 'view_kinerja_baris_list'
        return {'type': 'ir.actions.act_window', 'res_model': 'bakeslane.analytics.kinerja.baris',
                'name': dict(MODE)[self.mode], 'view_mode': 'tree',
                'views': [(self.env.ref(f'bakeslane_analytics.{view}').id, 'list')],
                'domain': [('wizard_id', '=', self.id)], 'context': {'create': False, 'delete': False}}


class KinerjaBaris(models.TransientModel):
    _name = 'bakeslane.analytics.kinerja.baris'
    _description = 'Baris Ringkasan Kinerja Bulanan'
    _order = 'bulan'
    _rec_name = 'bulan_label'

    wizard_id = fields.Many2one('bakeslane.analytics.kinerja.wizard', required=True, ondelete='cascade')
    bulan = fields.Date(string='Awal Bulan')
    bulan_label = fields.Char(string='Bulan', compute='_compute_bulan_label')
    qty_penjualan = fields.Float(string='Penjualan (pcs)', digits=(16, 0))
    nilai_penjualan = fields.Float(string='Nilai Penjualan (Rp)', digits=(16, 0))
    total_produksi = fields.Float(string='Total Produksi (pcs)', digits=(16, 0))
    gagal_awal = fields.Float(string='Gagal Awal (pcs)', digits=(16, 0))
    reject_rate = fields.Float(string='Reject Rate (%)', digits=(16, 1), group_operator=None)
    reject_rate_label = fields.Char(string='Reject Rate')
    reject_persediaan = fields.Float(string='Reject Persediaan (pcs)', digits=(16, 0))

    @api.depends('bulan')
    def _compute_bulan_label(self):
        for r in self:
            r.bulan_label = r.bulan.strftime('%Y-%m') if r.bulan else ''
