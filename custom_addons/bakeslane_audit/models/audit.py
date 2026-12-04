from odoo import api, fields, models
from odoo.exceptions import AccessError
from odoo.osv.expression import AND
from odoo.addons.bakeslane_contracts.services.role_guard import has_effective_role, require_effective_role


class AuditRecord(models.Model):
    _inherit = "bakeslane.catatan.sistem"

    event_code = fields.Char(index=True)
    action = fields.Char(index=True)
    object_model = fields.Char(index=True)
    object_id = fields.Integer(index=True)
    scope = fields.Selection([("operational", "Operasional"), ("technical", "Teknis")], index=True)
    event_label = fields.Char(compute="_compute_labels", string="Jenis Aktivitas")
    result_label = fields.Char(compute="_compute_labels", string="Hasil")

    @api.depends("event_code", "status")
    def _compute_labels(self):
        labels = {"AUTH_LOGIN_SUCCESS": "Login berhasil", "AUTH_LOGIN_FAILURE": "Login ditolak",
                  "AUTH_LOGOUT": "Logout", "ACCOUNT_CREATED": "Akun dibuat", "ACCOUNT_UPDATED": "Akun diubah",
                  "ACCOUNT_PASSWORD_CHANGED": "Password diubah", "ROLE_ASSIGNED": "Peran ditugaskan",
                  "ROLE_REVOKED": "Peran dicabut", "ACCESS_DENIED": "Akses ditolak",
                  "NOTIFICATION_PUBLISHED": "Notifikasi diterbitkan", "NOTIFICATION_READ": "Notifikasi dibaca",
                  "NOTIFICATION_FOLLOWED_UP": "Notifikasi ditindaklanjuti", "NOTIFICATION_RESOLVED": "Kondisi selesai"}
        results = {"success": "Berhasil", "failure": "Gagal", "denied": "Ditolak"}
        for record in self:
            record.event_label = labels.get(record.event_code, record.event_code or "Aktivitas")
            record.result_label = results.get(record.status, record.status or "")

    def _require_audit_role(self):
        try:
            require_effective_role(self.env, ("bakeslane_contracts.group_admin", "bakeslane_contracts.group_developer"))
        except AccessError:
            self.env["bakeslane.audit.service"].record_denial("read_audit", "bakeslane.catatan.sistem")
            raise

    def _search(self, domain, *args, **kwargs):
        self._require_audit_role()
        if not self.env.su and not has_effective_role(self.env, "bakeslane_contracts.group_admin"):
            domain = AND([domain or [], [("scope", "=", "technical")]])
        return super()._search(domain, *args, **kwargs)

    def read(self, *args, **kwargs):
        self._require_audit_role()
        if not self.env.su and not has_effective_role(self.env, "bakeslane_contracts.group_admin"):
            if any(record.scope != "technical" for record in self.sudo()):
                raise AccessError("Log tidak tersedia untuk pengguna ini.")
        return super().read(*args, **kwargs)

    def _read_format(self, fnames, load="_classic_read"):
        self._require_audit_role()
        if not self.env.su and not has_effective_role(self.env, "bakeslane_contracts.group_admin"):
            if any(record.scope != "technical" for record in self.sudo()):
                raise AccessError("Log tidak tersedia untuk pengguna ini.")
        return super()._read_format(fnames, load=load)

    def write(self, vals):
        if any(record.jenis == "audit" for record in self):
            raise AccessError("Catatan audit tidak dapat diubah.")
        return super().write(vals)

    def unlink(self):
        if any(record.jenis == "audit" for record in self):
            raise AccessError("Catatan audit tidak dapat dihapus.")
        return super().unlink()
