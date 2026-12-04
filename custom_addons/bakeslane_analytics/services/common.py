"""Helper bersama addon analytics: peran, zona waktu, dan data penjualan KW-6."""
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from odoo import fields
from odoo.exceptions import UserError
from odoo.addons.bakeslane_contracts.services.role_guard import has_effective_role, require_effective_role  # noqa: F401

TZ = ZoneInfo('Asia/Jakarta')
OWNER = 'bakeslane_contracts.group_owner'
ADMIN = 'bakeslane_contracts.group_admin'
STAFF = 'bakeslane_contracts.group_staff'
MANAJEMEN = (OWNER, ADMIN)
SEMUA = (OWNER, ADMIN, STAFF)

# Penanda internal impor ulasan: objek Python sehingga tidak dapat dikirim lewat konteks RPC.
IMPOR_INTERNAL = object()

def wajib_peran(env, peran):
    require_effective_role(env, peran)


def awal_hari_utc(tanggal):
    """Awal hari lokal Asia/Jakarta sebagai datetime UTC naif (format penyimpanan Odoo)."""
    lokal = datetime.combine(tanggal, time.min, tzinfo=TZ)
    return lokal.astimezone(timezone.utc).replace(tzinfo=None)


def batas_periode_utc(mulai, akhir):
    """Rentang [mulai, akhir] tanggal lokal -> (>= awal, < awal hari setelah akhir) dalam UTC."""
    return awal_hari_utc(mulai), awal_hari_utc(akhir + timedelta(days=1))


def tanggal_lokal(nilai):
    if not nilai:
        return None
    if isinstance(nilai, datetime):
        return nilai.replace(tzinfo=timezone.utc).astimezone(TZ).date()
    return nilai


def hari_ini_lokal():
    return datetime.now(TZ).date()


def rentang_tanggal(mulai, akhir):
    hari = mulai
    while hari <= akhir:
        yield hari
        hari += timedelta(days=1)


def periksa_periode(mulai, akhir):
    if not mulai or not akhir:
        raise UserError('Tanggal mulai dan tanggal akhir periode wajib diisi.')
    if mulai > akhir:
        raise UserError('Tanggal mulai periode tidak boleh setelah tanggal akhir.')


def hari_tercakup(env, mulai, akhir):
    """Tanggal di dalam rentang impor/sinkronisasi Majoo yang berhasil (KW-6).

    Memakai layanan milik Orang 4 bila sudah ada; selain itu dihitung dengan definisi
    yang sama dari periode_mulai/periode_sampai catatan sistem pos_import/pos_sync.
    """
    layanan = env['bakeslane.service.pos'].sudo()
    if hasattr(layanan, 'hari_tercakup'):
        return set(layanan.hari_tercakup(mulai, akhir))
    awal_utc, akhir_utc = batas_periode_utc(mulai, akhir)
    catatan = env['bakeslane.catatan.sistem'].sudo().search([
        ('jenis', 'in', ('pos_import', 'pos_sync')), ('status', 'in', ('success', 'partial')),
        ('periode_mulai', '!=', False), ('periode_sampai', '!=', False),
        ('periode_mulai', '<', akhir_utc), ('periode_sampai', '>=', awal_utc)])
    hasil = set()
    for rec in catatan:
        dari = max(tanggal_lokal(rec.periode_mulai), mulai)
        sampai = min(tanggal_lokal(rec.periode_sampai), akhir)
        hasil.update(rentang_tanggal(dari, sampai))
    return hasil


def info_sinkronisasi(env):
    """Waktu dan status sinkronisasi Majoo terakhir sebagai metadata pembaruan dashboard."""
    rec = env['bakeslane.catatan.sistem'].sudo().search(
        [('jenis', 'in', ('pos_sync', 'pos_import'))], order='mulai desc, id desc', limit=1)
    if not rec:
        return 'Belum ada sinkronisasi Majoo POS.'
    waktu = fields.Datetime.context_timestamp(env['res.users'].with_context(tz='Asia/Jakarta'),
                                              rec.selesai or rec.mulai)
    status = {'success': 'Berhasil', 'partial': 'Sebagian', 'failed': 'Gagal', 'running': 'Berjalan'}
    return f"{waktu:%d-%m-%Y %H:%M} WIB ({status.get(rec.status, rec.status)})"


def awal_bulan(tanggal):
    return date(tanggal.year, tanggal.month, 1)


def akhir_bulan(tanggal):
    berikut = date(tanggal.year + (tanggal.month == 12), tanggal.month % 12 + 1, 1)
    return berikut - timedelta(days=1)
