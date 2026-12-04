from odoo import models


class Service(models.AbstractModel):
    _name = "bakeslane.service.planning"
    _description = "Kontrak layanan planning"

    def hitung_ramalan(self, data):
        'Kontrak M4: hitungRamalan(data: ParameterRamalan): Ramalan'
        raise NotImplementedError("Metode hitung_ramalan merupakan tanggung jawab pemilik domain.")

    def terbitkan_ramalan(self, ramalan):
        'Kontrak M4: terbitkanRamalan(ramalan: Ramalan): void'
        raise NotImplementedError("Metode terbitkan_ramalan merupakan tanggung jawab pemilik domain.")

    def kelola_kalender_event(self, data):
        'Kontrak M4: kelolaKalenderEvent(data: DataEvent): KalenderEvent'
        raise NotImplementedError("Metode kelola_kalender_event merupakan tanggung jawab pemilik domain.")

    def susun_usulan(self, ramalan):
        'Kontrak M4: susunUsulan(ramalan: Ramalan): RencanaProduksi'
        raise NotImplementedError("Metode susun_usulan merupakan tanggung jawab pemilik domain.")

    def setujui_rencana(self, rencana, keputusan):
        'Kontrak M4: setujuiRencana(rencana: RencanaProduksi, keputusan: KeputusanRencana): void'
        raise NotImplementedError("Metode setujui_rencana merupakan tanggung jawab pemilik domain.")

    def hitung_kebutuhan_bahan(self, rencana):
        'Kontrak M4: hitungKebutuhanBahan(rencana: RencanaProduksi): List<KebutuhanBahanDTO>'
        raise NotImplementedError("Metode hitung_kebutuhan_bahan merupakan tanggung jawab pemilik domain.")

    def lihat_rencana_harian(self, tanggal):
        'Kontrak M4: lihatRencanaHarian(tanggal: Date): List<RencanaProduksi>'
        raise NotImplementedError("Metode lihat_rencana_harian merupakan tanggung jawab pemilik domain.")
