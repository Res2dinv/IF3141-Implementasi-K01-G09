from odoo import api, fields, models
from odoo.exceptions import ValidationError


class PosTransaction(models.Model):
    _name = "bakeslane.transaksi.pos"
    _description = "Transaksi POS"
    sumber_id = fields.Many2one("bakeslane.sumber.integrasi", required=True, ondelete="restrict")
    id_transaksi_eksternal = fields.Char(required=True, index=True)
    revisi_sumber_berlaku_id = fields.Many2one("bakeslane.revisi.transaksi.pos", ondelete="restrict")
    revisi_stok_diterapkan_id = fields.Many2one("bakeslane.revisi.transaksi.pos", ondelete="restrict")
    revisi_ids = fields.One2many("bakeslane.revisi.transaksi.pos", "transaksi_id")

    @api.constrains("revisi_sumber_berlaku_id", "revisi_stok_diterapkan_id")
    def _check_revision_ownership(self):
        for transaction in self:
            for revision in transaction.revisi_sumber_berlaku_id | transaction.revisi_stok_diterapkan_id:
                if revision.transaksi_id != transaction:
                    raise ValidationError("Revisi harus berasal dari transaksi POS yang sama.")


    _sql_constraints = [
        ('contract_unique', 'unique(sumber_id, id_transaksi_eksternal)', 'ID transaksi harus unik per sumber.'),
    ]
