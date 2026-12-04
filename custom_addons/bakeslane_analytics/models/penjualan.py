from odoo import fields, models, tools


class PenjualanAnalitik(models.Model):
    _name = 'bakeslane.analytics.penjualan'
    _description = 'Penjualan Majoo untuk Analitik'
    _auto = False
    _rec_name = 'nama_sumber'
    _order = 'tanggal desc, jam desc, id desc'
    _depends = {
        'bakeslane.transaksi.pos': ['revisi_sumber_berlaku_id'],
        'bakeslane.revisi.transaksi.pos': ['waktu_transaksi', 'kanal', 'status_validasi', 'status_sumber'],
        'bakeslane.detail.revisi.pos': ['revisi_id', 'produk_sumber_id', 'jumlah', 'nilai_baris'],
        'bakeslane.produk.sumber.pos': ['item_id', 'nama_sumber'],
        'bakeslane.item.persediaan': ['kelompok_id'],
    }

    tanggal = fields.Date(string='Tanggal (WIB)', readonly=True)
    jam = fields.Integer(string='Jam (WIB)', readonly=True, group_operator=None)
    kanal = fields.Char(readonly=True)
    item_id = fields.Many2one('bakeslane.item.persediaan', string='Produk', readonly=True)
    kelompok_id = fields.Many2one('bakeslane.kelompok.produk', string='Kelompok Produk', readonly=True)
    nama_sumber = fields.Char(string='Produk Majoo', readonly=True)
    qty_bersih = fields.Float(string='Jumlah Penjualan', readonly=True)
    nilai_bersih = fields.Float(string='Nilai Penjualan (Rp)', readonly=True)

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        # Retur fisik terpisah tidak membuktikan refund; nilai dan jumlah mengikuti revisi Majoo.
        self.env.cr.execute('''
            CREATE VIEW bakeslane_analytics_penjualan AS
            SELECT d.id, jakarta.waktu::date AS tanggal, EXTRACT(HOUR FROM jakarta.waktu)::integer AS jam,
                   r.kanal, p.item_id, i.kelompok_id, p.nama_sumber,
                   d.jumlah AS qty_bersih, d.nilai_baris AS nilai_bersih
              FROM bakeslane_transaksi_pos t
              JOIN bakeslane_revisi_transaksi_pos r ON r.id = t.revisi_sumber_berlaku_id
              JOIN bakeslane_detail_revisi_pos d ON d.revisi_id = r.id
         LEFT JOIN bakeslane_produk_sumber_pos p ON p.id = d.produk_sumber_id
         LEFT JOIN bakeslane_item_persediaan i ON i.id = p.item_id
        CROSS JOIN LATERAL (SELECT r.waktu_transaksi AT TIME ZONE 'UTC' AT TIME ZONE 'Asia/Jakarta' AS waktu) jakarta
             WHERE r.status_validasi IN ('valid', 'unmapped')
               AND r.status_sumber IN ('paid', 'completed', 'corrected')
        ''')
