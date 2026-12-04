from odoo import fields, models


class RejectionRecord(models.Model):
    _name = "bakeslane.catatan.reject"
    _description = "Catatan Reject"
    item_id = fields.Many2one("bakeslane.item.persediaan", required=True, ondelete="restrict")
    lokasi_id = fields.Many2one("bakeslane.lokasi", required=True, ondelete="restrict")
    tahap = fields.Char(required=True)
    batch_id = fields.Many2one("bakeslane.batch.produksi", ondelete="restrict")
    detail_penerimaan_id = fields.Many2one("bakeslane.detail.penerimaan", ondelete="restrict")
    jumlah_dasar = fields.Float(required=True)
    kategori = fields.Char(required=True)
    alasan = fields.Text(required=True)
    waktu = fields.Datetime(required=True)
    petugas_id = fields.Many2one("res.users", required=True, ondelete="restrict")
    status = fields.Char(required=True)
    jumlah_terlapor = fields.Float(required=True)
    jumlah_dikonfirmasi = fields.Float()
    penahanan_status = fields.Char()
    penahanan_dibuat_pada = fields.Datetime()
    penahanan_diselesaikan_pada = fields.Datetime()
    penahanan_petugas_id = fields.Many2one("res.users", ondelete="restrict")
    alasan_penyelesaian = fields.Text()


    def identifikasi_lot(self, lot):
        'Kontrak M4: identifikasiLot(lot: LotProduk): void'
        raise NotImplementedError("Metode identifikasi_lot belum diimplementasikan oleh pemilik domain.")
