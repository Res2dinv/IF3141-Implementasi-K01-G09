from odoo import fields, models

from ..services.common import SEMUA, hari_ini_lokal, awal_bulan, wajib_peran

GRUP_MANAJEMEN = 'bakeslane_contracts.group_owner,bakeslane_contracts.group_admin'


class RingkasanPersediaanWizard(models.TransientModel):
    """L-18 Dashboard Persediaan & Reject. Staf melihat versi tanpa kolom reject."""
    _name = 'bakeslane.analytics.ringkasan.wizard'
    _description = 'Dashboard Persediaan dan Reject'

    def _compute_display_name(self):
        for r in self:
            r.display_name = 'Persediaan dan Reject'

    tanggal_mulai = fields.Date(string='Periode Mulai', required=True,
                                default=lambda s: awal_bulan(hari_ini_lokal()))
    tanggal_akhir = fields.Date(string='Periode Akhir', required=True, default=lambda s: hari_ini_lokal())
    jenis = fields.Selection([('semua', 'Semua Item'), ('bahan_baku', 'Bahan Baku'), ('produk_jadi', 'Produk Jadi')],
                             string='Jenis Item', default='semua', required=True)
    info_sinkronisasi = fields.Char(string='Sinkronisasi Majoo Terakhir', readonly=True)
    reject_rate_total = fields.Char(string='Reject Rate Periode', readonly=True, groups=GRUP_MANAJEMEN)
    sudah_dihitung = fields.Boolean(readonly=True)
    baris_ids = fields.One2many('bakeslane.analytics.ringkasan.baris', 'wizard_id', string='Ringkasan', readonly=True)

    def action_tampilkan(self):
        self.ensure_one()
        wajib_peran(self.env, SEMUA)
        hasil = self.env['bakeslane.service.analytics'].susun_dasbor_persediaan(
            {'tanggal_mulai': self.tanggal_mulai, 'tanggal_akhir': self.tanggal_akhir, 'jenis': self.jenis})
        vals = {'info_sinkronisasi': hasil['info_sinkronisasi'], 'sudah_dihitung': True,
                'baris_ids': [(5, 0, 0)] + [(0, 0, b) for b in hasil['baris']]}
        # Field ber-groups ditulis dengan sudo; nilainya kosong untuk Staf (service tidak mengisinya).
        self.sudo().write(dict(vals, reject_rate_total=hasil['reject_rate_total']))
        return True

    def _aksi_drilldown(self, xmlid):
        return self.env.ref(xmlid).sudo().read()[0]

    def action_buka_saldo(self):
        return self._aksi_drilldown('bakeslane_analytics.action_laporan_inventaris')

    def action_buka_reject(self):
        return self._aksi_drilldown('bakeslane_analytics.action_laporan_reject')


class RingkasanPersediaanBaris(models.TransientModel):
    _name = 'bakeslane.analytics.ringkasan.baris'
    _description = 'Baris Dashboard Persediaan dan Reject'
    _order = 'jenis_item, id'

    wizard_id = fields.Many2one('bakeslane.analytics.ringkasan.wizard', required=True, ondelete='cascade')
    item_id = fields.Many2one('bakeslane.item.persediaan', string='Item', readonly=True)
    jenis_item = fields.Selection([('bahan_baku', 'Bahan Baku'), ('produk_jadi', 'Produk Jadi')], string='Jenis')
    satuan = fields.Char(string='Satuan')
    stok_saat_ini = fields.Float(string='Stok Layak Saat Ini')
    sisa_akhir_periode = fields.Float(string='Sisa Akhir Periode')
    batas_minimum = fields.Float(string='Batas Minimum')
    di_bawah_minimum = fields.Boolean(string='Di Bawah Minimum')
    # Kolom reject dibatasi di level field agar tidak terbuka lewat Export (Staf hanya persediaan).
    total_hasil = fields.Float(string='Total Hasil Produksi', groups=GRUP_MANAJEMEN)
    gagal_awal = fields.Float(string='Gagal Awal (Reject)', groups=GRUP_MANAJEMEN)
    reject_rate_label = fields.Char(string='Reject Rate', groups=GRUP_MANAJEMEN)
    reject_persediaan = fields.Float(string='Reject Persediaan', groups=GRUP_MANAJEMEN)
