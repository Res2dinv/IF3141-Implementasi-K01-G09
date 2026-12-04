import math

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from .guards import INTERNAL, INVENTORY_DOC_TYPES, authorize_admin, authorize_operator, internal


class StockDocument(models.Model):
    _name = "bakeslane.dokumen.stok"
    _inherit = ["bakeslane.dokumen.stok", "bakeslane.inventory.draft.guard"]
    _rec_name = "nomor"
    _order = "waktu_acuan desc, id desc"

    nomor = fields.Char(
        string="Nomor Dokumen",
        default=lambda s: s.env["ir.sequence"].next_by_code("bakeslane.dokumen.stok") or "STK/NEW",
        copy=False,
    )
    jenis = fields.Selection(
        [
            ("SALDO_AWAL", "Saldo Awal"),
            ("PENYESUAIAN", "Pemeriksaan & Penyesuaian Stok"),
            ("TRANSFER", "Perpindahan Antarlokasi"),
            ("TIDAK_LAYAK", "Bahan Tidak Layak"),
            ("RETUR_PENJUALAN", "Retur Penjualan POS"),
        ],
        string="Jenis Dokumen",
        required=True,
        default="PENYESUAIAN",
    )
    waktu_acuan = fields.Datetime(string="Waktu Acuan", default=fields.Datetime.now)
    pencatat_id = fields.Many2one(string="Petugas Pencatat", default=lambda s: s.env.user, readonly=True)
    verifikator_id = fields.Many2one(string="Verifikator", readonly=True, copy=False)
    waktu_verifikasi = fields.Datetime(string="Waktu Verifikasi", readonly=True, copy=False)
    status = fields.Selection(
        [
            ("draft", "Draft"),
            ("submitted", "Menunggu Persetujuan"),
            ("verified", "Dibukukan"),
            ("cancelled", "Dibatalkan"),
        ],
        string="Status",
        required=True,
        default="draft",
        copy=False,
    )
    alasan = fields.Text(string="Alasan / Keterangan")
    waktu_transfer = fields.Datetime(string="Waktu Transfer", readonly=True, copy=False)
    petugas_transfer_id = fields.Many2one(string="Petugas Transfer", readonly=True, copy=False)
    permintaan_referensi = fields.Char(string="Referensi Pemeriksaan / Permintaan")
    detail_ids = fields.One2many("bakeslane.detail.dokumen.stok", "dokumen_id", string="Rincian Dokumen")

    def _is_guarded_record(self, rec):
        return rec.jenis in INVENTORY_DOC_TYPES

    def _is_guarded_vals(self, vals):
        return vals.get("jenis", "PENYESUAIAN") in INVENTORY_DOC_TYPES

    def _protected_fields(self):
        return ("pencatat_id", "verifikator_id", "waktu_verifikasi", "waktu_transfer", "petugas_transfer_id")

    @api.model_create_multi
    def create(self, vals_list):
        if not internal(self.env):
            if any(v.get("jenis") == "SALDO_AWAL" for v in vals_list):
                authorize_admin(self.env, action="create_opening_balance", object_model=self._name)
        return super().create(vals_list)

    def write(self, vals):
        if not internal(self.env) and vals.get("jenis") == "SALDO_AWAL":
            authorize_admin(self.env, action="write_opening_balance", object_model=self._name)
        return super().write(vals)

    def validasi(self):
        self.ensure_one()
        if self.jenis not in INVENTORY_DOC_TYPES:
            raise ValidationError("Jenis dokumen tidak dikelola oleh alur inventaris.")
        if not (self.alasan or "").strip():
            raise ValidationError("Alasan pencatatan dokumen stok wajib diisi.")
        if not self.detail_ids:
            raise ValidationError("Dokumen stok harus memiliki minimal satu baris rincian.")

        seen_keys = set()
        for line in self.detail_ids:
            if not line.item_id or not line.item_id.aktif:
                raise ValidationError("Item persediaan pada baris dokumen harus aktif.")

            if self.jenis == "SALDO_AWAL":
                if not line.lokasi_id or not line.lokasi_id.aktif:
                    raise ValidationError("Lokasi penyimpanan wajib diisi dan aktif untuk saldo awal.")
                if not math.isfinite(line.jumlah_dasar) or line.jumlah_dasar <= 0:
                    raise ValidationError("Jumlah saldo awal harus bernilai positif.")
                key = (line.item_id.id, line.lokasi_id.id)
                if key in seen_keys:
                    raise ValidationError("Item dan lokasi tidak boleh duplikat pada saldo awal yang sama.")
                seen_keys.add(key)
                existing = self.env["bakeslane.detail.dokumen.stok"].sudo().search_count([
                    ("id", "!=", line.id),
                    ("dokumen_id.jenis", "=", "SALDO_AWAL"),
                    ("dokumen_id.status", "=", "verified"),
                    ("item_id", "=", line.item_id.id),
                    ("lokasi_id", "=", line.lokasi_id.id),
                ])
                if existing:
                    raise ValidationError(
                        f"Saldo awal untuk {line.item_id.nama} di {line.lokasi_id.nama} sudah pernah dibukukan."
                    )

            elif self.jenis == "PENYESUAIAN":
                if not line.lokasi_id or not line.lokasi_id.aktif:
                    raise ValidationError("Lokasi penyimpanan wajib diisi dan aktif untuk pemeriksaan stok.")
                if not math.isfinite(line.stok_fisik) or line.stok_fisik < 0:
                    raise ValidationError("Hasil pemeriksaan stok fisik tidak boleh negatif.")
                if line.lot_id and line.lot_id.item_id != line.item_id:
                    raise ValidationError("Lot produk tidak sesuai dengan item yang diperiksa.")
                key = (line.item_id.id, line.lokasi_id.id, line.lot_id.id or 0)
                if key in seen_keys:
                    raise ValidationError("Kombinasi item dan lokasi tidak boleh duplikat pada pemeriksaan yang sama.")
                seen_keys.add(key)

            elif self.jenis == "TRANSFER":
                if line.item_id.jenis != "bahan_baku":
                    raise ValidationError("Perpindahan antarlokasi hanya berlaku untuk bahan baku.")
                if not line.lokasi_asal_id or not line.lokasi_asal_id.aktif:
                    raise ValidationError("Lokasi asal wajib diisi dan aktif.")
                if not line.lokasi_tujuan_id or not line.lokasi_tujuan_id.aktif:
                    raise ValidationError("Lokasi tujuan wajib diisi dan aktif.")
                if line.lokasi_asal_id == line.lokasi_tujuan_id:
                    raise ValidationError("Lokasi asal dan lokasi tujuan harus berbeda.")
                if not math.isfinite(line.jumlah_dasar) or line.jumlah_dasar <= 0:
                    raise ValidationError("Jumlah perpindahan harus bernilai positif.")

            elif self.jenis == "TIDAK_LAYAK":
                if line.item_id.jenis != "bahan_baku":
                    raise ValidationError("Pencatatan bahan tidak layak hanya berlaku untuk bahan baku.")
                if not line.lokasi_id or not line.lokasi_id.aktif:
                    raise ValidationError("Lokasi penyimpanan wajib diisi dan aktif.")
                if not math.isfinite(line.jumlah_dasar) or line.jumlah_dasar <= 0:
                    raise ValidationError("Jumlah bahan tidak layak harus bernilai positif.")
                if not (line.kategori or "").strip():
                    raise ValidationError("Kategori bahan tidak layak wajib diisi.")

        return True

    def action_muat_stok_sistem(self):
        self.ensure_one()
        authorize_operator(self.env, action="refresh_system_stock", object_model=self._name)
        self._lock()
        self._check_draft()
        if self.jenis != "PENYESUAIAN":
            raise UserError("Muat stok sistem hanya berlaku untuk Pemeriksaan & Penyesuaian Stok.")
        inv_svc = self.env["bakeslane.service.inventory"]
        for line in self.detail_ids:
            if line.item_id and line.lokasi_id:
                bal = inv_svc.hitung_saldo_tersedia(line.item_id.id, line.lokasi_id.id)
                line.with_context(_inventory_capability=INTERNAL).write({
                    "stok_tercatat": bal,
                    "delta": line.stok_fisik - bal,
                })
        return True

    def action_ajukan_persetujuan(self):
        self.ensure_one()
        authorize_operator(self.env, action="submit_stock_doc", object_model=self._name)
        self._lock()
        if self.status != "draft":
            raise UserError("Hanya dokumen berstatus draft yang dapat diajukan.")
        if self.jenis != "PENYESUAIAN":
            raise UserError("Alur pengajuan persetujuan hanya untuk dokumen Pemeriksaan & Penyesuaian Stok.")
        inv_svc = self.env["bakeslane.service.inventory"]
        for line in self.detail_ids:
            if line.item_id and line.lokasi_id:
                bal = inv_svc.hitung_saldo_tersedia(line.item_id.id, line.lokasi_id.id)
                line.with_context(_inventory_capability=INTERNAL).write({
                    "stok_tercatat": bal,
                    "delta": line.stok_fisik - bal,
                })
        self.validasi()
        self.with_context(_inventory_capability=INTERNAL).write({"status": "submitted"})
        self.env["bakeslane.audit.service"].sudo().log_event(
            "STOCK_DOC_SUBMITTED", "submit", self._name, self.id, "success",
            after={"nomor": self.nomor, "jenis": self.jenis, "status": "submitted"},
        )
        return True

    def action_bukukan(self):
        self.ensure_one()
        if self.jenis in ("SALDO_AWAL", "PENYESUAIAN"):
            authorize_admin(self.env, action="post_stock_doc", object_model=self._name)
        else:
            authorize_operator(self.env, action="post_stock_doc", object_model=self._name)
        self._lock()
        if self.status == "verified":
            return True
        if self.status not in ("draft", "submitted"):
            raise UserError("Hanya dokumen draft atau menunggu persetujuan yang dapat dibukukan.")
        with self.env.cr.savepoint():
            self.validasi()
            postings = self.env["bakeslane.service.inventory"].bukukan_dokumen_stok(self)
            now = fields.Datetime.now()
            update_vals = {
                "status": "verified",
                "verifikator_id": self.env.uid,
                "waktu_verifikasi": now,
            }
            if self.jenis == "TRANSFER":
                update_vals["waktu_transfer"] = now
                update_vals["petugas_transfer_id"] = self.env.uid
            self.with_context(_inventory_capability=INTERNAL).write(update_vals)
            self.env["bakeslane.audit.service"].sudo().log_event(
                "STOCK_DOC_POSTED", "post", self._name, self.id, "success",
                after={"nomor": self.nomor, "jenis": self.jenis, "jumlah_posting": len(postings)},
            )
        return True

    def action_batalkan(self):
        self.ensure_one()
        authorize_operator(self.env, action="cancel_stock_doc", object_model=self._name)
        self._lock()
        if self.status not in ("draft", "submitted"):
            raise UserError("Dokumen yang sudah dibukukan tidak dapat dibatalkan.")
        self.with_context(_inventory_capability=INTERNAL).write({"status": "cancelled"})
        self.env["bakeslane.audit.service"].sudo().log_event(
            "STOCK_DOC_CANCELLED", "cancel", self._name, self.id, "success",
            after={"nomor": self.nomor, "jenis": self.jenis, "status": "cancelled"},
        )
        return True


class StockDocumentLine(models.Model):
    _inherit = "bakeslane.detail.dokumen.stok"
    _order = "id asc"

    dokumen_id = fields.Many2one(string="Dokumen Stok")
    dokumen_jenis = fields.Selection(related="dokumen_id.jenis", string="Jenis Dokumen", store=False)
    dokumen_status = fields.Selection(related="dokumen_id.status", string="Status Dokumen", store=False)
    item_id = fields.Many2one(string="Item Persediaan")
    lokasi_id = fields.Many2one(string="Lokasi")
    lokasi_asal_id = fields.Many2one(string="Lokasi Asal")
    lokasi_tujuan_id = fields.Many2one(string="Lokasi Tujuan")
    lot_id = fields.Many2one(string="Lot Produk")
    stok_tercatat = fields.Float(string="Stok Sistem")
    stok_fisik = fields.Float(string="Stok Fisik")
    delta = fields.Float(string="Selisih")
    jumlah_dasar = fields.Float(string="Jumlah (Satuan Dasar)")
    kategori = fields.Char(string="Kategori")
    temuan_id = fields.Many2one(string="Temuan Selisih POS")
    posting_ids = fields.One2many("bakeslane.posting.stok", "detail_dokumen_id", string="Pembukuan Stok")

    @api.depends("dokumen_id.nomor", "dokumen_id.jenis", "item_id.nama", "delta", "jumlah_dasar")
    def _compute_display_name(self):
        for r in self:
            nomor = r.dokumen_id.nomor or "Dokumen"
            item_name = r.item_id.nama or "Item"
            if r.dokumen_id.jenis == "PENYESUAIAN":
                r.display_name = f"{nomor} — {item_name} ({r.delta:+g})"
            else:
                r.display_name = f"{nomor} — {item_name} ({r.jumlah_dasar:g})"

    @api.onchange("item_id", "lokasi_id")
    def _onchange_item_lokasi(self):
        if self.dokumen_id.jenis == "PENYESUAIAN" and self.item_id and self.lokasi_id:
            bal = self.env["bakeslane.service.inventory"].hitung_saldo_tersedia(
                self.item_id.id, self.lokasi_id.id
            )
            self.stok_tercatat = bal
            self.delta = (self.stok_fisik or 0.0) - bal

    @api.onchange("stok_fisik", "stok_tercatat")
    def _onchange_stok_fisik(self):
        if self.dokumen_id.jenis == "PENYESUAIAN":
            self.delta = (self.stok_fisik or 0.0) - (self.stok_tercatat or 0.0)

    @api.model_create_multi
    def create(self, vals_list):
        if not internal(self.env):
            authorize_operator(self.env, action="create", object_model=self._name)
            for vals in vals_list:
                doc = self.env["bakeslane.dokumen.stok"].browse(vals.get("dokumen_id")).exists()
                if not doc:
                    raise UserError("Dokumen stok induk wajib diisi.")
                if doc.jenis in INVENTORY_DOC_TYPES:
                    doc._lock()
                    doc._check_draft()
                    if doc.jenis == "PENYESUAIAN" and vals.get("item_id") and vals.get("lokasi_id"):
                        bal = self.env["bakeslane.service.inventory"].hitung_saldo_tersedia(
                            vals["item_id"], vals["lokasi_id"]
                        )
                        vals.setdefault("stok_tercatat", bal)
                        if "delta" not in vals:
                            vals["delta"] = float(vals.get("stok_fisik", 0.0)) - float(vals["stok_tercatat"])
        return super().create(vals_list)

    def write(self, vals):
        if not internal(self.env):
            authorize_operator(self.env, action="write", object_model=self._name)
            if "dokumen_id" in vals:
                raise AccessError("Rincian tidak dapat dipindahkan ke dokumen stok lain.")
            docs = self.mapped("dokumen_id").filtered(lambda d: d.jenis in INVENTORY_DOC_TYPES)
            if docs:
                docs._lock()
                docs._check_draft()
        res = super().write(vals)
        if not internal(self.env) and ("stok_fisik" in vals or "stok_tercatat" in vals):
            for r in self.filtered(lambda x: x.dokumen_id.jenis == "PENYESUAIAN"):
                r.with_context(_inventory_capability=INTERNAL).write({"delta": r.stok_fisik - r.stok_tercatat})
        return res

    def unlink(self):
        if not internal(self.env):
            authorize_operator(self.env, action="unlink", object_model=self._name)
            docs = self.mapped("dokumen_id").filtered(lambda d: d.jenis in INVENTORY_DOC_TYPES)
            if docs:
                docs._lock()
                docs._check_draft()
        return super().unlink()
