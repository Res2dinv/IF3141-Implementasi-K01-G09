from markupsafe import Markup, escape

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

from ..services import common as c

STATUS = [('valid', 'Valid'), ('data_tidak_cukup', 'Data Tidak Mencukupi')]
STATUS_PROSES = [('draft', 'Draf'), ('diterbitkan', 'Diterbitkan')]
KATEGORI_LABEL = {'hari_besar': 'Hari Besar', 'hari_libur': 'Hari Libur', 'event': 'Event', 'lainnya': 'Lainnya'}


def _tgl(iso):
    return '-'.join(reversed(str(iso).split('-'))) if iso else '-'


def _daftar(nilai, kunci):
    if isinstance(nilai, dict):
        nilai = nilai.get(kunci)
    return [x for x in nilai if isinstance(x, dict)] if isinstance(nilai, list) else []


class Ramalan(models.Model):
    _inherit = 'bakeslane.ramalan'
    _order = 'tanggal_target desc, dibuat_pada desc, id desc'

    kelompok_id = fields.Many2one(string='Kelompok Produk', readonly=True)
    nilai_ramalan = fields.Float(string='Nilai Ramalan', readonly=True)
    jumlah_observasi = fields.Integer(string='Jumlah Observasi', readonly=True)
    status = fields.Selection(STATUS, string='Status Kecukupan', required=True, readonly=True)
    keterbatasan = fields.Text(string='Keterbatasan', readonly=True)
    jenis = fields.Selection([('dasar', 'Dasar')], string='Jenis', required=True, default='dasar', readonly=True)
    tanggal_target = fields.Date(string='Tanggal Target', readonly=True)
    n = fields.Integer(string='n (observasi)', readonly=True)
    cutoff_data = fields.Datetime(string='Batas Data', readonly=True,
                                  help='Hanya data sebelum awal tanggal target (WIB) yang dipakai.')
    dibuat_pada = fields.Datetime(string='Disusun Pada', readonly=True)
    pembuat_id = fields.Many2one(string='Disusun Oleh', readonly=True)
    hash_dataset = fields.Char(string='Sidik Dataset (SHA-256)', readonly=True)
    diterbitkan_pada = fields.Datetime(string='Diterbitkan Pada', readonly=True)
    penerbit_id = fields.Many2one(string='Diterbitkan Oleh', readonly=True)
    basis_observasi = fields.Json(string='Data Basis Observasi', readonly=True)
    anggota_kelompok = fields.Json(string='Data Anggota Kelompok', readonly=True)
    konteks_event = fields.Json(string='Data Konteks Event', readonly=True)
    status_proses = fields.Selection(STATUS_PROSES, string='Status', required=True, default='draft',
                                     readonly=True)

    periode_observasi = fields.Char(string='Periode Observasi', compute='_compute_tampilan')
    basis_html = fields.Html(string='Basis Observasi', compute='_compute_tampilan', sanitize=False)
    anggota_html = fields.Html(string='Anggota Kelompok', compute='_compute_tampilan', sanitize=False)
    konteks_event_html = fields.Html(string='Kalender Event', compute='_compute_tampilan', sanitize=False)
    nilai_label = fields.Char(string='Ramalan', compute='_compute_tampilan')
    bisa_diterbitkan = fields.Boolean(compute='_compute_tampilan')

    @api.depends('kelompok_id', 'tanggal_target')
    def _compute_display_name(self):
        for r in self:
            tanggal = r.tanggal_target.strftime('%d-%m-%Y') if r.tanggal_target else ''
            r.display_name = f'Ramalan {r.kelompok_id.nama or ""} {tanggal}'.strip()

    @api.depends('basis_observasi', 'anggota_kelompok', 'konteks_event', 'status', 'status_proses',
                 'nilai_ramalan')
    def _compute_tampilan(self):
        for r in self:
            basis = _daftar(r.basis_observasi, 'observasi')
            r.periode_observasi = (f"{_tgl(basis[0]['tanggal'])} s.d. {_tgl(basis[-1]['tanggal'])}"
                                   if basis else 'Tidak ada observasi')
            r.basis_html = self._tabel(['Tanggal', 'Jumlah Terjual'],
                                       [(_tgl(b.get('tanggal')), f"{float(b.get('qty') or 0):,.2f}")
                                        for b in basis], 'Belum ada observasi lengkap.')
            anggota = _daftar(r.anggota_kelompok, 'produk')
            r.anggota_html = self._tabel(['Kode', 'Produk', 'Layak Diramalkan'],
                                         [(a.get('kode'), a.get('nama'), 'Ya' if a.get('layak_ramalan') else 'Tidak')
                                          for a in anggota], 'Tidak ada produk jadi aktif.')
            event = _daftar(r.konteks_event, 'event')
            r.konteks_event_html = self._tabel(
                ['Kode', 'Event', 'Kategori', 'Periode', 'Hari Tutup', 'Pada Tanggal Target', 'Catatan'],
                [(e.get('kode'), e.get('nama'), KATEGORI_LABEL.get(e.get('kategori'), e.get('kategori')),
                  f"{_tgl(e.get('mulai'))} s.d. {_tgl(e.get('sampai'))}",
                  'Ya' if e.get('hari_tutup') else 'Tidak', 'Ya' if e.get('pada_target') else 'Tidak',
                  e.get('catatan') or '') for e in event],
                'Tidak ada event aktif pada periode observasi maupun tanggal target.')
            r.nilai_label = f'{r.nilai_ramalan:,.2f}' if r.status == 'valid' else 'Data tidak mencukupi'
            r.bisa_diterbitkan = bool(r.id) and r.dapat_diterbitkan()

    @staticmethod
    def _tabel(kepala, baris, kosong):
        if not baris:
            return Markup('<p class="text-muted">%s</p>') % kosong
        head = Markup('').join(Markup('<th>%s</th>') % h for h in kepala)
        body = Markup('').join(
            Markup('<tr>%s</tr>') % Markup('').join(Markup('<td>%s</td>') % escape(v if v is not None else '')
                                                    for v in row)
            for row in baris)
        return Markup('<table class="table table-sm table-striped o_bakeslane_tabel">'
                      '<thead><tr>%s</tr></thead><tbody>%s</tbody></table>') % (head, body)

    def dapat_diterbitkan(self):
        self.ensure_one()
        return self.status_proses == 'draft' and self.status == 'valid'

    @api.model_create_multi
    def create(self, vals_list):
        if not c.internal(self.env):
            raise AccessError('Ramalan hanya dapat disusun sistem melalui menu Hitung Ramalan.')
        return super().create(vals_list)

    def write(self, vals):
        if not c.internal(self.env):
            if any(r.status_proses == 'diterbitkan' for r in self):
                raise UserError('Ramalan yang sudah diterbitkan tidak dapat diubah.')
            raise AccessError('Nilai ramalan dihitung sistem dan tidak dapat diubah secara manual.')
        return super().write(vals)

    def unlink(self):
        if not c.internal(self.env):
            if any(r.status_proses == 'diterbitkan' for r in self):
                raise UserError('Ramalan yang sudah diterbitkan tidak dapat dihapus.')
            raise AccessError('Ramalan tidak dapat dihapus; hitung ulang bila perlu ramalan baru.')
        return super().unlink()

    def copy(self, default=None):
        raise UserError('Ramalan tidak dapat diduplikasi. Hitung ulang melalui menu Hitung Ramalan.')

    def action_terbitkan(self):
        planning = self.env['bakeslane.service.planning']
        for r in self:
            planning.terbitkan_ramalan(r)
        return True
