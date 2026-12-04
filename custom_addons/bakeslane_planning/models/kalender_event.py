from datetime import date

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from ..services import common as c

KATEGORI = [
    ('hari_besar', 'Hari Besar'),
    ('hari_libur', 'Hari Libur'),
    ('event', 'Event'),
    ('lainnya', 'Lainnya'),
]
KODE_SEMENTARA = '/'
FIELD_SISTEM = ('kode', 'versi', 'sumber', 'pengguna_id')
FIELD_SNAPSHOT = ('kode', 'nama', 'kategori', 'mulai', 'sampai', 'hari_tutup', 'aktif', 'catatan')


class KalenderEvent(models.Model):
    _inherit = 'bakeslane.kalender.event'
    _order = 'mulai desc, id desc'
    _rec_name = 'nama'

    kode = fields.Char(string='Kode', default=KODE_SEMENTARA, readonly=True, copy=False)
    versi = fields.Integer(string='Versi', default=1, readonly=True)
    nama = fields.Char(string='Nama Event')
    kategori = fields.Selection(KATEGORI, string='Kategori', required=True, default='event')
    mulai = fields.Date(string='Mulai')
    sampai = fields.Date(string='Sampai')
    sumber = fields.Char(string='Sumber', default='manual', readonly=True)
    catatan = fields.Text(string='Catatan Pengaruh')
    hari_tutup = fields.Boolean(string='Hari Tutup',
                                help='Toko tutup: hari ini dilewati saat menghitung ramalan.')
    aktif = fields.Boolean(string='Aktif')
    pengguna_id = fields.Many2one(string='Dicatat Oleh', default=lambda s: s.env.user, readonly=True)

    @staticmethod
    def _periksa_nilai(vals, rec=None):
        if 'kategori' in vals and vals['kategori'] not in dict(KATEGORI):
            raise ValidationError(
                'Kategori event tidak valid. Pilih: Hari Besar, Hari Libur, Event, atau Lainnya.')
        if 'nama' in vals and not (vals['nama'] or '').strip():
            raise ValidationError('Nama event wajib diisi.')
        mulai = fields.Date.to_date(vals['mulai']) if 'mulai' in vals else (rec.mulai if rec else None)
        sampai = fields.Date.to_date(vals['sampai']) if 'sampai' in vals else (rec.sampai if rec else None)
        if not mulai or not sampai:
            raise ValidationError('Tanggal mulai dan sampai event wajib diisi.')
        if mulai > sampai:
            raise ValidationError('Tanggal mulai event tidak boleh setelah tanggal sampai.')

    @api.constrains('kategori', 'mulai', 'sampai')
    def _check_event(self):
        for rec in self:
            rec._periksa_nilai({'kategori': rec.kategori}, rec)

    def _snapshot(self):
        self.ensure_one()
        return {nama: self[nama].isoformat() if isinstance(self[nama], date) else self[nama]
                for nama in FIELD_SNAPSHOT}

    @api.model_create_multi
    def create(self, vals_list):
        internal = c.internal(self.env)
        if not internal:
            c.wajib_manajemen(self.env)
        for vals in vals_list:
            if not internal and any(k in vals for k in ('versi', 'sumber', 'pengguna_id')):
                raise AccessError('Versi, sumber, dan pencatat event diisi oleh sistem.')
            vals.setdefault('kategori', 'event')
            self._periksa_nilai(vals)
        records = super().create(vals_list)
        for rec in records:
            if not rec.kode or rec.kode == KODE_SEMENTARA:
                super(KalenderEvent, rec).write({'kode': f'EV-{rec.id:05d}'})
            c.catat_audit(self.env, 'FORECAST_EVENT_CREATE', 'create', rec, after=rec._snapshot())
        return records

    def write(self, vals):
        if c.internal(self.env):
            return super().write(vals)
        c.wajib_manajemen(self.env)
        if any(k in vals for k in FIELD_SISTEM):
            raise AccessError('Kode, versi, sumber, dan pencatat event diisi oleh sistem.')
        for rec in self:
            rec._periksa_nilai(vals, rec)
        sebelum = {rec.id: rec._snapshot() for rec in self}
        res = super().write(vals)
        if set(vals) == {'aktif'}:
            kode, aksi = ('FORECAST_EVENT_ACTIVATE', 'activate') if vals['aktif'] else \
                ('FORECAST_EVENT_DEACTIVATE', 'deactivate')
        else:
            kode, aksi = 'FORECAST_EVENT_UPDATE', 'update'
        for rec in self:
            c.catat_audit(self.env, kode, aksi, rec, before=sebelum[rec.id], after=rec._snapshot())
        return res

    def unlink(self):
        if not c.internal(self.env):
            raise UserError('Event kalender tidak dapat dihapus. Gunakan tombol Nonaktifkan.')
        return super().unlink()

    def copy(self, default=None):
        raise UserError('Event kalender tidak dapat diduplikasi. Buat event baru.')

    def action_nonaktifkan(self):
        self.filtered('aktif').write({'aktif': False})
        return True

    def action_aktifkan(self):
        self.filtered(lambda r: not r.aktif).write({'aktif': True})
        return True
