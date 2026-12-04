from odoo import api, models
from odoo.exceptions import AccessError

from odoo.addons.bakeslane_contracts.services.role_guard import require_effective_role

INTERNAL = object()
ADMIN_ROLES = ("bakeslane_contracts.group_admin",)
CONFIG_ROLES = ("bakeslane_contracts.group_developer", "bakeslane_contracts.group_admin")


def internal(env):
    return env.context.get("_pos_capability") is INTERNAL


def _authorize_roles(env, roles, action, object_model):
    try:
        require_effective_role(env, roles)
    except AccessError:
        env["bakeslane.audit.service"].record_denial(action, object_model)
        raise


def authorize_admin(env, action="pos_access", object_model="bakeslane.transaksi.pos"):
    _authorize_roles(env, ADMIN_ROLES, action, object_model)


def authorize_config(env, action="pos_config", object_model="bakeslane.sumber.integrasi"):
    _authorize_roles(env, CONFIG_ROLES, action, object_model)


class PosImmutableGuard(models.AbstractModel):
    _name = "bakeslane.pos.immutable.guard"
    _description = "Perlindungan immutabilitas data integrasi POS"

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su and not internal(self.env):
            raise AccessError("Rekaman integrasi POS hanya dapat dibuat melalui layanan sinkronisasi.")
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.su and not internal(self.env):
            raise AccessError("Rekaman integrasi POS tidak dapat diubah secara langsung.")
        return super().write(vals)

    def unlink(self):
        raise AccessError("Rekaman integrasi dan rekonsiliasi POS bersifat tetap dan tidak dapat dihapus (CR-04).")
