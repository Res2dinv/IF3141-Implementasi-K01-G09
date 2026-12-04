import math

from odoo import api, fields, models
from odoo.exceptions import ValidationError
from .guards import INTERNAL, authorize


class Batch(models.Model):
    _name = 'bakeslane.batch.produksi'
    _inherit = ['bakeslane.batch.produksi', 'bakeslane.production.draft.guard']
    _rec_name = 'kode'
    _order = 'waktu_mulai desc, id desc'

    kode = fields.Char(string='Kode Batch', default=lambda s: s.env['ir.sequence'].next_by_code('bakeslane.batch'), copy=False)
    item_id = fields.Many2one(string='Produk')
    resep_id = fields.Many2one(string='Resep Acuan')
    detail_rencana_id = fields.Many2one(string='Rencana Produksi')
    waktu_mulai = fields.Datetime(string='Waktu Mulai', default=fields.Datetime.now)
    waktu_selesai = fields.Datetime(string='Waktu Selesai')
    total_hasil = fields.Float(string='Total Hasil')
    lolos_awal = fields.Float(string='Lolos Awal')
    gagal_awal = fields.Float(string='Gagal Awal')
    pengguna_id = fields.Many2one(string='Petugas', default=lambda s: s.env.user, readonly=True)
    status = fields.Selection([('draft', 'Draft'), ('posted', 'Dibukukan')], string='Status', default='draft', copy=False)
    lokasi_id = fields.Many2one('bakeslane.lokasi', string='Lokasi Produk Jadi', required=True, ondelete='restrict')
    pemakaian_ids = fields.One2many('bakeslane.pemakaian.bahan', 'batch_id', string='Pemakaian Bahan Aktual')
    reject_ids = fields.One2many('bakeslane.catatan.reject', 'batch_id', string='Riwayat Reject')
    posting_ids = fields.One2many('bakeslane.posting.stok', 'batch_id', string='Pembukuan Stok')
    kategori_reject = fields.Char(string='Kategori Reject Awal')
    alasan_reject = fields.Text(string='Alasan Reject Awal')
    versi_resep = fields.Integer(string='Versi Resep Saat Pembukuan', readonly=True, copy=False)
    resep_snapshot = fields.Json(string='Snapshot Resep', readonly=True, copy=False)
    identitas_snapshot = fields.Json(string='Identitas Saat Pembukuan', readonly=True, copy=False)
    kebutuhan_bahan = fields.Text(string='Kebutuhan Resep (Pembanding)', compute='_compute_kebutuhan')
    reject_rate = fields.Float(string='Tingkat Reject (%)', compute='_compute_rate', store=True, group_operator=None)
    reject_dapat_dihitung = fields.Boolean(string='Dapat Dihitung', compute='_compute_rate', store=True)
    reject_label = fields.Char(string='Tingkat Reject Produksi', compute='_compute_rate', store=True)
    data_lengkap = fields.Boolean(string='Valid untuk Perencanaan', compute='_compute_rate', store=True)

    def _protected_fields(self):
        return ('versi_resep', 'resep_snapshot', 'identitas_snapshot', 'pengguna_id', 'posting_ids', 'reject_ids',
                'reject_rate', 'reject_dapat_dihitung', 'reject_label', 'data_lengkap', 'kebutuhan_bahan')

    @api.depends('total_hasil', 'gagal_awal', 'status', 'resep_snapshot')
    def _compute_rate(self):
        for r in self:
            r.reject_dapat_dihitung = r.total_hasil > 0
            r.reject_rate = r.gagal_awal / r.total_hasil * 100 if r.total_hasil > 0 else 0
            r.reject_label = f'{r.reject_rate:.1f}%' if r.reject_dapat_dihitung else 'Tidak dapat dihitung'
            r.data_lengkap = r.status == 'posted' and r.reject_dapat_dihitung and bool(r.resep_snapshot)

    @api.depends('resep_id', 'resep_id.komponen_ids.jumlah', 'resep_id.hasil_acuan', 'total_hasil', 'resep_snapshot')
    def _compute_kebutuhan(self):
        for r in self:
            if r.resep_snapshot:
                r.kebutuhan_bahan = '\n'.join(f"{x['bahan']}: {x['kebutuhan']:g} {x['satuan']}" for x in r.resep_snapshot['komponen'])
            elif r.resep_id and r.resep_id.hasil_acuan > 0:
                r.kebutuhan_bahan = '\n'.join(f'{c.item_id.nama}: {c.jumlah * r.total_hasil / r.resep_id.hasil_acuan:g} {c.satuan_id.nama}' for c in r.resep_id.komponen_ids)
            else:
                r.kebutuhan_bahan = 'Pilih resep valid dan isi total hasil.'

    @api.constrains('total_hasil', 'lolos_awal', 'gagal_awal', 'waktu_mulai', 'waktu_selesai')
    def _check_values(self):
        for r in self:
            if any(not math.isfinite(q) or q < 0 for q in (r.total_hasil, r.lolos_awal, r.gagal_awal)):
                raise ValidationError('Jumlah hasil produksi tidak boleh negatif atau tidak terhingga.')
            if r.waktu_selesai and r.waktu_selesai < r.waktu_mulai:
                raise ValidationError('Waktu selesai tidak boleh sebelum waktu mulai.')

    def validasi_hasil_qc(self):
        self.ensure_one()
        self._check_values()
        if abs(self.total_hasil - self.lolos_awal - self.gagal_awal) > 1e-8:
            raise ValidationError('Total hasil harus sama dengan jumlah lolos awal ditambah gagal awal.')
        if self.gagal_awal and (not (self.kategori_reject or '').strip() or not (self.alasan_reject or '').strip()):
            raise ValidationError('Kategori dan alasan reject awal wajib diisi.')
        return True

    def _validate_recipe(self):
        self.ensure_one()
        recipe = self.resep_id
        date = self._production_date()
        if (not self.item_id.aktif or self.item_id.jenis != 'produk_jadi' or recipe.item_id != self.item_id
                or recipe.status != 'aktif' or recipe.hasil_acuan <= 0 or not math.isfinite(recipe.hasil_acuan)
                or recipe.satuan_id != self.item_id.satuan_id or not recipe.komponen_ids
                or recipe.berlaku_mulai > date or recipe.berlaku_sampai and recipe.berlaku_sampai < date):
            raise ValidationError('Resep tidak valid, tidak aktif, atau tidak sesuai dengan produk dan tanggal produksi.')
        if self.detail_rencana_id:
            plan = self.detail_rencana_id
            if not math.isfinite(plan.jumlah_final) or plan.jumlah_final <= 0:
                raise ValidationError('Jumlah akhir rencana produksi harus lebih besar dari nol.')
            if (plan.item_id != self.item_id or plan.resep_id != recipe
                    or plan.rencana_id.status != 'disetujui' or plan.rencana_id.tanggal_target != date):
                raise ValidationError('Rencana harus disetujui untuk produk, resep, dan tanggal produksi yang sama.')
        stock = self.env['bakeslane.production.stock']
        components = []
        for c in recipe.komponen_ids:
            if c.item_id.jenis != 'bahan_baku' or not math.isfinite(c.jumlah) or c.jumlah <= 0:
                raise ValidationError('Komponen resep harus berupa bahan baku dengan jumlah positif.')
            factor = stock._factor(c.item_id, c.satuan_id, date)
            components.append({'item_id': c.item_id.id, 'bahan': c.item_id.nama, 'kode': c.item_id.kode,
                'jumlah_acuan': c.jumlah, 'satuan': c.satuan_id.nama, 'satuan_id': c.satuan_id.id,
                'faktor_dasar': factor, 'kebutuhan': c.jumlah * self.total_hasil / recipe.hasil_acuan})
        return {'versi': recipe.nomor_versi, 'hasil_acuan': recipe.hasil_acuan, 'komponen': components}

    def _production_date(self):
        """Recipe and daily-plan validity use Bakeslane's local business day."""
        self.ensure_one()
        return fields.Datetime.context_timestamp(self.with_context(tz='Asia/Jakarta'), self.waktu_mulai).date()

    def action_bukukan(self):
        self.ensure_one()
        authorize(self.env)
        self._lock()
        if self.status == 'posted':
            return True
        self._check_draft()
        # Savepoint also protects a caller that catches the exception in Python.
        with self.env.cr.savepoint():
            self.validasi_hasil_qc()
            snapshot = self._validate_recipe()
            if not self.waktu_selesai:
                raise ValidationError('Waktu selesai produksi wajib diisi sebelum pembukuan.')
            expected = {c['item_id'] for c in snapshot['komponen']}
            if set(self.pemakaian_ids.mapped('item_id').ids) != expected:
                raise ValidationError('Catat pemakaian aktual seluruh bahan resep; bahan di luar resep tidak diperbolehkan.')
            stock = self.env['bakeslane.production.stock']
            lines = []
            for row in self.pemakaian_ids:
                factor = stock._factor(row.item_id, row.satuan_id, self._production_date())
                row.with_context(_production_capability=INTERNAL).write({
                    'faktor_dasar_snapshot': factor, 'pengguna_id': self.env.uid, 'waktu': fields.Datetime.now(),
                    'identitas_snapshot': {'bahan': row.item_id.nama, 'satuan': row.satuan_id.nama,
                                          'satuan_dasar': row.item_id.satuan_id.nama, 'lokasi': row.lokasi_id.nama}})
                lines.append((row.item_id, row.lokasi_id, None, -row.jumlah * factor))
            # Acquire item locks before creating lot foreign keys, avoiding
            # concurrent KEY SHARE -> FOR UPDATE lock upgrades on product rows.
            stock._lock_items(self.pemakaian_ids.mapped('item_id').ids + [self.item_id.id])
            lot = self.env['bakeslane.lot.produk'].with_context(_production_capability=INTERNAL).sudo().create({
                'kode': self.kode + '/LOT', 'item_id': self.item_id.id, 'batch_id': self.id,
                'asal': 'produksi', 'asal_terverifikasi': True, 'waktu_masuk': fields.Datetime.now()})
            if self.lolos_awal:
                lines.append((self.item_id, self.lokasi_id, lot, self.lolos_awal))
            stock._post(self, lines)
            if self.gagal_awal:
                self.env['bakeslane.catatan.reject'].with_context(_production_capability=INTERNAL).create({
                    'item_id': self.item_id.id, 'lokasi_id': self.lokasi_id.id, 'batch_id': self.id,
                    'tahap': 'awal', 'jumlah_dasar': self.gagal_awal, 'jumlah_terlapor': self.gagal_awal,
                    'jumlah_dikonfirmasi': self.gagal_awal, 'kategori': self.kategori_reject,
                    'alasan': self.alasan_reject, 'status': 'confirmed', 'waktu': fields.Datetime.now(),
                    'petugas_id': self.env.uid})
            self.with_context(_production_capability=INTERNAL).write({
                'status': 'posted', 'versi_resep': self.resep_id.nomor_versi, 'resep_snapshot': snapshot,
                'pengguna_id': self.env.uid, 'identitas_snapshot': {'produk': self.item_id.nama,
                    'kode_produk': self.item_id.kode, 'lokasi': self.lokasi_id.nama,
                    'satuan_produk': self.item_id.satuan_id.nama}})
            self.env['bakeslane.audit.service'].sudo().log_event('PRODUCTION_POSTED', 'post', self._name,
                self.id, 'success', after={'total': self.total_hasil, 'lolos': self.lolos_awal, 'gagal': self.gagal_awal})
        return True

    def action_isi_bahan(self):
        self.ensure_one()
        self._lock()
        self._check_draft()
        self._validate_recipe()
        if self.pemakaian_ids:
            raise ValidationError('Daftar pemakaian sudah terisi. Sesuaikan jumlah aktual pada baris yang tersedia.')
        self.write({'pemakaian_ids': [(0, 0, {'item_id': c.item_id.id, 'satuan_id': c.satuan_id.id,
            'lokasi_id': self.lokasi_id.id, 'jumlah': c.jumlah * self.total_hasil / self.resep_id.hasil_acuan})
            for c in self.resep_id.komponen_ids]})
        return True

    @api.model
    def hitung_reject_rate(self, domain=None):
        """Weighted rate for F-12/F-13/F-14; None is distinct from 0%."""
        rows = self.search(list(domain or []) + [('data_lengkap', '=', True)])
        total = sum(rows.mapped('total_hasil'))
        return sum(rows.mapped('gagal_awal')) / total * 100 if total else None
