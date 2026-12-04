from odoo import fields, models
from odoo.exceptions import AccessError, UserError, ValidationError


class AccountWizard(models.TransientModel):
    _name = "bakeslane.account.wizard"
    _description = "Pengelolaan akun Bakeslane"

    user_id = fields.Many2one("res.users", string="Pengguna")
    nama = fields.Char(required=True)
    login = fields.Char(required=True)
    email = fields.Char(required=True)
    aktif = fields.Boolean(default=True)
    peran = fields.Selection([("owner", "Owner / CEO"), ("admin", "Admin / Supervisor"),
                              ("staff", "Staf Dapur"), ("developer", "Pengembang Eksternal")], required=True)
    mulai = fields.Datetime(required=True, default=fields.Datetime.now)
    selesai = fields.Datetime()

    def action_save(self):
        self.ensure_one()
        service = self.env["bakeslane.access.service"]
        if self.user_id:
            service.update_account(self.user_id.id, self.nama, self.login, self.email, self.aktif)
        else:
            service.create_account(self.nama, self.login, self.email, self.peran, self.mulai, self.selesai)
        return {"type": "ir.actions.act_window_close"}

    def action_assign(self):
        self.ensure_one()
        self.env["bakeslane.access.service"].assign_role(self.user_id.id, self.peran, self.mulai, self.selesai)
        return {"type": "ir.actions.act_window_close"}

    def action_send_invitation(self):
        self.ensure_one()
        service = self.env["bakeslane.access.service"]
        service._check_admin()
        user = service._user(self.user_id.id)
        result = user.sudo().action_reset_password()
        if not isinstance(result, dict) or result.get("type") != "ir.actions.client":
            raise UserError("Tautan kata sandi tidak berhasil dikirim. Periksa konfigurasi email Odoo.")
        self.env["bakeslane.audit.service"].sudo().log_event(
            "ACCOUNT_INVITATION_SENT", "invite", "res.users", user.id, "success")
        return result

    def action_set_password(self):
        self.ensure_one()
        service = self.env["bakeslane.access.service"]
        service._check_admin()
        user = service._user(self.user_id.id)
        return {"type": "ir.actions.act_url", "url": "/bakeslane/accounts/%s/password" % user.id, "target": "self"}


class BootstrapWizard(models.TransientModel):
    _name = "bakeslane.bootstrap.wizard"
    _description = "Penyiapan Admin Bakeslane pertama"

    user_id = fields.Many2one("res.users", required=True, string="Akun Admin Bakeslane")

    def action_bootstrap(self):
        self.ensure_one()
        if not self.env.user.has_group("base.group_system"):
            raise AccessError("Penyiapan awal hanya tersedia bagi administrator Odoo.")
        user = self.user_id.sudo().exists()
        if not user or not user.active or user.share or user.has_group("base.group_system"):
            raise ValidationError("Pilih akun internal aktif tanpa hak administrator Odoo.")
        group = self.env.ref("bakeslane_contracts.group_admin")
        self.env.cr.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", ["bakeslane:bootstrap-admin"])
        now = fields.Datetime.now()
        assignments = self.env["bakeslane.pengguna.peran"].sudo()
        if assignments.search_count([("group_id", "=", group.id), ("dibatalkan", "=", False),
                                     ("user_id.active", "=", True), ("mulai", "<=", now),
                                     "|", ("selesai", "=", False), ("selesai", ">", now)]):
            raise ValidationError("Admin Bakeslane yang aktif sudah tersedia.")
        assignment = assignments.create({"user_id": user.id, "group_id": group.id,
                                         "mulai": now, "pemberi_id": self.env.uid})
        self.env["bakeslane.access.service"]._sync_user(user)
        self.env["bakeslane.audit.service"].sudo().log_event(
            "ROLE_ASSIGNED", "bootstrap", "bakeslane.pengguna.peran", assignment.id,
            "success", after={"user_id": user.id, "role": "admin"})
        return {"type": "ir.actions.act_window_close"}
