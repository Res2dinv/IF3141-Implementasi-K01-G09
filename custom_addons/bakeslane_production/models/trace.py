from odoo import api, fields, models
from odoo.exceptions import AccessError
from .guards import internal


class Lot(models.Model):
    _inherit = 'bakeslane.lot.produk'
    _rec_name = 'kode'

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su and not internal(self.env):
            raise AccessError('Lot hanya dapat dibuat melalui layanan persediaan.')
        return super().create(vals_list)

    def write(self, vals):
        if any(r.batch_id and r.batch_id.status == 'posted' for r in self):
            raise AccessError('Identitas lot produksi yang telah dibukukan tidak dapat diubah.')
        return super().write(vals)

    def unlink(self):
        if any(r.batch_id and r.batch_id.status == 'posted' for r in self):
            raise AccessError('Lot produksi yang telah dibukukan tidak dapat dihapus.')
        return super().unlink()


class Posting(models.Model):
    _inherit = 'bakeslane.posting.stok'
    _sql_constraints = [
        ('batch_unique', 'unique(batch_id)', 'Batch sudah dibukukan.'),
        ('reject_unique', 'unique(catatan_reject_id)', 'Reject sudah dibukukan.'),
    ]

    @api.model_create_multi
    def create(self, vals_list):
        if not internal(self.env) and not self.env.su and any(v.get('batch_id') or v.get('catatan_reject_id') for v in vals_list):
            raise AccessError('Pembukuan produksi harus melalui layanan produksi.')
        return super().create(vals_list)

    def write(self, vals):
        if any(r.batch_id or r.catatan_reject_id for r in self) or vals.get('batch_id') or vals.get('catatan_reject_id'):
            raise AccessError('Jurnal produksi bersifat tetap. Koreksi dilakukan melalui dokumen PENYESUAIAN.')
        return super().write(vals)

    def unlink(self):
        if any(r.batch_id or r.catatan_reject_id for r in self):
            raise AccessError('Jurnal produksi tidak dapat dihapus.')
        return super().unlink()


class Movement(models.Model):
    _inherit = 'bakeslane.baris.mutasi'

    @api.model_create_multi
    def create(self, vals_list):
        if not internal(self.env):
            for v in vals_list:
                posting = self.env['bakeslane.posting.stok'].browse(v.get('posting_id'))
                if posting and (posting.batch_id or posting.catatan_reject_id):
                    raise AccessError('Baris jurnal produksi hanya dibuat saat pembukuan.')
        return super().create(vals_list)

    def write(self, vals):
        if any(r.posting_id.batch_id or r.posting_id.catatan_reject_id for r in self):
            raise AccessError('Baris jurnal produksi tidak dapat diubah.')
        if vals.get('posting_id'):
            target = self.env['bakeslane.posting.stok'].browse(vals['posting_id'])
            if target.batch_id or target.catatan_reject_id:
                raise AccessError('Baris tidak dapat dipindahkan ke jurnal produksi.')
        return super().write(vals)

    def unlink(self):
        if any(r.posting_id.batch_id or r.posting_id.catatan_reject_id for r in self):
            raise AccessError('Baris jurnal produksi tidak dapat dihapus.')
        return super().unlink()


class Item(models.Model):
    _inherit = 'bakeslane.item.persediaan'
    _rec_name = 'nama'


class Unit(models.Model):
    _inherit = 'bakeslane.satuan'
    _rec_name = 'nama'


class Location(models.Model):
    _inherit = 'bakeslane.lokasi'
    _rec_name = 'nama'


class Recipe(models.Model):
    _inherit = 'bakeslane.resep'

    def _compute_display_name(self):
        for r in self:
            r.display_name = f'{r.item_id.nama} — versi {r.nomor_versi}'


class PlanLine(models.Model):
    _inherit = 'bakeslane.detail.rencana'

    def _compute_display_name(self):
        for r in self:
            r.display_name = f'{r.rencana_id.kode}: {r.item_id.nama} ({r.jumlah_final:g})'
