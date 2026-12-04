from odoo import fields
from odoo.exceptions import AccessError


def has_effective_role(env, xmlid):
    if env.su:
        return True
    user = env.user
    if not user.active or not user.has_group(xmlid):
        return False
    group = env.ref(xmlid)
    if not group.sudo().bakeslane_aktif:
        return False
    now = fields.Datetime.now()
    return bool(env["bakeslane.pengguna.peran"].sudo().search_count([
        ("user_id", "=", user.id), ("group_id", "=", group.id), ("dibatalkan", "=", False), ("mulai", "<=", now),
        "|", ("selesai", "=", False), ("selesai", ">", now),
    ]))


def require_effective_role(env, role_xmlids):
    """Enforce assignment windows even when a session still holds an old group."""
    if any(has_effective_role(env, xmlid) for xmlid in role_xmlids):
        return
    raise AccessError("Peran yang berlaku tidak mengizinkan akses ini.")
