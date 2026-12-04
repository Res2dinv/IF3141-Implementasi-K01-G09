import base64

from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .common import AnalyticsCase

CSV = """tanggal,sumber,referensi_sumber,rating,skala_min,skala_max,kategori,ringkasan,kode_produk,nama_pelanggan,email
2026-11-01,Google Maps,GM-1,5,1,5,Rasa,Enak sekali,T-ROTI1,Budi,budi@mail.com
2026-11-02,Google Maps,GM-2,4,1,5,Pelayanan,Ramah. Kontak 081234567890 atau sari@mail.com,,Sari,sari@mail.com
2026-11-03,GoFood,GF-1,9,1,10,Kemasan,Rapi,T-ROTI1;TIDAK-ADA,,
2026-11-03,GoFood,GF-2,12,1,10,Rasa,Rating aneh,,,
2026-11-04,GoFood,GF-3,,1,10,Rasa,Tanpa rating,,,
2026-11-04,Google Maps,GM-1,3,1,5,Rasa,Duplikat dalam berkas,,,
"""


@tagged('post_install', '-at_install')
class TestUlasan(AnalyticsCase):
    def _impor(self, user, konten=CSV):
        wizard = self.env['bakeslane.ulasan.impor.wizard'].with_user(user).create(
            {'berkas': base64.b64encode(konten.encode()), 'nama_berkas': 'ulasan.csv'})
        wizard.action_impor()
        return wizard

    def test_impor_validasi_duplikat_dan_pii(self):
        w = self._impor(self.admin)
        self.assertEqual((w.jumlah_valid, w.jumlah_ditandai, w.jumlah_ditolak, w.jumlah_duplikat), (3, 1, 1, 1))
        self.assertEqual(w.status_impor, 'partial')
        Ulasan = self.env['bakeslane.ulasan']
        gm2 = Ulasan.search([('referensi_sumber', '=', 'GM-2')])
        self.assertNotIn('081234567890', gm2.ringkasan)
        self.assertNotIn('sari@mail.com', gm2.ringkasan)
        gf2 = Ulasan.search([('referensi_sumber', '=', 'GF-2')])
        self.assertEqual(gf2.status, 'perlu_diperiksa')
        gf1 = Ulasan.search([('referensi_sumber', '=', 'GF-1')])
        self.assertEqual(gf1.kaitan_ids.item_id, self.roti)
        self.assertEqual(gf1.skala_label, '1–10')
        catatan = self.env['bakeslane.catatan.sistem'].search([('jenis', '=', 'impor_ulasan')], limit=1)
        self.assertEqual(catatan.payload['valid'], 3)

        # Impor ulang berkas yang sama: tidak ada ulasan baru.
        total = Ulasan.search_count([])
        w2 = self._impor(self.admin)
        self.assertEqual(Ulasan.search_count([]), total)
        self.assertEqual(w2.jumlah_duplikat, 5)

    def test_statistik_hanya_skala_sebanding(self):
        self._impor(self.admin)
        hasil = self.env['bakeslane.service.feedback'].with_user(self.owner).rangkum_ulasan()
        per_skala = {r['skala']: r for r in hasil['per_skala']}
        self.assertAlmostEqual(per_skala['1–5']['rata_rata'], 4.5)
        self.assertEqual(per_skala['1–10']['jumlah'], 1)      # rating 12 tidak ikut
        self.assertEqual(hasil['perlu_diperiksa'], 1)

    def test_header_wajib_dan_akses(self):
        with self.assertRaises(UserError):
            self._impor(self.admin, 'tanggal,sumber,rating\n2026-11-01,GM,5\n')
        with self.assertRaises(AccessError):
            self._impor(self.staff)
        with self.assertRaises(AccessError):
            self.env['bakeslane.ulasan'].with_user(self.owner).create({
                'sumber': 'X', 'referensi_sumber': 'X-1', 'tanggal': '2026-11-01', 'kategori': 'Rasa',
                'ringkasan': 'ok', 'rating': 4, 'skala_min': 1, 'skala_max': 5})

    def test_input_manual_membersihkan_pii(self):
        ulasan = self.env['bakeslane.ulasan'].with_user(self.admin).create({
            'sumber': 'Instagram', 'referensi_sumber': 'IG-1', 'tanggal': '2026-11-05', 'kategori': 'Rasa',
            'ringkasan': 'Kata @pelanggan_x enak, info www.contoh.id', 'rating': 4, 'skala_min': 1, 'skala_max': 5})
        self.assertNotIn('@pelanggan_x', ulasan.ringkasan)
        self.assertNotIn('www.contoh.id', ulasan.ringkasan)
        self.assertEqual(ulasan.status, 'valid')
