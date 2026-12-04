"""Internal capability cannot be supplied as a JSON/RPC context value."""
from odoo import api, models
from odoo.exceptions import AccessError, UserError
from odoo.addons.bakeslane_contracts.services.role_guard import require_effective_role

INTERNAL = object()
ROLES = ('bakeslane_contracts.group_staff', 'bakeslane_contracts.group_admin')


def internal(env):
    return env.context.get('_production_capability') is INTERNAL


def authorize(env):
    require_effective_role(env, ROLES)


class DraftGuard(models.AbstractModel):
    _name = 'bakeslane.production.draft.guard'
    _description = 'Perlindungan transaksi produksi'

    def _lock(self):
        self.flush_recordset()
        # Identifiers come exclusively from ORM model metadata.
        self.env.cr.execute(f'SELECT id FROM "{self._table}" WHERE id IN %s ORDER BY id FOR UPDATE',
                            [tuple(self.ids)])
        self.invalidate_recordset()

    def _check_draft(self):
        authorize(self.env)
        if self and any(r.status != 'draft' for r in self):
            raise UserError('Transaksi yang sudah dibukukan atau dibatalkan tidak dapat diubah. Koreksi dilakukan melalui dokumen PENYESUAIAN.')

    @api.model_create_multi
    def create(self, vals_list):
        authorize(self.env)
        if not internal(self.env):
            for vals in vals_list:
                if vals.get('status', 'draft') != 'draft':
                    raise AccessError('Status hanya dapat diubah melalui tombol transaksi.')
                if any(k in vals for k in self._protected_fields()):
                    raise AccessError('Informasi pembukuan diisi oleh sistem.')
        return super().create(vals_list)

    def _protected_fields(self):
        return ()

    def write(self, vals):
        if not internal(self.env):
            self._lock()
            self._check_draft()
            if 'status' in vals or any(k in vals for k in self._protected_fields()):
                raise AccessError('Informasi pembukuan hanya dapat diubah oleh sistem.')
        return super().write(vals)

    def unlink(self):
        self._lock()
        self._check_draft()
        return super().unlink()


class ChildGuard(models.AbstractModel):
    _name = 'bakeslane.production.child.guard'
    _description = 'Perlindungan detail produksi'
    _parent_field = 'batch_id'

    @api.model_create_multi
    def create(self, vals_list):
        if not internal(self.env):
            authorize(self.env)
            for vals in vals_list:
                parent = self.env[self._fields[self._parent_field].comodel_name].browse(vals.get(self._parent_field)).exists()
                if not parent:
                    raise UserError('Transaksi induk wajib diisi.')
                parent._lock()
                parent._check_draft()
        return super().create(vals_list)

    def write(self, vals):
        if not internal(self.env):
            if self._parent_field in vals:
                raise AccessError('Detail tidak dapat dipindahkan ke transaksi lain.')
            parent = self.mapped(self._parent_field)
            parent._lock()
            parent._check_draft()
        return super().write(vals)

    def unlink(self):
        if not internal(self.env):
            parent = self.mapped(self._parent_field)
            parent._lock()
            parent._check_draft()
        return super().unlink()
