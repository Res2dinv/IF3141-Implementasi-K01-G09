from odoo import models


class Service(models.AbstractModel):
    _name = "bakeslane.service.pos"
    _description = "Kontrak layanan pos"

    def impor_transaksi(self, data):
        'Kontrak M4: imporTransaksi(data: DataImporPOS): List<RevisiTransaksiPOS>'
        raise NotImplementedError("Metode impor_transaksi merupakan tanggung jawab pemilik domain.")

    def validasi_revisi(self, revisi):
        'Kontrak M4: validasiRevisi(revisi: RevisiTransaksiPOS): void'
        raise NotImplementedError("Metode validasi_revisi merupakan tanggung jawab pemilik domain.")

    def petakan_produk(self, data):
        'Kontrak M4: petakanProduk(data: PemetaanPOS): void'
        raise NotImplementedError("Metode petakan_produk merupakan tanggung jawab pemilik domain.")

    def terapkan_penjualan(self, revisi):
        'Kontrak M4: terapkanPenjualan(revisi: RevisiTransaksiPOS): void'
        raise NotImplementedError("Metode terapkan_penjualan merupakan tanggung jawab pemilik domain.")

    def verifikasi_retur(self, retur):
        'Kontrak M4: verifikasiRetur(retur: DataRetur): void'
        raise NotImplementedError("Metode verifikasi_retur merupakan tanggung jawab pemilik domain.")

    def rekonsiliasi(self, cutoff):
        'Kontrak M4: rekonsiliasi(cutoff: DateTime): List<TemuanSelisih>'
        raise NotImplementedError("Metode rekonsiliasi merupakan tanggung jawab pemilik domain.")

    def tindak_lanjuti_selisih(self, temuan, data):
        'Kontrak M4: tindakLanjutiSelisih(temuan: TemuanSelisih, data: DataTindakLanjut): void'
        raise NotImplementedError("Metode tindak_lanjuti_selisih merupakan tanggung jawab pemilik domain.")

    def atur_konfigurasi(self, data):
        'Kontrak M4: aturKonfigurasi(data: KonfigurasiKonektor): void'
        raise NotImplementedError("Metode atur_konfigurasi merupakan tanggung jawab pemilik domain.")
