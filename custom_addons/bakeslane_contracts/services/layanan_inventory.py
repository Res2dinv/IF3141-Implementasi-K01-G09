from odoo import models


class Service(models.AbstractModel):
    _name = "bakeslane.service.inventory"
    _description = "Kontrak layanan inventory"

    def bukukan_dokumen_stok(self, dokumen):
        'Kontrak M4: bukukanDokumenStok(dokumen: DokumenStok): List<PostingStok>'
        raise NotImplementedError("Metode bukukan_dokumen_stok merupakan tanggung jawab pemilik domain.")

    def hitung_saldo_tersedia(self, item_id, lokasi_id):
        'Kontrak M4: hitungSaldoTersedia(itemId: ID, lokasiId: ID): decimal'
        raise NotImplementedError("Metode hitung_saldo_tersedia merupakan tanggung jawab pemilik domain.")

    def tahan_stok(self, reject):
        'Kontrak M4: tahanStok(reject: CatatanReject): void'
        raise NotImplementedError("Metode tahan_stok merupakan tanggung jawab pemilik domain.")

    def finalisasi_reject(self, reject):
        'Kontrak M4: finalisasiReject(reject: CatatanReject): PostingStok'
        raise NotImplementedError("Metode finalisasi_reject merupakan tanggung jawab pemilik domain.")

    def bukukan_sumber(self, sumber):
        'Kontrak M4: bukukanSumber(sumber: SumberPosting): PostingStok'
        raise NotImplementedError("Metode bukukan_sumber merupakan tanggung jawab pemilik domain.")
