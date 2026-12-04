from odoo import api, models
from odoo.exceptions import AccessError, UserError
from odoo.addons.bakeslane_contracts.services.role_guard import require_effective_role

INTERNAL = object()
ROLE_ADMIN = ("bakeslane_contracts.group_admin",)
ROLE_STAFF_OR_ADMIN = ("bakeslane_contracts.group_staff", "bakeslane_contracts.group_admin")
INVENTORY_DOC_TYPES = ("SALDO_AWAL", "PENYESUAIAN", "TRANSFER", "TIDAK_LAYAK")


def internal(env):
    return env.context.get("_inventory_capability") is INTERNAL


def authorize_admin(env, action="manage", object_model="bakeslane.item.persediaan"):
    try:
        require_effective_role(env, ROLE_ADMIN)
    except AccessError:
        env["bakeslane.audit.service"].record_denial(action, object_model)
        raise


def authorize_operator(env, action="operate", object_model="bakeslane.dokumen.stok"):
    try:
        require_effective_role(env, ROLE_STAFF_OR_ADMIN)
    except AccessError:
        env["bakeslane.audit.service"].record_denial(action, object_model)
        raise


def snapshot_values(record, field_names):
    data = {}
    for fname in field_names:
        val = record[fname]
        if hasattr(val, "id"):
            data[fname] = val.id or False
        elif hasattr(val, "isoformat"):
            data[fname] = val.isoformat()
        else:
            data[fname] = val
    return data


class InventoryDraftGuard(models.AbstractModel):
    _name = "bakeslane.inventory.draft.guard"
    _description = "Perlindungan transaksi inventaris"

    def _lock(self):
        if not self.ids:
            return
        self.flush_recordset()
        self.env.cr.execute(
            f'SELECT id FROM "{self._table}" WHERE id IN %s ORDER BY id FOR UPDATE',
            [tuple(sorted(self.ids))],
        )
        self.invalidate_recordset()

    def _protected_fields(self):
        return ()

    def _is_guarded_record(self, rec):
        return True

    def _is_guarded_vals(self, vals):
        return True

    def _check_draft(self):
        authorize_operator(self.env, action="write", object_model=self._name)
        if any(self._is_guarded_record(r) and r.status != "draft" for r in self):
            raise UserError("Dokumen yang sudah diajukan, dibukukan, atau selesai tidak dapat diubah.")

    @api.model_create_multi
    def create(self, vals_list):
        if not internal(self.env):
            guarded = [v for v in vals_list if self._is_guarded_vals(v)]
            if guarded:
                authorize_operator(self.env, action="create", object_model=self._name)
                for vals in guarded:
                    if vals.get("status", "draft") != "draft":
                        raise AccessError("Status dokumen hanya dapat diubah melalui aksi sistem.")
                    if any(k in vals for k in self._protected_fields()):
                        raise AccessError("Field verifikasi diisi otomatis oleh sistem.")
        return super().create(vals_list)

    def write(self, vals):
        if not internal(self.env):
            guarded = self.filtered(self._is_guarded_record)
            if guarded:
                guarded._lock()
                guarded._check_draft()
                if "status" in vals or any(k in vals for k in self._protected_fields()):
                    raise AccessError("Status dan field verifikasi hanya dapat diubah melalui aksi sistem.")
        return super().write(vals)

    def unlink(self):
        if not internal(self.env):
            guarded = self.filtered(self._is_guarded_record)
            if guarded:
                guarded._lock()
                guarded._check_draft()
        return super().unlink()
