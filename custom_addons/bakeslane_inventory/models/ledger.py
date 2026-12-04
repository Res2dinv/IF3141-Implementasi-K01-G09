from odoo import api, models
from odoo.exceptions import AccessError
from .guards import internal


class InventoryStockPosting(models.Model):
    _inherit = "bakeslane.posting.stok"
    _sql_constraints = [
        ('receipt_detail_unique', 'unique(detail_penerimaan_id)', 'Detail penerimaan ini sudah dibukukan ke jurnal stok.'),
        ('doc_detail_unique', 'unique(detail_dokumen_id)', 'Detail dokumen stok ini sudah dibukukan ke jurnal stok.'),
    ]

    @api.model_create_multi
    def create(self, vals_list):
        if not internal(self.env) and not self.env.su and any(
            v.get("detail_penerimaan_id") or v.get("detail_dokumen_id") for v in vals_list
        ):
            raise AccessError("Pembukuan stok inventaris harus melalui layanan inventaris.")
        return super().create(vals_list)

    def write(self, vals):
        if (
            any(r.detail_penerimaan_id or r.detail_dokumen_id for r in self)
            or vals.get("detail_penerimaan_id")
            or vals.get("detail_dokumen_id")
        ):
            raise AccessError("Jurnal stok inventaris bersifat tetap dan tidak dapat diubah.")
        return super().write(vals)

    def unlink(self):
        if any(r.detail_penerimaan_id or r.detail_dokumen_id for r in self):
            raise AccessError("Jurnal stok inventaris tidak dapat dihapus.")
        return super().unlink()


class InventoryStockMovement(models.Model):
    _inherit = "bakeslane.baris.mutasi"
    _order = "waktu_kejadian desc, id desc"

    @api.model_create_multi
    def create(self, vals_list):
        if not internal(self.env) and not self.env.su:
            for v in vals_list:
                posting = self.env["bakeslane.posting.stok"].sudo().browse(v.get("posting_id"))
                if posting and (posting.detail_penerimaan_id or posting.detail_dokumen_id):
                    raise AccessError("Baris mutasi inventaris hanya dibuat saat pembukuan resmi.")
        return super().create(vals_list)

    def write(self, vals):
        if any(r.posting_id.detail_penerimaan_id or r.posting_id.detail_dokumen_id for r in self):
            raise AccessError("Baris mutasi inventaris tidak dapat diubah.")
        if vals.get("posting_id"):
            target = self.env["bakeslane.posting.stok"].sudo().browse(vals["posting_id"])
            if target.detail_penerimaan_id or target.detail_dokumen_id:
                raise AccessError("Baris mutasi tidak dapat dipindahkan ke jurnal inventaris.")
        return super().write(vals)

    def unlink(self):
        if any(r.posting_id.detail_penerimaan_id or r.posting_id.detail_dokumen_id for r in self):
            raise AccessError("Baris mutasi inventaris tidak dapat dihapus.")
        return super().unlink()
