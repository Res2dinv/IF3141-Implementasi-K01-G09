from odoo import api, models
from odoo.exceptions import AccessError, ValidationError


class NotificationFacade(models.AbstractModel):
    _inherit = "bakeslane.service.akses.audit"

    @api.private
    def terbitkan_notifikasi(self, data):
        'Kontrak M4: terbitkanNotifikasi(data: DataNotifikasi): Notifikasi'
        if not isinstance(data, dict):
            raise ValidationError("Data notifikasi harus berupa objek.")
        service = self.env["bakeslane.notification.service"]
        if data.get("jenis") == "MINIMUM_STOCK":
            identifier = service.notify_minimum_stock(data["item_id"], data["saldo"], data["minimum"], data["waktu"], data["kunci_kondisi"], data.get("context"))
        elif data.get("jenis") == "RECONCILIATION_DISCREPANCY":
            identifier = service.notify_discrepancy(data["temuan_id"], data["waktu"], data["kunci_kondisi"], data.get("context"))
        else:
            raise ValidationError("Jenis notifikasi tidak dikenal.")
        return self.env["bakeslane.notifikasi"].browse(identifier) if identifier else None

    def tandai_dibaca(self, notifikasi, pengguna):
        'Kontrak M4: tandaiDibaca(notifikasi: Notifikasi, pengguna: Pengguna): void'
        notification_id = notifikasi.id if hasattr(notifikasi, "id") else notifikasi
        user_id = pengguna.id if hasattr(pengguna, "id") else pengguna
        if user_id != self.env.uid:
            self.env["bakeslane.audit.service"].record_denial("read_notification", "bakeslane.notifikasi")
            raise AccessError("Pengguna tidak sesuai sesi.")
        recipient = self.env["bakeslane.penerima.notifikasi"].search([("notifikasi_id", "=", notification_id), ("pengguna_id", "=", user_id)], limit=1)
        if not recipient:
            raise AccessError("Notifikasi tidak tersedia untuk pengguna ini.")
        self.env["bakeslane.notification.service"].mark_notification_read(recipient.id, user_id)

    def lihat_notifikasi(self, pengguna):
        'Kontrak M4: lihatNotifikasi(pengguna: Pengguna): List<StatusPenerimaDTO>'
        user_id = pengguna.id if hasattr(pengguna, "id") else pengguna
        if user_id != self.env.uid:
            self.env["bakeslane.audit.service"].record_denial("read_notification", "bakeslane.notifikasi")
            raise AccessError("Pengguna tidak sesuai sesi.")
        if not self.periksa_izin(self.env.user, "lihat_notifikasi"):
            self.env["bakeslane.audit.service"].record_denial("read_notification", "bakeslane.notifikasi")
            raise AccessError("Notifikasi tidak tersedia untuk pengguna ini.")
        return self.env["bakeslane.penerima.notifikasi"].search_read([("pengguna_id", "=", user_id)],
            ["notifikasi_id", "jenis", "waktu", "pesan", "aktif", "dibaca_pada", "status_tindak_lanjut", "diperbarui_pada"])
