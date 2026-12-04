import math

from odoo import api, fields, models
from odoo.exceptions import ValidationError

from ..services.calc import bersihkan_pii
from ..services.common import ADMIN, IMPOR_INTERNAL, wajib_peran


def _impor_internal(env):
    return env.context.get('_bakeslane_impor_ulasan') is IMPOR_INTERNAL


class Ulasan(models.Model):
    _inherit = 'bakeslane.ulasan'
    _rec_name = 'referensi_sumber'
    _order = 'tanggal desc, id desc'

    sumber = fields.Char(string='Sumber/Kanal')
    referensi_sumber = fields.Char(string='Referensi Sumber')
    tanggal = fields.Date(string='Tanggal Ulasan', default=fields.Date.context_today)
    kategori = fields.Char(string='Kategori')
    ringkasan = fields.Text(string='Ringkasan Ulasan')
    rating = fields.Float(string='Rating', group_operator='avg')
    skala_min = fields.Float(string='Skala Minimum', default=1, group_operator=None)
    skala_max = fields.Float(string='Skala Maksimum', default=5, group_operator=None)
    catatan_sistem_id = fields.Many2one(string='Catatan Impor', readonly=True)
    pengguna_id = fields.Many2one(string='Dicatat Oleh', default=lambda s: s.env.user, readonly=True)
    status = fields.Selection([('valid', 'Valid'), ('perlu_diperiksa', 'Perlu Diperiksa')], string='Status',
                              compute='_compute_status', store=True, readonly=True)
    skala_label = fields.Char(string='Skala Rating', compute='_compute_status', store=True)
    kaitan_ids = fields.One2many('bakeslane.kaitan.ulasan.produk', 'ulasan_id', string='Produk Terkait')
    produk_terkait = fields.Char(string='Produk', compute='_compute_produk_terkait')

    _sql_constraints = [
        ('unik_sumber_referensi', 'unique(sumber, referensi_sumber)', 'Ulasan dengan sumber dan referensi yang sama sudah tercatat.'),
    ]

    @api.depends('rating', 'skala_min', 'skala_max')
    def _compute_status(self):
        for r in self:
            r.skala_label = f'{r.skala_min:g}–{r.skala_max:g}'
            dalam_skala = r.skala_min < r.skala_max and r.skala_min <= r.rating <= r.skala_max
            r.status = 'valid' if dalam_skala else 'perlu_diperiksa'

    @api.depends('kaitan_ids.item_id')
    def _compute_produk_terkait(self):
        for r in self:
            r.produk_terkait = ', '.join(r.kaitan_ids.item_id.mapped('nama'))

    @api.constrains('rating', 'skala_min', 'skala_max', 'sumber', 'referensi_sumber', 'kategori', 'ringkasan')
    def _check_ulasan(self):
        for r in self:
            if any(not math.isfinite(v) for v in (r.rating, r.skala_min, r.skala_max)):
                raise ValidationError('Rating dan skala harus berupa angka.')
            if r.skala_min >= r.skala_max:
                raise ValidationError('Skala minimum harus lebih kecil dari skala maksimum.')
            if not all((v or '').strip() for v in (r.sumber, r.referensi_sumber, r.kategori, r.ringkasan)):
                raise ValidationError('Sumber, referensi, kategori, dan ringkasan ulasan wajib diisi.')

    @staticmethod
    def _bersihkan(vals):
        vals = dict(vals)
        for key in ('sumber', 'referensi_sumber', 'kategori'):
            if isinstance(vals.get(key), str):
                vals[key] = vals[key].strip()
        if isinstance(vals.get('ringkasan'), str):
            vals['ringkasan'] = bersihkan_pii(vals['ringkasan'].strip())
        vals.pop('pengguna_id', None)
        return vals

    def _snapshot(self):
        return {'sumber': self.sumber, 'referensi_sumber': self.referensi_sumber, 'kategori': self.kategori,
                'rating': self.rating, 'skala': self.skala_label, 'status': self.status}

    def _log(self, kode, aksi, before=None, after=None):
        self.env['bakeslane.audit.service'].sudo().log_event(
            kode, aksi, self._name, self.id, 'success', before=before, after=after)

    @api.model_create_multi
    def create(self, vals_list):
        wajib_peran(self.env, (ADMIN,))
        vals_list = [dict(self._bersihkan(v), pengguna_id=self.env.uid) for v in vals_list]
        records = super().create(vals_list)
        if not _impor_internal(self.env):
            for r in records:
                r._log('REVIEW_CREATED', 'catat_ulasan', after=r._snapshot())
        return records

    def write(self, vals):
        wajib_peran(self.env, (ADMIN,))
        before = {r.id: r._snapshot() for r in self}
        result = super().write(self._bersihkan(vals))
        for r in self:
            r._log('REVIEW_UPDATED', 'ubah_ulasan', before=before[r.id], after=r._snapshot())
        return result

    def unlink(self):
        wajib_peran(self.env, (ADMIN,))
        for r in self:
            r._log('REVIEW_DELETED', 'hapus_ulasan', before=r._snapshot())
        self.kaitan_ids.unlink()
        return super().unlink()


class KaitanUlasanProduk(models.Model):
    _inherit = 'bakeslane.kaitan.ulasan.produk'

    ulasan_id = fields.Many2one(string='Ulasan')
    item_id = fields.Many2one(string='Produk', domain="[('jenis', '=', 'produk_jadi')]")

    @api.constrains('item_id')
    def _check_produk(self):
        if any(r.item_id.jenis != 'produk_jadi' for r in self):
            raise ValidationError('Ulasan hanya dapat dikaitkan dengan produk jadi.')

    @api.model_create_multi
    def create(self, vals_list):
        wajib_peran(self.env, (ADMIN,))
        return super().create(vals_list)

    def write(self, vals):
        wajib_peran(self.env, (ADMIN,))
        return super().write(vals)

    def unlink(self):
        wajib_peran(self.env, (ADMIN,))
        return super().unlink()
