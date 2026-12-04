from odoo.tests.common import BaseCase

from ..services import calc_plan as calc


class TestCalcPlan(BaseCase):
    def test_usulan_sama_dengan_hitungan_manual(self):
        r = calc.ramalan_produk(100, 60)
        self.assertAlmostEqual(r, 60)
        hasil = calc.hitung_usulan(r, 15, 0.1, 1)
        self.assertEqual(hasil['status'], calc.DIHITUNG)
        self.assertAlmostEqual(hasil['bersih'], 45)
        self.assertEqual(hasil['usulan'], 50)

    def test_pembulatan_kelipatan(self):
        self.assertEqual(calc.hitung_usulan(40, 0, 0.1, 6)['usulan'], 48)
        self.assertEqual(calc.bulatkan_kelipatan(12, 6), 12)
        self.assertEqual(calc.bulatkan_kelipatan(12.01, 6), 18)
        self.assertEqual(calc.bulatkan_kelipatan(4.2, 0), 5)

    def test_derau_float_tidak_menaikkan_kelipatan(self):
        self.assertGreater(17 / (1 - 0.32), 25)
        self.assertEqual(calc.hitung_usulan(17, 0, 0.32, 1)['usulan'], 25)
        self.assertAlmostEqual(calc.hitung_usulan(30, 0, 0.1, 2.5)['usulan'], 35)

    def test_stok_melebihi_ramalan_usulan_nol(self):
        hasil = calc.hitung_usulan(20, 35, 0.05, 6)
        self.assertEqual((hasil['status'], hasil['bersih'], hasil['usulan']), (calc.DIHITUNG, 0, 0))

    def test_reject_100_atau_kosong_tidak_dapat_dihitung(self):
        for rate in (1.0, 1.2, None):
            hasil = calc.hitung_usulan(20, 0, rate, 1)
            self.assertEqual(hasil['status'], calc.TIDAK_DAPAT)
            self.assertEqual(hasil['usulan'], 0)
            self.assertTrue(hasil['alasan'])
        self.assertEqual(calc.hitung_usulan(None, 0, 0.1, 1)['status'], calc.TIDAK_DAPAT)

    def test_proporsi_100_dengan_toleransi(self):
        self.assertTrue(calc.proporsi_lengkap([33.33, 33.33, 33.34]))
        self.assertTrue(calc.proporsi_lengkap([33.333, 33.333, 33.333]))
        self.assertFalse(calc.proporsi_lengkap([60, 30]))
        self.assertFalse(calc.proporsi_lengkap([60, 40.02]))
        self.assertFalse(calc.proporsi_lengkap([]))

    def test_kebutuhan_dan_kekurangan_bahan(self):
        keb = calc.kebutuhan_komponen(50, 10, 1, 1000)
        self.assertAlmostEqual(keb, 5000)
        self.assertAlmostEqual(calc.kekurangan(keb, 3000), 2000)
        self.assertEqual(calc.kekurangan(keb, 8000), 0)
        self.assertEqual(calc.status_kebutuhan(keb, 3000), calc.KURANG)
        self.assertEqual(calc.status_kebutuhan(keb, 5000), calc.CUKUP)
        self.assertEqual(calc.status_kebutuhan(keb, 9000, lengkap=False), calc.PERLU_DIPERIKSA)

    def test_label_reject_satu_desimal(self):
        self.assertEqual(calc.label_persen(0.0512), '5.1%')
        self.assertEqual(calc.label_persen(None), 'Tidak dapat dihitung')
