# Sistem Informasi Bakeslane

| Identitas | Keterangan |
|---|---|
| Nama kelompok | Kelompok 09 |
| Nomor kelompok | G09 |
| Nomor kelas | K01 |
| Mata kuliah | IF3141 Sistem Informasi |
| Perusahaan | Bakeslane |

| NIM | Anggota |
|---|---|
| 13524025 | Moh. Hafizh Irham Perdana |
| 13524052 | Raynard Fausta |
| 13524094 | Ishaq Irfan Farizal |
| 13524133 | Muhammad Daffa Arrizki Yanma |
| 13524139 | Azri Arzaq Pohan |
| 13524145 | Dzakwan Muhammad Khairan Putra Purnama |

## Deskripsi sistem

Sistem Informasi Bakeslane mendukung kegiatan operasional Bakeslane, perusahaan kuliner yang berfokus pada produk cheesecake. Sistem mencatat penerimaan bahan baku, perpindahan dan penyesuaian stok, penggunaan bahan dalam produksi, serta produk reject. Admin/Supervisor dapat mengimpor transaksi Majoo POS dari berkas CSV atau JSON, memeriksa selisih stok, dan mencatat tindak lanjut rekonsiliasi.

Data penjualan dan persediaan digunakan untuk melihat tren, meramalkan permintaan, menyusun rencana produksi, serta menghitung kebutuhan bahan. Sistem juga menyediakan evaluasi akurasi ramalan, laporan operasional, dan pencatatan ulasan pelanggan. Hak akses disesuaikan dengan peran pengguna. Implementasi berjalan dengan Odoo 17 dan PostgreSQL 16 melalui Docker, dengan sembilan modul Bakeslane di `custom_addons/`.

## Prasyarat

- Docker yang sedang berjalan, dengan Docker Compose v2 atau lebih baru
- Git untuk mengunduh repositori
- Python 3.11 jika ingin menjalankan lint

## Cara menjalankan sistem

1. **Siapkan konfigurasi.** Buka terminal di direktori repositori `IF3141-Implementasi-K01-G09`. Salin `.env.example` ke `.env`, lalu isi `POSTGRES_PASSWORD` untuk PostgreSQL lokal. Untuk penyiapan demo baru, gunakan nama database yang belum dipakai pada `ODOO_DB_NAME`. Nilai bawaan adalah `odoo_app`.

   ```sh
   docker compose config --quiet
   ```

   **Hasil yang diharapkan.** Terminal kembali ke prompt tanpa menampilkan pesan galat.

   ![Terminal kembali ke prompt setelah pemeriksaan konfigurasi Docker Compose](docs/setup/01-konfigurasi.png)

2. **Inisialisasi database dan jalankan Odoo.** Untuk database baru, jalankan perintah instalasi berikut satu kali. Jika `ODOO_DB_NAME` diubah, ganti `odoo_app` setelah opsi `-d` dengan nama yang sama.

   ```sh
   docker compose run --rm web odoo -d odoo_app -i bakeslane_contracts,bakeslane_audit,bakeslane_access,bakeslane_notifications,bakeslane_inventory,bakeslane_production,bakeslane_pos,bakeslane_analytics,bakeslane_planning --stop-after-init --without-demo=all
   ```

   Setelah instalasi selesai, jalankan layanan. Untuk database yang sudah diinisialisasi, mulai dari perintah di bawah ini.

   ```sh
   docker compose up -d
   docker compose ps
   ```

   **Hasil yang diharapkan.** Log instalasi menampilkan `Modules loaded` dan `Registry loaded`. Layanan `db` berstatus `healthy` dan layanan `web` berstatus `Up`. Tangkapan layar menggunakan port host `18069` untuk pengujian. Port bawaan adalah `8069`.

   ![Status PostgreSQL dan Odoo serta log pemuatan modul](docs/setup/02-docker.png)

3. **Masuk sebagai administrator Odoo.** Kunjungi <http://localhost:8069/web/login>. Jika `ODOO_PORT` diubah, gunakan port dari `.env`. Pada database baru, masuk dengan username `admin` dan password `admin`. Dari menu pengguna, buka **Preferences → Account Security → Change password** untuk mengganti password akun awal.

   **Hasil yang diharapkan.** Halaman masuk menerima kredensial administrator. Setelah masuk, administrator dapat membuka **Bakeslane → Penyiapan Admin Bakeslane**.

   ![Halaman masuk Bakeslane](docs/setup/03-login.png)

   ![Formulir Penyiapan Admin Bakeslane yang dapat dibuka setelah masuk sebagai administrator Odoo](docs/setup/03-penyiapan-admin.png)

4. **Buat akun Admin/Supervisor.** Buka **Bakeslane → Penyiapan Admin Bakeslane**. Isi nama, email, username, password, dan konfirmasi password sesuai tabel akun demo. Pilih **Simpan**, lalu **Keluar dan Masuk**. Masuk kembali sebagai `admin.demo`.

   **Hasil yang diharapkan.** Sistem menampilkan pesan **Admin Bakeslane berhasil dibuat**. Setelah masuk sebagai `admin.demo`, buka **Bakeslane → Akun dan Hak Akses**.

   ![Konfirmasi pembuatan akun Admin Bakeslane](docs/setup/04-admin-dibuat.png)

   ![Menu Akun dan Hak Akses setelah masuk sebagai Admin Bakeslane](docs/setup/04-menu-admin.png)

5. **Buat dan uji akun demo untuk peran lain.** Sebagai `admin.demo`, buka **Bakeslane → Akun dan Hak Akses → Tambah Akun**. Buat satu akun untuk setiap peran yang tersisa pada tabel. Isi nama, email, username, peran, password, dan konfirmasi password. Kosongkan tanggal mulai dan berakhir agar peran langsung aktif. Setelah setiap penyimpanan, pilih **Kembali ke Bakeslane**. Setelah ketiga akun dibuat, keluar dan masuk bergantian dengan tiap akun, lalu buka menu uji pada tabel.

   **Hasil yang diharapkan.** Sistem menampilkan **Akun berhasil dibuat** setiap kali akun disimpan. **Bakeslane → Akun dan Hak Akses → Daftar Akun** menampilkan keempat akun demo dengan peran aktifnya. Ketiga akun baru dapat masuk dan membuka menu uji sesuai perannya. Grafik dan daftar dapat masih kosong pada database baru.

   ![Konfirmasi pembuatan akun peran demo](docs/setup/05-akun-dibuat.png)

   ![Daftar akun demo dengan keempat peran aktif](docs/setup/04-daftar-akun.png)

   **Owner / CEO · Tren Penjualan**

   ![Dasbor Tren Penjualan setelah masuk sebagai Owner atau CEO](docs/setup/06-owner.png)

   **Staf Dapur · Batch Produksi**

   ![Daftar Batch Produksi setelah masuk sebagai Staf Dapur](docs/setup/07-staf.png)

   **Pengembang Eksternal · Aktivitas dan Galat**

   ![Halaman penelusuran log setelah masuk sebagai Pengembang Eksternal](docs/setup/08-pengembang.png)

### Kredensial akun demo lokal

Gunakan kredensial berikut saat membuat akun pada langkah 4–5 dan saat menguji akses. Akun ini dibuat khusus untuk database demo lokal. Jalur menu uji dimulai dari aplikasi **Bakeslane**.

| Peran | Username | Email demo | Password | Menu uji |
|---|---|---|---|---|
| Admin / Supervisor | `admin.demo` | `admin.demo@example.invalid` | `BakeslaneDemo09!` | Akun dan Hak Akses |
| Owner / CEO | `owner.demo` | `owner.demo@example.invalid` | `BakeslaneDemo09!` | Dashboard → Tren Penjualan |
| Staf Dapur | `staff.demo` | `staff.demo@example.invalid` | `BakeslaneDemo09!` | Produksi → Batch Produksi |
| Pengembang Eksternal | `developer.demo` | `developer.demo@example.invalid` | `BakeslaneDemo09!` | Aktivitas dan Galat |

## Perintah Docker

| Keperluan | Perintah |
|---|---|
| Mulai | `docker compose up -d` |
| Lihat log | `docker compose logs -f web` |
| Berhenti (data tetap) | `docker compose down` |
| Berhenti dan **MENGHAPUS data** | `docker compose down -v` |
| Setelah mengubah Python | `docker compose restart web` |
| Upgrade modul | `docker compose run --rm web odoo -d odoo_app -u bakeslane_inventory --stop-after-init` |
| Test modul | `docker compose run --rm web odoo -d odoo_test -i bakeslane_inventory --test-enable --test-tags /bakeslane_inventory --stop-after-init --without-demo=all` |
| Backup database | `./scripts/export_db.sh` (Windows: `scripts\export_db.cmd`) |
| Restore database | `./scripts/import_db.sh` (Windows: `scripts\import_db.cmd`) |

Catatan:

- Gunakan `docker compose run --rm web odoo ...`, bukan `exec`: hanya `run` melewati entrypoint yang memasang koneksi database dari `.env`.
- Perubahan file XML dan Python dimuat ulang otomatis (`--dev=reload,xml`); perubahan model (field baru) tetap perlu **Upgrade modul**.
- Menjalankan test untuk kedua kalinya pada `odoo_test` yang sama: ganti `-i` dengan `-u`.
- Backup menyimpan dump database dan filestore ke `dump/` (tidak di-commit). Restore **menimpa** database `ODOO_DB_NAME`; jika restore gagal, skrip berhenti dengan kode error dan `web` dibiarkan mati. Dump harus dipulihkan ke nama database yang sama dengan saat di-export, karena filestore Odoo disimpan per nama database.

## Data: XML untuk tim, dump untuk pribadi

- Data awal atau referensi yang dipakai bersama tim (jenis, kategori, konfigurasi) ditulis sebagai **XML** di modul: `data/` (mis. `noupdate="1"`) dan `demo/` untuk data contoh. XML masuk git, bisa di-review, dan hasilnya sama di setiap mesin. Lihat `custom_addons/starter_cats/data/seed_data.xml`.
- **Dump database** (`scripts/export_db`) hanya untuk backup pribadi atau memindahkan state sementara. Dump tidak di-commit dan tidak bisa di-review.

## Struktur folder

| Path | Isi |
|---|---|
| `custom_addons/` | Modul Anda (di-mount ke `/mnt/extras-addons`) |
| `config/odoo.conf` | Konfigurasi Odoo untuk development |
| `config/odoo.prod.conf.example` | Contoh konfigurasi deployment (tidak dipakai compose) |
| `dump/` | Hasil backup (di-ignore git) |
| `scripts/` | Skrip backup/restore (`.sh` dan `.cmd`) |
| `docs/` | Daftar bab guide |
| `.env.example` | Contoh variabel lingkungan; salin ke `.env` |

## Contoh modul dari template

Modul referensi `starter_cats` bersifat opsional. Contoh modul (domain kucing) berisi model dengan chatter, state machine dengan guard, constraint, group + ACL + record rule, view `<tree>`/form/search, data awal (`noupdate`), data demo, dan test.

## IDE dan lint

Salin source Odoo agar editor bisa autocomplete (hanya file yang dibutuhkan, ±70 MB; folder di-ignore git):

```bash
mkdir .odoo-src
docker compose run --rm -T --no-deps --entrypoint tar web cf - -C /usr/lib/python3/dist-packages --exclude=static --exclude=i18n --exclude=i18n_extra --exclude='l10n_*' --exclude='*.po' --exclude='*.pot' --exclude=demo --exclude=__pycache__ odoo | tar xf - -C .odoo-src
```

Karena `.vscode/` di-ignore, tambahkan sendiri di settings editor, mis. VS Code:

```json
{ "python.analysis.extraPaths": ["./.odoo-src"] }
```

Lint (opsional, perlu Python 3.11):

```bash
python3.11 -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
pylint --rcfile=.pylintrc custom_addons/starter_cats
```

## Troubleshooting

- **Port 8069 terpakai**: ubah `ODOO_PORT` di `.env`, lalu `docker compose up -d`.
- **Docker belum menyala**: jalankan Docker Desktop / daemon dulu.
- **`variable is missing a value`**: `.env` belum dibuat atau belum diisi.
- **Skrip `.sh` error `Permission denied` atau `\r`**: jalankan `chmod +x scripts/*.sh`; pastikan file memakai LF (`.gitattributes` sudah mengaturnya, clone ulang bila perlu).
- **Windows**: gunakan skrip `.cmd` dari Command Prompt, atau jalankan `.sh` di WSL.
- **Modul tidak muncul di Apps**: aktifkan Developer Mode, lalu **Apps → Update Apps List**.

## Keamanan: development vs deployment

Konfigurasi di repository ini untuk development lokal: kredensial dari `.env`, database tidak membuka port ke host, dan `admin_passwd` (master password database manager) sengaja tidak diset. Untuk deployment, mulai dari `config/odoo.prod.conf.example` (set `admin_passwd`, `list_db = False`, `proxy_mode`, worker, batas memori) dan jangan memakai `--dev`.

## Kesimpulan dan saran

Bakeslane dapat menelusuri pergerakan stok, produksi, dan reject melalui satu sistem. Data penjualan hasil impor juga mendukung rekonsiliasi, peramalan, dan perencanaan bahan. Sebelum dipakai secara operasional, uji rekonsiliasi dengan ekspor transaksi yang disetujui Bakeslane dan verifikasi hasil perhitungan stok bersama Admin/Supervisor.
