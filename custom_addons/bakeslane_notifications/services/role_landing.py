from odoo import api, fields, models


class RoleLandingService(models.AbstractModel):
    _inherit = "bakeslane.access.service"

    @api.model
    def _sync_user(self, user):
        super()._sync_user(user)
        now = fields.Datetime.now()
        assignments = self.env["bakeslane.pengguna.peran"].sudo().search([
            ("user_id", "=", user.id), ("dibatalkan", "=", False), ("mulai", "<=", now),
            "|", ("selesai", "=", False), ("selesai", ">", now)])
        group_ids = set(assignments.mapped("group_id").filtered("bakeslane_aktif").ids) if user.active else set()
        choices = (
            ("bakeslane_contracts.group_admin", "bakeslane_notifications.dashboard_action"),
            ("bakeslane_contracts.group_owner", "bakeslane_access.landing_action"),
            ("bakeslane_contracts.group_staff", "bakeslane_access.landing_action"),
            ("bakeslane_contracts.group_developer", "bakeslane_audit.audit_action"),
        )
        action = False
        for group_xmlid, action_xmlid in choices:
            if self.env.ref(group_xmlid).id in group_ids:
                action = self.env.ref(action_xmlid, raise_if_not_found=False)
                break
        if action and user.action_id != action:
            user.sudo().write({"action_id": action.id})
        elif not action and user.action_id:
            owned_actions = {record.id for _, xmlid in choices
                             if (record := self.env.ref(xmlid, raise_if_not_found=False))}
            if user.action_id.id in owned_actions:
                user.sudo().write({"action_id": False})
