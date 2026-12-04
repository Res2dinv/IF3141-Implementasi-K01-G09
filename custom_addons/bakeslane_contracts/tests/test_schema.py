from odoo.tests.common import TransactionCase


class TestSchema(TransactionCase):
    def test_required_shared_models_are_registered(self):
        models = (
            "bakeslane.item.persediaan", "bakeslane.satuan", "bakeslane.konversi.satuan",
            "bakeslane.kelompok.produk", "bakeslane.penyuplai", "bakeslane.resep",
            "bakeslane.komponen.resep", "bakeslane.lokasi", "bakeslane.penerimaan.bahan",
            "bakeslane.detail.penerimaan", "bakeslane.dokumen.stok", "bakeslane.detail.dokumen.stok",
            "bakeslane.batch.produksi", "bakeslane.lot.produk", "bakeslane.pemakaian.bahan",
            "bakeslane.catatan.reject", "bakeslane.detail.reject", "bakeslane.posting.stok",
            "bakeslane.baris.mutasi", "bakeslane.sumber.integrasi", "bakeslane.produk.sumber.pos",
            "bakeslane.transaksi.pos", "bakeslane.revisi.transaksi.pos", "bakeslane.detail.revisi.pos",
            "bakeslane.catatan.sistem", "bakeslane.detail.pengembalian.pos", "bakeslane.alokasi.pengembalian",
            "bakeslane.temuan.selisih", "bakeslane.tindak.lanjut", "bakeslane.kalender.event",
            "bakeslane.ramalan", "bakeslane.proporsi.produk", "bakeslane.rencana.produksi",
            "bakeslane.detail.rencana", "bakeslane.kebutuhan.bahan", "bakeslane.detail.evaluasi",
            "res.users", "res.groups", "bakeslane.pengguna.peran", "bakeslane.notifikasi",
            "bakeslane.penerima.notifikasi", "bakeslane.ulasan", "bakeslane.kaitan.ulasan.produk",
        )
        self.assertEqual(len(models), 43)
        for model in models:
            with self.subTest(model=model):
                self.assertIn(model, self.env.registry.models)

    def test_stub_has_no_business_effect(self):
        with self.assertRaises(NotImplementedError):
            self.env["bakeslane.service.planning"].hitung_ramalan({})

    def test_deferred_service_signatures_exist(self):
        expected = {
            "master": ("kelola_item", "buat_versi_resep", "tetapkan_kelompok", "tetapkan_proporsi"),
            "inventory": ("bukukan_dokumen_stok", "hitung_saldo_tersedia", "tahan_stok", "finalisasi_reject", "bukukan_sumber"),
            "production": ("catat_penerimaan", "verifikasi_penerimaan", "catat_batch", "catat_pemakaian_aktual", "selesaikan_qc", "catat_reject"),
            "pos": ("impor_transaksi", "validasi_revisi", "petakan_produk", "terapkan_penjualan", "verifikasi_retur", "rekonsiliasi", "tindak_lanjuti_selisih", "atur_konfigurasi"),
            "planning": ("hitung_ramalan", "terbitkan_ramalan", "kelola_kalender_event", "susun_usulan", "setujui_rencana", "hitung_kebutuhan_bahan", "lihat_rencana_harian"),
            "analytics": ("hitung_estimasi_bahan_penjualan", "hitung_reject_rate", "susun_tren_penjualan", "susun_dasbor_persediaan", "evaluasi_ramalan", "pratinjau_laporan", "ekspor_laporan", "susun_rekap_reject"),
            "feedback": ("catat_rekap_ulasan", "impor_ulasan", "rangkum_ulasan"),
        }
        self.assertEqual(sum(map(len, expected.values())), 41)
        for service, names in expected.items():
            for name in names:
                self.assertTrue(callable(getattr(self.env["bakeslane.service." + service], name)))
