from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.addons.bakeslane_contracts.services.role_guard import require_effective_role


class Notification(models.Model):
    _inherit = "bakeslane.notifikasi"

    def _search(self, *args, **kwargs):
        require_effective_role(self.env, ("bakeslane_contracts.group_admin",))
        return super()._search(*args, **kwargs)

    def read(self, *args, **kwargs):
        require_effective_role(self.env, ("bakeslane_contracts.group_admin",))
        return super().read(*args, **kwargs)

    def _read_format(self, fnames, load="_classic_read"):
        require_effective_role(self.env, ("bakeslane_contracts.group_admin",))
        return super()._read_format(fnames, load=load)


class NotificationRecipient(models.Model):
    _inherit = "bakeslane.penerima.notifikasi"

    pesan = fields.Text(related="notifikasi_id.pesan", readonly=True)
    waktu = fields.Datetime(related="notifikasi_id.waktu", readonly=True)
    jenis = fields.Char(related="notifikasi_id.jenis", readonly=True)
    aktif = fields.Boolean(related="notifikasi_id.aktif", readonly=True)
    jenis_label = fields.Char(compute="_compute_labels", string="Jenis")
    status_label = fields.Char(compute="_compute_labels", string="Tindak Lanjut")

    @api.depends("jenis", "status_tindak_lanjut")
    def _compute_labels(self):
        kinds = {"MINIMUM_STOCK": "Stok minimum", "RECONCILIATION_DISCREPANCY": "Selisih persediaan"}
        statuses = {"belum_ditindaklanjuti": "Belum ditindaklanjuti", "ditindaklanjuti": "Ditindaklanjuti"}
        for record in self:
            record.jenis_label = kinds.get(record.jenis, record.jenis or "")
            record.status_label = statuses.get(record.status_tindak_lanjut, record.status_tindak_lanjut or "")

    def _search(self, *args, **kwargs):
        require_effective_role(self.env, ("bakeslane_contracts.group_admin",))
        return super()._search(*args, **kwargs)

    def read(self, *args, **kwargs):
        require_effective_role(self.env, ("bakeslane_contracts.group_admin",))
        return super().read(*args, **kwargs)

    def _read_format(self, fnames, load="_classic_read"):
        require_effective_role(self.env, ("bakeslane_contracts.group_admin",))
        return super()._read_format(fnames, load=load)

    def action_mark_read(self):
        self.ensure_one()
        self.env["bakeslane.notification.service"].mark_notification_read(self.id)
        return {"type": "ir.actions.client", "tag": "reload"}

    def action_mark_followed_up(self):
        self.ensure_one()
        require_effective_role(self.env, ("bakeslane_contracts.group_admin",))
        if self.pengguna_id.id != self.env.uid:
            raise AccessError("Status hanya dapat diubah oleh penerima notifikasi.")
        if self.status_tindak_lanjut == "ditindaklanjuti":
            return {"type": "ir.actions.client", "tag": "reload"}
        before = self.status_tindak_lanjut
        self.sudo().write({"status_tindak_lanjut": "ditindaklanjuti", "diperbarui_pada": fields.Datetime.now()})
        self.env["bakeslane.audit.service"].sudo().log_event(
            "NOTIFICATION_FOLLOWED_UP", "write", "bakeslane.penerima.notifikasi", self.id, "success",
            before={"status_tindak_lanjut": before}, after={"status_tindak_lanjut": self.status_tindak_lanjut})
        return {"type": "ir.actions.client", "tag": "reload"}

    def action_open_source(self):
        self.ensure_one()
        try:
            require_effective_role(self.env, ("bakeslane_contracts.group_admin",))
            self.check_access_rights("read")
            self.check_access_rule("read")
            if self.pengguna_id.id != self.env.uid:
                raise AccessError("Notifikasi tidak tersedia untuk pengguna ini.")

            notification = self.notifikasi_id
            if notification.jenis == "RECONCILIATION_DISCREPANCY" and notification.temuan_id:
                view = self.env.ref("bakeslane_pos.view_temuan_selisih_form", raise_if_not_found=False)
                if view:
                    notification.temuan_id.check_access_rights("read")
                    notification.temuan_id.check_access_rule("read")
                    return {
                        "type": "ir.actions.act_window", "name": "Selisih Rekonsiliasi",
                        "res_model": "bakeslane.temuan.selisih", "res_id": notification.temuan_id.id,
                        "views": [(view.id, "form")], "target": "current",
                    }
            if notification.jenis == "MINIMUM_STOCK" and notification.item_id:
                view = self.env.ref("bakeslane_inventory.view_saldo_stok_pivot", raise_if_not_found=False)
                if view:
                    notification.item_id.check_access_rights("read")
                    notification.item_id.check_access_rule("read")
                    self.env["bakeslane.baris.mutasi"].check_access_rights("read")
                    self.env["bakeslane.baris.mutasi"].check_access_rule("read")
                    return {
                        "type": "ir.actions.act_window", "name": "Saldo Stok",
                        "res_model": "bakeslane.baris.mutasi", "domain": [("item_id", "=", notification.item_id.id)],
                        "views": [(view.id, "pivot")], "target": "current",
                    }
        except AccessError:
            self.env["bakeslane.audit.service"].record_denial("open_notification_source", self._name)
            raise
        raise UserError("Detail sumber notifikasi tidak tersedia.")
