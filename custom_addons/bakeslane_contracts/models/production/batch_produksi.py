from odoo import fields, models


class ProductionBatch(models.Model):
    _name = "bakeslane.batch.produksi"
    _description = "Batch Produksi"
    kode = fields.Char(required=True, index=True)
    item_id = fields.Many2one("bakeslane.item.persediaan", required=True, ondelete="restrict")
    resep_id = fields.Many2one("bakeslane.resep", required=True, ondelete="restrict")
    detail_rencana_id = fields.Many2one("bakeslane.detail.rencana", ondelete="restrict")
    waktu_mulai = fields.Datetime(required=True)
    waktu_selesai = fields.Datetime()
    total_hasil = fields.Float(required=True)
    lolos_awal = fields.Float(required=True)
    gagal_awal = fields.Float(required=True)
    pengguna_id = fields.Many2one("res.users", required=True, ondelete="restrict")
    status = fields.Char(required=True)


    def validasi_hasil_qc(self):
        'Kontrak M4: validasiHasilQC(): boolean'
        raise NotImplementedError("Metode validasi_hasil_qc belum diimplementasikan oleh pemilik domain.")

    _sql_constraints = [
        ('contract_unique', 'unique(kode)', 'Kode batch harus unik.'),
    ]
