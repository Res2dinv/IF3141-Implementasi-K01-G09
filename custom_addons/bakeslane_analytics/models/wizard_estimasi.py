from odoo import fields, models

from ..services.common import MANAJEMEN, awal_bulan, hari_ini_lokal, wajib_peran


class EstimasiBahanWizard(models.TransientModel):
    """L-16 Estimasi pemakaian bahan dari penjualan (FR-06). Hanya analitik: saldo tidak berubah."""
    _name = 'bakeslane.analytics.estimasi.wizard'
    _description = 'Estimasi Pemakaian Bahan dari Penjualan'

    def _compute_display_name(self):
        for r in self:
            r.display_name = 'Estimasi Bahan'

    tanggal_mulai = fields.Date(string='Periode Mulai', required=True,
                                default=lambda s: awal_bulan(hari_ini_lokal()))
    tanggal_akhir = fields.Date(string='Periode Akhir', required=True, default=lambda s: hari_ini_lokal())
    sudah_dihitung = fields.Boolean(readonly=True)
    bahan_ids = fields.One2many('bakeslane.analytics.estimasi.bahan', 'wizard_id', string='Per Bahan', readonly=True)
    rinci_ids = fields.One2many('bakeslane.analytics.estimasi.rinci', 'wizard_id', string='Per Produk', readonly=True)
    belum_ids = fields.One2many('bakeslane.analytics.estimasi.belum', 'wizard_id', string='Belum Dapat Dihitung',
                                readonly=True)

    def action_hitung(self):
        self.ensure_one()
        wajib_peran(self.env, MANAJEMEN)
        hasil = self.env['bakeslane.service.analytics'].hitung_estimasi_bahan_penjualan(
            {'tanggal_mulai': self.tanggal_mulai, 'tanggal_akhir': self.tanggal_akhir})
        Item = self.env['bakeslane.item.persediaan'].sudo()
        self.write({
            'sudah_dihitung': True,
            'bahan_ids': [(5, 0, 0)] + [(0, 0, {'item_id': b['item_id'], 'jumlah': b['jumlah'],
                                                'satuan': Item.browse(b['item_id']).satuan_id.nama})
                                        for b in hasil['per_bahan']],
            'rinci_ids': [(5, 0, 0)] + [(0, 0, {'produk_id': r['produk_id'], 'bahan_id': r['bahan_id'],
                                                'qty_terjual': r['qty_terjual'], 'jumlah': r['jumlah'],
                                                'satuan': Item.browse(r['bahan_id']).satuan_id.nama})
                                        for r in hasil['rinci']],
            'belum_ids': [(5, 0, 0)] + [(0, 0, b) for b in hasil['belum']],
        })
        return True


class EstimasiBahan(models.TransientModel):
    _name = 'bakeslane.analytics.estimasi.bahan'
    _description = 'Estimasi Pemakaian per Bahan'
    _order = 'jumlah desc'

    wizard_id = fields.Many2one('bakeslane.analytics.estimasi.wizard', required=True, ondelete='cascade')
    item_id = fields.Many2one('bakeslane.item.persediaan', string='Bahan', readonly=True)
    jumlah = fields.Float(string='Estimasi Pemakaian', digits=(16, 2))
    satuan = fields.Char(string='Satuan Dasar')


class EstimasiRinci(models.TransientModel):
    _name = 'bakeslane.analytics.estimasi.rinci'
    _description = 'Estimasi Pemakaian per Produk dan Bahan'
    _order = 'produk_id, bahan_id'

    wizard_id = fields.Many2one('bakeslane.analytics.estimasi.wizard', required=True, ondelete='cascade')
    produk_id = fields.Many2one('bakeslane.item.persediaan', string='Produk', readonly=True)
    bahan_id = fields.Many2one('bakeslane.item.persediaan', string='Bahan', readonly=True)
    qty_terjual = fields.Float(string='Produk Terjual')
    jumlah = fields.Float(string='Estimasi Bahan', digits=(16, 2))
    satuan = fields.Char(string='Satuan Dasar')


class EstimasiBelum(models.TransientModel):
    _name = 'bakeslane.analytics.estimasi.belum'
    _description = 'Produk Belum Dapat Diestimasi'

    wizard_id = fields.Many2one('bakeslane.analytics.estimasi.wizard', required=True, ondelete='cascade')
    produk = fields.Char(string='Produk')
    produk_id = fields.Many2one('bakeslane.item.persediaan', string='Produk Bakeslane', readonly=True)
    alasan = fields.Char(string='Alasan')
    qty_terjual = fields.Float(string='Jumlah Terjual')
