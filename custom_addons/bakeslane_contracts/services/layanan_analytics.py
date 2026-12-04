from odoo import models


class Service(models.AbstractModel):
    _name = "bakeslane.service.analytics"
    _description = "Kontrak layanan analytics"

    def hitung_estimasi_bahan_penjualan(self, filter):
        'Kontrak M4: hitungEstimasiBahanPenjualan(filter: FilterLaporan): List<EstimasiBahanDTO>'
        raise NotImplementedError("Metode hitung_estimasi_bahan_penjualan merupakan tanggung jawab pemilik domain.")

    def hitung_reject_rate(self, filter):
        'Kontrak M4: hitungRejectRate(filter: FilterLaporan): decimal?'
        raise NotImplementedError("Metode hitung_reject_rate merupakan tanggung jawab pemilik domain.")

    def susun_tren_penjualan(self, filter):
        'Kontrak M4: susunTrenPenjualan(filter: FilterLaporan): TrenDTO'
        raise NotImplementedError("Metode susun_tren_penjualan merupakan tanggung jawab pemilik domain.")

    def susun_dasbor_persediaan(self, filter):
        'Kontrak M4: susunDasborPersediaan(filter: FilterLaporan): DasborDTO'
        raise NotImplementedError("Metode susun_dasbor_persediaan merupakan tanggung jawab pemilik domain.")

    def evaluasi_ramalan(self, data):
        'Kontrak M4: evaluasiRamalan(data: ParameterEvaluasi): CatatanSistem'
        raise NotImplementedError("Metode evaluasi_ramalan merupakan tanggung jawab pemilik domain.")

    def pratinjau_laporan(self, filter):
        'Kontrak M4: pratinjauLaporan(filter: FilterLaporan): LaporanDTO'
        raise NotImplementedError("Metode pratinjau_laporan merupakan tanggung jawab pemilik domain.")

    def ekspor_laporan(self, laporan, tujuan):
        'Kontrak M4: eksporLaporan(laporan: LaporanDTO, tujuan: TujuanEkspor): CatatanSistem'
        raise NotImplementedError("Metode ekspor_laporan merupakan tanggung jawab pemilik domain.")

    def susun_rekap_reject(self, filter):
        'Kontrak M4: susunRekapReject(filter: FilterLaporan): RekapRejectDTO'
        raise NotImplementedError("Metode susun_rekap_reject merupakan tanggung jawab pemilik domain.")
