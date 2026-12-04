from odoo.tests.common import BaseCase

from ..services.calc import (BELUM, TERHITUNG, TIDAK_TERDEFINISI, bersihkan_pii, hitung_mae_mape,
                             label_metrik, label_reject_rate)


class TestCalc(BaseCase):
    def test_mae_mape_manual(self):
        hasil = hitung_mae_mape([(10, 8), (20, 25), (0, 3)])
        self.assertAlmostEqual(hasil['mae'], (2 + 5 + 3) / 3)
        # MAPE hanya atas A > 0: (2/10 + 5/20) / 2 x 100 = 22.5
        self.assertAlmostEqual(hasil['mape'], 22.5)
        self.assertEqual(hasil['pengecualian_nol'], 1)
        self.assertEqual(hasil['jumlah'], 3)
        self.assertEqual(label_metrik(hasil['mape'], hasil['status_mape'], 1, '%'), '22.5%')
        self.assertEqual(label_metrik(hasil['mae'], hasil['status_mae'], 2), '3.33')

    def test_semua_aktual_nol_mape_tidak_terdefinisi(self):
        hasil = hitung_mae_mape([(0, 2), (0, 4)])
        self.assertEqual(hasil['status_mape'], TIDAK_TERDEFINISI)
        self.assertIsNone(hasil['mape'])
        self.assertEqual(hasil['status_mae'], TERHITUNG)
        self.assertAlmostEqual(hasil['mae'], 3)
        self.assertEqual(label_metrik(None, hasil['status_mape'], 1), 'Tidak terdefinisi')

    def test_tanpa_pasangan_belum_dapat_dihitung(self):
        hasil = hitung_mae_mape([])
        self.assertEqual((hasil['status_mae'], hasil['status_mape']), (BELUM, BELUM))
        self.assertEqual(label_metrik(None, hasil['status_mae'], 2), 'Belum dapat dihitung')

    def test_pembersih_data_pribadi(self):
        teks = ('Hubungi saya di budi.s@mail.com atau 0812-3456-7890 / +62 811 2233 4455, '
                'cek https://contoh.id/review dan @budi_s. Roti 2026 enak, rating 5.')
        bersih = bersihkan_pii(teks)
        for pii in ('budi.s@mail.com', '0812-3456-7890', '811 2233 4455', 'https://contoh.id', '@budi_s'):
            self.assertNotIn(pii, bersih)
        self.assertIn('Roti 2026 enak, rating 5.', bersih)

    def test_label_reject_rate(self):
        self.assertEqual(label_reject_rate(None), 'Tidak dapat dihitung')
        self.assertEqual(label_reject_rate(12.345), '12.3%')
