# bakeslane_analytics — F-13, F-14, F-15 (Orang 6)

| Fitur | Menu | Isi |
|---|---|---|
| F-13 Dashboard (FR-13, FR-06) | Dashboard → Tren Penjualan / Persediaan dan Reject / Estimasi Bahan | L-21, L-18 (Staf tanpa kolom reject), L-16 |
| F-14 Evaluasi & laporan (FR-14) | Evaluasi dan Laporan → Evaluasi Akurasi, Laporan | L-17 (MAPE/MAE bulanan), L-19 (6 laporan + Ringkasan Investor) |
| F-15 Ulasan (FR-15) | Evaluasi dan Laporan → Ulasan Pelanggan | L-20: input manual, impor CSV, statistik per skala |

- **Perhitungan inti** ada di `services/calc.py` (fungsi murni) dan `services/analytics.py` / `services/feedback.py` (kontrak M4).
- **Ekspor** memakai fitur bawaan Odoo: unduh XLSX di pivot dan Export di list (ST-4).
- **Format CSV ulasan**: `tanggal, sumber, referensi_sumber, rating, skala_min, skala_max, kategori, ringkasan[, kode_produk]`. Kolom lain (nama, email, telepon) diabaikan; ringkasan dibersihkan dari email, telepon, URL, dan @handle.

## Ketergantungan pada modul lain

- **Data penjualan**: tren, estimasi, evaluasi, dan laporan membaca revisi sumber Majoo yang berlaku melalui `bakeslane.analytics.penjualan`. Pembatalan dan refund sumber tidak dihitung; retur fisik bukan bukti refund. Nilai penjualan memakai nilai baris dari Majoo.
- **Cakupan data**: tanpa rentang impor terkonfirmasi, pasangan tanggal dan kelompok yang tidak memiliki data tidak dihitung sebagai penjualan nol.
- **Ramalan**: evaluasi memakai ramalan dasar yang sudah ada atau meminta perhitungan dari `bakeslane.service.planning`. Jika Planning belum menyediakan ramalan, evaluasi menandai pasangan tersebut tidak lengkap.
- **G-02 (Orang 1)**: Owner melihat hasil evaluasi lewat wizard. Menu *Riwayat Evaluasi* baru dibuka untuk Owner setelah guard `bakeslane_audit` dibatasi ke `jenis='audit'`.

## Test

```sh
docker compose exec odoo odoo --config=/tmp/odoo.conf -d bakeslane_test -i bakeslane_analytics \
  --test-enable --test-tags /bakeslane_analytics --stop-after-init --http-port=8070 --without-demo=True
```
