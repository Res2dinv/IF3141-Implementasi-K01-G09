from odoo import models


class Service(models.AbstractModel):
    _name = "bakeslane.service.production"
    _description = "Kontrak layanan production"

    def catat_penerimaan(self, data):
        'Kontrak M4: catatPenerimaan(data: DataPenerimaan): PenerimaanBahan'
        raise NotImplementedError("Metode catat_penerimaan merupakan tanggung jawab pemilik domain.")

    def verifikasi_penerimaan(self, penerimaan):
        'Kontrak M4: verifikasiPenerimaan(penerimaan: PenerimaanBahan): void'
        raise NotImplementedError("Metode verifikasi_penerimaan merupakan tanggung jawab pemilik domain.")

    def catat_batch(self, data):
        'Kontrak M4: catatBatch(data: DataBatch): BatchProduksi'
        raise NotImplementedError("Metode catat_batch merupakan tanggung jawab pemilik domain.")

    def catat_pemakaian_aktual(self, batch, data):
        'Kontrak M4: catatPemakaianAktual(batch: BatchProduksi, data: DataPemakaian): BarisPemakaianDTO'
        raise NotImplementedError("Metode catat_pemakaian_aktual merupakan tanggung jawab pemilik domain.")

    def selesaikan_qc(self, batch, data):
        'Kontrak M4: selesaikanQC(batch: BatchProduksi, data: HasilQC): void'
        raise NotImplementedError("Metode selesaikan_qc merupakan tanggung jawab pemilik domain.")

    def catat_reject(self, data):
        'Kontrak M4: catatReject(data: DataReject): CatatanReject'
        raise NotImplementedError("Metode catat_reject merupakan tanggung jawab pemilik domain.")
