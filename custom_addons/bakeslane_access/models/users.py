import logging

from odoo import api, fields, models
from odoo.api import SUPERUSER_ID
from odoo.exceptions import AccessDenied, AccessError
from odoo.osv.expression import AND, is_leaf, normalize_domain
from odoo.addons.bakeslane_contracts.services.role_guard import has_effective_role

_logger = logging.getLogger(__name__)


class Users(models.Model):
    _inherit = "res.users"

    @api.model
    def _get_signup_invitation_scope(self):
        """Only existing, explicitly invited users can use signup/reset flows."""
        return "b2b"

    bakeslane_peran_label = fields.Char(string="Peran Aktif", compute="_compute_bakeslane_peran_label", groups="bakeslane_contracts.group_admin")

    @api.depends("groups_id")
    def _compute_bakeslane_peran_label(self):
        if not self._bakeslane_can_read_other_account_details():
            raise AccessError("Detail peran pengguna lain tidak tersedia.")
        now = fields.Datetime.now()
        assignments = self.env["bakeslane.pengguna.peran"].sudo()
        for user in self:
            if not user.active:
                user.bakeslane_peran_label = "Akun nonaktif"
                continue
            roles = assignments.search([("user_id", "=", user.id), ("dibatalkan", "=", False),
                                       ("mulai", "<=", now), "|", ("selesai", "=", False), ("selesai", ">", now)])
            user.bakeslane_peran_label = ", ".join(roles.mapped("group_id.name")) or "Belum ada peran aktif"

    _BAKESLANE_SENSITIVE_FIELDS = frozenset({"login", "email", "active", "groups_id", "api_key_ids", "log_ids", "password", "new_password", "bakeslane_peran_label"})

    def _bakeslane_can_read_other_account_details(self):
        return self.env.su or self.env.user.has_group("base.group_system") or has_effective_role(
            self.env, "bakeslane_contracts.group_admin")

    def _search(self, domain, *args, **kwargs):
        if not self._bakeslane_can_read_other_account_details():
            requested = normalize_domain(domain or [])
            if any(is_leaf(term) and isinstance(term[0], str)
                   and term[0].split(".", 1)[0] in self._BAKESLANE_SENSITIVE_FIELDS
                   for term in requested):
                domain = AND([requested, [("id", "=", self.env.uid)]])
        return super()._search(domain, *args, **kwargs)

    def _read_format(self, fnames, load="_classic_read"):
        if (set(fnames or ()) & self._BAKESLANE_SENSITIVE_FIELDS
                and any(record_id != self.env.uid for record_id in self.ids)
                and not self._bakeslane_can_read_other_account_details()):
            self.env["bakeslane.audit.service"].record_denial("read_account", "res.users")
            raise AccessError("Detail akun pengguna lain tidak tersedia.")
        return super()._read_format(fnames, load=load)

    def _read_group(self, domain, groupby=(), aggregates=(), *args, **kwargs):
        requested = tuple(groupby or ()) + tuple(aggregates or ())
        if (any(item.split(":", 1)[0].split(".", 1)[0] in self._BAKESLANE_SENSITIVE_FIELDS
                for item in requested if isinstance(item, str))
                and not self._bakeslane_can_read_other_account_details()):
            self.env["bakeslane.audit.service"].record_denial("read_account", "res.users")
            raise AccessError("Detail akun pengguna lain tidak tersedia.")
        return super()._read_group(domain, groupby, aggregates, *args, **kwargs)

    def export_data(self, fields_to_export):
        sensitive = any(field.split("/", 1)[0].split(".", 1)[0] in self._BAKESLANE_SENSITIVE_FIELDS
                        for field in fields_to_export)
        if (sensitive and any(record_id != self.env.uid for record_id in self.ids)
                and not self._bakeslane_can_read_other_account_details()):
            self.env["bakeslane.audit.service"].record_denial("export_account", "res.users")
            raise AccessError("Detail akun pengguna lain tidak tersedia.")
        return super().export_data(fields_to_export)

    @api.model_create_multi
    def create(self, vals_list):
        if any("groups_id" in vals for vals in vals_list) and not self.env.su and not self.env.user.has_group("base.group_system"):
            self.env["bakeslane.audit.service"].record_denial("change_groups", "res.users")
            raise AccessError("Perubahan grup harus melalui layanan peran yang berwenang.")
        return super().create(vals_list)

    def write(self, vals):
        if "groups_id" in vals and not self.env.su and not self.env.user.has_group("base.group_system"):
            self.env["bakeslane.audit.service"].record_denial("change_groups", "res.users")
            raise AccessError("Perubahan grup harus melalui layanan peran yang berwenang.")
        return super().write(vals)

    def action_bakeslane_manage(self):
        self.ensure_one()
        service = self.env["bakeslane.access.service"]
        service._check_admin()
        user = service._user(self.id)
        wizard = self.env["bakeslane.account.wizard"].create({
            "user_id": user.id, "nama": user.name, "login": user.login,
            "email": user.email or "", "aktif": user.active, "peran": "staff",
        })
        return {"type": "ir.actions.act_window", "name": "Pengelolaan akun",
                "res_model": "bakeslane.account.wizard", "res_id": wizard.id,
                "view_mode": "form", "target": "new"}

    @classmethod
    def _login(cls, db, login, password, user_agent_env):
        try:
            uid = super()._login(db, login, password, user_agent_env)
        except AccessDenied:
            try:
                with cls.pool.cursor() as audit_cursor:
                    audit_env = api.Environment(audit_cursor, SUPERUSER_ID, {})
                    now = fields.Datetime.now()
                    audit_env["bakeslane.catatan.sistem"].create({
                        "jenis": "audit", "status": "denied", "mulai": now, "selesai": now,
                        "event_code": "AUTH_LOGIN_FAILURE", "action": "login",
                        "object_model": "res.users", "scope": "operational",
                        "payload": {"error_code": "AUTH_DENIED"},
                    })
                    audit_cursor.commit()
            except Exception:
                _logger.error("Bakeslane failed-login audit could not be recorded")
            raise
        try:
            with cls.pool.cursor() as audit_cursor:
                audit_env = api.Environment(audit_cursor, uid, {}, su=True)
                audit_env["bakeslane.audit.service"].log_event(
                    "AUTH_LOGIN_SUCCESS", "login", "res.users", uid, "success")
        except Exception:
            _logger.error("Bakeslane login audit could not be recorded")
        return uid
