from datetime import datetime

import pytz

from odoo import fields, http
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.http import request
from odoo.tools import escape_psql


class BakeslaneAccounts(http.Controller):
    def _form(self, mode, error=None, account=None):
        return request.render("bakeslane_access.account_password_form", {
            "mode": mode, "error": error, "account": account,
        })

    def _validation_failure(self, action):
        request.env["bakeslane.audit.service"].sudo().record_failure(
            "ACCOUNT_VALIDATION_FAILED", action, "res.users", "VALIDATION_FAILED")

    def _local_datetime(self, value):
        if not value:
            return None
        try:
            local = datetime.fromisoformat(value)
            if local.tzinfo is not None:
                raise ValueError("timezone must be local")
            zone = pytz.timezone(request.env.user.tz or "UTC")
            return zone.localize(local, is_dst=None).astimezone(pytz.UTC).replace(tzinfo=None)
        except (ValueError, pytz.UnknownTimeZoneError, pytz.InvalidTimeError):
            raise ValidationError("Tanggal dan waktu penugasan tidak valid.") from None

    def _password(self, post):
        password = post.get("password", "")
        if len(password) < 8 or password != post.get("password_confirm"):
            raise ValidationError("Password minimal delapan karakter dan konfirmasi harus sama.")
        return password

    def _has_effective_admin(self):
        group = request.env.ref("bakeslane_contracts.group_admin")
        now = fields.Datetime.now()
        return bool(group.sudo().bakeslane_aktif and request.env["bakeslane.pengguna.peran"].sudo().search_count([
            ("group_id", "=", group.id), ("dibatalkan", "=", False), ("user_id.active", "=", True),
            ("mulai", "<=", now), "|", ("selesai", "=", False), ("selesai", ">", now)]))

    @http.route("/bakeslane/bootstrap", type="http", auth="user", methods=["GET", "POST"], csrf=True)
    def bootstrap(self, **post):
        if not request.env.user.has_group("base.group_system"):
            raise AccessError("Penyiapan awal hanya tersedia bagi administrator Odoo.")
        if request.httprequest.method == "GET" and self._has_effective_admin():
            return request.render("bakeslane_access.account_success", {
                "message": "Admin Bakeslane aktif sudah tersedia. Penyiapan ulang dapat digunakan untuk pemulihan jika tidak ada admin aktif.",
                "bootstrap": False,
            })
        if request.httprequest.method == "POST":
            try:
                with request.env.cr.savepoint():
                    return self._bootstrap_post(post)
            except (ValidationError, UserError) as error:
                self._validation_failure("bootstrap")
                return self._form("bootstrap", str(error))
        return self._form("bootstrap")

    def _bootstrap_post(self, post):
            password = self._password(post)
            name, login, email = (post.get(key, "").strip() for key in ("name", "login", "email"))
            if not name or not login or not email:
                raise ValidationError("Nama, username, dan email wajib diisi.")
            request.env.cr.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", ["bakeslane:bootstrap-admin"])
            request.env.cr.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", ["bakeslane:login:" + login.casefold()])
            group = request.env.ref("bakeslane_contracts.group_admin")
            if not group.sudo().bakeslane_aktif:
                raise ValidationError("Peran Admin Bakeslane tidak aktif; hubungi administrator sistem.")
            now = fields.Datetime.now()
            assignments = request.env["bakeslane.pengguna.peran"].sudo()
            if self._has_effective_admin():
                raise ValidationError("Admin Bakeslane yang aktif sudah tersedia.")
            users = request.env["res.users"].sudo().with_context(active_test=False, no_reset_password=True)
            if users.search_count([("login", "=ilike", escape_psql(login))]):
                raise ValidationError("Username sudah digunakan.")
            user = users.create({"name": name, "login": login, "email": email, "password": password,
                                 "groups_id": [(6, 0, [request.env.ref("base.group_user").id])]})
            assignment = assignments.create({"user_id": user.id, "group_id": group.id, "mulai": now,
                                              "pemberi_id": request.env.uid})
            request.env["bakeslane.access.service"]._sync_user(user)
            request.env["bakeslane.audit.service"].sudo().log_event(
                "ROLE_ASSIGNED", "bootstrap", "bakeslane.pengguna.peran", assignment.id, "success",
                after={"user_id": user.id, "role": "admin"})
            return request.render("bakeslane_access.account_success", {"message": "Admin Bakeslane berhasil dibuat. Silakan masuk menggunakan akun tersebut.", "bootstrap": True})

    @http.route("/bakeslane/accounts/create", type="http", auth="user", methods=["GET", "POST"], csrf=True)
    def create_account(self, **post):
        service = request.env["bakeslane.access.service"]
        service._check_admin()
        if request.httprequest.method == "POST":
            try:
                with request.env.cr.savepoint():
                    password = self._password(post)
                    mulai = self._local_datetime(post.get("mulai")) or fields.Datetime.now()
                    selesai = self._local_datetime(post.get("selesai"))
                    user_id = service.create_account(post.get("name"), post.get("login"), post.get("email"),
                                                      post.get("role"), mulai, selesai)
                    request.env["res.users"].sudo().browse(user_id).write({"password": password})
            except (ValidationError, UserError) as error:
                self._validation_failure("create_account")
                return self._form("create", str(error))
            return request.render("bakeslane_access.account_success", {"message": "Akun berhasil dibuat.", "bootstrap": False})
        return self._form("create")

    @http.route("/bakeslane/accounts/<int:user_id>/password", type="http", auth="user", methods=["GET", "POST"], csrf=True)
    def set_password(self, user_id, **post):
        service = request.env["bakeslane.access.service"]
        service._check_admin()
        user = service._user(user_id)
        if request.httprequest.method == "POST":
            try:
                with request.env.cr.savepoint():
                    user.sudo().write({"password": self._password(post)})
                    request.env["bakeslane.audit.service"].sudo().log_event(
                        "ACCOUNT_ACCESS_CHANGED", "write", "res.users", user.id, "success")
            except (ValidationError, UserError) as error:
                self._validation_failure("update_account")
                return self._form("password", str(error), user)
            return request.render("bakeslane_access.account_success", {"message": "Password akun berhasil diubah.", "bootstrap": False})
        return self._form("password", account=user)
