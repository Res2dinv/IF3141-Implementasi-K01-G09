from datetime import date, timedelta

from odoo.tests.common import BaseCase

from ..services.calc_forecast import DATA_TIDAK_CUKUP, VALID, hitung_moving_average, periksa_n

T = date(2026, 11, 20)


def h(k):
    return T - timedelta(days=k)


class TestCalcForecast(BaseCase):
    def test_rata_rata_sama_dengan_hitungan_manual(self):
        penjualan = {h(1): 10, h(2): 14, h(3): 9, h(4): 100}
        hasil = hitung_moving_average(T, 3, penjualan, {h(1), h(2), h(3), h(4)})
        self.assertEqual(hasil['status'], VALID)
        self.assertAlmostEqual(hasil['nilai'], (10 + 14 + 9) / 3)
        self.assertEqual(hasil['observasi'], [(h(3), 9.0), (h(2), 14.0), (h(1), 10.0)])
        self.assertEqual(hasil['hari_hilang'], [])

    def test_nol_terkonfirmasi_dihitung_hari_hilang_tidak(self):
        hasil = hitung_moving_average(T, 3, {h(1): 6, h(4): 9}, {h(1), h(2), h(4)})
        self.assertEqual(hasil['status'], VALID)
        self.assertAlmostEqual(hasil['nilai'], (6 + 0 + 9) / 3)
        self.assertEqual([d for d, _ in hasil['observasi']], [h(4), h(2), h(1)])
        self.assertEqual(hasil['hari_hilang'], [h(3)])

    def test_hari_tutup_dilewati(self):
        hasil = hitung_moving_average(T, 2, {h(1): 4, h(2): 50, h(3): 8}, {h(1), h(2), h(3)}, tutup={h(2)})
        self.assertAlmostEqual(hasil['nilai'], (4 + 8) / 2)
        self.assertEqual(hasil['hari_tutup'], [h(2)])
        self.assertEqual(hasil['hari_hilang'], [])

    def test_n_melebihi_histori_data_tidak_cukup(self):
        hasil = hitung_moving_average(T, 5, {h(1): 3, h(2): 4}, {h(1), h(2)})
        self.assertEqual(hasil['status'], DATA_TIDAK_CUKUP)
        self.assertIsNone(hasil['nilai'])
        self.assertEqual(len(hasil['observasi']), 2)
        self.assertEqual(len(hasil['hari_hilang']), 58)

    def test_maksimal_enam_puluh_hari(self):
        tercakup = {h(k) for k in range(1, 80)}
        hasil = hitung_moving_average(T, 61, {}, tercakup)
        self.assertEqual(hasil['status'], DATA_TIDAK_CUKUP)
        self.assertEqual(len(hasil['observasi']), 60)
        self.assertEqual(hasil['batas_awal'], h(60))

    def test_data_tanggal_target_dan_sesudahnya_diabaikan(self):
        penjualan = {T: 1000, T + timedelta(days=1): 1000, h(1): 2, h(2): 4}
        hasil = hitung_moving_average(T, 2, penjualan, {T, T + timedelta(days=1), h(1), h(2)})
        self.assertAlmostEqual(hasil['nilai'], 3)

    def test_n_tidak_valid_ditolak(self):
        for n in (0, -1, 1.5, '3', None, True):
            with self.assertRaises(ValueError, msg=repr(n)):
                periksa_n(n)
            with self.assertRaises(ValueError):
                hitung_moving_average(T, n, {}, set())
        self.assertEqual(periksa_n(1), 1)
