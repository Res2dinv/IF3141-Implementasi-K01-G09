import math

from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError
from .guards import INTERNAL, authorize, internal


class Reject(models.Model):
    _name = 'bakeslane.catatan.reject'
    _inherit = ['bakeslane.catatan.reject', 'bakeslane.production.draft.guard']
    _rec_name = 'kode'
    _order = 'waktu desc, id desc'
    kode = fields.Char(string='Kode Reject', required=True, copy=False,
                       default=lambda s: s.env['ir.sequence'].next_by_code('bakeslane.reject'))
    item_id = fields.Many2one(string='Produk')
    lokasi_id = fields.Many2one(string='Lokasi')
    batch_id = fields.Many2one(string='Batch Asal', required=True)
    tahap = fields.Selection([('awal', 'Pemeriksaan Awal'), ('persediaan', 'Setelah Masuk Persediaan')], string='Tahap Reject', default='persediaan', readonly=True)
    jumlah_dasar = fields.Float(string='Jumlah Reject')
    kategori = fields.Char(string='Kategori')
    alasan = fields.Text(string='Alasan')
    waktu = fields.Datetime(string='Waktu Pencatatan', default=fields.Datetime.now)
    petugas_id = fields.Many2one(string='Petugas', default=lambda s: s.env.user, readonly=True)
    status = fields.Selection([('draft', 'Draft'), ('confirmed', 'Terkonfirmasi'), ('cancelled', 'Dibatalkan')], string='Status', default='draft', copy=False)
    jumlah_terlapor = fields.Float(string='Jumlah Terlapor', compute='_compute_reported', store=True, precompute=True, readonly=True)
    jumlah_dikonfirmasi = fields.Float(string='Jumlah Terkonfirmasi', readonly=True, copy=False)
    detail_ids = fields.One2many('bakeslane.detail.reject', 'catatan_id', string='Alokasi Lot')
    posting_ids = fields.One2many('bakeslane.posting.stok', 'catatan_reject_id', string='Pembukuan Stok')
    awal_batch_id = fields.Many2one('bakeslane.batch.produksi', compute='_compute_initial', store=True)
    identitas_snapshot = fields.Json(readonly=True, copy=False)
    saldo_tersedia = fields.Float(string='Saldo Produk di Lokasi', compute='_compute_saldo')
    _sql_constraints = [
        ('kode_unique', 'unique(kode)', 'Kode reject harus unik.'),
        ('awal_unique', 'unique(awal_batch_id)', 'Reject awal batch tidak boleh terduplikasi.'),
    ]

    def _protected_fields(self):
        return ('tahap', 'jumlah_dikonfirmasi', 'petugas_id', 'awal_batch_id', 'identitas_snapshot',
                'jumlah_terlapor', 'posting_ids', 'penahanan_status', 'penahanan_dibuat_pada',
                'penahanan_diselesaikan_pada', 'penahanan_petugas_id', 'alasan_penyelesaian')

    @api.depends('jumlah_dasar')
    def _compute_reported(self):
        for r in self:
            r.jumlah_terlapor = r.jumlah_dasar

    @api.depends('tahap', 'batch_id')
    def _compute_initial(self):
        for r in self:
            r.awal_batch_id = r.batch_id if r.tahap == 'awal' else False

    @api.depends('item_id', 'lokasi_id')
    def _compute_saldo(self):
        for r in self:
            r.saldo_tersedia = self.env['bakeslane.production.stock']._balance(r.item_id, r.lokasi_id) if r.item_id and r.lokasi_id else 0

    @api.constrains('jumlah_dasar', 'kategori', 'alasan', 'item_id', 'batch_id')
    def _check_values(self):
        for r in self:
            if not math.isfinite(r.jumlah_dasar) or r.jumlah_dasar <= 0:
                raise ValidationError('Jumlah reject harus positif dan tidak boleh tidak terhingga.')
            if not (r.kategori or '').strip() or not (r.alasan or '').strip():
                raise ValidationError('Kategori dan alasan reject wajib diisi.')
            if r.item_id != r.batch_id.item_id:
                raise ValidationError('Produk reject harus sesuai dengan batch asal.')

    def identifikasi_lot(self, lot):
        self.ensure_one()
        self._check_draft()
        lot = self.env['bakeslane.lot.produk'].browse(lot).exists() if isinstance(lot, int) else lot
        if not lot or lot.batch_id != self.batch_id or lot.item_id != self.item_id:
            raise ValidationError('Batch, produk, dan lot tidak sesuai.')
        return self.write({'detail_ids': [(0, 0, {'lot_id': lot.id, 'jumlah_dasar': self.jumlah_dasar})]})

    def action_konfirmasi(self):
        self.ensure_one()
        authorize(self.env)
        self._lock()
        if self.status == 'confirmed':
            return True
        self._check_draft()
        with self.env.cr.savepoint():
            self._check_values()
            if self.tahap != 'persediaan' or self.batch_id.status != 'posted':
                raise ValidationError('Konfirmasi hanya untuk reject persediaan dari batch yang sudah dibukukan.')
            if not self.detail_ids or abs(sum(self.detail_ids.mapped('jumlah_dasar')) - self.jumlah_dasar) > 1e-8:
                raise ValidationError('Total alokasi lot harus sama dengan jumlah reject.')
            lines = []
            for row in self.detail_ids:
                if row.lot_id.batch_id != self.batch_id or row.lot_id.item_id != self.item_id or not row.lot_id.asal_terverifikasi:
                    raise ValidationError('Batch, produk, dan lot tidak sesuai atau asal lot belum terverifikasi.')
                lines.append((self.item_id, self.lokasi_id, row.lot_id, -row.jumlah_dasar))
            self.env['bakeslane.production.stock']._post(self, lines)
            self.detail_ids.with_context(_production_capability=INTERNAL).write({'jumlah_ditahan': 0})
            for row in self.detail_ids:
                row.with_context(_production_capability=INTERNAL).write({'jumlah_dikonfirmasi': row.jumlah_dasar})
            self.with_context(_production_capability=INTERNAL).write({
                'status': 'confirmed', 'jumlah_dikonfirmasi': self.jumlah_dasar, 'petugas_id': self.env.uid,
                'penahanan_status': 'tidak_diperlukan', 'identitas_snapshot': {
                    'produk': self.item_id.nama, 'batch': self.batch_id.kode, 'lokasi': self.lokasi_id.nama,
                    'lot': self.detail_ids.mapped('lot_id.kode'), 'kategori': self.kategori, 'alasan': self.alasan}})
            self.env['bakeslane.audit.service'].sudo().log_event('REJECT_CONFIRMED', 'confirm', self._name,
                self.id, 'success', after={'jumlah': self.jumlah_dasar, 'tahap': self.tahap})
        return True

    def action_batalkan(self):
        self.ensure_one()
        self._lock()
        self._check_draft()
        self.with_context(_production_capability=INTERNAL).write({'status': 'cancelled'})
        return True


class RejectDetail(models.Model):
    _name = 'bakeslane.detail.reject'
    _inherit = ['bakeslane.detail.reject', 'bakeslane.production.child.guard']
    _parent_field = 'catatan_id'
    lot_id = fields.Many2one(string='Lot Produk')
    jumlah_dasar = fields.Float(string='Jumlah dari Lot')
    jumlah_ditahan = fields.Float(default=0, readonly=True)
    jumlah_dikonfirmasi = fields.Float(string='Terkonfirmasi', readonly=True)
    saldo_lot = fields.Float(string='Saldo Lot', compute='_compute_saldo')

    @api.depends('lot_id', 'catatan_id.lokasi_id')
    def _compute_saldo(self):
        for r in self:
            r.saldo_lot = self.env['bakeslane.production.stock']._balance(r.lot_id.item_id, r.catatan_id.lokasi_id, r.lot_id) if r.lot_id and r.catatan_id.lokasi_id else 0

    @api.constrains('jumlah_dasar')
    def _check_amount(self):
        for r in self:
            if not math.isfinite(r.jumlah_dasar) or r.jumlah_dasar <= 0:
                raise ValidationError('Jumlah alokasi lot harus positif dan terbatas.')

    @api.model_create_multi
    def create(self, vals_list):
        if not internal(self.env) and any(set(v) & {'jumlah_ditahan', 'jumlah_dikonfirmasi'} for v in vals_list):
            raise AccessError('Konfirmasi alokasi diisi oleh sistem.')
        return super().create(vals_list)

    def write(self, vals):
        if not internal(self.env) and set(vals) & {'jumlah_ditahan', 'jumlah_dikonfirmasi'}:
            raise AccessError('Konfirmasi alokasi diisi oleh sistem.')
        return super().write(vals)
