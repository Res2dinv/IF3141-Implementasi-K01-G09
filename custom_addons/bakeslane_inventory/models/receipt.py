import math

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from .guards import INTERNAL, authorize_admin, authorize_operator, internal


class MaterialReceipt(models.Model):
    _name = "bakeslane.penerimaan.bahan"
    _inherit = ["bakeslane.penerimaan.bahan", "bakeslane.inventory.draft.guard"]
    _rec_name = "nomor"
    _order = "waktu_terima desc, id desc"

    nomor = fields.Char(
        string="Nomor Penerimaan",
        default=lambda s: s.env["ir.sequence"].next_by_code("bakeslane.penerimaan.bahan") or "RCV/NEW",
        copy=False,
    )
    penyuplai_id = fields.Many2one(string="Penyuplai")
    nota_pesanan = fields.Char(string="Nomor Nota / Pesanan")
    waktu_terima = fields.Datetime(string="Waktu Penerimaan", default=fields.Datetime.now)
    pencatat_id = fields.Many2one(string="Petugas Penerima", default=lambda s: s.env.user, readonly=True)
    verifikator_id = fields.Many2one(string="Verifikator", readonly=True, copy=False)
    waktu_verifikasi = fields.Datetime(string="Waktu Verifikasi", readonly=True, copy=False)
    status = fields.Selection(
        [
            ("draft", "Draft"),
            ("submitted", "Menunggu Verifikasi"),
            ("verified", "Terverifikasi"),
            ("rejected", "Ditolak"),
        ],
        string="Status",
        required=True,
        default="draft",
        copy=False,
    )
    alasan_penolakan = fields.Text(string="Alasan Penolakan", copy=False)
    detail_ids = fields.One2many("bakeslane.detail.penerimaan", "penerimaan_id", string="Rincian Bahan Diterima")

    def _protected_fields(self):
        return ("pencatat_id", "verifikator_id", "waktu_verifikasi")

    def write(self, vals):
        if (
            not internal(self.env)
            and set(vals) == {"alasan_penolakan"}
            and self
            and all(r.status == "submitted" for r in self)
        ):
            authorize_admin(self.env, action="write_reject_reason", object_model=self._name)
            return super(MaterialReceipt, self.with_context(_inventory_capability=INTERNAL)).write(vals)
        return super().write(vals)

    def _receipt_date(self):
        self.ensure_one()
        ts = self.waktu_terima or fields.Datetime.now()
        return fields.Datetime.context_timestamp(self.with_context(tz="Asia/Jakarta"), ts).date()

    def _validate_receipt_lines(self):
        self.ensure_one()
        if not self.penyuplai_id or not self.penyuplai_id.aktif:
            raise ValidationError("Penyuplai wajib dipilih dan berstatus aktif.")
        if not (self.nota_pesanan or "").strip():
            raise ValidationError("Nomor nota pesanan wajib diisi.")
        if not self.detail_ids:
            raise ValidationError("Penerimaan bahan harus memiliki minimal satu baris rincian.")

        inv_svc = self.env["bakeslane.service.inventory"]
        ref_date = self._receipt_date()
        for line in self.detail_ids:
            if not line.item_id or not line.item_id.aktif or line.item_id.jenis != "bahan_baku":
                raise ValidationError("Penerimaan bahan hanya berlaku untuk bahan baku aktif.")
            if not line.lokasi_id or not line.lokasi_id.aktif:
                raise ValidationError("Lokasi penyimpanan pada baris penerimaan harus aktif.")
            if any(
                not math.isfinite(q) or q < 0
                for q in (line.jumlah_dipesan, line.jumlah_tiba, line.jumlah_layak, line.jumlah_ditolak)
            ):
                raise ValidationError("Kuantitas penerimaan tidak boleh negatif.")
            if abs((line.jumlah_layak + line.jumlah_ditolak) - line.jumlah_tiba) > 1e-8:
                raise ValidationError(
                    f"Baris {line.nomor_baris} ({line.item_id.nama}): jumlah layak + ditolak harus sama dengan jumlah tiba."
                )
            if line.jumlah_ditolak > 0 and not (line.alasan or "").strip():
                raise ValidationError(
                    f"Baris {line.nomor_baris} ({line.item_id.nama}): alasan penolakan wajib diisi bila ada bahan ditolak."
                )
            if line.harga_satuan and (not math.isfinite(line.harga_satuan) or line.harga_satuan < 0):
                raise ValidationError("Harga satuan tidak boleh negatif.")
            factor = inv_svc._resolve_conversion_factor(line.item_id, line.satuan_id, ref_date)
            if abs((line.faktor_dasar_snapshot or 0.0) - factor) > 1e-8:
                line.with_context(_inventory_capability=INTERNAL).write({"faktor_dasar_snapshot": factor})

    def ajukan_verifikasi(self):
        self.ensure_one()
        authorize_operator(self.env, action="submit_receipt", object_model=self._name)
        self._lock()
        if self.status != "draft":
            raise UserError("Hanya penerimaan berstatus draft yang dapat diajukan untuk verifikasi.")
        self._validate_receipt_lines()
        self.with_context(_inventory_capability=INTERNAL).write({"status": "submitted"})
        self.env["bakeslane.audit.service"].sudo().log_event(
            "RECEIPT_SUBMITTED", "submit", self._name, self.id, "success",
            after={"nomor": self.nomor, "status": "submitted"},
        )
        return True

    def action_verifikasi(self):
        self.ensure_one()
        authorize_admin(self.env, action="verify_receipt", object_model=self._name)
        self._lock()
        if self.status == "verified":
            return True
        if self.status != "submitted":
            raise UserError("Hanya penerimaan berstatus menunggu verifikasi yang dapat diverifikasi.")
        with self.env.cr.savepoint():
            self._validate_receipt_lines()
            inv_svc = self.env["bakeslane.service.inventory"]
            inv_svc._lock_items(self.detail_ids.mapped("item_id").ids)
            posted_count = 0
            for line in self.detail_ids:
                if line.jumlah_layak > 1e-8:
                    inv_svc.bukukan_sumber(line)
                    posted_count += 1
            self.with_context(_inventory_capability=INTERNAL).write({
                "status": "verified",
                "verifikator_id": self.env.uid,
                "waktu_verifikasi": fields.Datetime.now(),
            })
            self.env["bakeslane.audit.service"].sudo().log_event(
                "RECEIPT_VERIFIED", "verify", self._name, self.id, "success",
                after={"nomor": self.nomor, "jumlah_posting": posted_count},
            )
        return True

    def action_tolak(self):
        self.ensure_one()
        authorize_admin(self.env, action="reject_receipt", object_model=self._name)
        self._lock()
        if self.status != "submitted":
            raise UserError("Hanya penerimaan menunggu verifikasi yang dapat ditolak.")
        if not (self.alasan_penolakan or "").strip() and not any((l.alasan or "").strip() for l in self.detail_ids):
            raise ValidationError("Isi alasan penolakan pada dokumen atau baris rincian sebelum menolak penerimaan.")
        self.with_context(_inventory_capability=INTERNAL).write({
            "status": "rejected",
            "verifikator_id": self.env.uid,
            "waktu_verifikasi": fields.Datetime.now(),
        })
        self.env["bakeslane.audit.service"].sudo().log_event(
            "RECEIPT_REJECTED", "reject", self._name, self.id, "success",
            after={"nomor": self.nomor, "status": "rejected"},
        )
        return True


class ReceiptLine(models.Model):
    _inherit = "bakeslane.detail.penerimaan"
    _order = "nomor_baris asc, id asc"

    penerimaan_id = fields.Many2one(string="Penerimaan Bahan")
    nomor_baris = fields.Integer(string="No. Baris", readonly=True, copy=False)
    item_id = fields.Many2one(string="Bahan Baku")
    lokasi_id = fields.Many2one(string="Lokasi Penyimpanan")
    satuan_id = fields.Many2one(string="Satuan")
    jumlah_dipesan = fields.Float(string="Jml Dipesan", default=0.0)
    jumlah_tiba = fields.Float(string="Jml Tiba", default=0.0)
    selisih_pesanan = fields.Float(string="Selisih Pesanan", compute="_compute_derived")
    jumlah_layak = fields.Float(string="Jml Layak", default=0.0)
    jumlah_ditolak = fields.Float(string="Jml Ditolak", default=0.0)
    harga_satuan = fields.Float(string="Harga Satuan")
    faktor_dasar_snapshot = fields.Float(string="Faktor Satuan", default=1.0, readonly=True)
    jumlah_layak_dasar = fields.Float(string="Layak (Satuan Dasar)", compute="_compute_derived")
    alasan = fields.Text(string="Alasan Penolakan")
    posting_ids = fields.One2many("bakeslane.posting.stok", "detail_penerimaan_id", string="Pembukuan Stok")

    @api.depends("jumlah_dipesan", "jumlah_tiba", "jumlah_layak", "faktor_dasar_snapshot")
    def _compute_derived(self):
        for r in self:
            r.selisih_pesanan = (r.jumlah_dipesan or 0.0) - (r.jumlah_tiba or 0.0)
            r.jumlah_layak_dasar = (r.jumlah_layak or 0.0) * (r.faktor_dasar_snapshot or 1.0)

    @api.onchange("item_id")
    def _onchange_item_id(self):
        if self.item_id:
            self.satuan_id = self.item_id.satuan_id
            self.faktor_dasar_snapshot = 1.0

    @api.onchange("item_id", "satuan_id")
    def _onchange_conversion(self):
        if self.item_id and self.satuan_id:
            try:
                ref_date = (
                    self.penerimaan_id._receipt_date()
                    if self.penerimaan_id and self.penerimaan_id.waktu_terima
                    else fields.Date.context_today(self)
                )
                self.faktor_dasar_snapshot = self.env["bakeslane.service.inventory"]._resolve_conversion_factor(
                    self.item_id, self.satuan_id, ref_date
                )
            except ValidationError:
                self.faktor_dasar_snapshot = 0.0

    @api.onchange("jumlah_tiba", "jumlah_ditolak")
    def _onchange_quantities(self):
        if self.jumlah_tiba >= 0 and self.jumlah_ditolak >= 0:
            self.jumlah_layak = max(0.0, self.jumlah_tiba - self.jumlah_ditolak)

    @api.onchange("jumlah_layak")
    def _onchange_layak(self):
        if self.jumlah_tiba >= 0 and 0 <= self.jumlah_layak <= self.jumlah_tiba:
            self.jumlah_ditolak = max(0.0, self.jumlah_tiba - self.jumlah_layak)

    @api.model_create_multi
    def create(self, vals_list):
        if not internal(self.env):
            authorize_operator(self.env, action="create", object_model=self._name)
            used_nums = {}
            for vals in vals_list:
                rec_id = vals.get("penerimaan_id")
                receipt = self.env["bakeslane.penerimaan.bahan"].browse(rec_id).exists()
                if not receipt:
                    raise UserError("Dokumen penerimaan induk wajib diisi.")
                receipt._lock()
                receipt._check_draft()
                if rec_id not in used_nums:
                    existing = self.sudo().search([("penerimaan_id", "=", rec_id)])
                    used_nums[rec_id] = set(existing.mapped("nomor_baris"))
                num = vals.get("nomor_baris")
                if not num or num in used_nums[rec_id]:
                    num = (max(used_nums[rec_id]) if used_nums[rec_id] else 0) + 1
                    vals["nomor_baris"] = num
                used_nums[rec_id].add(num)
                if vals.get("item_id") and vals.get("satuan_id") and not vals.get("faktor_dasar_snapshot"):
                    item = self.env["bakeslane.item.persediaan"].browse(vals["item_id"])
                    unit = self.env["bakeslane.satuan"].browse(vals["satuan_id"])
                    vals["faktor_dasar_snapshot"] = self.env["bakeslane.service.inventory"]._resolve_conversion_factor(
                        item, unit, receipt._receipt_date()
                    )
        return super().create(vals_list)

    def write(self, vals):
        if not internal(self.env):
            authorize_operator(self.env, action="write", object_model=self._name)
            if "penerimaan_id" in vals:
                raise AccessError("Rincian penerimaan tidak dapat dipindahkan ke dokumen lain.")
            receipts = self.mapped("penerimaan_id")
            receipts._lock()
            receipts._check_draft()
        return super().write(vals)

    def unlink(self):
        if not internal(self.env):
            authorize_operator(self.env, action="unlink", object_model=self._name)
            receipts = self.mapped("penerimaan_id")
            receipts._lock()
            receipts._check_draft()
        return super().unlink()
