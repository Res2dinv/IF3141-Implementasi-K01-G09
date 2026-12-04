import math

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from ..services import calc_plan as calc
from ..services.common import catat_audit, internal, wajib_manajemen

FIELD_SISTEM = ('status', 'nomor_versi', 'pengguna_id', 'waktu_persetujuan')
FIELD_AUDIT = ('item_id', 'kelompok_id', 'proporsi', 'berlaku_mulai', 'berlaku_sampai', 'status', 'nomor_versi')


def snapshot_proporsi(rec):
    return {
        'item_id': rec.item_id.id, 'produk': rec.item_id.nama, 'kelompok_id': rec.kelompok_id.id,
        'proporsi': rec.proporsi, 'nomor_versi': rec.nomor_versi, 'status': rec.status,
        'berlaku_mulai': rec.berlaku_mulai.isoformat() if rec.berlaku_mulai else None,
        'berlaku_sampai': rec.berlaku_sampai.isoformat() if rec.berlaku_sampai else None,
    }


class ProporsiProduk(models.Model):
    _inherit = 'bakeslane.proporsi.produk'
    _order = 'kelompok_id, status, berlaku_mulai desc, item_id, id'
    _rec_name = 'item_id'

    item_id = fields.Many2one(string='Produk', domain="[('jenis', '=', 'produk_jadi'), ('kelompok_id', '!=', False)]")
    proporsi = fields.Float(string='Proporsi (%)', digits=(16, 2), group_operator='sum')
    kelompok_id = fields.Many2one(string='Kelompok Produk')
    nomor_versi = fields.Integer(string='Versi', readonly=True, default=0, copy=False)
    berlaku_mulai = fields.Date(string='Berlaku Mulai', default=fields.Date.context_today)
    berlaku_sampai = fields.Date(string='Berlaku Sampai', readonly=True, copy=False)
    pengguna_id = fields.Many2one(string='Disetujui Oleh', readonly=True, copy=False)
    waktu_persetujuan = fields.Datetime(string='Waktu Persetujuan', readonly=True, copy=False)
    status = fields.Selection([('draft', 'Draft'), ('disetujui', 'Disetujui')], string='Status',
                              default='draft', readonly=True, copy=False)
    total_kelompok = fields.Float(string='Total Kelompok (%)', digits=(16, 2), compute='_compute_total_kelompok',
                                  group_operator=None)
    total_valid = fields.Boolean(string='Total 100%', compute='_compute_total_kelompok')
    peringatan_total = fields.Char(string='Pemeriksaan Total', compute='_compute_total_kelompok')

    @api.depends('proporsi', 'kelompok_id', 'status', 'berlaku_mulai')
    def _compute_total_kelompok(self):
        for r in self:
            if not r.kelompok_id:
                r.total_kelompok, r.total_valid, r.peringatan_total = r.proporsi, False, 'Kelompok belum diisi.'
                continue
            domain = [('kelompok_id', '=', r.kelompok_id.id), ('status', '=', r.status or 'draft')]
            if r.status == 'disetujui':
                domain.append(('berlaku_mulai', '=', r.berlaku_mulai))
            rows = self.sudo().search(domain)
            nilai = {row.id: row.proporsi for row in rows}
            nilai[r._origin.id or 'baru'] = r.proporsi
            total = calc.total_proporsi(nilai.values())
            r.total_kelompok = total
            r.total_valid = calc.proporsi_lengkap(nilai.values())
            r.peringatan_total = 'Total 100%' if r.total_valid else f'Galat: total {total:.2f}% (harus 100%)'

    @api.constrains('item_id', 'kelompok_id', 'proporsi')
    def _check_proporsi(self):
        for r in self:
            if r.item_id.jenis != 'produk_jadi':
                raise ValidationError('Proporsi hanya untuk produk jadi.')
            if r.item_id.kelompok_id != r.kelompok_id:
                raise ValidationError(f'Produk {r.item_id.nama} bukan anggota kelompok {r.kelompok_id.nama}.')
            if not math.isfinite(r.proporsi) or r.proporsi < 0 or r.proporsi > 100:
                raise ValidationError('Proporsi harus di antara 0% dan 100%.')
            if r.status == 'draft' and self.search_count([
                    ('id', '!=', r.id), ('item_id', '=', r.item_id.id), ('status', '=', 'draft')]):
                raise ValidationError(f'Produk {r.item_id.nama} sudah memiliki proporsi draft.')

    @api.onchange('item_id')
    def _onchange_item_id(self):
        if self.item_id:
            self.kelompok_id = self.item_id.kelompok_id

    def _next_versi(self, item_id):
        last = self.sudo().search([('item_id', '=', item_id)], order='nomor_versi desc', limit=1)
        return (last.nomor_versi or 0) + 1

    @api.model_create_multi
    def create(self, vals_list):
        if not internal(self.env):
            wajib_manajemen(self.env)
            for vals in vals_list:
                if vals.get('status', 'draft') != 'draft' or any(vals.get(k) for k in FIELD_SISTEM if k != 'status'):
                    raise AccessError('Status dan persetujuan proporsi diisi oleh sistem.')
        Item = self.env['bakeslane.item.persediaan']
        for vals in vals_list:
            item = Item.browse(vals.get('item_id')).exists()
            if item and not vals.get('kelompok_id'):
                vals['kelompok_id'] = item.kelompok_id.id
            if not vals.get('nomor_versi') and item:
                vals['nomor_versi'] = self._next_versi(item.id)
        records = super().create(vals_list)
        for r in records:
            catat_audit(self.env, 'PLAN_PROPORTION_CREATE', 'create', r, after=snapshot_proporsi(r))
        return records

    def write(self, vals):
        if not internal(self.env):
            wajib_manajemen(self.env)
            if any(r.status != 'draft' for r in self):
                raise UserError('Proporsi yang sudah disetujui terkunci. Buat proporsi draft baru untuk perubahan.')
            if any(k in vals for k in FIELD_SISTEM) or 'berlaku_sampai' in vals:
                raise AccessError('Status dan persetujuan proporsi diisi oleh sistem.')
            if 'item_id' in vals and 'kelompok_id' not in vals:
                item = self.env['bakeslane.item.persediaan'].browse(vals['item_id']).exists()
                vals = dict(vals, kelompok_id=item.kelompok_id.id)
        sebelum = {r.id: snapshot_proporsi(r) for r in self}
        res = super().write(vals)
        if not internal(self.env) and set(vals) & set(FIELD_AUDIT):
            for r in self:
                catat_audit(self.env, 'PLAN_PROPORTION_UPDATE', 'write', r, before=sebelum[r.id],
                            after=snapshot_proporsi(r))
        return res

    def unlink(self):
        if not internal(self.env):
            wajib_manajemen(self.env)
            if any(r.status != 'draft' for r in self):
                raise UserError('Proporsi yang sudah disetujui tidak dapat dihapus.')
        for r in self:
            catat_audit(self.env, 'PLAN_PROPORTION_DELETE', 'unlink', r, before=snapshot_proporsi(r))
        return super().unlink()

    def action_setujui(self):
        wajib_manajemen(self.env)
        kelompok = self.filtered(lambda r: r.status == 'draft').kelompok_id
        if not kelompok:
            raise UserError('Pilih minimal satu proporsi berstatus draft.')
        layanan = self.env['bakeslane.service.master']
        for grup in kelompok:
            layanan.tetapkan_proporsi({'kelompok_id': grup.id, 'setujui': True})
        return True
