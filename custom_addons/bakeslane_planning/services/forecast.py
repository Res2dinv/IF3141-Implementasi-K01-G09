import hashlib
import json
from datetime import date

from odoo import fields, models
from odoo.exceptions import UserError

from . import calc_forecast as cf
from . import common as c

FIELD_EVENT = ('nama', 'kategori', 'mulai', 'sampai', 'catatan', 'hari_tutup', 'aktif')


def _iso(d):
    return d.isoformat() if isinstance(d, date) else d


def _sidik(data):
    kanonik = json.dumps(data, sort_keys=True, separators=(',', ':'), ensure_ascii=True, default=str)
    return hashlib.sha256(kanonik.encode('utf-8')).hexdigest()


def _daftar_tanggal(hari, maks=31):
    teks = ', '.join(d.strftime('%d-%m-%Y') for d in hari[:maks])
    return teks + (f', dan {len(hari) - maks} hari lain' if len(hari) > maks else '')


class PlanningForecastService(models.AbstractModel):
    _inherit = 'bakeslane.service.planning'

    def _ctx_internal(self, model):
        return self.env[model].with_context(_planning_capability=c.INTERNAL)

    @staticmethod
    def _parameter_ramalan(data):
        if not isinstance(data, dict):
            raise UserError('Parameter ramalan harus berupa objek.')
        try:
            n = cf.periksa_n(data.get('n'))
        except ValueError as exc:
            raise UserError(str(exc)) from None
        tanggal = data.get('tanggal_target')
        try:
            tanggal = fields.Date.to_date(tanggal) if tanggal else None
        except ValueError:
            tanggal = None
        if not tanggal:
            raise UserError('Tanggal target ramalan wajib diisi dengan tanggal yang valid.')
        kelompok_id = data.get('kelompok_id')
        if isinstance(kelompok_id, models.BaseModel):
            kelompok_id = kelompok_id.id
        if isinstance(kelompok_id, bool) or not isinstance(kelompok_id, int) or kelompok_id <= 0:
            raise UserError('Kelompok produk wajib dipilih.')
        return kelompok_id, tanggal, n

    def _hari_tutup(self, env, mulai, akhir):
        tutup = set()
        for ev in env['bakeslane.kalender.event'].search([
                ('aktif', '=', True), ('hari_tutup', '=', True), ('mulai', '<=', akhir), ('sampai', '>=', mulai)]):
            tutup.update(c.rentang_tanggal(max(ev.mulai, mulai), min(ev.sampai, akhir)))
        return tutup

    def _konteks_event(self, env, mulai, tanggal_target):
        events = env['bakeslane.kalender.event'].search(
            [('aktif', '=', True), ('mulai', '<=', tanggal_target), ('sampai', '>=', mulai)],
            order='mulai, id')
        return [{
            'id': ev.id, 'kode': ev.kode, 'nama': ev.nama, 'kategori': ev.kategori,
            'mulai': ev.mulai.isoformat(), 'sampai': ev.sampai.isoformat(), 'hari_tutup': ev.hari_tutup,
            'catatan': ev.catatan or '', 'pada_target': ev.mulai <= tanggal_target <= ev.sampai,
        } for ev in events]

    def hitung_ramalan(self, data):
        c.wajib_manajemen(self.env)
        kelompok_id, tanggal_target, n = self._parameter_ramalan(data)
        env = self.env(su=True)
        kelompok = env['bakeslane.kelompok.produk'].browse(kelompok_id).exists()
        if not kelompok or not kelompok.aktif:
            raise UserError('Kelompok produk tidak ditemukan atau sudah tidak aktif.')

        mulai, akhir = cf.jendela(tanggal_target)
        penjualan = {fields.Date.to_date(t): q or 0.0 for t, q in env['bakeslane.analytics.penjualan']._read_group(
            [('kelompok_id', '=', kelompok.id), ('tanggal', '>=', mulai), ('tanggal', '<=', akhir)],
            ['tanggal:day'], ['qty_bersih:sum'])}
        tercakup = set(c.hari_tercakup(self.env, mulai, akhir)) | set(penjualan)
        tutup = self._hari_tutup(env, mulai, akhir)
        hasil = cf.hitung_moving_average(tanggal_target, n, penjualan, tercakup, tutup)

        observasi = [{'tanggal': t.isoformat(), 'qty': q} for t, q in hasil['observasi']]
        basis = {
            'observasi': observasi,
            'periode_mulai': observasi[0]['tanggal'] if observasi else None,
            'periode_sampai': observasi[-1]['tanggal'] if observasi else None,
            'hari_hilang': [d.isoformat() for d in hasil['hari_hilang']],
            'hari_tutup': [d.isoformat() for d in hasil['hari_tutup']],
            'batas_awal': _iso(hasil['batas_awal']), 'batas_akhir': _iso(hasil['batas_akhir']),
        }
        anggota = [{'id': p.id, 'kode': p.kode, 'nama': p.nama, 'layak_ramalan': p.layak_ramalan}
                   for p in env['bakeslane.item.persediaan'].search(
                       [('kelompok_id', '=', kelompok.id), ('jenis', '=', 'produk_jadi'), ('aktif', '=', True)],
                       order='kode, id')]
        awal_konteks = hasil['batas_awal'] or mulai
        konteks = self._konteks_event(env, awal_konteks, tanggal_target)

        keterbatasan = []
        if hasil['status'] == cf.DATA_TIDAK_CUKUP:
            keterbatasan.append(
                f"Data tidak mencukupi: hanya {len(observasi)} dari {n} observasi lengkap dalam "
                f"{cf.MAKS_HARI} hari sebelum tanggal target.")
        if hasil['hari_hilang']:
            keterbatasan.append(
                f"{len(hasil['hari_hilang'])} hari tanpa data penjualan Majoo (di luar rentang impor) "
                f"tidak dihitung: {_daftar_tanggal(hasil['hari_hilang'])}.")
        if hasil['hari_tutup']:
            keterbatasan.append(
                f"{len(hasil['hari_tutup'])} hari tutup dilewati: {_daftar_tanggal(hasil['hari_tutup'])}.")
        if konteks:
            keterbatasan.append('Kalender event hanya konteks; nilai ramalan tidak disesuaikan oleh event.')
        if not any(a['layak_ramalan'] for a in anggota):
            keterbatasan.append('Kelompok ini belum memiliki produk jadi aktif yang layak diramalkan.')
        keterbatasan.append('Penanda produk habis belum tersedia; penjualan dapat lebih rendah dari permintaan.')

        sekarang = fields.Datetime.now()
        vals = {
            'kelompok_id': kelompok.id,
            'jenis': 'dasar',
            'status': hasil['status'],
            'nilai_ramalan': hasil['nilai'] if hasil['status'] == cf.VALID else False,
            'jumlah_observasi': len(observasi),
            'n': n,
            'tanggal_target': tanggal_target,
            'keterbatasan': '\n'.join(f'• {k}' for k in keterbatasan),
            'cutoff_data': c.awal_hari_utc(tanggal_target),
            'dibuat_pada': sekarang,
            'pembuat_id': self.env.uid,
            'hash_dataset': _sidik({'kelompok_id': kelompok.id, 'tanggal_target': tanggal_target.isoformat(),
                                    'n': n, 'basis_observasi': basis}),
            'basis_observasi': basis,
            'anggota_kelompok': {'kelompok_id': kelompok.id, 'produk': anggota},
            'konteks_event': {'periode_mulai': awal_konteks.isoformat(), 'tanggal_target': tanggal_target.isoformat(),
                              'event': konteks},
            'status_proses': 'draft',
        }
        ramalan = self._ctx_internal('bakeslane.ramalan').create(vals)
        c.catat_audit(self.env, 'FORECAST_COMPUTE', 'compute', ramalan, after={
            'kelompok_id': kelompok.id, 'tanggal_target': tanggal_target.isoformat(), 'n': n,
            'status': hasil['status'], 'nilai_ramalan': hasil['nilai'], 'jumlah_observasi': len(observasi),
            'hari_hilang': len(hasil['hari_hilang']), 'hari_tutup': len(hasil['hari_tutup'])})
        return ramalan.with_env(self.env)

    def terbitkan_ramalan(self, ramalan):
        c.wajib_manajemen(self.env)
        if not isinstance(ramalan, models.BaseModel):
            ramalan = self.env['bakeslane.ramalan'].browse(int(ramalan))
        ramalan = ramalan.with_env(self.env).exists()
        if len(ramalan) != 1:
            raise UserError('Pilih tepat satu ramalan untuk diterbitkan.')
        self.env.cr.execute('SELECT id FROM bakeslane_ramalan WHERE id = %s FOR UPDATE', [ramalan.id])
        ramalan.invalidate_recordset()
        if not ramalan.dapat_diterbitkan():
            if ramalan.status_proses == 'diterbitkan':
                raise UserError('Ramalan ini sudah diterbitkan.')
            raise UserError('Ramalan berstatus "data tidak mencukupi" tidak dapat diterbitkan.')
        ramalan.with_context(_planning_capability=c.INTERNAL).write({
            'status_proses': 'diterbitkan', 'diterbitkan_pada': fields.Datetime.now(),
            'penerbit_id': self.env.uid})
        c.catat_audit(self.env, 'FORECAST_PUBLISH', 'publish', ramalan,
                      before={'status_proses': 'draft'},
                      after={'status_proses': 'diterbitkan', 'nilai_ramalan': ramalan.nilai_ramalan,
                             'tanggal_target': ramalan.tanggal_target.isoformat(),
                             'kelompok_id': ramalan.kelompok_id.id})

    def kelola_kalender_event(self, data):
        c.wajib_manajemen(self.env)
        if not isinstance(data, dict):
            raise UserError('Data event harus berupa objek.')
        data = dict(data)
        event_id = data.pop('id', None)
        lain = set(data) - set(FIELD_EVENT)
        if lain:
            raise UserError(f"Field event tidak dikenal atau diisi sistem: {', '.join(sorted(lain))}.")
        Event = self.env['bakeslane.kalender.event']
        if not event_id:
            return Event.create(data)
        event = Event.browse(int(event_id)).exists()
        if not event:
            raise UserError('Event kalender tidak ditemukan.')
        if data:
            event.write(data)
        return event
