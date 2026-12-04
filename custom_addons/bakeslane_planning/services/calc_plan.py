import math

TOLERANSI_PROPORSI = 0.01
PRESISI = 6
EPS = 1e-9

DIHITUNG = 'dihitung'
TIDAK_DAPAT = 'tidak_dapat_dihitung'
DISESUAIKAN = 'disesuaikan'

CUKUP = 'cukup'
KURANG = 'kurang'
PERLU_DIPERIKSA = 'perlu_diperiksa'


def angka_valid(nilai):
    return isinstance(nilai, (int, float)) and not isinstance(nilai, bool) and math.isfinite(nilai)


def total_proporsi(nilai):
    return round(sum(nilai), PRESISI)


def proporsi_lengkap(nilai):
    nilai = list(nilai)
    return bool(nilai) and abs(total_proporsi(nilai) - 100.0) <= TOLERANSI_PROPORSI + EPS


def ramalan_produk(ramalan_kelompok, proporsi_persen):
    return ramalan_kelompok * proporsi_persen / 100.0


def kebutuhan_bersih(ramalan, stok):
    return max(0.0, ramalan - max(0.0, stok))


def kelipatan_efektif(kelipatan):
    return kelipatan if angka_valid(kelipatan) and kelipatan > 0 else 1.0


def bulatkan_kelipatan(jumlah, kelipatan):
    k = kelipatan_efektif(kelipatan)
    if jumlah <= 0:
        return 0.0
    return math.ceil(round(jumlah / k, PRESISI)) * k


def hitung_usulan(ramalan, stok, reject_rate, kelipatan):
    k = kelipatan_efektif(kelipatan)
    alasan = []
    if ramalan is None or not angka_valid(ramalan) or ramalan < 0:
        alasan.append('Ramalan kelompok tidak tersedia atau tidak valid.')
    if reject_rate is None or not angka_valid(reject_rate):
        alasan.append('Reject rate tidak dapat dihitung: belum ada batch produksi lengkap.')
    elif reject_rate >= 1:
        alasan.append('Reject rate 100%: usulan tidak dapat dihitung.')
    elif reject_rate < 0:
        alasan.append('Reject rate tidak valid.')
    bersih = kebutuhan_bersih(ramalan, stok) if angka_valid(ramalan) and ramalan >= 0 else 0.0
    if alasan:
        return {'status': TIDAK_DAPAT, 'bersih': bersih, 'usulan': 0.0, 'kelipatan': k, 'alasan': alasan}
    usulan = bulatkan_kelipatan(bersih / (1.0 - reject_rate), k)
    return {'status': DIHITUNG, 'bersih': bersih, 'usulan': usulan, 'kelipatan': k, 'alasan': []}


def kebutuhan_komponen(jumlah_final, hasil_acuan, jumlah_komponen, faktor):
    return jumlah_final / hasil_acuan * jumlah_komponen * faktor


def kekurangan(kebutuhan, saldo):
    return max(0.0, round(kebutuhan - saldo, PRESISI))


def status_kebutuhan(kebutuhan, saldo, lengkap=True):
    if not lengkap:
        return PERLU_DIPERIKSA
    return KURANG if kekurangan(kebutuhan, saldo) > EPS else CUKUP


def label_persen(fraksi):
    return 'Tidak dapat dihitung' if fraksi is None else f'{fraksi * 100:.1f}%'
