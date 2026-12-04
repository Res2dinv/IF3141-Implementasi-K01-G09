from odoo.addons.bakeslane_analytics.services import common as ac
from odoo.addons.bakeslane_contracts.services.role_guard import require_effective_role

OWNER = ac.OWNER
ADMIN = ac.ADMIN
STAFF = ac.STAFF
MANAJEMEN = ac.MANAJEMEN

TZ = ac.TZ
hari_ini_lokal = ac.hari_ini_lokal
rentang_tanggal = ac.rentang_tanggal
hari_tercakup = ac.hari_tercakup
awal_hari_utc = ac.awal_hari_utc
batas_periode_utc = ac.batas_periode_utc
tanggal_lokal = ac.tanggal_lokal

INTERNAL = object()


def internal(env):
    return env.context.get('_planning_capability') is INTERNAL


def wajib_manajemen(env):
    require_effective_role(env, MANAJEMEN)


def catat_audit(env, kode, aksi, record, before=None, after=None, metadata=None):
    env['bakeslane.audit.service'].sudo().log_event(
        kode, aksi, record._name, record.id, 'success',
        before=before or {}, after=after or {}, metadata=metadata or {})
