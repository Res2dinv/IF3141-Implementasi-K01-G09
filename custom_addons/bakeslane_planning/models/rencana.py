import math

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from ..services import calc_plan as calc
from ..services.common import INTERNAL, catat_audit, internal, wajib_manajemen

STATUS_RENCANA = [('draft', 'Draft'), ('disetujui', 'Disetujui')]
FASE_RENCANA = [('usulan', 'Usulan'), ('final', 'Final')]
STATUS_USULAN = [(calc.DIHITUNG, 'Dihitung'), (calc.TIDAK_DAPAT, 'Tidak dapat dihitung'),
                 (calc.DISESUAIKAN, 'Disesuaikan')]
SUMBER = [('sistem', 'Sistem'), ('manual', 'Penyesuaian manual')]

RENCANA_DAPAT_DIUBAH = {'detail_ids', 'alasan'}
DETAIL_DAPAT_DIUBAH = {'jumlah_final', 'alasan'}


def _teks_tanggal(nilai):
    try:
        return fields.Date.to_date(nilai).strftime('%d-%m-%Y')
    except (TypeError, ValueError, AttributeError):
        return str(nilai)


def ringkas_periode(basis, jumlah_observasi):
    tanggal = []
    if isinstance(basis, dict):
        for a, b in (('periode_mulai', 'periode_sampai'), ('mulai', 'sampai'), ('dari', 'sampai'),
                     ('tanggal_mulai', 'tanggal_akhir')):
            if basis.get(a) and basis.get(b):
                return f'{_teks_tanggal(basis[a])} s.d. {_teks_tanggal(basis[b])}'
        basis = basis.get('observasi') or basis.get('tanggal') or basis.get('data') or []
    if isinstance(basis, list):
        for row in basis:
            nilai = row.get('tanggal') if isinstance(row, dict) else row
            try:
                tanggal.append(fields.Date.to_date(nilai))
            except (TypeError, ValueError):
                continue
    tanggal = [t for t in tanggal if t]
    if tanggal:
        return f'{min(tanggal):%d-%m-%Y} s.d. {max(tanggal):%d-%m-%Y}'
    return f'{jumlah_observasi or 0} observasi'


def ringkas_event(konteks):
    if isinstance(konteks, dict):
        konteks = konteks.get('event') or konteks.get('events') or konteks.get('daftar') or (
            [konteks] if konteks.get('nama') else [])
    if not isinstance(konteks, list):
        return ''
    nama = []
    for ev in konteks:
        if isinstance(ev, dict):
            teks = ev.get('nama') or ev.get('name') or ''
            if teks and ev.get('hari_tutup'):
                teks += ' (tutup)'
        else:
            teks = str(ev)
        if teks:
            nama.append(teks)
    return ', '.join(nama)


class RencanaProduksi(models.Model):
    _inherit = 'bakeslane.rencana.produksi'
    _rec_name = 'kode'
    _order = 'tanggal_target desc, versi desc, id desc'

    kode = fields.Char(string='Kode Rencana', readonly=True)
    versi = fields.Integer(string='Versi', default=1, readonly=True)
    tanggal_target = fields.Date(string='Tanggal Produksi', readonly=True)
    rencana_sebelumnya_id = fields.Many2one(string='Versi Sebelumnya', readonly=True)
    dibuat_pada = fields.Datetime(string='Disusun Pada', default=fields.Datetime.now, readonly=True)
    penyetuju_id = fields.Many2one(string='Disetujui Oleh', readonly=True)
    waktu_persetujuan = fields.Datetime(string='Waktu Persetujuan', readonly=True)
    status = fields.Selection(STATUS_RENCANA, string='Status', default='draft', readonly=True, copy=False)
    alasan = fields.Text(string='Catatan Persetujuan')
    fase = fields.Selection(FASE_RENCANA, string='Fase', default='usulan', readonly=True, copy=False)
    pembuat_id = fields.Many2one(string='Disusun Oleh', default=lambda s: s.env.user, readonly=True)
    detail_ids = fields.One2many(string='Usulan Produk')
    catatan_penyusunan = fields.Text(string='Peringatan Penyusunan', readonly=True)
    kebutuhan_ids = fields.One2many('bakeslane.kebutuhan.bahan', 'rencana_id', string='Riwayat Kebutuhan Bahan',
                                    readonly=True)
    kebutuhan_terbaru_ids = fields.Many2many('bakeslane.kebutuhan.bahan', string='Kebutuhan Bahan',
                                            compute='_compute_kebutuhan_terbaru')
    dasar_ids = fields.Many2many('bakeslane.detail.rencana', string='Dasar Perhitungan',
                                compute='_compute_dasar')
    versi_hitung_terakhir = fields.Integer(string='Versi Hitung Kebutuhan', compute='_compute_kebutuhan_terbaru')
    jumlah_produk = fields.Integer(string='Jumlah Produk', compute='_compute_ringkasan')
    jumlah_tidak_dapat = fields.Integer(string='Tidak Dapat Dihitung', compute='_compute_ringkasan')
    jumlah_disesuaikan = fields.Integer(string='Disesuaikan', compute='_compute_ringkasan')

    @api.depends('kebutuhan_ids.versi_hitung')
    def _compute_kebutuhan_terbaru(self):
        for r in self:
            versi = max(r.kebutuhan_ids.mapped('versi_hitung') or [0])
            r.versi_hitung_terakhir = versi
            r.kebutuhan_terbaru_ids = r.kebutuhan_ids.filtered(lambda k: k.versi_hitung == versi)

    @api.depends('detail_ids')
    def _compute_dasar(self):
        for r in self:
            r.dasar_ids = r.detail_ids

    @api.depends('detail_ids.status_usulan')
    def _compute_ringkasan(self):
        for r in self:
            r.jumlah_produk = len(r.detail_ids)
            r.jumlah_tidak_dapat = len(r.detail_ids.filtered(lambda d: d.status_usulan == calc.TIDAK_DAPAT))
            r.jumlah_disesuaikan = len(r.detail_ids.filtered(lambda d: d.status_usulan == calc.DISESUAIKAN))

    @api.model_create_multi
    def create(self, vals_list):
        if not internal(self.env):
            raise AccessError('Rencana produksi disusun sistem melalui menu Susun Rencana.')
        return super().create(vals_list)

    def write(self, vals):
        if not internal(self.env):
            wajib_manajemen(self.env)
            self._kunci_baris()
            if any(r.status != 'draft' for r in self):
                raise UserError('Rencana yang sudah disetujui terkunci dan tidak dapat diubah.')
            if set(vals) - RENCANA_DAPAT_DIUBAH:
                raise AccessError('Informasi rencana dan persetujuan diisi oleh sistem.')
        return super().write(vals)

    def unlink(self):
        if not internal(self.env):
            wajib_manajemen(self.env)
            if any(r.status != 'draft' for r in self):
                raise UserError('Rencana yang sudah disetujui tidak dapat dihapus.')
        self.detail_ids.with_context(_planning_capability=INTERNAL).unlink()
        return super().unlink()

    def _kunci_baris(self):
        if self.ids:
            self.flush_recordset()
            self.env.cr.execute(f'SELECT id FROM "{self._table}" WHERE id IN %s ORDER BY id FOR UPDATE',
                                [tuple(self.ids)])
            self.invalidate_recordset()

    def _masalah_persetujuan(self):
        self.ensure_one()
        masalah = []
        if self.status != 'draft':
            masalah.append('Rencana sudah disetujui.')
        if not self.detail_ids:
            masalah.append('Rencana belum memiliki usulan produk.')
        for d in self.detail_ids:
            nama = d.item_id.nama
            if not math.isfinite(d.jumlah_final) or d.jumlah_final < 0:
                masalah.append(f'{nama}: jumlah final tidak valid.')
            if d.status_usulan == calc.DISESUAIKAN and not (d.alasan or '').strip():
                masalah.append(f'{nama}: alasan penyesuaian wajib diisi.')
            if d.jumlah_final > 0 and (d.item_id.jenis != 'produk_jadi' or not d.resep_id
                                       or d.resep_id.status != 'aktif'):
                masalah.append(f'{nama}: tidak memiliki resep aktif, jumlah final harus 0.')
        return masalah

    def dapat_disetujui(self):
        self.ensure_one()
        return not self._masalah_persetujuan()

    def action_setujui(self):
        self.ensure_one()
        self.env['bakeslane.service.planning'].setujui_rencana(self, {'keputusan': 'setujui'})
        return True

    def action_hitung_kebutuhan(self):
        self.ensure_one()
        self.env['bakeslane.service.planning'].hitung_kebutuhan_bahan(self)
        return True


class DetailRencana(models.Model):
    _inherit = 'bakeslane.detail.rencana'
    _order = 'rencana_id, kelompok_id, item_id, id'

    rencana_id = fields.Many2one(string='Rencana', readonly=True)
    item_id = fields.Many2one(string='Produk', readonly=True)
    resep_id = fields.Many2one(string='Resep Aktif', readonly=True)
    jumlah_final = fields.Float(string='Jumlah Final')
    sumber_keputusan = fields.Selection(SUMBER, string='Sumber Keputusan', default='sistem', readonly=True)
    ramalan_id = fields.Many2one(string='Ramalan Kelompok', readonly=True)
    proporsi_id = fields.Many2one(string='Proporsi', readonly=True)
    proporsi_snapshot = fields.Float(string='Proporsi (%)', digits=(16, 2), readonly=True, group_operator=None)
    ramalan_produk = fields.Float(string='Ramalan Produk (R)', digits=(16, 2), readonly=True)
    stok_layak_snapshot = fields.Float(string='Stok Layak Jual (S)', readonly=True)
    waktu_stok_snapshot = fields.Datetime(string='Waktu Stok', readonly=True)
    reject_rate_snapshot = fields.Float(string='Reject Rate (fraksi)', digits=(16, 4), readonly=True,
                                        group_operator=None)
    kelipatan_snapshot = fields.Float(string='Kelipatan (k)', readonly=True, group_operator=None)
    jumlah_usulan = fields.Float(string='Usulan Sistem', readonly=True)
    basis_reject = fields.Json(string='Dasar Reject Rate', readonly=True)
    alasan = fields.Text(string='Alasan Penyesuaian')
    status_usulan = fields.Selection(STATUS_USULAN, string='Status Usulan', readonly=True)

    kelompok_id = fields.Many2one('bakeslane.kelompok.produk', string='Kelompok', related='item_id.kelompok_id',
                                  store=True)
    rencana_status = fields.Selection(related='rencana_id.status', string='Status Rencana')
    tanggal_target = fields.Date(related='rencana_id.tanggal_target', string='Tanggal Produksi', store=True)
    dapat_dihitung = fields.Boolean(string='Usulan Dapat Dihitung', readonly=True)
    kebutuhan_bersih = fields.Float(string='Kebutuhan Bersih (N)', digits=(16, 2), readonly=True)
    keterangan = fields.Text(string='Keterangan', readonly=True)
    reject_rate_label = fields.Char(string='Reject Rate', compute='_compute_transparansi', compute_sudo=True)
    ramalan_kelompok = fields.Float(string='Nilai Ramalan Kelompok', digits=(16, 2),
                                    compute='_compute_transparansi', compute_sudo=True)
    ramalan_n = fields.Integer(string='n', compute='_compute_transparansi', compute_sudo=True)
    ramalan_observasi = fields.Integer(string='Jumlah Observasi', compute='_compute_transparansi',
                                       compute_sudo=True)
    ramalan_periode = fields.Char(string='Periode Observasi', compute='_compute_transparansi', compute_sudo=True)
    konteks_event_label = fields.Char(string='Event', compute='_compute_transparansi', compute_sudo=True)
    basis_reject_label = fields.Char(string='Dasar Reject', compute='_compute_transparansi', compute_sudo=True)

    @api.depends('reject_rate_snapshot', 'basis_reject', 'ramalan_id')
    def _compute_transparansi(self):
        for r in self:
            basis = r.basis_reject if isinstance(r.basis_reject, dict) else {}
            persen = basis.get('reject_persen')
            r.reject_rate_label = calc.label_persen(None if persen is None else r.reject_rate_snapshot)
            r.basis_reject_label = (f"{basis.get('jumlah_batch', 0)} batch lengkap sebelum "
                                    f"{_teks_tanggal(basis['sebelum'])}") if basis.get('sebelum') else ''
            ram = r.ramalan_id
            r.ramalan_kelompok = ram.nilai_ramalan if ram else 0.0
            r.ramalan_n = ram.n if ram else 0
            r.ramalan_observasi = ram.jumlah_observasi if ram else 0
            r.ramalan_periode = ringkas_periode(ram.basis_observasi, ram.jumlah_observasi) if ram else ''
            r.konteks_event_label = (ringkas_event(ram.konteks_event) or 'Tidak ada event') if ram else ''

    @api.constrains('jumlah_final')
    def _check_jumlah_final(self):
        for r in self:
            if not math.isfinite(r.jumlah_final) or r.jumlah_final < 0:
                raise ValidationError('Jumlah final tidak boleh negatif.')

    @api.model_create_multi
    def create(self, vals_list):
        if not internal(self.env):
            raise AccessError('Usulan produk disusun oleh sistem.')
        return super().create(vals_list)

    def write(self, vals):
        if internal(self.env):
            return super().write(vals)
        wajib_manajemen(self.env)
        if set(vals) - DETAIL_DAPAT_DIUBAH:
            raise AccessError('Dasar perhitungan usulan diisi oleh sistem.')
        rencana = self.rencana_id
        rencana._kunci_baris()
        if any(r.status != 'draft' for r in rencana):
            raise UserError('Rencana yang sudah disetujui terkunci dan tidak dapat diubah.')
        sebelum = {r.id: (r.jumlah_final, r.alasan, r.status_usulan) for r in self}
        res = super().write(vals)
        for r in self:
            r._terapkan_penyesuaian(sebelum[r.id])
        return res

    def _terapkan_penyesuaian(self, sebelum):
        self.ensure_one()
        berubah = abs(self.jumlah_final - self.jumlah_usulan) > calc.EPS
        if berubah:
            if not (self.alasan or '').strip():
                raise UserError(f'{self.item_id.nama}: alasan wajib diisi bila jumlah final berbeda dari usulan '
                                f'({self.jumlah_usulan:g}).')
            nilai = {'status_usulan': calc.DISESUAIKAN, 'sumber_keputusan': 'manual'}
        else:
            nilai = {'status_usulan': calc.DIHITUNG if self.dapat_dihitung else calc.TIDAK_DAPAT,
                     'sumber_keputusan': 'sistem'}
        if any(self[k] != v for k, v in nilai.items()):
            self.with_context(_planning_capability=INTERNAL).write(nilai)
        if (self.jumlah_final, self.alasan, self.status_usulan) != sebelum:
            catat_audit(self.env, 'PLAN_LINE_ADJUST', 'write', self,
                        before={'jumlah_final': sebelum[0], 'alasan': sebelum[1] or '', 'status_usulan': sebelum[2]},
                        after={'jumlah_final': self.jumlah_final, 'alasan': self.alasan or '',
                               'status_usulan': self.status_usulan, 'jumlah_usulan': self.jumlah_usulan},
                        metadata={'rencana_id': self.rencana_id.id})

    def unlink(self):
        if not internal(self.env):
            raise AccessError('Usulan produk tidak dapat dihapus.')
        if any(r.rencana_id.status != 'draft' for r in self):
            raise UserError('Usulan pada rencana yang sudah disetujui tidak dapat dihapus.')
        return super().unlink()
