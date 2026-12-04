from odoo import api, fields, models
from odoo.api import SUPERUSER_ID
from odoo.exceptions import AccessError, ValidationError
from odoo.tools import escape_psql


ROLES = {"owner": "bakeslane_contracts.group_owner", "admin": "bakeslane_contracts.group_admin",
         "staff": "bakeslane_contracts.group_staff", "developer": "bakeslane_contracts.group_developer"}


class AccessService(models.AbstractModel):
    _name = "bakeslane.access.service"
    _description = "Layanan akun Bakeslane"

    @api.model
    def _check_admin(self):
        now = fields.Datetime.now()
        group = self.env.ref("bakeslane_contracts.group_admin")
        valid = self.env["bakeslane.pengguna.peran"].sudo().search_count([
            ("user_id", "=", self.env.uid), ("group_id", "=", group.id), ("dibatalkan", "=", False),
            ("mulai", "<=", now), "|", ("selesai", "=", False), ("selesai", ">", now)])
        if not self.env.user.active or not group.sudo().bakeslane_aktif or not self.env.user.has_group("bakeslane_contracts.group_admin") or not valid:
            self.env["bakeslane.audit.service"].record_denial("manage_account", "res.users")
            raise AccessError("Hanya Admin/Supervisor yang dapat mengelola akun.")

    @api.model
    def _user(self, user_id):
        user = self.env["res.users"].sudo().browse(user_id).exists()
        if (not user or user.id in (self.env.uid, SUPERUSER_ID, self.env.ref("base.user_admin").id)
                or user.share or user.has_group("base.group_system")):
            self.env["bakeslane.audit.service"].record_denial("manage_account", "res.users")
            raise AccessError("Akun ini tidak dapat dikelola melalui layanan Bakeslane.")
        return user

    @api.model
    def create_account(self, nama, login, email, role, mulai, selesai=None):
        self._check_admin()
        if not all(isinstance(x, str) and x.strip() for x in (nama, login, email)) or role not in ROLES:
            raise ValidationError("Nama, username, email, dan peran yang sah wajib diisi.")
        self.env.cr.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", ["bakeslane:login:" + login.strip().casefold()])
        if self.env["res.users"].sudo().with_context(active_test=False).search_count([("login", "=ilike", escape_psql(login.strip()))]):
            raise ValidationError("Username sudah digunakan.")
        user = self.env["res.users"].sudo().with_context(no_reset_password=True).create({
            "name": nama.strip(), "login": login.strip(), "email": email.strip(),
            "groups_id": [(6, 0, [self.env.ref("base.group_user").id])],
        })
        self.assign_role(user.id, role, mulai, selesai)
        self.env["bakeslane.audit.service"].sudo().log_event("ACCOUNT_CREATED", "create", "res.users", user.id, "success",
                                                              after={"name": user.name, "login": user.login, "active": user.active})
        return user.id

    @api.model
    def update_account(self, user_id, nama, login, email, aktif):
        self._check_admin()
        user = self._user(user_id)
        if not all(isinstance(x, str) and x.strip() for x in (nama, login, email)) or not isinstance(aktif, bool):
            raise ValidationError("Data akun tidak valid.")
        self.env.cr.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", ["bakeslane:login:" + login.strip().casefold()])
        if self.env["res.users"].sudo().with_context(active_test=False).search_count([("login", "=ilike", escape_psql(login.strip())), ("id", "!=", user.id)]):
            raise ValidationError("Username sudah digunakan.")
        before = {"name": user.name, "login": user.login, "email": user.email, "active": user.active}
        user.write({"name": nama.strip(), "login": login.strip(), "email": email.strip(), "active": aktif})
        self._sync_user(user)
        self.env["bakeslane.audit.service"].sudo().log_event("ACCOUNT_UPDATED", "write", "res.users", user.id, "success",
                                                              before=before, after={"name": user.name, "login": user.login, "email": user.email, "active": user.active})
        return True

    @api.model
    def assign_role(self, user_id, role, mulai, selesai=None):
        self._check_admin()
        user = self._user(user_id)
        if role not in ROLES or not mulai:
            raise ValidationError("Peran dan waktu mulai wajib valid.")
        start = fields.Datetime.to_datetime(mulai)
        end = fields.Datetime.to_datetime(selesai) if selesai else False
        if end and end <= start:
            raise ValidationError("Waktu berakhir harus setelah waktu mulai.")
        group = self.env.ref(ROLES[role])
        if not group.sudo().bakeslane_aktif:
            raise ValidationError("Peran yang dipilih tidak aktif.")
        self.env.cr.execute("SELECT pg_advisory_xact_lock(%s, %s)", [user.id, group.id])
        domain = [("user_id", "=", user.id), ("group_id", "=", group.id), ("dibatalkan", "=", False), "|", ("selesai", "=", False), ("selesai", ">", start)]
        if end:
            domain.append(("mulai", "<", end))
        if self.env["bakeslane.pengguna.peran"].sudo().search_count(domain):
            raise ValidationError("Periode peran bertumpang tindih.")
        assignment = self.env["bakeslane.pengguna.peran"].sudo().create({"user_id": user.id, "group_id": group.id,
                                                                         "mulai": start, "selesai": end, "pemberi_id": self.env.uid})
        self._sync_user(user)
        self.env["bakeslane.audit.service"].sudo().log_event("ROLE_ASSIGNED", "create", "bakeslane.pengguna.peran", assignment.id,
                                                              "success", after={"user_id": user.id, "role": role, "mulai": str(start), "selesai": str(end) if end else None})
        return assignment.id

    @api.model
    def revoke_role(self, assignment_id):
        self._check_admin()
        assignment = self.env["bakeslane.pengguna.peran"].sudo().browse(assignment_id).exists()
        if not assignment:
            raise ValidationError("Penugasan tidak ditemukan.")
        user = self._user(assignment.user_id.id)
        now = fields.Datetime.now()
        if assignment.dibatalkan or (assignment.selesai and assignment.selesai <= now):
            raise ValidationError("Penugasan sudah berakhir atau dibatalkan.")
        before = {"selesai": str(assignment.selesai) if assignment.selesai else None, "dibatalkan": assignment.dibatalkan}
        assignment.write({"dibatalkan": True} if assignment.mulai >= now else {"selesai": now})
        self._sync_user(user)
        self.env["bakeslane.audit.service"].sudo().log_event("ROLE_REVOKED", "write", "bakeslane.pengguna.peran", assignment.id, "success",
            before=before, after={"selesai": str(assignment.selesai) if assignment.selesai else None, "dibatalkan": assignment.dibatalkan})
        return True

    @api.model
    def _sync_user(self, user):
        now = fields.Datetime.now()
        managed = {self.env.ref(xmlid).id for xmlid in ROLES.values()}
        assignments = self.env["bakeslane.pengguna.peran"].sudo().search([("user_id", "=", user.id), ("group_id", "in", list(managed)), ("dibatalkan", "=", False),
                    ("mulai", "<=", now), "|", ("selesai", "=", False), ("selesai", ">", now)])
        current = set(user.groups_id.ids)
        effective = set(assignments.mapped("group_id").filtered("bakeslane_aktif").ids) if user.active else set()
        target = (current - managed) | effective
        if target != current:
            user.sudo().write({"groups_id": [(6, 0, sorted(target))]})

    @api.model
    def sync_roles(self):
        if not self.env.su:
            raise AccessError("Sinkronisasi hanya untuk pekerjaan sistem.")
        for user in self.env["bakeslane.pengguna.peran"].search([]).mapped("user_id"):
            self._sync_user(user)
