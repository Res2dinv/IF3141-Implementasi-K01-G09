from odoo import fields, models

from ..services.common import ADMIN, wajib_peran
from ..services.feedback import berkas_ke_bytes

STATUS_BARIS = [('valid', 'Valid'), ('duplikat', 'Duplikat (dilewati)'), ('ditolak', 'Ditolak'),
                ('ditandai', 'Ditandai Perlu Diperiksa')]


class ImporUlasanWizard(models.TransientModel):
    _name = 'bakeslane.ulasan.impor.wizard'
    _description = 'Impor Ulasan Pelanggan (CSV)'

    def _compute_display_name(self):
        for r in self:
            r.display_name = 'Impor Ulasan'

    berkas = fields.Binary(string='Berkas CSV', required=True)
    nama_berkas = fields.Char(string='Nama Berkas')
    tahap = fields.Selection([('unggah', 'Unggah'), ('hasil', 'Hasil')], default='unggah')
    status_impor = fields.Selection([('success', 'Berhasil'), ('partial', 'Sebagian'), ('failed', 'Gagal')],
                                    string='Status Impor', readonly=True)
    jumlah_valid = fields.Integer(string='Valid', readonly=True)
    jumlah_duplikat = fields.Integer(string='Duplikat Dilewati', readonly=True)
    jumlah_ditolak = fields.Integer(string='Ditolak', readonly=True)
    jumlah_ditandai = fields.Integer(string='Ditandai Perlu Diperiksa', readonly=True)
    baris_ids = fields.One2many('bakeslane.ulasan.impor.baris', 'wizard_id', string='Rincian Baris', readonly=True)

    def action_impor(self):
        self.ensure_one()
        wajib_peran(self.env, (ADMIN,))
        hasil = self.env['bakeslane.service.feedback'].impor_ulasan(
            {'konten': berkas_ke_bytes(self.berkas), 'nama_berkas': self.nama_berkas})
        self.write({
            'tahap': 'hasil', 'status_impor': hasil['status'], 'jumlah_valid': hasil['valid'],
            'jumlah_duplikat': hasil['duplikat'], 'jumlah_ditolak': hasil['ditolak'],
            'jumlah_ditandai': hasil['ditandai'],
            'baris_ids': [(5, 0, 0)] + [(0, 0, {'nomor': b['nomor'], 'referensi': b['referensi'],
                                                'status': b['status'], 'alasan': b['alasan']})
                                        for b in hasil['baris']],
        })
        return {'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': self.id,
                'view_mode': 'form', 'target': 'new', 'name': 'Hasil Impor Ulasan'}

    def action_lihat_ulasan(self):
        return self.env.ref('bakeslane_analytics.action_ulasan').sudo().read()[0]


class ImporUlasanBaris(models.TransientModel):
    _name = 'bakeslane.ulasan.impor.baris'
    _description = 'Rincian Baris Impor Ulasan'
    _order = 'nomor'

    wizard_id = fields.Many2one('bakeslane.ulasan.impor.wizard', required=True, ondelete='cascade')
    nomor = fields.Integer(string='Baris')
    referensi = fields.Char(string='Referensi')
    status = fields.Selection(STATUS_BARIS, string='Hasil')
    alasan = fields.Text(string='Keterangan')
