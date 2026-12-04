import logging
import re

from odoo import api, fields, models
from odoo.api import SUPERUSER_ID
from odoo.exceptions import AccessError, ValidationError


SECRET = re.compile(r"password|passwd|secret|token|cookie|authorization|credential|api.?key|hash", re.I)
SAFE_CODES = re.compile(r"^[A-Za-z0-9_.:-]{1,100}$")
_logger = logging.getLogger(__name__)


def sanitize(value, depth=0):
    if depth > 5:
        return "[TRUNCATED]"
    if isinstance(value, dict):
        return {str(k)[:100]: "[REDACTED]" if SECRET.search(str(k)) else sanitize(v, depth + 1)
                for k, v in list(value.items())[:100]}
    if isinstance(value, list):
        return [sanitize(v, depth + 1) for v in value[:100]]
    if isinstance(value, str):
        return "[REDACTED]" if SECRET.search(value) else value[:500]
    if value is None or isinstance(value, (int, float, bool)):
        return value
    return "[UNSUPPORTED]"


class AuditService(models.AbstractModel):
    _name = "bakeslane.audit.service"
    _description = "Layanan audit Bakeslane"

    @api.private
    def record_denial(self, action, object_model):
        """Record a denied operation in a transaction independent of the caller."""
        self._record_failure("ACCESS_DENIED", action, object_model, "denied", "ACCESS_DENIED")

    @api.private
    def record_failure(self, event_code, action, object_model, error_code):
        """Persist a sanitized failure when the caller's transaction will roll back."""
        if not self.env.su:
            raise AccessError("Pencatatan galat hanya untuk layanan internal yang berwenang.")
        self._record_failure(event_code, action, object_model, "failure", error_code)

    def _record_failure(self, event_code, action, object_model, result, error_code):
        if not all(isinstance(v, str) and SAFE_CODES.fullmatch(v) and not SECRET.search(v)
                   for v in (action, object_model)):
            raise ValidationError("Kode penolakan tidak valid.")
        if not all(isinstance(v, str) and SAFE_CODES.fullmatch(v) and not SECRET.search(v)
                   for v in (event_code, error_code)):
            raise ValidationError("Kode galat tidak valid.")
        try:
            with self.env.registry.cursor() as cursor:
                env = api.Environment(cursor, SUPERUSER_ID, {})
                now = fields.Datetime.now()
                env["bakeslane.catatan.sistem"].create({
                    "jenis": "audit", "status": result, "pengguna_id": self.env.uid,
                    "mulai": now, "selesai": now, "event_code": event_code,
                    "action": action, "object_model": object_model,
                    "scope": "technical" if event_code.startswith("TECH_") else "operational",
                    "payload": {"error_code": error_code},
                })
                cursor.commit()
        except Exception:
            _logger.error("Bakeslane failure audit could not be recorded")

    @api.model
    def log_event(self, event_code, action, object_model, object_id, result,
                  before=None, after=None, error_code=None, metadata=None, correlation_id=None):
        if not self.env.su:
            raise AccessError("Pencatatan audit hanya untuk layanan internal yang berwenang.")
        if not all(isinstance(v, str) and SAFE_CODES.fullmatch(v) and not SECRET.search(v)
                   for v in (event_code, action, object_model)):
            raise ValidationError("Kode peristiwa audit tidak valid.")
        if result not in ("success", "failure", "denied"):
            raise ValidationError("Status audit tidak valid.")
        if object_id is not None and (not isinstance(object_id, int) or isinstance(object_id, bool) or object_id <= 0):
            raise ValidationError("ID objek audit tidak valid.")
        if any(v is not None and not isinstance(v, dict) for v in (before, after, metadata)):
            raise ValidationError("Snapshot audit harus berupa objek.")
        now = fields.Datetime.now()
        payload = sanitize({"before": before or {}, "after": after or {}, "metadata": metadata or {},
                            "error_code": error_code, "correlation_id": correlation_id})
        record = self.env["bakeslane.catatan.sistem"].create({
            "jenis": "audit", "status": result, "pengguna_id": self.env.uid,
            "mulai": now, "selesai": now, "event_code": event_code,
            "action": action, "object_model": object_model, "object_id": object_id or False,
            "scope": "technical" if event_code.startswith("TECH_") else "operational", "payload": payload,
        })
        return record.id
