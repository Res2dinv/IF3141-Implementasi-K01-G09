from datetime import timedelta

from odoo import fields, models
from odoo.exceptions import UserError

from ..services import common as c


def _besok():
    return c.hari_ini_lokal() + timedelta(days=1)


class RamalanWizard(models.TransientModel):
    _name = 'bakeslane.planning.ramalan.wizard'
    _description = 'Parameter Ramalan'

    def _default_kelompok(self):
        produk = self.env['bakeslane.item.persediaan'].sudo().search([
            ('jenis', '=', 'produk_jadi'), ('layak_ramalan', '=', True), ('aktif', '=', True),
            ('kelompok_id', '!=', False)])
        return produk.kelompok_id.filtered('aktif').sorted('kode').ids

    def _compute_display_name(self):
        for r in self:
            r.display_name = 'Hitung Ramalan'

    tanggal_target = fields.Date(string='Tanggal Target', required=True, default=lambda s: _besok())
    kelompok_ids = fields.Many2many(
        'bakeslane.kelompok.produk', 'bakeslane_planning_ramalan_wizard_kelompok_rel', 'wizard_id', 'kelompok_id',
        string='Kelompok Produk', default=_default_kelompok, domain=[('aktif', '=', True)])
    n = fields.Integer(string='n (jumlah observasi)', required=True, default=7,
                       help='Jumlah hari observasi lengkap terbaru (bilangan bulat minimal 1) dalam 60 hari '
                            'sebelum tanggal target.')

    def action_hitung(self):
        self.ensure_one()
        c.wajib_manajemen(self.env)
        if not self.kelompok_ids:
            raise UserError('Pilih minimal satu kelompok produk.')
        if self.n < 1:
            raise UserError('Parameter n harus bilangan bulat minimal 1.')
        planning = self.env['bakeslane.service.planning']
        hasil = self.env['bakeslane.ramalan']
        for kelompok in self.kelompok_ids:
            hasil |= planning.hitung_ramalan(
                {'kelompok_id': kelompok.id, 'tanggal_target': self.tanggal_target, 'n': self.n})
        aksi = {
            'type': 'ir.actions.act_window', 'name': 'Hasil Ramalan', 'res_model': 'bakeslane.ramalan',
            'target': 'current',
        }
        if len(hasil) == 1:
            return dict(aksi, view_mode='form', views=[(False, 'form')], res_id=hasil.id)
        return dict(aksi, view_mode='tree,form', views=[(False, 'tree'), (False, 'form')],
                    domain=[('id', 'in', hasil.ids)])
