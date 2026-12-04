from odoo import models


class Service(models.AbstractModel):
    _name = "bakeslane.service.feedback"
    _description = "Kontrak layanan feedback"

    def catat_rekap_ulasan(self, data):
        'Kontrak M4: catatRekapUlasan(data: DataUlasan): Ulasan'
        raise NotImplementedError("Metode catat_rekap_ulasan merupakan tanggung jawab pemilik domain.")

    def impor_ulasan(self, data):
        'Kontrak M4: imporUlasan(data: DataImporUlasan): List<Ulasan>'
        raise NotImplementedError("Metode impor_ulasan merupakan tanggung jawab pemilik domain.")

    def rangkum_ulasan(self, filter):
        'Kontrak M4: rangkumUlasan(filter: FilterLaporan): RingkasanUlasanDTO'
        raise NotImplementedError("Metode rangkum_ulasan merupakan tanggung jawab pemilik domain.")
