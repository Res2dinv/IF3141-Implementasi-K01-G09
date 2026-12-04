"""F-13 Dashboard + estimasi bahan (FR-13, FR-06) dan F-14 Evaluasi + laporan (FR-14)."""
from collections import defaultdict
from datetime import timedelta

from odoo import fields, models
from odoo.exceptions import UserError, ValidationError

from . import common as c
from .calc import TERHITUNG, hitung_mae_mape, label_reject_rate


class AnalyticsService(models.AbstractModel):
    _inherit = 'bakeslane.service.analytics'

    # ------------------------------------------------------------------ util
    def _reject_rate_persen(self, domain):
        """KW-5: metode production (persen, batch lengkap) atau None."""
        return self.env['bakeslane.batch.produksi'].sudo().hitung_reject_rate(domain)

    @staticmethod
    def _domain_batch(item_ids, mulai, akhir):
        awal, batas = c.batas_periode_utc(mulai, akhir)
        domain = [('status', '=', 'posted'), ('waktu_mulai', '>=', awal), ('waktu_mulai', '<', batas)]
        if item_ids is not None:
            domain.append(('item_id', 'in', list(item_ids)))
        return domain

    def _penjualan_domain(self, mulai, akhir):
        return [('tanggal', '>=', mulai), ('tanggal', '<=', akhir)]

    # ------------------------------------------------------- kontrak M4 F-13
    def hitung_reject_rate(self, filter):
        """Reject rate desimal (0–1) sesuai FR-12, atau None bila tidak dapat dihitung."""
        c.wajib_peran(self.env, c.MANAJEMEN)
        filter = filter or {}
        domain = []
        if filter.get('item_id'):
            domain.append(('item_id', '=', filter['item_id']))
        if filter.get('tanggal_mulai') and filter.get('tanggal_akhir'):
            domain = self._domain_batch(None, filter['tanggal_mulai'], filter['tanggal_akhir']) + domain
        persen = self._reject_rate_persen(domain)
        return None if persen is None else persen / 100

    def susun_dasbor_persediaan(self, filter):
        """L-18: stok layak, sisa akhir periode, dan reject per item.

        filter: {'tanggal_mulai', 'tanggal_akhir', 'jenis' ('semua'|'bahan_baku'|'produk_jadi')}
        Kolom reject hanya diisi untuk Owner/Admin.
        """
        c.wajib_peran(self.env, c.SEMUA)
        mulai, akhir = filter['tanggal_mulai'], filter['tanggal_akhir']
        c.periksa_periode(mulai, akhir)
        boleh_reject = any(c.has_effective_role(self.env, g) for g in c.MANAJEMEN)
        env = self.env(su=True)
        domain_item = [('aktif', '=', True)]
        if filter.get('jenis') in ('bahan_baku', 'produk_jadi'):
            domain_item.append(('jenis', '=', filter['jenis']))
        items = env['bakeslane.item.persediaan'].search(domain_item, order='jenis, kode')
        Mutasi = env['bakeslane.baris.mutasi']
        _, batas = c.batas_periode_utc(mulai, akhir)
        stok = dict(Mutasi._read_group([('item_id', 'in', items.ids)], ['item_id'], ['jumlah_bertanda:sum']))
        sisa = dict(Mutasi._read_group([('item_id', 'in', items.ids), ('waktu_kejadian', '<', batas)],
                                       ['item_id'], ['jumlah_bertanda:sum']))
        hasil_batch, reject_persediaan = {}, {}
        if boleh_reject:
            domain_batch = self._domain_batch(items.ids, mulai, akhir) + [('data_lengkap', '=', True)]
            hasil_batch = {item: (total, gagal) for item, total, gagal in env['bakeslane.batch.produksi']._read_group(
                domain_batch, ['item_id'], ['total_hasil:sum', 'gagal_awal:sum'])}
            awal, batas = c.batas_periode_utc(mulai, akhir)
            reject_persediaan = dict(env['bakeslane.catatan.reject']._read_group(
                [('item_id', 'in', items.ids), ('tahap', '=', 'persediaan'), ('status', '=', 'confirmed'),
                 ('waktu', '>=', awal), ('waktu', '<', batas)], ['item_id'], ['jumlah_dasar:sum']))
        baris = []
        for item in items:
            total, gagal = hasil_batch.get(item, (0.0, 0.0))
            persen = gagal / total * 100 if total else None
            saldo = stok.get(item, 0.0) or 0.0
            baris.append({
                'item_id': item.id, 'jenis_item': item.jenis, 'satuan': item.satuan_id.nama,
                'stok_saat_ini': saldo, 'sisa_akhir_periode': sisa.get(item, 0.0) or 0.0,
                'batas_minimum': item.batas_minimum,
                'di_bawah_minimum': item.batas_minimum > 0 and saldo <= item.batas_minimum,
                'total_hasil': total or 0.0, 'gagal_awal': gagal or 0.0,
                'reject_rate_label': label_reject_rate(persen) if item.jenis == 'produk_jadi' else '',
                'reject_persediaan': reject_persediaan.get(item, 0.0) or 0.0,
            })
        total_rate = None
        if boleh_reject:
            total_rate = self._reject_rate_persen(self._domain_batch(None, mulai, akhir))
        return {'baris': baris, 'info_sinkronisasi': c.info_sinkronisasi(self.env),
                'reject_rate_total': label_reject_rate(total_rate) if boleh_reject else ''}

    def susun_rekap_reject(self, filter):
        """Ringkasan penyebab reject per kategori dan tahap dalam periode (FR-07 via FR-13)."""
        c.wajib_peran(self.env, c.MANAJEMEN)
        awal, batas = c.batas_periode_utc(filter['tanggal_mulai'], filter['tanggal_akhir'])
        rows = self.env['bakeslane.catatan.reject'].sudo()._read_group(
            [('status', '=', 'confirmed'), ('waktu', '>=', awal), ('waktu', '<', batas)],
            ['tahap', 'kategori'], ['jumlah_dasar:sum', '__count'])
        return [{'tahap': t, 'kategori': k, 'jumlah': j, 'kejadian': n} for t, k, j, n in rows]

    def susun_tren_penjualan(self, filter):
        """Tren penjualan valid per dimensi (tanggal/jam/kanal/item_id/kelompok_id)."""
        c.wajib_peran(self.env, c.MANAJEMEN)
        dimensi = filter.get('dimensi', 'tanggal')
        if dimensi not in ('tanggal', 'jam', 'kanal', 'item_id', 'kelompok_id'):
            raise UserError('Dimensi tren tidak dikenal.')
        groupby = 'tanggal:day' if dimensi == 'tanggal' else dimensi
        rows = self.env['bakeslane.analytics.penjualan']._read_group(
            self._penjualan_domain(filter['tanggal_mulai'], filter['tanggal_akhir']),
            [groupby], ['qty_bersih:sum', 'nilai_bersih:sum'])
        return [{'dimensi': key if key is not False and key is not None and key != '' else 'Tidak tersedia',
                 'qty': qty, 'nilai': nilai} for key, qty, nilai in rows]

    def hitung_estimasi_bahan_penjualan(self, filter):
        """L-16 / FR-06: estimasi bahan dalam produk terjual. Tidak mengubah saldo stok.

        Rumus per penjualan valid: qty_bersih / hasil_acuan x jumlah komponen x faktor konversi,
        memakai versi resep yang berlaku pada tanggal penjualan.
        """
        c.wajib_peran(self.env, c.MANAJEMEN)
        mulai, akhir = filter['tanggal_mulai'], filter['tanggal_akhir']
        c.periksa_periode(mulai, akhir)
        env = self.env(su=True)
        rows = env['bakeslane.analytics.penjualan']._read_group(
            self._penjualan_domain(mulai, akhir),
            ['tanggal:day', 'item_id', 'nama_sumber'], ['qty_bersih:sum'])
        Resep = env['bakeslane.resep']
        stock = env['bakeslane.production.stock']
        per_bahan = defaultdict(float)
        rinci = defaultdict(lambda: [0.0, 0.0])          # (produk, bahan) -> [qty terjual, estimasi]
        belum = defaultdict(float)                       # (label produk, item_id, alasan) -> qty
        cache_resep = {}

        for tanggal, item, nama_sumber, qty in rows:
            tanggal = fields.Date.to_date(tanggal)
            if not item:
                label = nama_sumber or 'Produk tanpa kode'
                belum[(label, False, 'Produk Majoo belum dipetakan ke produk Bakeslane.')] += qty
                continue
            kunci = (item.id, tanggal)
            if kunci not in cache_resep:
                cache_resep[kunci] = Resep.search([
                    ('item_id', '=', item.id), ('status', 'in', ('aktif', 'arsip')),
                    ('berlaku_mulai', '<=', tanggal), '|', ('berlaku_sampai', '=', False),
                    ('berlaku_sampai', '>=', tanggal)], order='nomor_versi desc', limit=1)
            resep = cache_resep[kunci]
            if not resep or resep.hasil_acuan <= 0 or not resep.komponen_ids:
                belum[(item.nama, item.id, 'Tidak ada resep yang berlaku pada tanggal penjualan.')] += qty
                continue
            try:
                komponen = [(k.item_id, k.jumlah * stock._factor(k.item_id, k.satuan_id, tanggal))
                            for k in resep.komponen_ids]
            except ValidationError:
                belum[(item.nama, item.id, 'Satuan atau konversi bahan pada resep belum lengkap.')] += qty
                continue
            for bahan, jumlah_dasar in komponen:
                nilai = qty / resep.hasil_acuan * jumlah_dasar
                per_bahan[bahan.id] += nilai
                rinci[(item.id, bahan.id)][1] += nilai
            for bahan, _ in komponen:
                rinci[(item.id, bahan.id)][0] += qty

        return {
            'per_bahan': [{'item_id': k, 'jumlah': v} for k, v in per_bahan.items()],
            'rinci': [{'produk_id': p, 'bahan_id': b, 'qty_terjual': q, 'jumlah': v}
                      for (p, b), (q, v) in rinci.items()],
            'belum': [{'produk': label, 'produk_id': pid, 'alasan': alasan, 'qty_terjual': q}
                      for (label, pid, alasan), q in belum.items()],
        }

    # ------------------------------------------------------- kontrak M4 F-14
    def _ramalan_untuk(self, kelompok, tanggal, n):
        """Ramalan dasar untuk (kelompok, tanggal); hitung lewat F-11 bila belum ada."""
        Ramalan = self.env['bakeslane.ramalan'].sudo()
        kandidat = Ramalan.search([('kelompok_id', '=', kelompok.id), ('tanggal_target', '=', tanggal),
                                   ('jenis', '=', 'dasar')], order='dibuat_pada desc, id desc')
        if kandidat:
            terbit = kandidat.filtered(lambda r: r.status_proses == 'diterbitkan')
            return (terbit or kandidat)[0]
        try:
            with self.env.cr.savepoint():
                hasil = self.env['bakeslane.service.planning'].hitung_ramalan(
                    {'kelompok_id': kelompok.id, 'tanggal_target': tanggal, 'n': n})
        except (NotImplementedError, UserError, ValidationError):
            return Ramalan
        return hasil if isinstance(hasil, models.BaseModel) and hasil._name == 'bakeslane.ramalan' else Ramalan

    def evaluasi_ramalan(self, data):
        """L-17: MAPE dan MAE bulanan per pasangan (kelompok, tanggal).

        data: {'bulan_target': date (hari apa pun di bulan itu), 'n': int}
        Mengembalikan catatan sistem jenis 'evaluasi_ramalan' (sudo) + DetailEvaluasi per pasangan.
        """
        c.wajib_peran(self.env, c.MANAJEMEN)
        n = int(data.get('n') or 7)
        if n < 1:
            raise UserError('Parameter n harus bilangan bulat minimal 1.')
        mulai = c.awal_bulan(data['bulan_target'])
        akhir = min(c.akhir_bulan(mulai), c.hari_ini_lokal() - timedelta(days=1))
        if akhir < mulai:
            raise UserError('Bulan target belum memiliki hari yang sudah berlalu untuk dievaluasi.')

        env = self.env(su=True)
        cakupan = c.hari_tercakup(self.env, mulai, akhir)
        tutup = set()
        for ev in env['bakeslane.kalender.event'].search([('aktif', '=', True), ('hari_tutup', '=', True),
                                                          ('mulai', '<=', akhir), ('sampai', '>=', mulai)]):
            tutup.update(c.rentang_tanggal(max(ev.mulai, mulai), min(ev.sampai, akhir)))
        kelompok = env['bakeslane.item.persediaan'].search([
            ('jenis', '=', 'produk_jadi'), ('layak_ramalan', '=', True), ('aktif', '=', True),
            ('kelompok_id', '!=', False)]).kelompok_id.filtered('aktif').sorted('kode')
        if not kelompok:
            raise UserError('Belum ada kelompok produk yang layak diramalkan.')
        aktual = {(fields.Date.to_date(t), k.id): q for t, k, q in env['bakeslane.analytics.penjualan']._read_group(
            self._penjualan_domain(mulai, akhir) + [('kelompok_id', 'in', kelompok.ids)],
            ['tanggal:day', 'kelompok_id'], ['qty_bersih:sum'])}

        catatan = env['bakeslane.catatan.sistem'].create({
            'jenis': 'evaluasi_ramalan', 'status': 'running', 'pengguna_id': self.env.uid,
            'mulai': fields.Datetime.now(), 'bulan_target': mulai, 'jenis_evaluasi': 'bulanan',
            'periode_mulai': c.awal_hari_utc(mulai), 'periode_sampai': c.awal_hari_utc(akhir + timedelta(days=1)),
            'konfigurasi': {'n': n}, 'payload': {'tahap': 'berjalan'}})
        pasangan, detail, hari_hilang, tanpa_ramalan, tidak_lengkap = [], [], set(), [], 0
        for grup in kelompok:
            for tanggal in c.rentang_tanggal(mulai, akhir):
                if tanggal in tutup:
                    continue
                tercakup = (tanggal, grup.id) in aktual or tanggal in cakupan
                if not tercakup:
                    hari_hilang.add(tanggal)
                ramalan = self._ramalan_untuk(grup, tanggal, n)
                if not ramalan:
                    tidak_lengkap += 1
                    tanpa_ramalan.append(f'{grup.nama} {tanggal:%d-%m}')
                    continue
                a = aktual.get((tanggal, grup.id), 0.0) or 0.0
                f = ramalan.nilai_ramalan or 0.0
                lengkap = tercakup and ramalan.status == 'valid'
                catatan_baris = []
                if not tercakup:
                    catatan_baris.append('Data penjualan kelompok pada tanggal ini tidak tersedia.')
                if ramalan.status != 'valid':
                    catatan_baris.append('Ramalan tidak valid: data historis tidak mencukupi.')
                if lengkap:
                    pasangan.append((a, f))
                    if a == 0:
                        catatan_baris.append('Aktual 0: dihitung di MAE, dikecualikan dari MAPE.')
                else:
                    tidak_lengkap += 1
                detail.append({
                    'catatan_sistem_id': catatan.id, 'ramalan_id': ramalan.id, 'kelompok_id': grup.id,
                    'tanggal_target': tanggal, 'ramalan_snapshot': f, 'aktual_snapshot': a if tercakup else 0.0,
                    'lengkap': lengkap, 'produk_habis': False,
                    'galat_absolut': abs(a - f) if lengkap else 0.0,
                    'galat_persen': abs(a - f) / a * 100 if lengkap and a > 0 else 0.0,
                    'catatan': ' '.join(catatan_baris) or False,
                    'bukti_dataset': {'ramalan_id': ramalan.id, 'hash_dataset': ramalan.hash_dataset,
                                      'status_ramalan': ramalan.status, 'hari_tercakup': tercakup,
                                      'sumber_aktual': 'bakeslane.analytics.penjualan'}})
        env['bakeslane.detail.evaluasi'].create(detail)

        hasil = hitung_mae_mape(pasangan)
        keterbatasan = []
        if hari_hilang:
            keterbatasan.append(f'{len(hari_hilang)} hari tanpa data penjualan Majoo tidak dievaluasi.')
        if tutup:
            keterbatasan.append(f'{len(tutup)} hari tutup dilewati.')
        if tanpa_ramalan:
            keterbatasan.append(f'{len(tanpa_ramalan)} pasangan belum memiliki ramalan dasar.')
        if hasil['pengecualian_nol']:
            keterbatasan.append(f"{hasil['pengecualian_nol']} pasangan beraktual 0 dikecualikan dari MAPE.")
        keterbatasan.append('Penanda produk habis belum tersedia; aktual dapat lebih rendah dari permintaan.')
        catatan.write({
            'status': 'success' if not tidak_lengkap else 'partial', 'selesai': fields.Datetime.now(),
            'mape': hasil['mape'] if hasil['status_mape'] == TERHITUNG else False,
            'mae': hasil['mae'] if hasil['status_mae'] == TERHITUNG else False,
            'pasangan_lengkap': hasil['jumlah'], 'pengecualian_nol': hasil['pengecualian_nol'],
            'data_tidak_lengkap': tidak_lengkap,
            'payload': {'status_mape': hasil['status_mape'], 'status_mae': hasil['status_mae'], 'n': n,
                        'hari_hilang': sorted(t.isoformat() for t in hari_hilang),
                        'hari_tutup': sorted(t.isoformat() for t in tutup),
                        'tanpa_ramalan': tanpa_ramalan[:200], 'keterbatasan': keterbatasan}})
        self.env['bakeslane.audit.service'].sudo().log_event(
            'EVAL_FORECAST_RUN', 'evaluasi_ramalan', 'bakeslane.catatan.sistem', catatan.id, 'success',
            after={'bulan': mulai.isoformat(), 'mape': hasil['mape'], 'mae': hasil['mae'],
                   'pasangan_lengkap': hasil['jumlah'], 'pengecualian_nol': hasil['pengecualian_nol']})
        return catatan

    def susun_ringkasan_kinerja(self, filter):
        """Ringkasan bulanan penjualan, produksi, dan reject (laporan kinerja / Investor)."""
        c.wajib_peran(self.env, c.MANAJEMEN)
        mulai, akhir = filter['tanggal_mulai'], filter['tanggal_akhir']
        c.periksa_periode(mulai, akhir)
        env = self.env(su=True, context=dict(self.env.context, tz='Asia/Jakarta'))
        bulan = defaultdict(lambda: {'qty_penjualan': 0.0, 'nilai_penjualan': 0.0, 'total_produksi': 0.0,
                                     'gagal_awal': 0.0, 'reject_persediaan': 0.0})
        penjualan = env['bakeslane.analytics.penjualan']._read_group(
            self._penjualan_domain(mulai, akhir), ['tanggal:month'], ['qty_bersih:sum', 'nilai_bersih:sum'])
        for t, qty, nilai in penjualan:
            kunci = c.awal_bulan(fields.Date.to_date(t))
            bulan[kunci]['qty_penjualan'] += qty or 0.0
            bulan[kunci]['nilai_penjualan'] += nilai or 0.0
        for t, total, gagal in env['bakeslane.batch.produksi']._read_group(
                self._domain_batch(None, mulai, akhir) + [('data_lengkap', '=', True)],
                ['waktu_mulai:month'], ['total_hasil:sum', 'gagal_awal:sum']):
            kunci = c.awal_bulan(fields.Date.to_date(t))
            bulan[kunci]['total_produksi'] += total or 0.0
            bulan[kunci]['gagal_awal'] += gagal or 0.0
        awal, batas = c.batas_periode_utc(mulai, akhir)
        for t, qty in env['bakeslane.catatan.reject']._read_group(
                [('tahap', '=', 'persediaan'), ('status', '=', 'confirmed'), ('waktu', '>=', awal),
                 ('waktu', '<', batas)], ['waktu:month'], ['jumlah_dasar:sum']):
            bulan[c.awal_bulan(fields.Date.to_date(t))]['reject_persediaan'] += qty or 0.0
        baris = []
        for kunci in sorted(bulan):
            v = bulan[kunci]
            persen = v['gagal_awal'] / v['total_produksi'] * 100 if v['total_produksi'] else None
            baris.append(dict(v, bulan=kunci, reject_rate=persen or 0.0, reject_rate_label=label_reject_rate(persen)))
        return {'baris': baris, 'penjualan_tersedia': bool(penjualan),
                'info_sinkronisasi': c.info_sinkronisasi(self.env)}
