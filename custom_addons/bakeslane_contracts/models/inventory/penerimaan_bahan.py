from odoo import fields, models


class MaterialReceipt(models.Model):
    _name = "bakeslane.penerimaan.bahan"
    _description = "Penerimaan Bahan"
    nomor = fields.Char(required=True, index=True)
    penyuplai_id = fields.Many2one("bakeslane.penyuplai", required=True, ondelete="restrict")
    nota_pesanan = fields.Char(required=True)
    waktu_terima = fields.Datetime(required=True)
    pencatat_id = fields.Many2one("res.users", required=True, ondelete="restrict")
    verifikator_id = fields.Many2one("res.users", ondelete="restrict")
    waktu_verifikasi = fields.Datetime()
    status = fields.Char(required=True)
    detail_ids = fields.One2many("bakeslane.detail.penerimaan", "penerimaan_id")


    def ajukan_verifikasi(self):
        'Kontrak M4: ajukanVerifikasi(): void'
        raise NotImplementedError("Metode ajukan_verifikasi belum diimplementasikan oleh pemilik domain.")

    _sql_constraints = [
        ('contract_unique', 'unique(nomor)', 'Nomor penerimaan harus unik.'),
    ]
