from datetime import date, timedelta

from odoo.exceptions import AccessError
from odoo.tests import tagged
from odoo.addons.bakeslane_production.models.guards import INTERNAL

from ..services.common import awal_hari_utc, hari_ini_lokal
from .common import AnalyticsCase


@tagged('post_install', '-at_install')
class TestDashboard(AnalyticsCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.resep = cls.env['bakeslane.resep'].create({
            'item_id': cls.roti.id, 'nomor_versi': 1, 'hasil_acuan': 10, 'satuan_id': cls.pcs.id,
            'berlaku_mulai': date(2026, 1, 1), 'status': 'draft',
            'komponen_ids': [(0, 0, {'item_id': cls.tepung.id, 'jumlah': 1, 'satuan_id': cls.kg.id})]})
        cls.resep.action_aktifkan()
        cls.env['bakeslane.konversi.satuan'].create({
            'item_id': cls.tepung.id, 'satuan_asal_id': cls.kg.id, 'satuan_tujuan_id': cls.g.id,
            'faktor': 1000, 'berlaku_mulai': date(2026, 1, 1)})

    def _batch(self, total, gagal, waktu):
        return self.env['bakeslane.batch.produksi'].with_context(_production_capability=INTERNAL).create({
            'item_id': self.roti.id, 'resep_id': self.resep.id, 'lokasi_id': self.lokasi.id,
            'waktu_mulai': waktu, 'total_hasil': total, 'lolos_awal': total - gagal, 'gagal_awal': gagal,
            'status': 'posted', 'resep_snapshot': {'komponen': []}, 'pengguna_id': self.env.uid})

    def _ringkasan(self, user, mulai, akhir):
        wizard = self.env['bakeslane.analytics.ringkasan.wizard'].with_user(user).create(
            {'tanggal_mulai': mulai, 'tanggal_akhir': akhir, 'jenis': 'semua'})
        wizard.action_tampilkan()
        return wizard

    def test_stok_sisa_akhir_periode_dan_reject_rate(self):
        hari_ini = hari_ini_lokal()
        awal = hari_ini - timedelta(days=10)
        self._mutasi(self.tepung, 500, awal_hari_utc(awal) + timedelta(hours=3))
        self._mutasi(self.tepung, -450, awal_hari_utc(hari_ini) + timedelta(hours=1))
        waktu_batch = awal_hari_utc(awal) + timedelta(hours=4)
        self._batch(100, 10, waktu_batch)
        self._batch(50, 5, waktu_batch)
        self._batch(0, 0, waktu_batch)            # total 0 tidak ikut reject rate

        wizard = self._ringkasan(self.owner, awal, hari_ini - timedelta(days=1))
        tepung = wizard.baris_ids.filtered(lambda b: b.item_id == self.tepung)
        self.assertEqual(tepung.stok_saat_ini, 50)
        self.assertEqual(tepung.sisa_akhir_periode, 500)
        self.assertTrue(tepung.di_bawah_minimum)
        roti = wizard.baris_ids.filtered(lambda b: b.item_id == self.roti)
        self.assertEqual((roti.total_hasil, roti.gagal_awal), (150, 15))
        self.assertEqual(roti.reject_rate_label, '10.0%')      # Σ gagal / Σ total, bukan rata-rata
        self.assertTrue(wizard.info_sinkronisasi)

    def test_staf_hanya_persediaan(self):
        self._mutasi(self.tepung, 200)
        wizard = self._ringkasan(self.staff, hari_ini_lokal(), hari_ini_lokal())
        baris = wizard.baris_ids.filtered(lambda b: b.item_id == self.tepung)
        self.assertEqual(baris.stok_saat_ini, 200)
        with self.assertRaises(AccessError):
            baris.read(['reject_rate_label'])
        with self.assertRaises(AccessError):
            self.env['bakeslane.analytics.estimasi.wizard'].with_user(self.staff).create(
                {'tanggal_mulai': hari_ini_lokal(), 'tanggal_akhir': hari_ini_lokal()}).action_hitung()
        with self.assertRaises(AccessError):
            self.env['bakeslane.analytics.kinerja.wizard'].with_user(self.staff).create({}).action_tampilkan()

    def test_ringkasan_kinerja_investor(self):
        bulan_ini = hari_ini_lokal().replace(day=1)
        self._batch(200, 20, awal_hari_utc(bulan_ini) + timedelta(hours=5))
        wizard = self.env['bakeslane.analytics.kinerja.wizard'].with_user(self.owner).create(
            {'mode': 'investor', 'tanggal_mulai': bulan_ini, 'tanggal_akhir': hari_ini_lokal()})
        wizard.action_tampilkan()
        self.assertEqual(len(wizard.baris_ids), 1)
        self.assertEqual(wizard.baris_ids.total_produksi, 200)
        self.assertEqual(wizard.baris_ids.reject_rate_label, '10.0%')
        aksi = wizard.action_tabel_ekspor()
        self.assertEqual(aksi['res_model'], 'bakeslane.analytics.kinerja.baris')

    def test_laporan_mengikuti_revisi_majoo_dan_estimasi_tidak_mengubah_stok(self):
        hari = date(2026, 11, 1)
        pos = self.env['bakeslane.service.pos'].with_user(self.admin)
        sumber = pos.atur_konfigurasi({
            'kode': 'ANALYTICS', 'nama': 'Majoo Uji', 'identitas_outlet': 'OUTLET-UJI',
            'jenis_akses': 'scheduled_import', 'lokasi_id': self.lokasi.id})
        pemetaan = {'sumber_id': sumber.id, 'id_produk_eksternal': 'ROTI'}
        row = dict(pemetaan, id_transaksi_eksternal='SALE', waktu_transaksi='2026-10-31 17:30:00',
                   status_sumber='paid', kanal='Online', jumlah=4, nilai_baris=40000)
        revisi = pos.impor_transaksi({'sumber_id': sumber.id, 'rows': [row]})
        analytics = self.env['bakeslane.service.analytics'].with_user(self.owner)
        periode = {'tanggal_mulai': hari, 'tanggal_akhir': hari}
        hasil = analytics.hitung_estimasi_bahan_penjualan(periode)
        self.assertEqual([b['qty_terjual'] for b in hasil['belum']], [4])
        pos.petakan_produk(dict(pemetaan, item_id=self.roti.id))

        Report = self.env['bakeslane.analytics.penjualan']
        baris = Report.with_user(self.owner).search([])
        self.assertEqual((baris.tanggal, baris.jam, baris.item_id, baris.kelompok_id),
                         (hari, 0, self.roti, self.kelompok))
        with self.assertRaises(AccessError):
            revisi.sudo().detail_ids.with_user(self.owner).read(['data_sumber'])
        with self.assertRaises(AccessError):
            Report.with_user(self.staff).search([])

        koreksi = dict(row, status_sumber='corrected', jumlah=2, nilai_baris=18000)
        for _ in range(2):
            pos.impor_transaksi({'sumber_id': sumber.id, 'rows': [koreksi]})
        self.assertEqual(analytics.susun_tren_penjualan(dict(periode, dimensi='kanal')),
                         [{'dimensi': 'Online', 'qty': 2, 'nilai': 18000}])
        self.assertEqual(analytics.susun_tren_penjualan(dict(periode, dimensi='jam')),
                         [{'dimensi': 0, 'qty': 2, 'nilai': 18000}])
        bulanan = analytics.susun_ringkasan_kinerja(periode)['baris']
        self.assertEqual([(b['qty_penjualan'], b['nilai_penjualan']) for b in bulanan], [(2, 18000)])
        jumlah_mutasi = self.env['bakeslane.baris.mutasi'].search_count([])
        hasil = analytics.hitung_estimasi_bahan_penjualan(periode)
        self.assertEqual(hasil['per_bahan'], [{'item_id': self.tepung.id, 'jumlah': 200}])
        self.assertEqual(self.env['bakeslane.baris.mutasi'].search_count([]), jumlah_mutasi)

        pos.impor_transaksi({'sumber_id': sumber.id, 'rows': [dict(row, status_sumber='refunded')]})
        self.assertFalse(analytics.susun_tren_penjualan(periode))
