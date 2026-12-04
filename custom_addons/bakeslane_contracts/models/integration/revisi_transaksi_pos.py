from odoo import api, fields, models
from odoo.exceptions import ValidationError


class PosRevision(models.Model):
    _name = "bakeslane.revisi.transaksi.pos"
    _description = "Revisi Transaksi POS"
    transaksi_id = fields.Many2one("bakeslane.transaksi.pos", required=True, ondelete="restrict")
    nomor_internal = fields.Integer(required=True)
    versi_sumber = fields.Char()
    revisi_sebelumnya_id = fields.Many2one("bakeslane.revisi.transaksi.pos", ondelete="restrict")
    catatan_sistem_id = fields.Many2one("bakeslane.catatan.sistem", required=True, ondelete="restrict")
    hash_isi = fields.Char(required=True)
    waktu_transaksi = fields.Datetime(required=True)
    waktu_sumber = fields.Datetime()
    kanal = fields.Char()
    nilai_transaksi = fields.Float()
    status_sumber = fields.Char(required=True)
    status_validasi = fields.Char(required=True)
    status_penerapan_stok = fields.Char(required=True)
    data_sumber = fields.Json(required=True)
    detail_ids = fields.One2many("bakeslane.detail.revisi.pos", "revisi_id")

    @api.constrains("transaksi_id", "revisi_sebelumnya_id")
    def _check_previous_revision(self):
        for revision in self:
            previous = revision.revisi_sebelumnya_id
            if previous and (previous == revision or previous.transaksi_id != revision.transaksi_id):
                raise ValidationError("Revisi sebelumnya harus berasal dari transaksi yang sama.")


    def siap_diterapkan(self):
        'Kontrak M4: siapDiterapkan(): boolean'
        raise NotImplementedError("Metode siap_diterapkan belum diimplementasikan oleh pemilik domain.")

    _sql_constraints = [
        ('contract_unique', 'unique(transaksi_id, nomor_internal)', 'Nomor revisi harus unik per transaksi.'),
    ]
