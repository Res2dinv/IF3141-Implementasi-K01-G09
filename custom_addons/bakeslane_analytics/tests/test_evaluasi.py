from datetime import date

from odoo.exceptions import AccessError
from odoo.tests import tagged

from .common import AnalyticsCase


@tagged('post_install', '-at_install')
class TestEvaluasi(AnalyticsCase):
    def test_tanpa_data_tidak_dianggap_nol(self):
        wizard = self.env['bakeslane.analytics.evaluasi.wizard'].with_user(self.owner).create(
            {'bulan_target': date(2026, 10, 1)})
        wizard.action_evaluasi()
        self.assertEqual((wizard.status_evaluasi, wizard.pasangan_lengkap), ('partial', 0))

    def test_staf_tidak_dapat_mengevaluasi(self):
        with self.assertRaises(AccessError):
            self.env['bakeslane.service.analytics'].with_user(self.staff).evaluasi_ramalan(
                {'bulan_target': date(2026, 11, 1), 'n': 7})

    def test_label_catatan_evaluasi(self):
        catatan = self.env['bakeslane.catatan.sistem'].create({
            'jenis': 'evaluasi_ramalan', 'status': 'success', 'mulai': '2026-11-28 00:00:00',
            'mape': 0, 'mae': 1.234, 'payload': {'status_mape': 'tidak_terdefinisi', 'status_mae': 'terhitung'}})
        self.assertEqual(catatan.mape_label, 'Tidak terdefinisi')
        self.assertEqual(catatan.mae_label, '1.23')
