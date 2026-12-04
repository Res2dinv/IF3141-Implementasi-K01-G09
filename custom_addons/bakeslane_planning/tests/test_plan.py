from datetime import date, datetime

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from ..services.common import INTERNAL
from .common import PlanningCase

TANGGAL = date(2026, 12, 15)
KW4_PRODUKSI = [('rencana_id.status', '=', 'disetujui'), ('jumlah_final', '>', 0),
                ('item_id.jenis', '=', 'produk_jadi'), ('resep_id.status', '=', 'aktif')]


@tagged('post_install', '-at_install')
class TestPlan(PlanningCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Item = cls.env['bakeslane.item.persediaan']
        cls.gula = Item.create({'kode': 'P-GLA', 'nama': 'Gula Uji', 'jenis': 'bahan_baku', 'satuan_id': cls.g.id})
        cls.donat = Item.create({'kode': 'P-ROTI2', 'nama': 'Donat Uji', 'jenis': 'produk_jadi',
                                 'satuan_id': cls.pcs.id, 'kelompok_id': cls.kelompok.id,
                                 'layak_ramalan': True, 'kelipatan_produksi': 6})
        cls.resep_donat = cls._resep_aktif(cls.donat, hasil=12, komponen=[(cls.gula, 0.5, cls.kg)])
        cls.planning = cls.env['bakeslane.service.planning']
        cls.master = cls.env['bakeslane.service.master']

    def _ramalan(self, nilai, status='valid', tanggal=TANGGAL, status_proses='diterbitkan'):
        sekarang = fields.Datetime.now()
        return self.env['bakeslane.ramalan'].with_context(_planning_capability=INTERNAL).sudo().create({
            'kelompok_id': self.kelompok.id, 'nilai_ramalan': nilai, 'jumlah_observasi': 7, 'status': status,
            'jenis': 'dasar', 'tanggal_target': tanggal, 'n': 7, 'cutoff_data': datetime(2026, 12, 14, 17, 0),
            'dibuat_pada': sekarang, 'pembuat_id': self.owner.id, 'hash_dataset': 'uji-f12',
            'diterbitkan_pada': sekarang, 'penerbit_id': self.owner.id,
            'basis_observasi': {'periode_mulai': '2026-12-08', 'periode_sampai': '2026-12-14'},
            'anggota_kelompok': [self.roti.id, self.donat.id],
            'konteks_event': [{'nama': 'Natal', 'hari_tutup': False}],
            'status_proses': status_proses})

    def _proporsi(self, nilai, mulai=date(2026, 12, 1), setujui=True, user=None):
        return self.master.with_user(user or self.owner).tetapkan_proporsi({
            'kelompok_id': self.kelompok.id, 'proporsi': nilai, 'berlaku_mulai': mulai, 'setujui': setujui})

    def _siapkan(self, stok_roti=15, roti_gagal=10, donat_batch=True):
        self._proporsi({self.roti.id: 60, self.donat.id: 40})
        ramalan = self._ramalan(100)
        if stok_roti:
            self._mutasi(self.roti, stok_roti)
        self._batch(self.roti, self.resep, 100, roti_gagal, datetime(2026, 11, 20, 3, 0))
        if donat_batch:
            self._batch(self.donat, self.resep_donat, 50, 5, datetime(2026, 11, 21, 3, 0))
        self._batch(self.roti, self.resep, 50, 50, datetime(2026, 12, 15, 3, 0))
        return ramalan

    def _susun(self, arg=TANGGAL, user=None):
        return self.planning.with_user(user or self.owner).susun_usulan(arg)

    @staticmethod
    def _baris(rencana, item):
        return rencana.detail_ids.filtered(lambda d: d.item_id == item)

    def test_usulan_dan_pembulatan_kelipatan_sama_dengan_manual(self):
        ramalan = self._siapkan()
        rencana = self._susun()
        self.assertEqual((rencana.kode, rencana.versi, rencana.status, rencana.fase),
                         ('RP-20261215', 1, 'draft', 'usulan'))
        self.assertEqual(rencana.pembuat_id, self.owner)
        roti = self._baris(rencana, self.roti)
        self.assertAlmostEqual(roti.ramalan_produk, 60)
        self.assertAlmostEqual(roti.stok_layak_snapshot, 15)
        self.assertAlmostEqual(roti.kebutuhan_bersih, 45)
        self.assertAlmostEqual(roti.reject_rate_snapshot, 0.1)
        self.assertEqual(roti.reject_rate_label, '10.0%')
        self.assertEqual(roti.basis_reject['jumlah_batch'], 1)
        self.assertEqual((roti.jumlah_usulan, roti.jumlah_final), (50, 50))
        self.assertEqual((roti.status_usulan, roti.sumber_keputusan), ('dihitung', 'sistem'))
        self.assertEqual((roti.resep_id, roti.ramalan_id), (self.resep, ramalan))
        self.assertAlmostEqual(roti.proporsi_snapshot, 60)
        self.assertEqual(roti.ramalan_periode, '08-12-2026 s.d. 14-12-2026')
        self.assertEqual(roti.konteks_event_label, 'Natal')
        donat = self._baris(rencana, self.donat)
        self.assertAlmostEqual(donat.ramalan_produk, 40)
        self.assertEqual((donat.jumlah_usulan, donat.kelipatan_snapshot), (48, 6))
        kedua = self._susun(ramalan)
        self.assertEqual((kedua.kode, kedua.versi, kedua.rencana_sebelumnya_id), (rencana.kode, 2, rencana))
        self.assertEqual(ramalan.nilai_ramalan, 100)

    def test_stok_melebihi_ramalan_usulan_nol(self):
        self._siapkan(stok_roti=100)
        roti = self._baris(self._susun(), self.roti)
        self.assertEqual((roti.status_usulan, roti.kebutuhan_bersih, roti.jumlah_usulan), ('dihitung', 0, 0))

    def test_reject_100_tidak_dapat_dihitung(self):
        self._siapkan(roti_gagal=100, donat_batch=False)
        rencana = self._susun()
        roti = self._baris(rencana, self.roti)
        self.assertEqual((roti.status_usulan, roti.jumlah_usulan, roti.jumlah_final), ('tidak_dapat_dihitung', 0, 0))
        self.assertIn('100%', roti.keterangan)
        donat = self._baris(rencana, self.donat)
        self.assertEqual(donat.status_usulan, 'tidak_dapat_dihitung')
        self.assertEqual(donat.reject_rate_label, 'Tidak dapat dihitung')
        self.assertTrue(rencana.dapat_disetujui())

    def test_ramalan_belum_diterbitkan_tidak_dapat_dihitung(self):
        self._proporsi({self.roti.id: 60, self.donat.id: 40})
        self._batch(self.roti, self.resep, 100, 10, datetime(2026, 11, 20, 3, 0))
        rencana = self._susun()
        roti = self._baris(rencana, self.roti)
        self.assertEqual(roti.status_usulan, 'tidak_dapat_dihitung')
        self.assertIn('belum diterbitkan', roti.keterangan)
        draft = self._ramalan(100, status_proses='draft')
        with self.assertRaises(UserError):
            self._susun(draft)

    def test_ramalan_data_tidak_cukup_tidak_dapat_dihitung(self):
        self._proporsi({self.roti.id: 60, self.donat.id: 40})
        self._ramalan(0, status='data_tidak_cukup')
        self._batch(self.roti, self.resep, 100, 10, datetime(2026, 11, 20, 3, 0))
        roti = self._baris(self._susun(), self.roti)
        self.assertEqual(roti.status_usulan, 'tidak_dapat_dihitung')

    def test_proporsi_tidak_100_ditolak(self):
        with self.assertRaisesRegex(UserError, 'harus 100%'):
            self._proporsi({self.roti.id: 60, self.donat.id: 30})
        self.assertFalse(self.env['bakeslane.proporsi.produk'].search([('status', '=', 'disetujui')]))
        self._ramalan(100)
        with self.assertRaises(UserError):
            self._susun()
        draft = self._proporsi({self.roti.id: 60, self.donat.id: 30}, setujui=False)
        self.assertFalse(draft[0].total_valid)
        self.assertIn('Galat', draft[0].peringatan_total)
        with self.assertRaises(UserError):
            draft.with_user(self.owner).action_setujui()
        draft.filtered(lambda p: p.item_id == self.donat).with_user(self.owner).write({'proporsi': 40})
        draft.with_user(self.owner).action_setujui()
        self.assertEqual(set(draft.mapped('status')), {'disetujui'})
        self.assertEqual(draft.mapped('pengguna_id'), self.owner)
        self.assertTrue(all(draft.mapped('waktu_persetujuan')))

    def test_proporsi_baru_menutup_set_lama_dan_terkunci(self):
        lama = self._proporsi({self.roti.id: 60, self.donat.id: 40})
        with self.assertRaises(UserError):
            lama[0].with_user(self.owner).write({'proporsi': 50})
        baru = self._proporsi({self.roti.id: 50, self.donat.id: 50}, mulai=date(2026, 12, 10))
        self.assertEqual(set(lama.mapped('berlaku_sampai')), {date(2026, 12, 9)})
        self.assertEqual(set(baru.mapped('nomor_versi')), {2})
        self.assertFalse(any(baru.mapped('berlaku_sampai')))
        audit = self.env['bakeslane.catatan.sistem'].sudo().search(
            [('jenis', '=', 'audit'), ('event_code', '=', 'PLAN_PROPORTION_APPROVE')])
        self.assertEqual(len(audit), 2)
        self.assertEqual(len(audit[0].payload['before']['proporsi']), 2)

    def test_staf_tidak_dapat_menetapkan_proporsi(self):
        with self.assertRaises(AccessError):
            self._proporsi({self.roti.id: 60, self.donat.id: 40}, user=self.staff)

    def test_penyesuaian_wajib_alasan(self):
        ramalan = self._siapkan()
        rencana = self._susun()
        roti = self._baris(rencana, self.roti).with_user(self.admin)
        with self.assertRaisesRegex(UserError, 'alasan wajib'):
            roti.write({'jumlah_final': 55})
        with self.assertRaises(UserError):
            rencana.with_user(self.admin).write({'detail_ids': [(1, roti.id, {'jumlah_final': 55})]})
        roti.write({'jumlah_final': 55, 'alasan': 'Pesanan arisan'})
        self.assertEqual((roti.status_usulan, roti.sumber_keputusan, roti.jumlah_usulan), ('disesuaikan', 'manual', 50))
        self.assertEqual(ramalan.nilai_ramalan, 100)
        with self.assertRaises(AccessError):
            roti.write({'jumlah_usulan': 70})
        roti.write({'jumlah_final': 50})
        self.assertEqual((roti.status_usulan, roti.sumber_keputusan), ('dihitung', 'sistem'))

    def test_persetujuan_mengunci_dan_muncul_di_rencana_harian(self):
        self._siapkan()
        self._mutasi(self.tepung, 3000)
        rencana = self._susun()
        donat = self._baris(rencana, self.donat)
        donat.with_user(self.owner).write({'jumlah_final': 0, 'alasan': 'Donat libur produksi'})
        self.assertTrue(rencana.dapat_disetujui())
        rencana.with_user(self.owner).action_setujui()
        self.assertEqual((rencana.status, rencana.fase, rencana.penyetuju_id), ('disetujui', 'final', self.owner))
        self.assertTrue(rencana.waktu_persetujuan)
        self.assertFalse(rencana.dapat_disetujui())
        roti = self._baris(rencana, self.roti)
        with self.assertRaises(UserError):
            roti.with_user(self.owner).write({'jumlah_final': 10, 'alasan': 'ubah'})
        with self.assertRaises(UserError):
            rencana.with_user(self.owner).write({'alasan': 'ubah'})
        with self.assertRaises(UserError):
            self.planning.with_user(self.owner).setujui_rencana(rencana, {})
        with self.assertRaises(UserError):
            self._susun()
        harian = self.planning.with_user(self.staff).lihat_rencana_harian(TANGGAL)
        self.assertEqual(harian, roti)
        self.assertEqual(self.env['bakeslane.detail.rencana'].with_user(self.staff).search(KW4_PRODUKSI), roti)
        self.assertFalse(self.planning.with_user(self.staff).lihat_rencana_harian(date(2026, 12, 16)))
        audit = self.env['bakeslane.catatan.sistem'].sudo().search(
            [('event_code', '=', 'PLAN_APPROVE'), ('object_id', '=', rencana.id)])
        self.assertEqual(len(audit), 1)

    def test_kekurangan_bahan_dengan_konversi(self):
        self._siapkan()
        self._mutasi(self.tepung, 3000)
        rencana = self._susun()
        with self.assertRaises(UserError):
            self.planning.with_user(self.owner).hitung_kebutuhan_bahan(rencana)
        self.planning.with_user(self.owner).setujui_rencana(rencana, {'catatan': 'OK'})
        tepung = rencana.kebutuhan_terbaru_ids.filtered(lambda k: k.item_id == self.tepung)
        self.assertAlmostEqual(tepung.kebutuhan_total, 5000)
        self.assertAlmostEqual(tepung.stok_layak_snapshot, 3000)
        self.assertAlmostEqual(tepung.kekurangan, 2000)
        self.assertEqual((tepung.status, tepung.satuan_id, tepung.minimum_snapshot), ('kurang', self.g, 100))
        self.assertEqual(tepung.versi_hitung, 1)
        gula = rencana.kebutuhan_terbaru_ids.filtered(lambda k: k.item_id == self.gula)
        self.assertEqual(gula.status, 'perlu_diperiksa')
        self.assertTrue(gula.peringatan)
        catatan = self.env['bakeslane.catatan.sistem'].sudo().search(
            [('jenis', '=', 'hitung_kebutuhan')], order='id desc', limit=1)
        self.assertEqual((catatan.status, catatan.payload['rencana_id']), ('partial', rencana.id))
        self._mutasi(self.tepung, 3000)
        hasil = self.planning.with_user(self.admin).hitung_kebutuhan_bahan(rencana)
        baru = {h['item_id']: h for h in hasil}[self.tepung.id]
        self.assertEqual((baru['status'], baru['kekurangan'], baru['versi_hitung']), ('cukup', 0, 2))
        self.assertFalse(tepung.terbaru)
        self.assertEqual(rencana.versi_hitung_terakhir, 2)
        with self.assertRaises(AccessError):
            rencana.kebutuhan_terbaru_ids[0].with_user(self.owner).write({'kekurangan': 0})

    def test_staf_tidak_dapat_menyusun_atau_menyetujui(self):
        self._siapkan()
        with self.assertRaises(AccessError):
            self._susun(user=self.staff)
        rencana = self._susun()
        with self.assertRaises(AccessError):
            self.planning.with_user(self.staff).setujui_rencana(rencana, {})
        with self.assertRaises(AccessError):
            rencana.with_user(self.staff).action_setujui()
        self.assertEqual(rencana.status, 'draft')

    def test_wizard_membuka_rencana(self):
        self._siapkan()
        wizard = self.env['bakeslane.planning.susun.wizard'].with_user(self.owner).create({'tanggal_target': TANGGAL})
        self.assertIn('ramalan 100', wizard.ringkasan)
        aksi = wizard.action_susun()
        rencana = self.env['bakeslane.rencana.produksi'].browse(aksi['res_id'])
        self.assertEqual((aksi['res_model'], rencana.tanggal_target), ('bakeslane.rencana.produksi', TANGGAL))
