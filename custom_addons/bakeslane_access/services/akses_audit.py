import logging

from odoo import api, fields, models
from odoo.exceptions import AccessDenied, AccessError, ValidationError
from odoo.http import request


_logger = logging.getLogger(__name__)


class AccessAuditFacade(models.AbstractModel):
    _inherit = "bakeslane.service.akses.audit"

    @api.private
    def autentikasi(self, kredensial):
        'Kontrak M4: autentikasi(kredensial: Kredensial): HasilAutentikasi'
        if not request:
            raise AccessError("Autentikasi memerlukan sesi HTTP Odoo.")
        if kredensial.get("type") != "password":
            raise AccessDenied()
        uid = request.session.authenticate(request.db, kredensial.get("login"), kredensial.get("password"))
        return {"uid": uid, "auth_method": "password", "mfa": "default"}

    def periksa_izin(self, pengguna, aksi):
        'Kontrak M4: periksaIzin(pengguna: Pengguna, aksi: String): boolean'
        if not isinstance(aksi, str):
            return False
        user = self.env["res.users"].browse(pengguna.id if hasattr(pengguna, "id") else pengguna).exists()
        if not user or user.id != self.env.uid or not user.active:
            return False
        groups = {"kelola_akun": "bakeslane_contracts.group_admin", "lihat_notifikasi": "bakeslane_contracts.group_admin",
                  "cari_log": "bakeslane_contracts.group_admin", "cari_log_teknis": "bakeslane_contracts.group_developer"}
        xmlid = groups.get(aksi)
        if not xmlid or not user.has_group(xmlid):
            return False
        group = self.env.ref(xmlid)
        if not group.sudo().bakeslane_aktif:
            return False
        now = fields.Datetime.now()
        return bool(self.env["bakeslane.pengguna.peran"].sudo().search_count([
            ("user_id", "=", user.id), ("group_id", "=", group.id), ("dibatalkan", "=", False), ("mulai", "<=", now),
            "|", ("selesai", "=", False), ("selesai", ">", now)]))

    def atur_penugasan_peran(self, data):
        'Kontrak M4: aturPenugasanPeran(data: PenugasanPeran): void'
        if not isinstance(data, dict):
            raise ValidationError("Data penugasan harus berupa objek.")
        self.env["bakeslane.access.service"].assign_role(data.get("user_id"), data.get("peran"), data.get("mulai"), data.get("selesai"))

    def kelola_akun(self, data):
        'Kontrak M4: kelolaAkun(data: DataAkun): Pengguna'
        if not isinstance(data, dict):
            raise ValidationError("Data akun harus berupa objek.")
        service = self.env["bakeslane.access.service"]
        if data.get("user_id"):
            service.update_account(data["user_id"], data.get("nama"), data.get("login"), data.get("email"), data.get("aktif"))
            return self.env["res.users"].browse(data["user_id"]).read(["id", "name", "login", "active"])[0]
        user_id = service.create_account(data.get("nama"), data.get("login"), data.get("email"), data.get("peran"), data.get("mulai"), data.get("selesai"))
        return self.env["res.users"].browse(user_id).read(["id", "name", "login", "active"])[0]

    @api.private
    def akhiri_sesi(self):
        'Kontrak M4: akhiriSesi(): void'
        if not request or not request.session.uid:
            raise AccessError("Sesi tidak tersedia.")
        try:
            with request.env.cr.savepoint():
                request.env["bakeslane.audit.service"].sudo().log_event(
                    "AUTH_LOGOUT", "logout", "res.users", request.session.uid, "success")
        except Exception:
            _logger.error("Bakeslane logout audit could not be recorded")
        request.session.logout(keep_db=True)
