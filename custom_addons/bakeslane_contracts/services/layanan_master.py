from odoo import models


class Service(models.AbstractModel):
    _name = "bakeslane.service.master"
    _description = "Kontrak layanan master"

    def kelola_item(self, data):
        'Kontrak M4: kelolaItem(data: DataItem): ItemPersediaan'
        raise NotImplementedError("Metode kelola_item merupakan tanggung jawab pemilik domain.")

    def buat_versi_resep(self, data):
        'Kontrak M4: buatVersiResep(data: DataResep): Resep'
        raise NotImplementedError("Metode buat_versi_resep merupakan tanggung jawab pemilik domain.")

    def tetapkan_kelompok(self, item, kelompok):
        'Kontrak M4: tetapkanKelompok(item: ItemPersediaan, kelompok: KelompokProduk): void'
        raise NotImplementedError("Metode tetapkan_kelompok merupakan tanggung jawab pemilik domain.")

    def tetapkan_proporsi(self, data):
        'Kontrak M4: tetapkanProporsi(data: DataProporsi): void'
        raise NotImplementedError("Metode tetapkan_proporsi merupakan tanggung jawab pemilik domain.")
