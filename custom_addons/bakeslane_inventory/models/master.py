from datetime import timedelta
import math

from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError
from .guards import INTERNAL, authorize_admin, internal, snapshot_values


def _check_unique_code_ci(record, field_name="kode", label="Kode"):
    code = (record[field_name] or "").strip()
    if not code:
        raise ValidationError(f"{label} wajib diisi.")
    dupes = record.sudo().search_count([
        ("id", "!=", record.id),
        (field_name, "=ilike", code),
    ])
    if dupes:
        raise ValidationError(f"{label} '{code}' sudah digunakan.")


class Unit(models.Model):
    _inherit = "bakeslane.satuan"
    _rec_name = "nama"
    _order = "kode asc, id asc"

    kode = fields.Char(string="Kode Satuan")
    nama = fields.Char(string="Nama Satuan")
    dimensi = fields.Selection(
        [("massa", "Massa"), ("volume", "Volume"), ("unit", "Unit")],
        string="Dimensi",
        required=True,
        default="unit",
    )
    aktif = fields.Boolean(string="Aktif", default=True)

    @api.constrains("kode", "nama")
    def _check_unit(self):
        for r in self:
            _check_unique_code_ci(r, "kode", "Kode satuan")
            if not (r.nama or "").strip():
                raise ValidationError("Nama satuan wajib diisi.")

    @api.model_create_multi
    def create(self, vals_list):
        if not internal(self.env):
            authorize_admin(self.env, action="create", object_model=self._name)
        for v in vals_list:
            if v.get("kode"):
                v["kode"] = v["kode"].strip()
        records = super().create(vals_list)
        for r in records:
            self.env["bakeslane.audit.service"].sudo().log_event(
                "MASTER_UNIT_CREATED", "create", self._name, r.id, "success",
                after=snapshot_values(r, ("kode", "nama", "dimensi", "aktif")),
            )
        return records

    def write(self, vals):
        if not internal(self.env):
            authorize_admin(self.env, action="write", object_model=self._name)
        if vals.get("kode"):
            vals = dict(vals, kode=vals["kode"].strip())
        if "dimensi" in vals:
            for r in self:
                if vals["dimensi"] != r.dimensi and self.env["bakeslane.item.persediaan"].sudo().search_count([("satuan_id", "=", r.id)]):
                    raise ValidationError("Dimensi satuan yang sudah dipakai item tidak dapat diubah.")
        tracked = ("kode", "nama", "dimensi", "aktif")
        before_map = {r.id: snapshot_values(r, tracked) for r in self}
        res = super().write(vals)
        for r in self:
            self.env["bakeslane.audit.service"].sudo().log_event(
                "MASTER_UNIT_UPDATED", "write", self._name, r.id, "success",
                before=before_map[r.id],
                after=snapshot_values(r, tracked),
            )
        return res

    def unlink(self):
        if not internal(self.env):
            authorize_admin(self.env, action="unlink", object_model=self._name)
        return super().unlink()


class Location(models.Model):
    _inherit = "bakeslane.lokasi"
    _rec_name = "nama"
    _order = "kode asc, id asc"

    kode = fields.Char(string="Kode Lokasi")
    nama = fields.Char(string="Nama Lokasi")
    aktif = fields.Boolean(string="Aktif", default=True)

    @api.constrains("kode", "nama")
    def _check_location(self):
        for r in self:
            _check_unique_code_ci(r, "kode", "Kode lokasi")
            if not (r.nama or "").strip():
                raise ValidationError("Nama lokasi wajib diisi.")

    @api.model_create_multi
    def create(self, vals_list):
        if not internal(self.env):
            authorize_admin(self.env, action="create", object_model=self._name)
        for v in vals_list:
            if v.get("kode"):
                v["kode"] = v["kode"].strip()
        records = super().create(vals_list)
        for r in records:
            self.env["bakeslane.audit.service"].sudo().log_event(
                "MASTER_LOCATION_CREATED", "create", self._name, r.id, "success",
                after=snapshot_values(r, ("kode", "nama", "aktif")),
            )
        return records

    def write(self, vals):
        if not internal(self.env):
            authorize_admin(self.env, action="write", object_model=self._name)
        if vals.get("kode"):
            vals = dict(vals, kode=vals["kode"].strip())
        tracked = ("kode", "nama", "aktif")
        before_map = {r.id: snapshot_values(r, tracked) for r in self}
        res = super().write(vals)
        for r in self:
            self.env["bakeslane.audit.service"].sudo().log_event(
                "MASTER_LOCATION_UPDATED", "write", self._name, r.id, "success",
                before=before_map[r.id],
                after=snapshot_values(r, tracked),
            )
        return res

    def unlink(self):
        if not internal(self.env):
            authorize_admin(self.env, action="unlink", object_model=self._name)
        return super().unlink()


class ProductGroup(models.Model):
    _inherit = "bakeslane.kelompok.produk"
    _rec_name = "nama"
    _order = "kode asc, id asc"

    kode = fields.Char(string="Kode Kelompok")
    nama = fields.Char(string="Nama Kelompok")
    aktif = fields.Boolean(string="Aktif", default=True)

    @api.constrains("kode", "nama")
    def _check_group(self):
        for r in self:
            _check_unique_code_ci(r, "kode", "Kode kelompok")
            if not (r.nama or "").strip():
                raise ValidationError("Nama kelompok produk wajib diisi.")

    @api.model_create_multi
    def create(self, vals_list):
        if not internal(self.env):
            authorize_admin(self.env, action="create", object_model=self._name)
        for v in vals_list:
            if v.get("kode"):
                v["kode"] = v["kode"].strip()
        records = super().create(vals_list)
        for r in records:
            self.env["bakeslane.audit.service"].sudo().log_event(
                "MASTER_GROUP_CREATED", "create", self._name, r.id, "success",
                after=snapshot_values(r, ("kode", "nama", "aktif")),
            )
        return records

    def write(self, vals):
        if not internal(self.env):
            authorize_admin(self.env, action="write", object_model=self._name)
        if vals.get("kode"):
            vals = dict(vals, kode=vals["kode"].strip())
        tracked = ("kode", "nama", "aktif")
        before_map = {r.id: snapshot_values(r, tracked) for r in self}
        res = super().write(vals)
        for r in self:
            self.env["bakeslane.audit.service"].sudo().log_event(
                "MASTER_GROUP_UPDATED", "write", self._name, r.id, "success",
                before=before_map[r.id],
                after=snapshot_values(r, tracked),
            )
        return res

    def unlink(self):
        if not internal(self.env):
            authorize_admin(self.env, action="unlink", object_model=self._name)
        return super().unlink()


class Supplier(models.Model):
    _inherit = "bakeslane.penyuplai"
    _rec_name = "nama"
    _order = "kode asc, id asc"

    kode = fields.Char(string="Kode Penyuplai")
    nama = fields.Char(string="Nama Penyuplai")
    kontak = fields.Char(string="Kontak")
    alamat = fields.Text(string="Alamat")
    aktif = fields.Boolean(string="Aktif", default=True)

    @api.constrains("kode", "nama")
    def _check_supplier(self):
        for r in self:
            _check_unique_code_ci(r, "kode", "Kode penyuplai")
            if not (r.nama or "").strip():
                raise ValidationError("Nama penyuplai wajib diisi.")

    @api.model_create_multi
    def create(self, vals_list):
        if not internal(self.env):
            authorize_admin(self.env, action="create", object_model=self._name)
        for v in vals_list:
            if v.get("kode"):
                v["kode"] = v["kode"].strip()
        records = super().create(vals_list)
        for r in records:
            self.env["bakeslane.audit.service"].sudo().log_event(
                "MASTER_SUPPLIER_CREATED", "create", self._name, r.id, "success",
                after=snapshot_values(r, ("kode", "nama", "kontak", "aktif")),
            )
        return records

    def write(self, vals):
        if not internal(self.env):
            authorize_admin(self.env, action="write", object_model=self._name)
        if vals.get("kode"):
            vals = dict(vals, kode=vals["kode"].strip())
        tracked = ("kode", "nama", "kontak", "aktif")
        before_map = {r.id: snapshot_values(r, tracked) for r in self}
        res = super().write(vals)
        for r in self:
            self.env["bakeslane.audit.service"].sudo().log_event(
                "MASTER_SUPPLIER_UPDATED", "write", self._name, r.id, "success",
                before=before_map[r.id],
                after=snapshot_values(r, tracked),
            )
        return res

    def unlink(self):
        if not internal(self.env):
            authorize_admin(self.env, action="unlink", object_model=self._name)
        return super().unlink()


class InventoryItem(models.Model):
    _inherit = "bakeslane.item.persediaan"
    _rec_name = "nama"
    _order = "kode asc, id asc"

    kode = fields.Char(string="Kode Item")
    nama = fields.Char(string="Nama Item")
    jenis = fields.Selection(
        [("bahan_baku", "Bahan Baku"), ("produk_jadi", "Produk Jadi")],
        string="Jenis Item",
        required=True,
        default="bahan_baku",
    )
    satuan_id = fields.Many2one(string="Satuan Dasar")
    aktif = fields.Boolean(string="Aktif", default=True)
    batas_minimum = fields.Float(string="Batas Minimum", default=0.0)
    kelipatan_produksi = fields.Float(string="Kelipatan Produksi", default=1.0)
    catatan = fields.Text(string="Catatan")
    kelompok_id = fields.Many2one(string="Kelompok Produk")
    layak_ramalan = fields.Boolean(string="Layak Ramalan", default=False)
    saldo_total = fields.Float(string="Saldo Total", compute="_compute_saldo_total")

    def _compute_saldo_total(self):
        if not self.ids:
            return
        rows = self.env["bakeslane.baris.mutasi"].sudo()._read_group(
            [("item_id", "in", self.ids)],
            ["item_id"],
            ["jumlah_bertanda:sum"],
        )
        totals = {item.id: qty or 0.0 for item, qty in rows}
        for r in self:
            r.saldo_total = totals.get(r.id, 0.0)

    @api.constrains("kode", "nama", "jenis", "satuan_id", "batas_minimum", "kelipatan_produksi", "kelompok_id", "layak_ramalan")
    def _check_item(self):
        for r in self:
            _check_unique_code_ci(r, "kode", "Kode item")
            if not (r.nama or "").strip():
                raise ValidationError("Nama item wajib diisi.")
            if not r.satuan_id.aktif:
                raise ValidationError("Satuan dasar item harus aktif.")
            if not math.isfinite(r.batas_minimum) or r.batas_minimum < 0:
                raise ValidationError("Batas minimum tidak boleh negatif.")
            if r.jenis == "produk_jadi":
                if not math.isfinite(r.kelipatan_produksi) or r.kelipatan_produksi < 1:
                    raise ValidationError("Kelipatan produksi produk jadi minimal 1.")
                if r.layak_ramalan and not r.kelompok_id:
                    raise ValidationError("Kelompok produk wajib diisi untuk produk layak ramalan.")
            else:
                if r.kelompok_id or r.layak_ramalan:
                    raise ValidationError("Kelompok produk dan status layak ramalan hanya untuk produk jadi.")
            if r.kelompok_id and not r.kelompok_id.aktif:
                raise ValidationError("Kelompok produk harus aktif.")

    @api.model_create_multi
    def create(self, vals_list):
        if not internal(self.env):
            authorize_admin(self.env, action="create", object_model=self._name)
        for v in vals_list:
            if v.get("kode"):
                v["kode"] = v["kode"].strip()
        records = super().create(vals_list)
        tracked = ("kode", "nama", "jenis", "satuan_id", "batas_minimum", "kelipatan_produksi", "kelompok_id", "layak_ramalan", "aktif")
        for r in records:
            self.env["bakeslane.audit.service"].sudo().log_event(
                "MASTER_ITEM_CREATED", "create", self._name, r.id, "success",
                after=snapshot_values(r, tracked),
            )
        return records

    def write(self, vals):
        if not internal(self.env):
            authorize_admin(self.env, action="write", object_model=self._name)
        if vals.get("kode"):
            vals = dict(vals, kode=vals["kode"].strip())
        if "satuan_id" in vals or "jenis" in vals:
            for r in self:
                has_ledger = self.env["bakeslane.baris.mutasi"].sudo().search_count([("item_id", "=", r.id)])
                if has_ledger:
                    if "satuan_id" in vals and vals["satuan_id"] != r.satuan_id.id:
                        raise ValidationError("Satuan dasar item yang sudah memiliki mutasi tidak dapat diubah.")
                    if "jenis" in vals and vals["jenis"] != r.jenis:
                        raise ValidationError("Jenis item yang sudah memiliki mutasi tidak dapat diubah.")
        tracked = ("kode", "nama", "jenis", "satuan_id", "batas_minimum", "kelipatan_produksi", "kelompok_id", "layak_ramalan", "aktif")
        before_map = {r.id: snapshot_values(r, tracked) for r in self}
        res = super().write(vals)
        for r in self:
            self.env["bakeslane.audit.service"].sudo().log_event(
                "MASTER_ITEM_UPDATED", "write", self._name, r.id, "success",
                before=before_map[r.id],
                after=snapshot_values(r, tracked),
            )
        return res

    def unlink(self):
        if not internal(self.env):
            authorize_admin(self.env, action="unlink", object_model=self._name)
        return super().unlink()


class UnitConversion(models.Model):
    _inherit = "bakeslane.konversi.satuan"
    _order = "item_id asc, berlaku_mulai desc, id desc"

    item_id = fields.Many2one(string="Item")
    satuan_asal_id = fields.Many2one(string="Satuan Asal")
    satuan_tujuan_id = fields.Many2one(string="Satuan Tujuan")
    faktor = fields.Float(string="Faktor Konversi")
    berlaku_mulai = fields.Date(string="Berlaku Mulai", default=fields.Date.context_today)
    berlaku_sampai = fields.Date(string="Berlaku Sampai")

    def _compute_display_name(self):
        for r in self:
            if r.item_id and r.satuan_asal_id and r.satuan_tujuan_id:
                r.display_name = f"{r.item_id.kode}: 1 {r.satuan_asal_id.kode} = {r.faktor:g} {r.satuan_tujuan_id.kode}"
            else:
                r.display_name = "Konversi Satuan"

    @api.onchange("item_id")
    def _onchange_item_id(self):
        if self.item_id:
            self.satuan_tujuan_id = self.item_id.satuan_id

    @api.constrains("item_id", "satuan_asal_id", "satuan_tujuan_id", "faktor", "berlaku_mulai", "berlaku_sampai")
    def _check_conversion(self):
        for r in self:
            if not math.isfinite(r.faktor) or r.faktor <= 0:
                raise ValidationError("Faktor konversi harus bernilai positif.")
            if r.satuan_asal_id == r.satuan_tujuan_id:
                raise ValidationError("Satuan asal dan satuan tujuan harus berbeda.")
            if r.satuan_tujuan_id != r.item_id.satuan_id:
                raise ValidationError("Satuan tujuan konversi harus sama dengan satuan dasar item.")
            if r.satuan_asal_id.dimensi != r.satuan_tujuan_id.dimensi:
                raise ValidationError("Konversi hanya berlaku untuk satuan dengan dimensi yang sama.")
            if r.berlaku_sampai and r.berlaku_sampai < r.berlaku_mulai:
                raise ValidationError("Tanggal akhir konversi tidak boleh sebelum tanggal mulai.")
            domain = [
                ("id", "!=", r.id),
                ("item_id", "=", r.item_id.id),
                ("satuan_asal_id", "=", r.satuan_asal_id.id),
                ("satuan_tujuan_id", "=", r.satuan_tujuan_id.id),
            ]
            if r.berlaku_sampai:
                domain.append(("berlaku_mulai", "<=", r.berlaku_sampai))
            domain += ["|", ("berlaku_sampai", "=", False), ("berlaku_sampai", ">=", r.berlaku_mulai)]
            if self.sudo().search_count(domain):
                raise ValidationError("Periode konversi bertumpuk dengan aturan konversi aktif lainnya.")

    @api.model_create_multi
    def create(self, vals_list):
        if not internal(self.env):
            authorize_admin(self.env, action="create", object_model=self._name)
        return super().create(vals_list)

    def write(self, vals):
        if not internal(self.env):
            authorize_admin(self.env, action="write", object_model=self._name)
        return super().write(vals)

    def unlink(self):
        if not internal(self.env):
            authorize_admin(self.env, action="unlink", object_model=self._name)
        return super().unlink()


class Recipe(models.Model):
    _inherit = "bakeslane.resep"
    _order = "item_id asc, nomor_versi desc, id desc"

    item_id = fields.Many2one(string="Produk Jadi")
    nomor_versi = fields.Integer(string="Versi", default=1)
    hasil_acuan = fields.Float(string="Hasil Acuan", default=1.0)
    satuan_id = fields.Many2one(string="Satuan Hasil")
    berlaku_mulai = fields.Date(string="Berlaku Mulai", default=fields.Date.context_today)
    berlaku_sampai = fields.Date(string="Berlaku Sampai")
    status = fields.Selection(
        [("draft", "Draft"), ("aktif", "Aktif"), ("arsip", "Arsip")],
        string="Status",
        required=True,
        default="draft",
        copy=False,
    )
    komponen_ids = fields.One2many("bakeslane.komponen.resep", "resep_id", string="Komponen Bahan")

    def _compute_display_name(self):
        for r in self:
            r.display_name = f"{r.item_id.nama} — versi {r.nomor_versi}" if r.item_id else f"Resep v{r.nomor_versi}"

    @api.onchange("item_id")
    def _onchange_item_id(self):
        if self.item_id:
            self.satuan_id = self.item_id.satuan_id

    @api.constrains("item_id", "nomor_versi", "hasil_acuan", "satuan_id", "berlaku_mulai", "berlaku_sampai")
    def _check_recipe(self):
        for r in self:
            if r.item_id.jenis != "produk_jadi":
                raise ValidationError("Resep hanya dapat dibuat untuk produk jadi.")
            if r.nomor_versi <= 0:
                raise ValidationError("Nomor versi resep harus positif.")
            if not math.isfinite(r.hasil_acuan) or r.hasil_acuan <= 0:
                raise ValidationError("Hasil acuan resep harus bernilai positif.")
            if r.satuan_id != r.item_id.satuan_id:
                raise ValidationError("Satuan hasil resep harus sama dengan satuan dasar produk.")
            if r.berlaku_sampai and r.berlaku_sampai < r.berlaku_mulai:
                raise ValidationError("Tanggal akhir resep tidak boleh sebelum tanggal mulai.")

    @api.model_create_multi
    def create(self, vals_list):
        if not internal(self.env):
            authorize_admin(self.env, action="create", object_model=self._name)
            for vals in vals_list:
                if vals.get("status", "draft") not in ("draft", "aktif"):
                    raise AccessError("Status awal resep tidak valid.")
        records = super().create(vals_list)
        for r in records:
            self.env["bakeslane.audit.service"].sudo().log_event(
                "MASTER_RECIPE_CREATED", "create", self._name, r.id, "success",
                after={"item_id": r.item_id.id, "nomor_versi": r.nomor_versi, "status": r.status},
            )
        return records

    def write(self, vals):
        if not internal(self.env):
            authorize_admin(self.env, action="write", object_model=self._name)
            locked_fields = {"item_id", "nomor_versi", "hasil_acuan", "satuan_id", "komponen_ids"}
            if any(r.status != "draft" for r in self) and (set(vals) & locked_fields):
                raise ValidationError("Resep aktif atau arsip tidak dapat diubah komposisinya. Gunakan Buat Versi Baru.")
        return super().write(vals)

    def unlink(self):
        if not internal(self.env):
            authorize_admin(self.env, action="unlink", object_model=self._name)
            if any(r.status != "draft" for r in self):
                raise ValidationError("Resep aktif atau arsip tidak dapat dihapus.")
        return super().unlink()

    def action_aktifkan(self):
        authorize_admin(self.env, action="activate", object_model=self._name)
        for r in self:
            if not r.komponen_ids:
                raise ValidationError("Resep harus memiliki minimal satu komponen bahan baku sebelum diaktifkan.")
            if len(set(r.komponen_ids.mapped("item_id").ids)) != len(r.komponen_ids):
                raise ValidationError("Bahan baku pada komponen resep tidak boleh duplikat.")
            overlaps = self.search([
                ("id", "!=", r.id),
                ("item_id", "=", r.item_id.id),
                ("status", "=", "aktif"),
            ])
            for old in overlaps:
                end_date = r.berlaku_mulai - timedelta(days=1)
                if end_date < old.berlaku_mulai:
                    end_date = old.berlaku_mulai
                old.with_context(_inventory_capability=INTERNAL).write({
                    "status": "arsip",
                    "berlaku_sampai": end_date,
                })
            r.with_context(_inventory_capability=INTERNAL).write({"status": "aktif"})
            self.env["bakeslane.audit.service"].sudo().log_event(
                "MASTER_RECIPE_ACTIVATED", "activate", self._name, r.id, "success",
                after={"item_id": r.item_id.id, "nomor_versi": r.nomor_versi},
            )
        return True

    def action_buat_versi_baru(self):
        self.ensure_one()
        authorize_admin(self.env, action="new_version", object_model=self._name)
        last = self.search([("item_id", "=", self.item_id.id)], order="nomor_versi desc", limit=1)
        next_version = (last.nomor_versi if last else 0) + 1
        new_recipe = self.with_context(_inventory_capability=INTERNAL).create({
            "item_id": self.item_id.id,
            "nomor_versi": next_version,
            "hasil_acuan": self.hasil_acuan,
            "satuan_id": self.satuan_id.id,
            "berlaku_mulai": fields.Date.context_today(self),
            "status": "draft",
            "komponen_ids": [
                (0, 0, {
                    "item_id": c.item_id.id,
                    "jumlah": c.jumlah,
                    "satuan_id": c.satuan_id.id,
                })
                for c in self.komponen_ids
            ],
        })
        return {
            "type": "ir.actions.act_window",
            "name": "Versi Resep Baru",
            "res_model": "bakeslane.resep",
            "res_id": new_recipe.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_arsipkan(self):
        authorize_admin(self.env, action="archive", object_model=self._name)
        for r in self:
            r.with_context(_inventory_capability=INTERNAL).write({"status": "arsip"})
            self.env["bakeslane.audit.service"].sudo().log_event(
                "MASTER_RECIPE_ARCHIVED", "archive", self._name, r.id, "success",
                after={"item_id": r.item_id.id, "nomor_versi": r.nomor_versi},
            )
        return True


class RecipeComponent(models.Model):
    _inherit = "bakeslane.komponen.resep"

    resep_id = fields.Many2one(string="Resep")
    item_id = fields.Many2one(string="Bahan Baku")
    jumlah = fields.Float(string="Jumlah")
    satuan_id = fields.Many2one(string="Satuan")

    @api.onchange("item_id")
    def _onchange_item_id(self):
        if self.item_id and not self.satuan_id:
            self.satuan_id = self.item_id.satuan_id

    @api.constrains("resep_id", "item_id", "jumlah", "satuan_id")
    def _check_component(self):
        for r in self:
            if r.item_id.jenis != "bahan_baku":
                raise ValidationError("Komponen resep harus berupa bahan baku.")
            if not math.isfinite(r.jumlah) or r.jumlah <= 0:
                raise ValidationError("Jumlah komponen resep harus bernilai positif.")
            if r.satuan_id.dimensi != r.item_id.satuan_id.dimensi:
                raise ValidationError("Dimensi satuan komponen tidak sesuai dengan satuan dasar bahan.")
            dupes = self.sudo().search_count([
                ("id", "!=", r.id),
                ("resep_id", "=", r.resep_id.id),
                ("item_id", "=", r.item_id.id),
            ])
            if dupes:
                raise ValidationError("Bahan baku tidak boleh duplikat dalam resep yang sama.")

    @api.model_create_multi
    def create(self, vals_list):
        if not internal(self.env):
            authorize_admin(self.env, action="create", object_model=self._name)
            for vals in vals_list:
                recipe = self.env["bakeslane.resep"].browse(vals.get("resep_id")).exists()
                if recipe and recipe.status != "draft":
                    raise ValidationError("Komponen tidak dapat ditambahkan pada resep aktif atau arsip.")
        return super().create(vals_list)

    def write(self, vals):
        if not internal(self.env):
            authorize_admin(self.env, action="write", object_model=self._name)
            if any(r.resep_id.status != "draft" for r in self):
                raise ValidationError("Komponen resep aktif atau arsip tidak dapat diubah.")
        return super().write(vals)

    def unlink(self):
        if not internal(self.env):
            authorize_admin(self.env, action="unlink", object_model=self._name)
            if any(r.resep_id.status != "draft" for r in self):
                raise ValidationError("Komponen resep aktif atau arsip tidak dapat dihapus.")
        return super().unlink()
