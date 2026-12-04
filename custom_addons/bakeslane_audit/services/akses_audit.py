from odoo import api, models
from odoo.exceptions import AccessError, ValidationError


class AuditFacade(models.AbstractModel):
    _inherit = "bakeslane.service.akses.audit"

    @api.private
    def catat_aktivitas(self, data):
        'Kontrak M4: catatAktivitas(data: DataAudit): CatatanSistem'
        if not isinstance(data, dict):
            raise ValidationError("Data audit harus berupa objek.")
        identifier = self.env["bakeslane.audit.service"].log_event(**data)
        return self.env["bakeslane.catatan.sistem"].browse(identifier)

    def cari_log(self, filter):
        'Kontrak M4: cariLog(filter: FilterLaporan): List<CatatanSistem>'
        if not isinstance(filter, dict):
            raise ValidationError("Filter harus berupa objek.")
        if not (self.env.user.has_group("bakeslane_contracts.group_admin") or self.env.user.has_group("bakeslane_contracts.group_developer")):
            self.env["bakeslane.audit.service"].record_denial("search_audit", "bakeslane.catatan.sistem")
            raise AccessError("Log tidak tersedia untuk pengguna ini.")
        permitted = {"mulai_dari": ("mulai", ">="), "mulai_sampai": ("mulai", "<="),
                     "pengguna_id": ("pengguna_id", "="), "object_model": ("object_model", "="),
                     "object_id": ("object_id", "="), "status": ("status", "="),
                     "scope": ("scope", "="), "event_code": ("event_code", "=")}
        if set(filter) - set(permitted):
            raise ValidationError("Filter log tidak valid.")
        domain = [("jenis", "=", "audit")] + [(permitted[k][0], permitted[k][1], v) for k, v in filter.items()]
        return self.env["bakeslane.catatan.sistem"].search_read(
            domain, ["id", "mulai", "pengguna_id", "event_code", "action", "object_model",
                     "object_id", "status", "scope", "payload"], limit=500)
