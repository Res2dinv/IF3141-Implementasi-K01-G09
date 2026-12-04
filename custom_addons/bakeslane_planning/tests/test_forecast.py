from datetime import date, timedelta

from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged

from ..services import common as c
from .common import PlanningCase

T = date(2026, 11, 20)


def h(k):
    return T - timedelta(days=k)


@tagged('post_install', '-at_install')
class TestForecast(PlanningCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.pos = cls.env['bakeslane.service.pos'].with_user(cls.admin)
        cls.sumber = cls.pos.atur_konfigurasi({
            'kode': 'PLANNING', 'nama': 'Majoo Uji Planning', 'identitas_outlet': 'OUTLET-PLANNING',
            'jenis_akses': 'scheduled_import', 'lokasi_id': cls.lokasi.id})
        cls.pos.petakan_produk({'sumber_id': cls.sumber.id, 'id_produk_eksternal': 'P-ROTI',
                                'item_id': cls.roti.id})
        cls.planning = cls.env['bakeslane.service.planning']
        cls._seq = 0

    def _jual(self, tanggal, qty, status='paid'):
        type(self)._seq += 1
        self.pos.impor_transaksi({'sumber_id': self.sumber.id, 'rows': [{
            'sumber_id': self.sumber.id, 'id_produk_eksternal': 'P-ROTI',
            'id_transaksi_eksternal': f'PLN-{self._seq}', 'waktu_transaksi': c.awal_hari_utc(tanggal) + timedelta(hours=5),
            'status_sumber': status, 'kanal': 'Offline', 'jumlah': qty, 'nilai_baris': qty * 10000}]})

    def _cakup(self, mulai, sampai):
        self.env['bakeslane.catatan.sistem'].sudo().create({
            'jenis': 'pos_import', 'status': 'success', 'scope': 'technical', 'mulai': fields.Datetime.now(),
            'periode_mulai': c.awal_hari_utc(mulai) + timedelta(hours=1),
            'periode_sampai': c.awal_hari_utc(sampai) + timedelta(hours=20), 'payload': {'nama_berkas': 'uji'}})

    def _hitung(self, n, user=None, tanggal=T, kelompok=None):
        return self.planning.with_user(user or self.owner).hitung_ramalan(
            {'kelompok_id': (kelompok or self.kelompok).id, 'tanggal_target': tanggal, 'n': n})

    def _audit(self, kode, record):
        return self.env['bakeslane.catatan.sistem'].sudo().search([
            ('jenis', '=', 'audit'), ('event_code', '=', kode),
            ('object_model', '=', record._name), ('object_id', '=', record.id)])

    def _event(self, **vals):
        data = dict({'nama': 'Event Uji', 'kategori': 'event', 'mulai': h(3), 'sampai': h(3)}, **vals)
        return self.planning.with_user(self.owner).kelola_kalender_event(data)

    def test_ramalan_sama_dengan_hitungan_manual(self):
        self._cakup(h(10), T + timedelta(days=2))
        self._jual(h(1), 7)
        self._jual(h(1), 3)
        self._jual(h(1), 100, status='cancelled')
        self._jual(h(3), 8)
        self._jual(h(4), 500)
        self._jual(T, 999)
        self._jual(T + timedelta(days=1), 999)

        ramalan = self._hitung(3)
        self.assertEqual(ramalan.status, 'valid')
        self.assertAlmostEqual(ramalan.nilai_ramalan, (10 + 0 + 8) / 3)
        self.assertEqual(ramalan.nilai_label, '6.00')
        self.assertEqual((ramalan.jumlah_observasi, ramalan.n, ramalan.jenis, ramalan.status_proses),
                         (3, 3, 'dasar', 'draft'))
        self.assertEqual(ramalan.basis_observasi['observasi'], [
            {'tanggal': h(3).isoformat(), 'qty': 8.0}, {'tanggal': h(2).isoformat(), 'qty': 0.0},
            {'tanggal': h(1).isoformat(), 'qty': 10.0}])
        self.assertEqual(ramalan.periode_observasi, '17-11-2026 s.d. 19-11-2026')
        self.assertEqual(ramalan.cutoff_data, c.awal_hari_utc(T))
        self.assertEqual(ramalan.pembuat_id, self.owner)
        self.assertTrue(ramalan.dibuat_pada)
        self.assertEqual(len(ramalan.hash_dataset), 64)
        self.assertEqual([a['id'] for a in ramalan.anggota_kelompok['produk']], [self.roti.id])
        self.assertIn('19-11-2026', ramalan.basis_html)
        self.assertTrue(ramalan.dapat_diterbitkan())
        self.assertEqual(len(self._audit('FORECAST_COMPUTE', ramalan)), 1)
        self.assertEqual(self._hitung(3).hash_dataset, ramalan.hash_dataset)

    def test_hari_hilang_tidak_dihitung_dan_hari_tutup_dilewati(self):
        self._cakup(h(1), h(1))
        self._cakup(h(3), h(5))
        for k, qty in ((1, 6), (3, 50), (4, 4), (5, 2)):
            self._jual(h(k), qty)
        tutup = self._event(nama='Renovasi', kategori='lainnya', hari_tutup=True)
        target = self._event(nama='Bazar', mulai=T, sampai=T + timedelta(days=1), catatan='Ramai')

        ramalan = self._hitung(2)
        self.assertEqual(ramalan.status, 'valid')
        self.assertAlmostEqual(ramalan.nilai_ramalan, (6 + 4) / 2)
        self.assertEqual([b['tanggal'] for b in ramalan.basis_observasi['observasi']], [h(4).isoformat(), h(1).isoformat()])
        self.assertIn('18-11-2026', ramalan.keterbatasan)
        self.assertEqual(ramalan.basis_observasi['hari_hilang'], [h(2).isoformat()])
        self.assertEqual(ramalan.basis_observasi['hari_tutup'], [h(3).isoformat()])
        self.assertIn('hari tutup dilewati', ramalan.keterbatasan)
        konteks = {e['id']: e for e in ramalan.konteks_event['event']}
        self.assertEqual(set(konteks), {tutup.id, target.id})
        self.assertTrue(konteks[target.id]['pada_target'])
        self.assertFalse(konteks[tutup.id]['pada_target'])

        tutup.action_nonaktifkan()
        ulang = self._hitung(2)
        self.assertAlmostEqual(ulang.nilai_ramalan, (6 + 50) / 2)
        self.assertEqual([e['id'] for e in ulang.konteks_event['event']], [target.id])

    def test_n_melebihi_histori_data_tidak_cukup(self):
        self._cakup(h(2), h(1))
        self._jual(h(1), 5)
        ramalan = self._hitung(5)
        self.assertEqual(ramalan.status, 'data_tidak_cukup')
        self.assertFalse(ramalan.nilai_ramalan)
        self.assertEqual(ramalan.nilai_label, 'Data tidak mencukupi')
        self.assertEqual(ramalan.jumlah_observasi, 2)
        self.assertIn('Data tidak mencukupi', ramalan.keterbatasan)
        self.assertFalse(ramalan.dapat_diterbitkan())
        self.assertFalse(ramalan.bisa_diterbitkan)
        with self.assertRaises(UserError):
            self.planning.with_user(self.owner).terbitkan_ramalan(ramalan)

    def test_parameter_tidak_valid_ditolak(self):
        for n in (0, -2, 1.5, '7', None):
            with self.assertRaises(UserError, msg=repr(n)):
                self._hitung(n)
        with self.assertRaises(UserError):
            self.planning.with_user(self.owner).hitung_ramalan({'kelompok_id': self.kelompok.id, 'n': 7})
        nonaktif = self.env['bakeslane.kelompok.produk'].create({'kode': 'P-OFF', 'nama': 'Nonaktif', 'aktif': False})
        with self.assertRaises(UserError):
            self._hitung(7, kelompok=nonaktif)
        self.assertFalse(self.env['bakeslane.ramalan'].sudo().search([('kelompok_id', '=', self.kelompok.id)]))

    def test_terbitkan_lalu_tidak_dapat_diubah(self):
        self._cakup(h(3), h(1))
        self._jual(h(1), 4)
        ramalan = self._hitung(3, user=self.admin)
        with self.assertRaises(AccessError):
            ramalan.write({'nilai_ramalan': 99})
        ramalan.action_terbitkan()
        self.assertEqual((ramalan.status_proses, ramalan.penerbit_id), ('diterbitkan', self.admin))
        self.assertTrue(ramalan.diterbitkan_pada)
        self.assertFalse(ramalan.dapat_diterbitkan())
        self.assertEqual(len(self._audit('FORECAST_PUBLISH', ramalan)), 1)
        with self.assertRaises(UserError):
            ramalan.write({'nilai_ramalan': 99})
        with self.assertRaises(UserError):
            ramalan.sudo().write({'status_proses': 'draft'})
        with self.assertRaises(UserError):
            ramalan.sudo().unlink()
        with self.assertRaises(UserError):
            self.planning.with_user(self.owner).terbitkan_ramalan(ramalan)
        self.assertAlmostEqual(ramalan.nilai_ramalan, 4 / 3)

    def test_ramalan_hanya_dibuat_sistem(self):
        vals = {'kelompok_id': self.kelompok.id, 'nilai_ramalan': 10, 'jumlah_observasi': 7, 'status': 'valid',
                'jenis': 'dasar', 'tanggal_target': T, 'n': 7, 'cutoff_data': c.awal_hari_utc(T),
                'dibuat_pada': fields.Datetime.now(), 'pembuat_id': self.owner.id, 'hash_dataset': 'x',
                'basis_observasi': {'observasi': []}, 'anggota_kelompok': {'produk': []}, 'konteks_event': {'event': []},
                'status_proses': 'diterbitkan'}
        with self.assertRaises(AccessError):
            self.env['bakeslane.ramalan'].with_user(self.owner).create(vals)
        terbit = self.env['bakeslane.ramalan'].with_context(_planning_capability=c.INTERNAL).create(vals)
        self.assertEqual(terbit.status_proses, 'diterbitkan')

    def test_staf_ditolak(self):
        with self.assertRaises(AccessError):
            self._hitung(7, user=self.staff)
        with self.assertRaises(AccessError):
            self.planning.with_user(self.staff).kelola_kalender_event(
                {'nama': 'X', 'kategori': 'event', 'mulai': T, 'sampai': T})
        with self.assertRaises(AccessError):
            self.env['bakeslane.planning.ramalan.wizard'].with_user(self.staff).create({}).action_hitung()
        with self.assertRaises(AccessError):
            self.env['bakeslane.ramalan'].with_user(self.staff).search([])

    def test_wizard_hitung_per_kelompok(self):
        wizard = self.env['bakeslane.planning.ramalan.wizard'].with_user(self.owner).create({'tanggal_target': T})
        self.assertIn(self.kelompok, wizard.kelompok_ids)
        self.assertEqual(wizard.n, 7)
        wizard.kelompok_ids = self.kelompok
        aksi = wizard.action_hitung()
        ramalan = self.env['bakeslane.ramalan'].browse(aksi['res_id'])
        self.assertEqual((ramalan.kelompok_id, ramalan.tanggal_target, ramalan.status),
                         (self.kelompok, T, 'data_tidak_cukup'))
        self.assertEqual(self.env['bakeslane.planning.ramalan.wizard'].with_user(self.owner).create({}).tanggal_target,
                         c.hari_ini_lokal() + timedelta(days=1))

    def test_kalender_validasi_dan_audit(self):
        event = self._event(nama='Lebaran', kategori='hari_besar', mulai=h(2), sampai=h(1))
        self.assertTrue(event.kode.startswith('EV-'))
        self.assertEqual((event.versi, event.sumber, event.pengguna_id, event.aktif),
                         (1, 'manual', self.owner, True))
        dibuat = self._audit('FORECAST_EVENT_CREATE', event)
        self.assertEqual(len(dibuat), 1)
        self.assertEqual(dibuat.payload['after']['nama'], 'Lebaran')

        with self.assertRaises(ValidationError):
            self._event(mulai=h(1), sampai=h(2))
        with self.assertRaises(ValidationError):
            self._event(kategori='konser')
        with self.assertRaises(ValidationError):
            self.planning.with_user(self.owner).kelola_kalender_event({'id': event.id, 'sampai': h(5)})
        with self.assertRaises(UserError):
            self.planning.with_user(self.owner).kelola_kalender_event({'id': event.id, 'versi': 2})
        with self.assertRaises(AccessError):
            event.with_user(self.admin).write({'kode': 'EV-LAIN'})

        self.planning.with_user(self.admin).kelola_kalender_event(
            {'id': event.id, 'nama': 'Idulfitri', 'hari_tutup': True})
        self.assertEqual((event.nama, event.hari_tutup), ('Idulfitri', True))
        ubah = self._audit('FORECAST_EVENT_UPDATE', event)
        self.assertEqual(len(ubah), 1)
        self.assertEqual((ubah.payload['before']['nama'], ubah.payload['after']['nama']), ('Lebaran', 'Idulfitri'))
        self.assertEqual(ubah.pengguna_id, self.admin)

        event.with_user(self.owner).action_nonaktifkan()
        self.assertFalse(event.aktif)
        nonaktif = self._audit('FORECAST_EVENT_DEACTIVATE', event)
        self.assertEqual((nonaktif.payload['before']['aktif'], nonaktif.payload['after']['aktif']), (True, False))
        event.with_user(self.owner).action_aktifkan()
        self.assertTrue(event.aktif)
        self.assertEqual(len(self._audit('FORECAST_EVENT_ACTIVATE', event)), 1)
        with self.assertRaises(UserError):
            event.with_user(self.owner).unlink()
