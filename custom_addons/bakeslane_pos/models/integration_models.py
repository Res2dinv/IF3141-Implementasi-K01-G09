import json
import re

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from .guards import authorize_admin, authorize_config, internal

POS_SYSTEM_RECORD_TYPES = ("pos_sync", "pos_import", "pos_mapping")

_RAW_SECRET_RE = re.compile(
    r"(?i)(?:"
    r"\bbearer\s+\S+"
    r"|https?://[^/\s:@]+:[^/\s@]+@"
    r"|(?:^|[\s,;&{\"'?])(?:password|passwd|pwd|secret|client_secret|api_key|api-key|apikey|access_token|refresh_token|auth_token|token)\s*[:=]"
    r")"
)


def contains_raw_secret(value):
    if not value or not isinstance(value, str):
        return False
    return bool(_RAW_SECRET_RE.search(value))


def _parse_payload_dict(payload):
    if isinstance(payload, dict):
        return payload
    if isinstance(payload, str):
        try:
            parsed = json.loads(payload)
            return parsed if isinstance(parsed, dict) else {}
        except (TypeError, ValueError):
            return {}
    return {}


class IntegrationSource(models.Model):
    _inherit = "bakeslane.sumber.integrasi"
    _rec_name = "nama"

    @api.model
    def _default_lokasi_id(self):
        Location = self.env["bakeslane.lokasi"].sudo()
        outlet = Location.search(
            [("aktif", "=", True), "|", ("kode", "ilike", "outlet"), ("nama", "ilike", "outlet")],
            order="id asc",
            limit=1,
        )
        if outlet:
            return outlet.id
        return Location.search([("aktif", "=", True)], order="id asc", limit=1).id

    lokasi_id = fields.Many2one(
        "bakeslane.lokasi",
        string="Lokasi Outlet Default",
        ondelete="restrict",
        default=_default_lokasi_id,
    )
    endpoint = fields.Char(string="Endpoint / Jalur Impor")
    jadwal_cron = fields.Char(string="Jadwal Sinkronisasi", default="Setiap 15 menit")
    waktu_sinkron_terakhir = fields.Datetime(string="Sinkronisasi Terakhir", readonly=True)
    status_sinkron_terakhir = fields.Char(string="Status Terakhir", readonly=True)
    simulasi_gagal = fields.Boolean(string="Simulasi Gangguan Koneksi", default=False)

    @api.constrains("konfigurasi_referensi", "endpoint")
    def _check_no_secrets(self):
        for rec in self:
            if contains_raw_secret(rec.konfigurasi_referensi) or contains_raw_secret(rec.endpoint):
                raise ValidationError(
                    "Konfigurasi konektor dan endpoint tidak boleh menyimpan kredensial atau token mentah. "
                    "Gunakan nama referensi variabel lingkungan."
                )

    @api.constrains("jenis_akses")
    def _check_jenis_akses(self):
        for rec in self:
            if rec.jenis_akses not in ("scheduled_import", "api"):
                raise ValidationError("jenis_akses harus bernilai 'scheduled_import' atau 'api'.")

    def _config_snapshot(self):
        self.ensure_one()
        return {
            "kode": self.kode,
            "nama": self.nama,
            "identitas_outlet": self.identitas_outlet,
            "jenis_akses": self.jenis_akses,
            "aktif": self.aktif,
            "lokasi_id": self.lokasi_id.id if self.lokasi_id else False,
            "endpoint": self.endpoint or "",
            "jadwal_cron": self.jadwal_cron or "",
            "konfigurasi_referensi": self.konfigurasi_referensi or "",
            "simulasi_gagal": self.simulasi_gagal,
        }

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su and not internal(self.env):
            authorize_config(self.env)
        records = super().create(vals_list)
        if not self.env.su and not internal(self.env) and not self.env.context.get("_skip_pos_config_audit"):
            audit = self.env["bakeslane.audit.service"].sudo()
            for rec in records:
                audit.log_event(
                    "TECH_POS_CONFIG_UPDATED",
                    "configure",
                    "bakeslane.sumber.integrasi",
                    rec.id,
                    "success",
                    before={},
                    after=rec._config_snapshot(),
                )
        return records

    def write(self, vals):
        audit_needed = (
            not self.env.su
            and not internal(self.env)
            and not self.env.context.get("_skip_pos_config_audit")
        )
        if not self.env.su and not internal(self.env):
            authorize_config(self.env)
        before_map = {rec.id: rec._config_snapshot() for rec in self} if audit_needed else {}
        res = super().write(vals)
        if audit_needed:
            audit = self.env["bakeslane.audit.service"].sudo()
            for rec in self:
                audit.log_event(
                    "TECH_POS_CONFIG_UPDATED",
                    "configure",
                    "bakeslane.sumber.integrasi",
                    rec.id,
                    "success",
                    before=before_map.get(rec.id, {}),
                    after=rec._config_snapshot(),
                )
        return res

    def unlink(self):
        raise AccessError("Konfigurasi sumber integrasi POS tidak dapat dihapus (CR-04).")

    def action_sinkronkan_sekarang(self):
        self.ensure_one()
        authorize_admin(self.env, action="pos_sync_trigger", object_model="bakeslane.sumber.integrasi")
        result = self.env["bakeslane.service.pos"].sinkronkan_penjualan({"sumber_id": self.id})
        if result and getattr(result, "_name", None) == "bakeslane.catatan.sistem" and len(result) == 1:
            return {
                "type": "ir.actions.act_window",
                "name": "Hasil Sinkronisasi POS",
                "res_model": "bakeslane.catatan.sistem",
                "res_id": result.id,
                "view_id": self.env.ref("bakeslane_pos.view_pos_sync_form").id,
                "view_mode": "form",
                "target": "current",
            }
        return {"type": "ir.actions.client", "tag": "reload"}

    def action_buka_impor(self):
        self.ensure_one()
        authorize_admin(self.env, action="pos_import_open", object_model="bakeslane.sumber.integrasi")
        return {
            "type": "ir.actions.act_window",
            "name": "Impor / Sinkronkan Data POS",
            "res_model": "bakeslane.pos.import.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_sumber_id": self.id},
        }


class PosProduct(models.Model):
    _name = "bakeslane.produk.sumber.pos"
    _inherit = ["bakeslane.produk.sumber.pos", "bakeslane.pos.immutable.guard"]
    _rec_name = "nama_sumber"
    _order = "id_produk_eksternal, versi desc"

    def petakan_ke_item(self, item):
        self.ensure_one()
        authorize_admin(self.env, action="pos_map_product", object_model="bakeslane.produk.sumber.pos")
        item_id = item.id if hasattr(item, "id") else int(item)
        if not item_id:
            raise UserError("Item persediaan tujuan pemetaan harus valid.")
        return self.env["bakeslane.service.pos"].petakan_produk(
            {
                "sumber_id": self.sumber_id.id,
                "id_produk_eksternal": self.id_produk_eksternal,
                "nama_sumber": self.nama_sumber,
                "item_id": item_id,
                "data_sumber": self.data_sumber or {},
                "catatan_sistem_id": self.catatan_sistem_id.id if self.catatan_sistem_id else False,
            }
        )

    def action_petakan_item(self):
        self.ensure_one()
        authorize_admin(self.env, action="pos_map_product", object_model="bakeslane.produk.sumber.pos")
        if self.berlaku_sampai:
            raise UserError("Versi pemetaan produk POS yang sudah historis tidak dapat dipetakan ulang.")
        return {
            "type": "ir.actions.act_window",
            "name": "Pemetaan Produk POS ke Item Persediaan",
            "res_model": "bakeslane.pos.mapping.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_produk_sumber_id": self.id,
                "default_item_id": self.item_id.id if self.item_id else False,
            },
        }


class PosTransaction(models.Model):
    _name = "bakeslane.transaksi.pos"
    _inherit = ["bakeslane.transaksi.pos", "bakeslane.pos.immutable.guard"]
    _rec_name = "id_transaksi_eksternal"
    _order = "id desc"


class PosRevision(models.Model):
    _name = "bakeslane.revisi.transaksi.pos"
    _inherit = ["bakeslane.revisi.transaksi.pos", "bakeslane.pos.immutable.guard"]
    _order = "id desc"

    item_ringkas = fields.Char(string="Ringkasan Item", compute="_compute_ringkasan")
    sudah_terpetakan = fields.Boolean(string="Sudah Terpetakan", compute="_compute_ringkasan")

    @api.depends("transaksi_id", "transaksi_id.id_transaksi_eksternal", "nomor_internal")
    def _compute_display_name(self):
        for rev in self:
            trx_code = rev.transaksi_id.id_transaksi_eksternal or "-"
            rev.display_name = f"{trx_code} #v{rev.nomor_internal}"

    @api.depends(
        "detail_ids",
        "detail_ids.nomor_baris",
        "detail_ids.produk_sumber_id",
        "detail_ids.produk_sumber_id.nama_sumber",
        "detail_ids.produk_sumber_id.item_id",
        "detail_ids.produk_sumber_id.item_id.nama",
        "detail_ids.jumlah",
        "detail_ids.id_baris_sumber",
        "detail_ids.data_sumber",
    )
    def _compute_ringkasan(self):
        for rev in self:
            lines = rev.detail_ids.sorted("nomor_baris")
            parts = []
            for line in lines:
                raw_line = _parse_payload_dict(line.data_sumber)
                label = (
                    line.produk_sumber_id.item_id.nama
                    or line.produk_sumber_id.nama_sumber
                    or raw_line.get("nama_sumber")
                    or raw_line.get("id_produk_eksternal")
                    or line.id_baris_sumber
                    or f"Baris {line.nomor_baris}"
                )
                parts.append(f"{label} ({line.jumlah:g})")
            rev.item_ringkas = ", ".join(parts) if parts else "-"
            rev.sudah_terpetakan = bool(lines) and all(
                bool(line.produk_sumber_id and line.produk_sumber_id.item_id) for line in lines
            )

    def siap_diterapkan(self):
        self.ensure_one()
        if self.status_validasi != "valid":
            return False
        if self.status_penerapan_stok not in ("pending", "unapplied", "pending_discrepancy"):
            return False
        if self.transaksi_id.revisi_stok_diterapkan_id == self:
            return False
        if not self.detail_ids:
            return False
        return all(
            d.status_data == "valid"
            and d.produk_sumber_id
            and d.produk_sumber_id.item_id
            and d.produk_sumber_id.item_id.aktif
            and d.jumlah > 0
            for d in self.detail_ids
        )


class PosRevisionLine(models.Model):
    _name = "bakeslane.detail.revisi.pos"
    _inherit = ["bakeslane.detail.revisi.pos", "bakeslane.pos.immutable.guard"]


class StockPosting(models.Model):
    _inherit = "bakeslane.posting.stok"

    _sql_constraints = [
        ('revisi_pos_unique', 'unique(revisi_pos_id)', 'Revisi transaksi POS sudah dibukukan.'),
        ('pengembalian_unique', 'unique(detail_pengembalian_id)', 'Detail pengembalian POS sudah dibukukan.'),
    ]

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su and not internal(self.env) and any(
            v.get("revisi_pos_id") or v.get("detail_pengembalian_id") for v in vals_list
        ):
            raise AccessError("Pembukuan stok POS hanya dapat dibuat melalui layanan POS.")
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.su and not internal(self.env):
            if (
                any(r.revisi_pos_id or r.detail_pengembalian_id for r in self)
                or vals.get("revisi_pos_id")
                or vals.get("detail_pengembalian_id")
            ):
                raise AccessError("Jurnal stok POS bersifat tetap dan tidak dapat diubah.")
        return super().write(vals)

    def unlink(self):
        if any(r.revisi_pos_id or r.detail_pengembalian_id for r in self):
            raise AccessError("Jurnal stok POS bersifat tetap dan tidak dapat dihapus (CR-04).")
        return super().unlink()


class StockMovementLine(models.Model):
    _inherit = "bakeslane.baris.mutasi"

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su and not internal(self.env):
            posting_ids = [v.get("posting_id") for v in vals_list if v.get("posting_id")]
            if posting_ids:
                postings = self.env["bakeslane.posting.stok"].sudo().browse(posting_ids)
                if any(p.revisi_pos_id or p.detail_pengembalian_id for p in postings):
                    raise AccessError("Baris mutasi POS hanya dapat dibuat melalui layanan POS.")
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.su and not internal(self.env):
            if any(r.posting_id.revisi_pos_id or r.posting_id.detail_pengembalian_id for r in self):
                raise AccessError("Baris mutasi POS bersifat tetap dan tidak dapat diubah.")
            if vals.get("posting_id"):
                target = self.env["bakeslane.posting.stok"].sudo().browse(vals["posting_id"])
                if target.revisi_pos_id or target.detail_pengembalian_id:
                    raise AccessError("Baris mutasi tidak dapat dipindahkan ke jurnal POS.")
        return super().write(vals)

    def unlink(self):
        if any(r.posting_id.revisi_pos_id or r.posting_id.detail_pengembalian_id for r in self):
            raise AccessError("Baris mutasi POS bersifat tetap dan tidak dapat dihapus (CR-04).")
        return super().unlink()


class SystemRecord(models.Model):
    _inherit = "bakeslane.catatan.sistem"

    kode_sinkron = fields.Char(string="Kode Sinkronisasi", compute="_compute_pos_sync_summary")
    nama_berkas = fields.Char(string="Nama Berkas", compute="_compute_pos_sync_summary")
    jumlah_sukses = fields.Integer(string="Jumlah Sukses", compute="_compute_pos_sync_summary")
    jumlah_gagal = fields.Integer(string="Jumlah Gagal", compute="_compute_pos_sync_summary")
    jumlah_duplikat = fields.Integer(string="Jumlah Duplikat", compute="_compute_pos_sync_summary")
    jumlah_belum_terpetakan = fields.Integer(string="Belum Terpetakan", compute="_compute_pos_sync_summary")
    ringkasan_gagal = fields.Text(string="Ringkasan Gagal / Belum Terpetakan", compute="_compute_pos_sync_summary")
    status_sync_label = fields.Char(string="Status Sinkronisasi", compute="_compute_pos_sync_summary")

    @api.depends("payload", "status", "jenis")
    def _compute_pos_sync_summary(self):
        status_map = {
            "success": "Berhasil",
            "partial": "Sebagian Berhasil",
            "failed": "Gagal",
            "failure": "Gagal",
            "running": "Sedang Berjalan",
        }
        for rec in self:
            data = _parse_payload_dict(rec.payload)
            failed_rows = data.get("failed_rows") if isinstance(data.get("failed_rows"), list) else []
            unmapped_skus = data.get("unmapped_skus") if isinstance(data.get("unmapped_skus"), list) else []

            rec.kode_sinkron = data.get("kode_sinkron") or data.get("kode") or (f"SYNC-{rec.id}" if rec.id else "")
            rec.nama_berkas = data.get("nama_berkas") or data.get("file_name") or "-"
            rec.jumlah_sukses = int(data.get("jumlah_sukses", data.get("success_count", 0)) or 0)
            rec.jumlah_gagal = int(
                data.get("jumlah_gagal", data.get("failed_count", len(failed_rows))) or 0
            )
            rec.jumlah_duplikat = int(data.get("jumlah_duplikat", data.get("duplicate_count", 0)) or 0)
            rec.jumlah_belum_terpetakan = int(
                data.get("jumlah_belum_terpetakan", data.get("unmapped_count", len(unmapped_skus))) or 0
            )

            lines = []
            if data.get("error_message"):
                lines.append(str(data["error_message"]))
            for row in failed_rows:
                if isinstance(row, dict):
                    row_ref = row.get("id_transaksi_eksternal") or row.get("row") or row.get("baris") or "-"
                    reason = row.get("reason") or row.get("error") or json.dumps(row, ensure_ascii=False)
                    lines.append(f"[{row_ref}] {reason}")
                else:
                    lines.append(str(row))
            if unmapped_skus:
                lines.append("SKU belum terpetakan: " + ", ".join(str(sku) for sku in unmapped_skus))
            rec.ringkasan_gagal = "\n".join(lines)
            rec.status_sync_label = status_map.get(rec.status, rec.status or "")

    def write(self, vals):
        if not self.env.su and not internal(self.env):
            if (
                any(r.jenis in POS_SYSTEM_RECORD_TYPES for r in self)
                or vals.get("jenis") in POS_SYSTEM_RECORD_TYPES
            ):
                raise AccessError("Catatan sinkronisasi POS bersifat tetap dan tidak dapat diubah.")
        return super().write(vals)

    def unlink(self):
        if not self.env.su and not internal(self.env):
            if any(r.jenis in POS_SYSTEM_RECORD_TYPES for r in self):
                raise AccessError("Catatan sinkronisasi POS bersifat tetap dan tidak dapat dihapus (CR-04).")
        return super().unlink()


class Discrepancy(models.Model):
    _name = "bakeslane.temuan.selisih"
    _inherit = ["bakeslane.temuan.selisih", "bakeslane.pos.immutable.guard"]
    _rec_name = "kode"
    _order = "waktu_acuan desc, id desc"

    kode = fields.Char(string="Kode Temuan", readonly=True, copy=False, index=True)
    tindak_lanjut_ids = fields.One2many(
        "bakeslane.tindak.lanjut",
        "temuan_id",
        string="Riwayat Tindak Lanjut",
    )
    petugas_terakhir_id = fields.Many2one(
        "res.users",
        string="Petugas Terakhir",
        compute="_compute_petugas_terakhir",
    )
    ringkasan_perbandingan = fields.Text(
        string="Ringkasan Perbandingan POS vs Stok",
        compute="_compute_ringkasan_perbandingan",
    )

    @api.model_create_multi
    def create(self, vals_list):
        seq = self.env["ir.sequence"].sudo()
        for vals in vals_list:
            if not vals.get("kode"):
                vals["kode"] = seq.next_by_code("bakeslane.temuan.selisih") or "REK/NEW"
        return super().create(vals_list)

    @api.depends("tindak_lanjut_ids", "tindak_lanjut_ids.pengguna_id", "tindak_lanjut_ids.waktu")
    def _compute_petugas_terakhir(self):
        for rec in self:
            latest = rec.tindak_lanjut_ids.sorted(
                key=lambda r: (r.waktu or fields.Datetime.now(), r.id),
                reverse=True,
            )[:1]
            rec.petugas_terakhir_id = latest.pengguna_id

    @api.depends(
        "transaksi_pos_id",
        "transaksi_pos_id.id_transaksi_eksternal",
        "transaksi_pos_id.revisi_ids",
        "transaksi_pos_id.revisi_sumber_berlaku_id",
        "transaksi_pos_id.revisi_stok_diterapkan_id",
        "item_id",
        "lokasi_id",
        "nilai_sumber",
        "nilai_pembanding",
        "selisih",
    )
    def _compute_ringkasan_perbandingan(self):
        Posting = self.env["bakeslane.posting.stok"].sudo()
        for rec in self:
            lines = [
                f"Item: {rec.item_id.nama or '-'} | Lokasi: {rec.lokasi_id.nama or '-'}",
                f"Nilai Majoo POS: {rec.nilai_sumber:g} | Nilai Sistem: {rec.nilai_pembanding:g} | Selisih: {rec.selisih:g}",
            ]
            trx = rec.transaksi_pos_id
            if trx:
                lines.append(f"Transaksi POS: {trx.id_transaksi_eksternal}")
                active_rev = trx.revisi_sumber_berlaku_id or trx.revisi_ids.sorted("nomor_internal", reverse=True)[:1]
                if active_rev:
                    lines.append(
                        f"  Revisi #{active_rev.nomor_internal} ({active_rev.status_sumber} / "
                        f"{active_rev.status_validasi} / {active_rev.status_penerapan_stok}):"
                    )
                    for det in active_rev.detail_ids.sorted("nomor_baris"):
                        item_name = det.produk_sumber_id.item_id.nama or det.produk_sumber_id.nama_sumber or "-"
                        lines.append(f"    - {item_name}: {det.jumlah:g} ({det.status_data})")
                postings = Posting.search([("revisi_pos_id", "in", trx.revisi_ids.ids)], order="id asc")
                if postings:
                    lines.append("Pembukuan Stok Terkait:")
                    for post in postings:
                        lines.append(f"  Posting #{post.id} (Revisi #{post.revisi_pos_id.nomor_internal}):")
                        for move in post.baris_ids.sorted("nomor_baris"):
                            lot_label = f" [Lot {move.lot_id.kode}]" if move.lot_id else ""
                            lines.append(
                                f"    - {move.item_id.nama} @ {move.lokasi_id.nama}{lot_label}: "
                                f"{move.jumlah_bertanda:+g} ({move.metode_alokasi or '-'})"
                            )
                else:
                    lines.append("Pembukuan Stok Terkait: Belum ada PostingStok.")
            rec.ringkasan_perbandingan = "\n".join(lines)

    def action_buka_tindak_lanjut(self):
        self.ensure_one()
        authorize_admin(
            self.env,
            action="pos_discrepancy_followup_open",
            object_model="bakeslane.temuan.selisih",
        )
        return {
            "type": "ir.actions.act_window",
            "name": "Tindak Lanjut Selisih Rekonsiliasi",
            "res_model": "bakeslane.pos.followup.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_temuan_id": self.id,
                "default_status_sesudah": "resolved" if self.status == "in_progress" else "in_progress",
            },
        }


class FollowUp(models.Model):
    _name = "bakeslane.tindak.lanjut"
    _inherit = ["bakeslane.tindak.lanjut", "bakeslane.pos.immutable.guard"]
    _order = "waktu desc, id desc"


class PosReturnLine(models.Model):
    _inherit = "bakeslane.detail.pengembalian.pos"

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su and not internal(self.env):
            authorize_admin(
                self.env,
                action="pos_return_line",
                object_model="bakeslane.detail.pengembalian.pos",
            )
            Doc = self.env["bakeslane.dokumen.stok"].sudo()
            doc_ids = [vals.get("dokumen_id") for vals in vals_list]
            if any(not doc_id for doc_id in doc_ids):
                raise UserError("Detail pengembalian POS harus terhubung ke dokumen stok retur.")
            docs_by_id = {d.id: d for d in Doc.browse(doc_ids).exists()}
            for doc_id in doc_ids:
                doc = docs_by_id.get(doc_id)
                if not doc:
                    raise UserError("Dokumen stok retur tidak ditemukan.")
                if doc.jenis != "RETUR_PENJUALAN":
                    raise UserError("Detail pengembalian POS hanya dapat dibuat pada dokumen berjenis RETUR_PENJUALAN.")
                if doc.status != "draft":
                    raise AccessError("Detail pengembalian POS hanya dapat ditambahkan saat dokumen berstatus draft.")
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.su and not internal(self.env):
            authorize_admin(
                self.env,
                action="pos_return_line",
                object_model="bakeslane.detail.pengembalian.pos",
            )
            if "dokumen_id" in vals:
                for rec in self:
                    if vals["dokumen_id"] != rec.dokumen_id.id:
                        raise AccessError("Dokumen induk detail pengembalian POS tidak dapat diubah.")
            if any(r.dokumen_id.status != "draft" for r in self):
                raise AccessError("Detail pengembalian POS pada dokumen non-draft tidak dapat diubah.")
        return super().write(vals)

    def unlink(self):
        if not self.env.su and not internal(self.env):
            authorize_admin(
                self.env,
                action="pos_return_line",
                object_model="bakeslane.detail.pengembalian.pos",
            )
            if any(r.dokumen_id.status != "draft" for r in self):
                raise AccessError("Detail pengembalian POS pada dokumen yang sudah diverifikasi atau non-draft tidak dapat dihapus.")
        return super().unlink()


class ReturnAllocation(models.Model):
    _name = "bakeslane.alokasi.pengembalian"
    _inherit = ["bakeslane.alokasi.pengembalian", "bakeslane.pos.immutable.guard"]
