from datetime import timedelta

MAKS_HARI = 60
VALID = 'valid'
DATA_TIDAK_CUKUP = 'data_tidak_cukup'


def periksa_n(n):
    if isinstance(n, bool) or not isinstance(n, int) or n < 1:
        raise ValueError('Parameter n harus bilangan bulat minimal 1.')
    return n


def jendela(tanggal_target, maks_hari=MAKS_HARI):
    return tanggal_target - timedelta(days=maks_hari), tanggal_target - timedelta(days=1)


def hitung_moving_average(tanggal_target, n, penjualan, tercakup, tutup=(), maks_hari=MAKS_HARI):
    periksa_n(n)
    tercakup, tutup = set(tercakup), set(tutup)
    observasi, hilang, dilewati = [], [], []
    diperiksa = 0
    for mundur in range(1, maks_hari + 1):
        if len(observasi) >= n:
            break
        hari = tanggal_target - timedelta(days=mundur)
        diperiksa += 1
        if hari in tutup:
            dilewati.append(hari)
        elif hari in tercakup:
            observasi.append((hari, float(penjualan.get(hari, 0.0) or 0.0)))
        else:
            hilang.append(hari)
    cukup = len(observasi) >= n
    nilai = sum(q for _, q in observasi) / n if cukup else None
    return {
        'status': VALID if cukup else DATA_TIDAK_CUKUP,
        'nilai': nilai,
        'n': n,
        'observasi': sorted(observasi),
        'hari_hilang': sorted(hilang),
        'hari_tutup': sorted(dilewati),
        'hari_diperiksa': diperiksa,
        'batas_awal': tanggal_target - timedelta(days=diperiksa) if diperiksa else None,
        'batas_akhir': tanggal_target - timedelta(days=1),
    }
