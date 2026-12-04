"""F-15 Ulasan dan rating pelanggan (FR-15, UC-15)."""
import base64
import csv
import io
from datetime import datetime

from odoo import fields, models
from odoo.exceptions import UserError

from .common import ADMIN, IMPOR_INTERNAL, MANAJEMEN, wajib_peran

KOLOM_WAJIB = ('tanggal', 'sumber', 'referensi_sumber', 'rating', 'skala_min', 'skala_max', 'kategori', 'ringkasan')
FORMAT_TANGGAL = ('%Y-%m-%d', '%d/%m/%Y', '%d-%m-%Y')


def _baca_tanggal(teks):
    for fmt in FORMAT_TANGGAL:
        try:
            return datetime.strptime(teks, fmt).date()
        except ValueError:
            continue
    raise ValueError(f'Format tanggal tidak dikenali: {teks}')


def _baca_angka(teks, nama):
    try:
        return float(teks.replace(',', '.'))
    except ValueError:
        raise ValueError(f'{nama} bukan angka: {teks}') from None


def baca_csv(konten):
    """Bytes CSV -> (header ternormalisasi, list baris dict). Delimiter ',' atau ';'."""
    try:
        teks = konten.decode('utf-8-sig')
    except UnicodeDecodeError:
        raise UserError('Berkas harus berupa CSV dengan encoding UTF-8.') from None
    baris_pertama = teks.splitlines()[0] if teks.strip() else ''
    delimiter = ';' if baris_pertama.count(';') > baris_pertama.count(',') else ','
    reader = csv.DictReader(io.StringIO(teks), delimiter=delimiter)
    header = [(h or '').strip().lower() for h in (reader.fieldnames or [])]
    rows = []
    for row in reader:
        rows.append({(k or '').strip().lower(): (v or '').strip() for k, v in row.items() if k is not None})
    return header, rows


class FeedbackService(models.AbstractModel):
    _inherit = 'bakeslane.service.feedback'

    def catat_rekap_ulasan(self, data):
        """Input manual satu ulasan (UC-15 alur manual)."""
        wajib_peran(self.env, (ADMIN,))
        produk = data.pop('produk_ids', [])
        ulasan = self.env['bakeslane.ulasan'].create(data)
        for item_id in produk:
            self.env['bakeslane.kaitan.ulasan.produk'].create({'ulasan_id': ulasan.id, 'item_id': item_id})
        return ulasan

    def impor_ulasan(self, data):
        """Impor berkas CSV ulasan.

        data: {'konten': bytes, 'nama_berkas': str}
        Mengembalikan dict ringkasan {valid, duplikat, ditolak, ditandai, baris, catatan_id, ulasan_ids}.
        Kolom di luar format (nama, email, telepon pelanggan) tidak pernah dibaca.
        """
        wajib_peran(self.env, (ADMIN,))
        header, rows = baca_csv(data['konten'])
        kurang = [k for k in KOLOM_WAJIB if k not in header]
        if kurang:
            raise UserError('Berkas ditolak karena kolom wajib tidak ada: ' + ', '.join(kurang))
        if not rows:
            raise UserError('Berkas tidak berisi baris ulasan.')

        now = fields.Datetime.now()
        catatan = self.env['bakeslane.catatan.sistem'].sudo().create({
            'jenis': 'impor_ulasan', 'status': 'running', 'pengguna_id': self.env.uid, 'mulai': now,
            'payload': {'nama_berkas': (data.get('nama_berkas') or '')[:200]}})
        Ulasan = self.env['bakeslane.ulasan'].with_context(_bakeslane_impor_ulasan=IMPOR_INTERNAL)
        Item = self.env['bakeslane.item.persediaan'].sudo()
        hasil = {'valid': 0, 'duplikat': 0, 'ditolak': 0, 'ditandai': 0, 'baris': [], 'ulasan_ids': []}
        terlihat = set()

        for nomor, row in enumerate(rows, start=2):
            def catat(status, alasan, referensi=row.get('referensi_sumber', '')):
                hasil[status] += 1
                hasil['baris'].append({'nomor': nomor, 'referensi': referensi[:100], 'status': status, 'alasan': alasan})

            kosong = [k for k in KOLOM_WAJIB if not row.get(k)]
            if kosong:
                catat('ditolak', 'Kolom wajib kosong: ' + ', '.join(kosong))
                continue
            try:
                tanggal = _baca_tanggal(row['tanggal'])
                rating = _baca_angka(row['rating'], 'Rating')
                skala_min = _baca_angka(row['skala_min'], 'Skala minimum')
                skala_max = _baca_angka(row['skala_max'], 'Skala maksimum')
            except ValueError as e:
                catat('ditolak', str(e))
                continue
            if skala_min >= skala_max:
                catat('ditolak', 'Skala tidak valid: skala minimum harus lebih kecil dari maksimum.')
                continue
            kunci = (row['sumber'], row['referensi_sumber'])
            if kunci in terlihat or Ulasan.sudo().search_count(
                    [('sumber', '=', kunci[0]), ('referensi_sumber', '=', kunci[1])], limit=1):
                catat('duplikat', 'Ulasan dengan sumber dan referensi yang sama sudah ada; baris dilewati.')
                continue
            terlihat.add(kunci)

            kaitan, tidak_dikenal = [], []
            for kode in filter(None, (k.strip() for k in row.get('kode_produk', '').split(';'))):
                item = Item.search([('kode', '=ilike', kode), ('jenis', '=', 'produk_jadi')], limit=1)
                (kaitan.append(item.id) if item else tidak_dikenal.append(kode))
            ulasan = Ulasan.create({
                'tanggal': tanggal, 'sumber': row['sumber'], 'referensi_sumber': row['referensi_sumber'],
                'rating': rating, 'skala_min': skala_min, 'skala_max': skala_max,
                'kategori': row['kategori'], 'ringkasan': row['ringkasan'], 'catatan_sistem_id': catatan.id,
                'kaitan_ids': [(0, 0, {'item_id': i}) for i in dict.fromkeys(kaitan)]})
            hasil['ulasan_ids'].append(ulasan.id)
            peringatan = f" Kode produk tidak dikenal: {', '.join(tidak_dikenal)}." if tidak_dikenal else ''
            if ulasan.status == 'perlu_diperiksa':
                catat('ditandai', f'Rating {rating:g} di luar skala {skala_min:g}–{skala_max:g}; '
                                  f'disimpan dengan status Perlu Diperiksa dan tidak masuk statistik.' + peringatan)
            else:
                hasil['valid'] += 1
                if peringatan:
                    hasil['baris'].append({'nomor': nomor, 'referensi': row['referensi_sumber'][:100],
                                           'status': 'valid', 'alasan': peringatan.strip()})

        status = 'success' if not (hasil['ditolak'] or hasil['duplikat'] or hasil['ditandai']) else 'partial'
        if not hasil['ulasan_ids']:
            status = 'failed'
        ringkas = {k: hasil[k] for k in ('valid', 'duplikat', 'ditolak', 'ditandai')}
        catatan.write({'status': status, 'selesai': fields.Datetime.now(),
                       'payload': dict(catatan.payload, **ringkas, baris=hasil['baris'][:500])})
        self.env['bakeslane.audit.service'].sudo().log_event(
            'REVIEW_IMPORT', 'impor_ulasan', 'bakeslane.catatan.sistem', catatan.id, 'success', after=ringkas)
        hasil['catatan_id'] = catatan.id
        hasil['status'] = status
        return hasil

    def rangkum_ulasan(self, filter=None):
        """Statistik ulasan valid per skala (rata-rata hanya dalam skala yang sama) dan per kategori."""
        wajib_peran(self.env, MANAJEMEN)
        filter = filter or {}
        domain = [('status', '=', 'valid')]
        if filter.get('tanggal_mulai'):
            domain.append(('tanggal', '>=', filter['tanggal_mulai']))
        if filter.get('tanggal_akhir'):
            domain.append(('tanggal', '<=', filter['tanggal_akhir']))
        Ulasan = self.env['bakeslane.ulasan']
        per_skala = [{'skala': skala, 'jumlah': n, 'rata_rata': avg}
                     for skala, n, avg in Ulasan._read_group(domain, ['skala_label'], ['__count', 'rating:avg'])]
        per_kategori = [{'kategori': kat, 'jumlah': n}
                        for kat, n in Ulasan._read_group(domain, ['kategori'], ['__count'])]
        perlu_diperiksa = Ulasan.search_count([('status', '=', 'perlu_diperiksa')])
        return {'per_skala': per_skala, 'per_kategori': per_kategori, 'perlu_diperiksa': perlu_diperiksa}


def berkas_ke_bytes(berkas):
    return base64.b64decode(berkas or b'')
