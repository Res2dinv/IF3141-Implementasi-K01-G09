"""Fungsi murni F-13/F-14/F-15 (tanpa ORM) agar mudah diuji."""
import math
import re

BELUM = 'belum_dapat_dihitung'
TIDAK_TERDEFINISI = 'tidak_terdefinisi'
TERHITUNG = 'terhitung'

LABEL_STATUS = {
    BELUM: 'Belum dapat dihitung',
    TIDAK_TERDEFINISI: 'Tidak terdefinisi',
}

# Urutan penting: URL dan email dibersihkan sebelum @handle.
_POLA_PII = (
    re.compile(r'(?:https?://|www\.)\S+', re.I),
    re.compile(r'[\w.+-]+@[\w-]+(?:\.[\w-]+)+'),
    re.compile(r'(?:\+62|\b62|\b0)[\s.-]?\d(?:[\s.-]?\d){7,12}\b'),
    re.compile(r'(?<![\w.])@\w{2,}'),
)
PENGGANTI_PII = '[disamarkan]'


def bersihkan_pii(teks):
    """Hapus email, nomor telepon, URL, dan @handle dari teks ulasan (CR-03)."""
    if not teks:
        return teks
    for pola in _POLA_PII:
        teks = pola.sub(PENGGANTI_PII, teks)
    return teks


def hitung_mae_mape(pasangan):
    """Hitung MAE dan MAPE bulanan dari pasangan (aktual, ramalan) yang LENGKAP.

    - MAE  = rata-rata |A - F| atas semua pasangan, termasuk A = 0.
    - MAPE = 100 x rata-rata(|A - F| / A) hanya atas A > 0.
    - Tanpa pasangan -> keduanya belum dapat dihitung.
    - Semua A = 0   -> MAPE tidak terdefinisi, MAE tetap dihitung.
    """
    pasangan = [(float(a), float(f)) for a, f in pasangan]
    if any(not math.isfinite(a) or not math.isfinite(f) for a, f in pasangan):
        raise ValueError('Nilai aktual dan ramalan harus berupa bilangan terhingga.')
    hasil = {'jumlah': len(pasangan), 'pengecualian_nol': sum(1 for a, _ in pasangan if a == 0),
             'mae': None, 'mape': None, 'status_mae': BELUM, 'status_mape': BELUM}
    if not pasangan:
        return hasil
    hasil['mae'] = sum(abs(a - f) for a, f in pasangan) / len(pasangan)
    hasil['status_mae'] = TERHITUNG
    positif = [(a, f) for a, f in pasangan if a > 0]
    if positif:
        hasil['mape'] = 100 * sum(abs(a - f) / a for a, f in positif) / len(positif)
        hasil['status_mape'] = TERHITUNG
    else:
        hasil['status_mape'] = TIDAK_TERDEFINISI
    return hasil


def label_metrik(nilai, status, desimal, akhiran=''):
    """MAPE tampil 1 desimal, MAE 2 desimal; status non-angka tampil sebagai teks."""
    if status != TERHITUNG or nilai is None:
        return LABEL_STATUS.get(status, LABEL_STATUS[BELUM])
    return f'{nilai:.{desimal}f}{akhiran}'


def label_reject_rate(persen):
    """Reject rate persen 1 desimal (QR-06); None berarti tidak dapat dihitung."""
    return 'Tidak dapat dihitung' if persen is None else f'{persen:.1f}%'
