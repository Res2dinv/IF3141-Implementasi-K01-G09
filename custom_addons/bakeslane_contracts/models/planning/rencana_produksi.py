from odoo import fields, models


class ProductionPlan(models.Model):
    _name = "bakeslane.rencana.produksi"
    _description = "Rencana Produksi"
    kode = fields.Char(required=True)
    versi = fields.Integer(required=True)
    tanggal_target = fields.Date(required=True)
    rencana_sebelumnya_id = fields.Many2one("bakeslane.rencana.produksi", ondelete="restrict")
    dibuat_pada = fields.Datetime(required=True)
    penyetuju_id = fields.Many2one("res.users", ondelete="restrict")
    waktu_persetujuan = fields.Datetime()
    status = fields.Char(required=True)
    alasan = fields.Text()
    fase = fields.Char(required=True)
    pembuat_id = fields.Many2one("res.users", required=True, ondelete="restrict")
    detail_ids = fields.One2many("bakeslane.detail.rencana", "rencana_id")


    def dapat_disetujui(self):
        'Kontrak M4: dapatDisetujui(): boolean'
        raise NotImplementedError("Metode dapat_disetujui belum diimplementasikan oleh pemilik domain.")

    _sql_constraints = [
        ('contract_unique', 'unique(kode, versi)', 'Versi rencana harus unik per kode.'),
    ]
