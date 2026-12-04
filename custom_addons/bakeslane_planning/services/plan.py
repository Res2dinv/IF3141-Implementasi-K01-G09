from collections import defaultdict
from datetime import timedelta
import math

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.addons.bakeslane_contracts.services.role_guard import require_effective_role

from . import calc_plan as calc
from .common import (ADMIN, INTERNAL, OWNER, STAFF, awal_hari_utc, catat_audit, hari_ini_lokal,
                     wajib_manajemen)
from ..models.proporsi import snapshot_proporsi


def _id(nilai):
    return nilai.id if hasattr(nilai, 'id') else nilai


def _sistem(env):
    return env(context=dict(env.context, _planning_capability=INTERNAL))


def proporsi_berlaku_domain(tanggal):
    return [('status', '=', 'disetujui'), ('berlaku_mulai', '<=', tanggal),
            '|', ('berlaku_sampai', '=', False), ('berlaku_sampai', '>=', tanggal)]


def resep_berlaku_domain(item_id, tanggal):
    return [('item_id', '=', item_id), ('status', '=', 'aktif'), ('berlaku_mulai', '<=', tanggal),
            '|', ('berlaku_sampai', '=', False), ('berlaku_sampai', '>=', tanggal)]


class MasterServicePlanning(models.AbstractModel):
    _inherit = 'bakeslane.service.master'

    @api.model
    def tetapkan_proporsi(self, data):
        wajib_manajemen(self.env)
        if not isinstance(data, dict):
            raise ValidationError('Data proporsi harus berupa objek.')
        kelompok = self.env['bakeslane.kelompok.produk'].browse(_id(data.get('kelompok_id'))).exists()
        if not kelompok:
            raise UserError('Kelompok produk wajib diisi.')
        Proporsi = self.env['bakeslane.proporsi.produk']
        rows = Proporsi.search([('kelompok_id', '=', kelompok.id), ('status', '=', 'draft')])
        if data.get('proporsi') is not None:
            nilai = data['proporsi']
            if isinstance(nilai, dict):
                nilai = [{'item_id': k, 'proporsi': v} for k, v in nilai.items()]
            mulai = fields.Date.to_date(data.get('berlaku_mulai')) or hari_ini_lokal()
            if rows:
                _sistem(self.env)['bakeslane.proporsi.produk'].browse(rows.ids).sudo().unlink()
            rows = Proporsi.create([{'item_id': int(_id(v['item_id'])), 'kelompok_id': kelompok.id,
                                     'proporsi': float(v['proporsi']), 'berlaku_mulai': mulai} for v in nilai])
        if data.get('setujui', True):
            self._setujui_proporsi(kelompok, rows)
        return rows

    def _setujui_proporsi(self, kelompok, rows):
        if not rows:
            raise UserError(f'Tidak ada proporsi draft untuk kelompok {kelompok.nama}.')
        if any(r.status != 'draft' for r in rows):
            raise UserError('Hanya proporsi draft yang dapat disetujui.')
        nilai = rows.mapped('proporsi')
        if not calc.proporsi_lengkap(nilai):
            raise UserError(f'Proporsi kelompok {kelompok.nama} harus 100% '
                            f'(saat ini {calc.total_proporsi(nilai):.2f}%).')
        mulai = set(rows.mapped('berlaku_mulai'))
        if len(mulai) != 1:
            raise UserError('Seluruh proporsi draft satu kelompok harus memiliki tanggal berlaku mulai yang sama.')
        mulai = mulai.pop()
        if len(set(rows.mapped('item_id').ids)) != len(rows):
            raise UserError('Produk dalam satu set proporsi tidak boleh duplikat.')
        tidak_aktif = rows.filtered(lambda r: not r.item_id.aktif)
        if tidak_aktif:
            raise UserError(f"Produk tidak aktif: {', '.join(tidak_aktif.mapped('item_id.nama'))}.")
        sistem = _sistem(self.env)['bakeslane.proporsi.produk']
        lama = sistem.search([('kelompok_id', '=', kelompok.id), ('status', '=', 'disetujui'),
                              '|', ('berlaku_sampai', '=', False), ('berlaku_sampai', '>=', mulai)])
        if any(r.berlaku_mulai >= mulai for r in lama):
            batas = max(lama.mapped('berlaku_mulai'))
            raise UserError(f'Proporsi baru harus berlaku setelah {batas:%d-%m-%Y} '
                            f'(tanggal mulai proporsi disetujui sebelumnya).')
        sebelum = [snapshot_proporsi(r) for r in lama]
        lama.write({'berlaku_sampai': mulai - timedelta(days=1)})
        sistem.browse(rows.ids).write({'status': 'disetujui', 'pengguna_id': self.env.uid,
                                       'waktu_persetujuan': fields.Datetime.now()})
        catat_audit(self.env, 'PLAN_PROPORTION_APPROVE', 'approve', kelompok,
                    before={'proporsi': sebelum}, after={'proporsi': [snapshot_proporsi(r) for r in rows]},
                    metadata={'proporsi_ids': rows.ids, 'ditutup_ids': lama.ids})
        return rows


class PlanningServicePlan(models.AbstractModel):
    _inherit = 'bakeslane.service.planning'

    def _ramalan_per_kelompok(self, ramalan):
        Ramalan = self.env['bakeslane.ramalan'].sudo()
        if isinstance(ramalan, models.BaseModel):
            if ramalan._name != 'bakeslane.ramalan' or not ramalan:
                raise UserError('Pilih ramalan dasar yang sudah diterbitkan.')
            ramalan = Ramalan.browse(ramalan.ids)
            tanggal = set(ramalan.mapped('tanggal_target'))
            if len(tanggal) != 1:
                raise UserError('Seluruh ramalan harus untuk tanggal target yang sama.')
            belum = ramalan.filtered(lambda r: r.status_proses != 'diterbitkan' or r.jenis != 'dasar')
            if belum:
                raise UserError('Usulan hanya dapat disusun dari ramalan dasar yang sudah diterbitkan.')
            per_kelompok = {}
            for r in ramalan:
                if r.kelompok_id.id in per_kelompok:
                    raise UserError(f'Lebih dari satu ramalan untuk kelompok {r.kelompok_id.nama}.')
                per_kelompok[r.kelompok_id.id] = r
            return tanggal.pop(), per_kelompok, False
        if isinstance(ramalan, dict):
            ramalan = ramalan.get('tanggal_target')
        tanggal = fields.Date.to_date(ramalan)
        if not tanggal:
            raise UserError('Tanggal produksi wajib diisi.')
        per_kelompok = {}
        for r in Ramalan.search([('tanggal_target', '=', tanggal), ('status_proses', '=', 'diterbitkan'),
                                 ('jenis', '=', 'dasar')], order='diterbitkan_pada desc, dibuat_pada desc, id desc'):
            per_kelompok.setdefault(r.kelompok_id.id, r)
        return tanggal, per_kelompok, True

    def _reject_rate(self, item, tanggal):
        Batch = self.env['bakeslane.batch.produksi'].sudo()
        batas = awal_hari_utc(tanggal)
        domain = [('item_id', '=', item.id), ('status', '=', 'posted'), ('waktu_mulai', '<', batas)]
        persen = Batch.hitung_reject_rate(domain)
        batch = Batch.search(domain + [('data_lengkap', '=', True)])
        basis = {'domain': f'Batch posted lengkap produk {item.nama} dengan waktu mulai sebelum {tanggal:%d-%m-%Y}',
                 'sebelum': tanggal.isoformat(), 'jumlah_batch': len(batch),
                 'total_hasil': sum(batch.mapped('total_hasil')), 'gagal_awal': sum(batch.mapped('gagal_awal')),
                 'reject_persen': persen}
        return (None if persen is None else persen / 100.0), basis

    def susun_usulan(self, ramalan):
        wajib_manajemen(self.env)
        tanggal, ramalan_kelompok, mode_tanggal = self._ramalan_per_kelompok(ramalan)
        env = self.env
        Rencana = env['bakeslane.rencana.produksi']
        if Rencana.sudo().search_count([('tanggal_target', '=', tanggal), ('status', '=', 'disetujui')]):
            raise UserError(f'Rencana produksi {tanggal:%d-%m-%Y} sudah disetujui dan terkunci.')

        su = env(su=True)
        proporsi = su['bakeslane.proporsi.produk'].search(proporsi_berlaku_domain(tanggal))
        per_kelompok = defaultdict(lambda: su['bakeslane.proporsi.produk'])
        for p in proporsi:
            per_kelompok[p.kelompok_id] |= p
        peringatan, diproses = [], []
        kandidat = per_kelompok.keys() if mode_tanggal else su['bakeslane.kelompok.produk'].browse(
            list(ramalan_kelompok))
        for grup in sorted(kandidat, key=lambda g: g.kode or ''):
            rows = per_kelompok.get(grup)
            if not rows:
                peringatan.append(f'Kelompok {grup.nama}: belum ada proporsi disetujui yang berlaku, tidak diproses.')
            elif not calc.proporsi_lengkap(rows.mapped('proporsi')):
                peringatan.append(f"Kelompok {grup.nama}: total proporsi {calc.total_proporsi(rows.mapped('proporsi')):.2f}% "
                                  f'(harus 100%), tidak diproses.')
            else:
                diproses.append((grup, rows))
        if mode_tanggal:
            for kid, ram in ramalan_kelompok.items():
                if not any(g.id == kid for g in per_kelompok):
                    peringatan.append(f'Kelompok {ram.kelompok_id.nama}: belum ada proporsi disetujui yang berlaku, '
                                      'tidak diproses.')
        if not diproses:
            raise UserError('Usulan tidak dapat disusun: tidak ada kelompok dengan proporsi disetujui berjumlah 100% '
                            f'yang berlaku pada {tanggal:%d-%m-%Y}.\n' + '\n'.join(peringatan))

        kode = f'RP-{tanggal:%Y%m%d}'
        sebelumnya = Rencana.sudo().search([('kode', '=', kode)], order='versi desc', limit=1)
        sekarang = fields.Datetime.now()
        inventory = env['bakeslane.service.inventory'].sudo()
        Resep = su['bakeslane.resep']
        baris = []
        for grup, rows in diproses:
            ram = ramalan_kelompok.get(grup.id)
            ram_valid = bool(ram) and ram.status == 'valid' and calc.angka_valid(ram.nilai_ramalan) \
                and ram.nilai_ramalan >= 0
            for p in rows.sorted(lambda r: r.item_id.kode or ''):
                item = p.item_id
                if not item.aktif or item.jenis != 'produk_jadi':
                    continue
                r_produk = calc.ramalan_produk(ram.nilai_ramalan, p.proporsi) if ram_valid else None
                stok = inventory.hitung_saldo_tersedia(item.id)
                rate, basis = self._reject_rate(item, tanggal)
                hasil = calc.hitung_usulan(r_produk, stok, rate, item.kelipatan_produksi)
                resep = Resep.search(resep_berlaku_domain(item.id, tanggal), order='nomor_versi desc', limit=1)
                alasan = [a for a in hasil['alasan'] if not a.startswith('Ramalan')]
                if not ram:
                    alasan.insert(0, 'Ramalan dasar kelompok untuk tanggal ini belum diterbitkan.')
                elif not ram_valid:
                    alasan.insert(0, 'Ramalan kelompok tidak valid (data historis tidak mencukupi).')
                if not resep:
                    alasan.append('Tidak ada resep aktif yang berlaku pada tanggal produksi.')
                dapat = not alasan
                usulan = hasil['usulan'] if dapat else 0.0
                baris.append({
                    'item_id': item.id, 'resep_id': resep.id or False,
                    'ramalan_id': ram.id if ram else False, 'proporsi_id': p.id,
                    'proporsi_snapshot': p.proporsi, 'ramalan_produk': r_produk or 0.0,
                    'stok_layak_snapshot': stok, 'waktu_stok_snapshot': sekarang,
                    'reject_rate_snapshot': rate if rate is not None and calc.angka_valid(rate) else 0.0,
                    'basis_reject': basis, 'kelipatan_snapshot': hasil['kelipatan'],
                    'kebutuhan_bersih': hasil['bersih'],
                    'jumlah_usulan': usulan, 'jumlah_final': usulan, 'sumber_keputusan': 'sistem',
                    'status_usulan': calc.DIHITUNG if dapat else calc.TIDAK_DAPAT, 'dapat_dihitung': dapat,
                    'keterangan': ' '.join(alasan) or False,
                })
        if not baris:
            raise UserError('Tidak ada produk jadi aktif pada proporsi yang disetujui.')
        if not ramalan_kelompok:
            peringatan.append(f'Belum ada ramalan dasar diterbitkan untuk {tanggal:%d-%m-%Y}.')
        rencana = _sistem(env)['bakeslane.rencana.produksi'].create({
            'kode': kode, 'versi': (sebelumnya.versi or 0) + 1, 'tanggal_target': tanggal,
            'rencana_sebelumnya_id': sebelumnya.id or False, 'status': 'draft', 'fase': 'usulan',
            'pembuat_id': env.uid, 'dibuat_pada': sekarang, 'catatan_penyusunan': '\n'.join(peringatan) or False,
            'detail_ids': [(0, 0, v) for v in baris]})
        catat_audit(env, 'PLAN_PROPOSAL_CREATE', 'create', rencana,
                    after={'kode': rencana.kode, 'versi': rencana.versi, 'tanggal_target': tanggal.isoformat(),
                           'jumlah_produk': len(baris),
                           'tidak_dapat_dihitung': sum(1 for b in baris if not b['dapat_dihitung'])},
                    metadata={'ramalan_ids': [r.id for r in ramalan_kelompok.values()]})
        return Rencana.browse(rencana.id)

    def setujui_rencana(self, rencana, keputusan=None):
        wajib_manajemen(self.env)
        rencana = self.env['bakeslane.rencana.produksi'].browse(_id(rencana)).exists()
        if len(rencana) != 1:
            raise UserError('Pilih satu rencana produksi.')
        rencana._kunci_baris()
        keputusan = keputusan if isinstance(keputusan, dict) else {}
        for adj in keputusan.get('penyesuaian') or []:
            detail = rencana.detail_ids.filtered(lambda d: d.id == _id(adj.get('detail_id')))
            if not detail:
                raise UserError('Detail penyesuaian bukan bagian dari rencana ini.')
            detail.write({'jumlah_final': adj.get('jumlah_final', detail.jumlah_final),
                          'alasan': adj.get('alasan', detail.alasan)})
        masalah = rencana._masalah_persetujuan()
        if masalah:
            raise UserError('Rencana belum dapat disetujui:\n' + '\n'.join(masalah))
        if self.env['bakeslane.rencana.produksi'].sudo().search_count([
                ('tanggal_target', '=', rencana.tanggal_target), ('status', '=', 'disetujui'),
                ('id', '!=', rencana.id)]):
            raise UserError('Sudah ada rencana disetujui untuk tanggal produksi yang sama.')
        nilai = {'status': 'disetujui', 'fase': 'final', 'penyetuju_id': self.env.uid,
                 'waktu_persetujuan': fields.Datetime.now()}
        if keputusan.get('catatan'):
            nilai['alasan'] = keputusan['catatan']
        rencana.with_context(_planning_capability=INTERNAL).write(nilai)
        catat_audit(self.env, 'PLAN_APPROVE', 'approve', rencana,
                    before={'status': 'draft', 'fase': 'usulan'},
                    after={'status': 'disetujui', 'fase': 'final', 'penyetuju_id': self.env.uid,
                           'detail': [{'item_id': d.item_id.id, 'jumlah_usulan': d.jumlah_usulan,
                                       'jumlah_final': d.jumlah_final, 'status_usulan': d.status_usulan,
                                       'alasan': d.alasan or ''} for d in rencana.detail_ids]})
        self.hitung_kebutuhan_bahan(rencana)

    def hitung_kebutuhan_bahan(self, rencana):
        wajib_manajemen(self.env)
        rencana = self.env['bakeslane.rencana.produksi'].browse(_id(rencana)).exists()
        if len(rencana) != 1:
            raise UserError('Pilih satu rencana produksi.')
        if rencana.status != 'disetujui':
            raise UserError('Kebutuhan bahan hanya dihitung untuk rencana yang sudah disetujui.')
        su = self.env(su=True)
        stock = su['bakeslane.production.stock']
        inventory = su['bakeslane.service.inventory']
        Kebutuhan = _sistem(self.env)['bakeslane.kebutuhan.bahan']
        tanggal = rencana.tanggal_target
        sekarang = fields.Datetime.now()
        lama = Kebutuhan.search([('rencana_id', '=', rencana.id)])
        versi = max(lama.mapped('versi_hitung') or [0]) + 1

        total = defaultdict(float)
        catatan_bahan = defaultdict(list)
        peringatan_bahan = defaultdict(list)
        peringatan_umum = []
        for d in su['bakeslane.detail.rencana'].browse(rencana.detail_ids.ids):
            if d.jumlah_final <= 0:
                continue
            resep = d.resep_id
            if not resep or resep.hasil_acuan <= 0 or not math.isfinite(resep.hasil_acuan) or not resep.komponen_ids:
                peringatan_umum.append(f'{d.item_id.nama}: resep belum lengkap, kebutuhan bahan tidak dihitung.')
                continue
            for k in resep.komponen_ids:
                bahan = k.item_id
                try:
                    if bahan.jenis != 'bahan_baku':
                        raise ValidationError('Komponen bukan bahan baku.')
                    faktor = stock._factor(bahan, k.satuan_id, tanggal)
                except ValidationError:
                    peringatan_bahan[bahan].append(
                        f'{d.item_id.nama}: satuan {k.satuan_id.nama} → {bahan.satuan_id.nama} '
                        'atau konversi belum lengkap; jumlah belum dihitung.')
                    continue
                total[bahan] += calc.kebutuhan_komponen(d.jumlah_final, resep.hasil_acuan, k.jumlah, faktor)
                catatan_bahan[bahan].append(d.item_id.nama)

        lama.filtered('terbaru').write({'terbaru': False})
        vals, hasil = [], []
        for bahan in sorted(set(total) | set(peringatan_bahan), key=lambda b: b.kode or ''):
            kebutuhan = round(total.get(bahan, 0.0), calc.PRESISI)
            saldo = inventory.hitung_saldo_tersedia(bahan.id)
            lengkap = not peringatan_bahan.get(bahan)
            status = calc.status_kebutuhan(kebutuhan, saldo, lengkap)
            kurang = calc.kekurangan(kebutuhan, saldo)
            catatan = []
            if catatan_bahan.get(bahan):
                catatan.append('Dipakai oleh: ' + ', '.join(sorted(set(catatan_bahan[bahan]))) + '.')
            if bahan.batas_minimum > 0 and saldo - kebutuhan < bahan.batas_minimum:
                catatan.append(f'Sisa stok setelah produksi di bawah batas minimum ({bahan.batas_minimum:g}).')
            vals.append({
                'rencana_id': rencana.id, 'item_id': bahan.id, 'satuan_id': bahan.satuan_id.id,
                'kebutuhan_total': kebutuhan, 'stok_layak_snapshot': saldo, 'kekurangan': kurang,
                'minimum_snapshot': bahan.batas_minimum, 'status': status,
                'peringatan': '\n'.join(peringatan_bahan.get(bahan, [])) or False,
                'versi_hitung': versi, 'dihitung_pada': sekarang, 'cutoff_stok': sekarang,
                'catatan': ' '.join(catatan) or False, 'terbaru': True})
            hasil.append({'item_id': bahan.id, 'bahan': bahan.nama, 'satuan': bahan.satuan_id.nama,
                          'kebutuhan_total': kebutuhan, 'stok_tersedia': saldo, 'kekurangan': kurang,
                          'batas_minimum': bahan.batas_minimum, 'status': status,
                          'peringatan': vals[-1]['peringatan'] or '', 'versi_hitung': versi})
        Kebutuhan.create(vals)
        perlu = sum(1 for h in hasil if h['status'] == calc.PERLU_DIPERIKSA)
        su['bakeslane.catatan.sistem'].create({
            'jenis': 'hitung_kebutuhan', 'status': 'partial' if perlu or peringatan_umum else 'success',
            'pengguna_id': self.env.uid, 'mulai': sekarang, 'selesai': fields.Datetime.now(), 'cutoff': sekarang,
            'versi': versi,
            'payload': {'rencana_id': rencana.id, 'kode': rencana.kode, 'versi_rencana': rencana.versi,
                        'tanggal_target': tanggal.isoformat(), 'versi_hitung': versi, 'jumlah_bahan': len(hasil),
                        'kurang': sum(1 for h in hasil if h['status'] == calc.KURANG), 'perlu_diperiksa': perlu,
                        'peringatan': peringatan_umum[:50]}})
        return hasil

    def lihat_rencana_harian(self, tanggal):
        require_effective_role(self.env, (OWNER, ADMIN, STAFF))
        tanggal = fields.Date.to_date(tanggal)
        if not tanggal:
            raise UserError('Tanggal produksi wajib diisi.')
        return self.env['bakeslane.detail.rencana'].search([
            ('rencana_id.status', '=', 'disetujui'), ('rencana_id.tanggal_target', '=', tanggal),
            ('jumlah_final', '>', 0), ('item_id.jenis', '=', 'produk_jadi'), ('resep_id.status', '=', 'aktif'),
            ('resep_id.berlaku_mulai', '<=', tanggal), '|', ('resep_id.berlaku_sampai', '=', False),
            ('resep_id.berlaku_sampai', '>=', tanggal)])
