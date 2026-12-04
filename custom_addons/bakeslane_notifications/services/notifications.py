import math
import re

from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError


KEY_PATTERN = re.compile(r"^[A-Za-z0-9:_-]{1,160}$")
SECRET_PATTERN = re.compile(r"password|passwd|secret|token|cookie|authorization|credential|api.?key", re.I)


class NotificationService(models.AbstractModel):
    _name = "bakeslane.notification.service"
    _description = "Layanan notifikasi Bakeslane"

    @api.model
    def _check_publisher(self):
        if not self.env.su:
            raise AccessError("Penerbitan notifikasi hanya untuk layanan internal yang berwenang.")

    @api.model
    def _lock(self, condition_key):
        if not isinstance(condition_key, str) or not KEY_PATTERN.fullmatch(condition_key):
            raise ValidationError("Kunci kondisi tidak valid.")
        self.env.cr.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", [condition_key])

    @api.model
    def _context_description(self, context):
        if context is None:
            return ""
        if not isinstance(context, dict):
            raise ValidationError("Konteks notifikasi harus berupa objek.")
        labels = {"reference": "referensi", "severity": "tingkat", "location": "lokasi"}
        parts = []
        for key, label in labels.items():
            value = context.get(key)
            if value is None:
                continue
            if not isinstance(value, (str, int, float)) or isinstance(value, bool):
                raise ValidationError("Konteks notifikasi tidak valid.")
            text = str(value).strip()[:120]
            if SECRET_PATTERN.search(text):
                raise ValidationError("Konteks notifikasi tidak boleh berisi kredensial.")
            if text:
                parts.append("%s: %s" % (label, text))
        return "; ".join(parts)

    @api.model
    def notify_minimum_stock(self, item_id, usable_balance, minimum_balance, occurrence_at, condition_key, context=None):
        self._check_publisher()
        if minimum_balance is None:
            self._resolve_stock_condition(item_id, condition_key)
            return None
        if any(isinstance(x, bool) or not isinstance(x, (float, int)) or not math.isfinite(x)
               for x in (usable_balance, minimum_balance)):
            raise ValidationError("Saldo dan batas minimum harus berupa angka yang valid.")
        item = self.env["bakeslane.item.persediaan"].browse(item_id).exists()
        if not item or not item.aktif:
            raise ValidationError("Item persediaan tidak tersedia.")
        if abs(item.batas_minimum - minimum_balance) > 0.000001:
            raise ValidationError("Batas minimum tidak sesuai konfigurasi item.")
        if usable_balance > minimum_balance:
            self._resolve_stock_condition(item.id, condition_key)
            return None
        detail = self._context_description(context)
        return self._publish(condition_key, "MINIMUM_STOCK", occurrence_at,
                             "Stok %s: %s, batas minimum %s. %s" % (item.nama, usable_balance, minimum_balance, detail),
                             item_id=item.id)

    @api.model
    def _resolve_stock_condition(self, item_id, condition_key):
        self._lock(condition_key)
        notification = self.env["bakeslane.notifikasi"].search([
            ("kunci_kondisi", "=", condition_key), ("aktif", "=", True)], limit=1)
        if notification:
            if notification.jenis != "MINIMUM_STOCK" or notification.item_id.id != item_id:
                raise ValidationError("Kunci kondisi sudah digunakan untuk sumber berbeda.")
            notification.write({"aktif": False})
            self.env["bakeslane.audit.service"].sudo().log_event(
                "NOTIFICATION_RESOLVED", "resolve", "bakeslane.notifikasi", notification.id, "success",
                after={"aktif": False})

    @api.model
    def notify_discrepancy(self, discrepancy_id, occurrence_at, condition_key, context=None):
        self._check_publisher()
        discrepancy = self.env["bakeslane.temuan.selisih"].browse(discrepancy_id).exists()
        if not discrepancy or discrepancy.status not in ("open", "unresolved"):
            raise ValidationError("Temuan selisih harus ada dan berstatus terbuka.")
        item_name = discrepancy.item_id.nama if discrepancy.item_id else "Item tidak ditentukan"
        detail = self._context_description(context)
        return self._publish(condition_key, "RECONCILIATION_DISCREPANCY", occurrence_at,
                             "%s — selisih %s. %s %s" % (item_name, discrepancy.selisih, discrepancy.uraian, detail),
                             temuan_id=discrepancy.id)

    @api.model
    def _publish(self, condition_key, kind, occurrence_at, message, item_id=False, temuan_id=False):
        self._lock(condition_key)
        model = self.env["bakeslane.notifikasi"].with_context(active_test=False)
        existing = model.search([("kunci_kondisi", "=", condition_key), ("aktif", "=", True)], limit=1)
        if existing:
            if existing.jenis != kind or existing.item_id.id != (item_id or False) or existing.temuan_id.id != (temuan_id or False):
                raise ValidationError("Kunci kondisi sudah digunakan untuk sumber berbeda.")
            existing.write({"pesan": message[:1000]})
            self._sync_recipients(existing)
            return existing.id
        last = model.search([("kunci_kondisi", "=", condition_key)], order="nomor_episode desc", limit=1)
        if last and (last.jenis != kind or last.item_id.id != (item_id or False) or last.temuan_id.id != (temuan_id or False)):
            raise ValidationError("Kunci kondisi sudah digunakan untuk sumber berbeda.")
        next_episode = (last.nomor_episode or 0) + 1
        notification = model.create({"kunci_kondisi": condition_key, "nomor_episode": next_episode,
                                     "jenis": kind, "waktu": occurrence_at or fields.Datetime.now(),
                                     "pesan": message[:1000], "item_id": item_id, "temuan_id": temuan_id})
        self._sync_recipients(notification)
        self.env["bakeslane.audit.service"].sudo().log_event(
            "NOTIFICATION_PUBLISHED", "create", "bakeslane.notifikasi", notification.id, "success",
            after={"jenis": kind, "nomor_episode": next_episode})
        return notification.id

    @api.model
    def _sync_recipients(self, notification):
        admin_group = self.env.ref("bakeslane_contracts.group_admin")
        if not admin_group.sudo().bakeslane_aktif:
            return
        now = fields.Datetime.now()
        assignments = self.env["bakeslane.pengguna.peran"].search([
            ("group_id", "=", admin_group.id), ("dibatalkan", "=", False), ("mulai", "<=", now),
            "|", ("selesai", "=", False), ("selesai", ">", now)])
        recipients = assignments.mapped("user_id").filtered(lambda user: user.active and user.has_group("bakeslane_contracts.group_admin"))
        existing_ids = set(notification.penerima_ids.mapped("pengguna_id").ids)
        recipients = recipients.filtered(lambda user: user.id not in existing_ids)
        if recipients:
            self.env["bakeslane.penerima.notifikasi"].create([
                {"notifikasi_id": notification.id, "pengguna_id": user.id,
                 "status_tindak_lanjut": "belum_ditindaklanjuti", "diperbarui_pada": fields.Datetime.now()}
                for user in recipients
            ])

    @api.model
    def resolve_condition(self, condition_key, resolved_at=None):
        self._check_publisher()
        self._lock(condition_key)
        notification = self.env["bakeslane.notifikasi"].search([("kunci_kondisi", "=", condition_key), ("aktif", "=", True)], limit=1)
        if not notification:
            return False
        notification.write({"aktif": False})
        self.env["bakeslane.audit.service"].sudo().log_event(
            "NOTIFICATION_RESOLVED", "resolve", "bakeslane.notifikasi", notification.id, "success",
            after={"aktif": False})
        return True

    @api.model
    def mark_notification_read(self, recipient_row_id, acting_user_id=None):
        if acting_user_id is not None and acting_user_id != self.env.uid:
            raise AccessError("Identitas pengguna tidak sesuai sesi.")
        recipient = self.env["bakeslane.penerima.notifikasi"].browse(recipient_row_id).exists()
        if not self.env["bakeslane.service.akses.audit"].periksa_izin(self.env.user, "lihat_notifikasi") or not recipient or recipient.pengguna_id.id != self.env.uid:
            self.env["bakeslane.audit.service"].record_denial("mark_read", "bakeslane.notifikasi")
            raise AccessError("Notifikasi tidak tersedia untuk pengguna ini.")
        if not recipient.dibaca_pada:
            now = fields.Datetime.now()
            recipient.sudo().write({"dibaca_pada": now, "diperbarui_pada": now})
            self.env["bakeslane.audit.service"].sudo().log_event(
                "NOTIFICATION_READ", "write", "bakeslane.penerima.notifikasi", recipient.id,
                "success", after={"dibaca_pada": str(now)})
