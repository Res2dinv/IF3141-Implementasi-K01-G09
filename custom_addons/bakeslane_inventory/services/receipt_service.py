from odoo import api, models
from odoo.exceptions import ValidationError
from ..models.guards import authorize_admin, authorize_operator


class ReceiptProductionService(models.AbstractModel):
    _inherit = "bakeslane.service.production"

    @api.model
    def catat_penerimaan(self, data):
        authorize_operator(self.env, action="catat_penerimaan", object_model="bakeslane.penerimaan.bahan")
        if not isinstance(data, dict):
            raise ValidationError("Data penerimaan bahan harus berupa objek.")
        payload = dict(data)
        raw_details = payload.pop("details", None) or payload.pop("detail_ids", None)
        if raw_details and isinstance(raw_details, list) and raw_details and isinstance(raw_details[0], dict):
            payload["detail_ids"] = [(0, 0, row) for row in raw_details]
        elif raw_details:
            payload["detail_ids"] = raw_details
        receipt = self.env["bakeslane.penerimaan.bahan"].create(payload)
        if data.get("ajukan_verifikasi"):
            receipt.ajukan_verifikasi()
        return receipt

    @api.model
    def verifikasi_penerimaan(self, penerimaan):
        authorize_admin(self.env, action="verifikasi_penerimaan", object_model="bakeslane.penerimaan.bahan")
        rec = (
            self.env["bakeslane.penerimaan.bahan"].browse(penerimaan).exists()
            if isinstance(penerimaan, int)
            else penerimaan.with_env(self.env).exists()
        )
        if not rec or not rec.exists():
            raise ValidationError("Dokumen penerimaan bahan tidak ditemukan.")
        rec.ensure_one()
        if rec.status == "draft":
            rec.ajukan_verifikasi()
        return rec.action_verifikasi()
