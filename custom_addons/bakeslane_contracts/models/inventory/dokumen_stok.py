from odoo import fields, models


class StockDocument(models.Model):
    _name = "bakeslane.dokumen.stok"
    _description = "Dokumen Stok"
    nomor = fields.Char(required=True, index=True)
    jenis = fields.Char(required=True)
    waktu_acuan = fields.Datetime(required=True)
    pencatat_id = fields.Many2one("res.users", required=True, ondelete="restrict")
    verifikator_id = fields.Many2one("res.users", ondelete="restrict")
    waktu_verifikasi = fields.Datetime()
    status = fields.Char(required=True)
    alasan = fields.Text(required=True)
    waktu_transfer = fields.Datetime()
    petugas_transfer_id = fields.Many2one("res.users", ondelete="restrict")
    transaksi_pos_id = fields.Many2one("bakeslane.transaksi.pos", ondelete="restrict")
    permintaan_referensi = fields.Char(help="Referensi permintaan sesuai dictionary M4.")
    pengembalian_sumber = fields.Char(help="Referensi pengembalian sumber sesuai dictionary M4.")
    waktu_terima = fields.Datetime()


    def validasi(self):
        'Kontrak M4: validasi(): boolean'
        raise NotImplementedError("Metode validasi belum diimplementasikan oleh pemilik domain.")

    _sql_constraints = [
        ('contract_unique', 'unique(nomor)', 'Nomor dokumen harus unik.'),
    ]
