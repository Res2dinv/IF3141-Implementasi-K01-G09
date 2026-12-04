import base64
import csv
import io
import json

from odoo import api, fields, models
from odoo.exceptions import UserError

from .guards import authorize_admin


class PosImportWizard(models.TransientModel):
    _name = "bakeslane.pos.import.wizard"
    _description = "Wizard Impor dan Sinkronisasi Data POS"

    @api.model
    def _default_sumber_id(self):
        return (
            self.env["bakeslane.sumber.integrasi"]
            .sudo()
            .search([("aktif", "=", True)], order="id asc", limit=1)
            .id
        )

    sumber_id = fields.Many2one(
        "bakeslane.sumber.integrasi",
        string="Sumber Integrasi",
        required=True,
        default=_default_sumber_id,
    )
    format_berkas = fields.Selection(
        [("csv", "CSV"), ("json", "JSON")],
        string="Format Berkas",
        required=True,
        default="csv",
    )
    berkas = fields.Binary(string="Berkas Impor")
    nama_berkas = fields.Char(string="Nama Berkas")
    json_teks = fields.Text(string="Teks Data (JSON / CSV)")
    cutoff = fields.Datetime(
        string="Waktu Cutoff Rekonsiliasi",
        default=fields.Datetime.now,
    )
    terapkan_dan_rekonsiliasi = fields.Boolean(
        string="Terapkan Stok & Rekonsiliasi Otomatis",
        default=True,
    )

    def _read_raw_text(self):
        if self.berkas:
            try:
                raw_bytes = base64.b64decode(self.berkas)
                return raw_bytes.decode("utf-8-sig")
            except (ValueError, UnicodeDecodeError) as exc:
                raise UserError(f"Berkas impor harus berformat UTF-8 yang valid: {exc}") from exc
        if self.json_teks and self.json_teks.strip():
            return self.json_teks
        return ""

    def _parse_rows(self, raw_text):
        if not raw_text.strip():
            return []
        if self.format_berkas == "json":
            try:
                parsed = json.loads(raw_text)
            except json.JSONDecodeError as exc:
                raise UserError(f"Format JSON tidak valid: {exc}") from exc
            if isinstance(parsed, list):
                return parsed
            if isinstance(parsed, dict):
                for key in ("rows", "transactions", "data"):
                    if isinstance(parsed.get(key), list):
                        return parsed[key]
                return [parsed]
            raise UserError("Konten JSON harus berupa daftar transaksi atau objek transaksi.")

        reader = csv.DictReader(io.StringIO(raw_text.strip()))
        if not reader.fieldnames:
            raise UserError("Berkas CSV kosong atau tidak memiliki header kolom.")
        rows = []
        for raw_row in reader:
            cleaned = {
                key.strip(): (val.strip() if isinstance(val, str) else val)
                for key, val in raw_row.items()
                if key is not None
            }
            if any(val not in (None, "") for val in cleaned.values()):
                rows.append(cleaned)
        return rows

    def action_proses(self):
        self.ensure_one()
        authorize_admin(self.env, action="pos_import", object_model="bakeslane.pos.import.wizard")

        raw_text = self._read_raw_text()
        if not raw_text.strip() and not self.sumber_id.simulasi_gagal and self.sumber_id.jenis_akses != "api":
            raise UserError("Unggah berkas CSV/JSON atau isi teks data POS terlebih dahulu.")

        rows = self._parse_rows(raw_text)
        if raw_text.strip() and not rows:
            raise UserError("Tidak ada baris data transaksi yang dapat diproses dari berkas impor.")

        cutoff = self.cutoff or fields.Datetime.now()
        payload_data = {
            "sumber_id": self.sumber_id.id,
            "format_berkas": self.format_berkas,
            "nama_berkas": self.nama_berkas or f"manual_import.{self.format_berkas}",
            "rows": rows,
            "raw_text": raw_text,
            "cutoff": cutoff,
        }

        service = self.env["bakeslane.service.pos"]
        catatan = self.env["bakeslane.catatan.sistem"]

        if self.terapkan_dan_rekonsiliasi:
            result = service.sinkronkan_penjualan(payload_data, cutoff=cutoff)
            if result and getattr(result, "_name", None) == "bakeslane.catatan.sistem":
                catatan = result[:1]
        else:
            revisions = service.impor_transaksi(payload_data)
            if revisions:
                catatan = revisions[:1].catatan_sistem_id

        if not catatan:
            catatan = (
                self.env["bakeslane.catatan.sistem"]
                .sudo()
                .search(
                    [
                        ("sumber_integrasi_id", "=", self.sumber_id.id),
                        ("jenis", "in", ("pos_sync", "pos_import")),
                    ],
                    order="id desc",
                    limit=1,
                )
            )

        if catatan and len(catatan) == 1:
            return {
                "type": "ir.actions.act_window",
                "name": "Riwayat Sinkronisasi & Impor POS",
                "res_model": "bakeslane.catatan.sistem",
                "res_id": catatan.id,
                "view_id": self.env.ref("bakeslane_pos.view_pos_sync_form").id,
                "view_mode": "form",
                "target": "current",
            }
        return {"type": "ir.actions.client", "tag": "reload"}


class PosFollowUpWizard(models.TransientModel):
    _name = "bakeslane.pos.followup.wizard"
    _description = "Wizard Tindak Lanjut Selisih Rekonsiliasi"

    temuan_id = fields.Many2one(
        "bakeslane.temuan.selisih",
        string="Temuan Selisih",
        required=True,
        ondelete="cascade",
    )
    penyebab = fields.Text(string="Penyebab Selisih", required=True)
    tindakan = fields.Text(string="Tindakan Korektif", required=True)
    detail_dokumen_id = fields.Many2one(
        "bakeslane.detail.dokumen.stok",
        string="Referensi Penyesuaian Stok (FR-02)",
        domain="[('dokumen_id.jenis', 'in', ('PENYESUAIAN', 'penyesuaian'))]",
        ondelete="set null",
    )
    status_sesudah = fields.Selection(
        [
            ("in_progress", "Dalam Pemeriksaan"),
            ("resolved", "Selesai"),
        ],
        string="Status Sesudah",
        required=True,
        default="resolved",
    )

    def action_simpan(self):
        self.ensure_one()
        authorize_admin(
            self.env,
            action="pos_discrepancy_followup",
            object_model="bakeslane.pos.followup.wizard",
        )
        if not (self.penyebab or "").strip() or not (self.tindakan or "").strip():
            raise UserError("Penyebab selisih dan tindakan korektif wajib diisi.")
        self.env["bakeslane.service.pos"].tindak_lanjuti_selisih(
            self.temuan_id,
            {
                "penyebab": self.penyebab.strip(),
                "tindakan": self.tindakan.strip(),
                "detail_dokumen_id": self.detail_dokumen_id.id if self.detail_dokumen_id else False,
                "status_sesudah": self.status_sesudah,
            },
        )
        return {"type": "ir.actions.act_window_close"}


class PosMappingWizard(models.TransientModel):
    _name = "bakeslane.pos.mapping.wizard"
    _description = "Wizard Pemetaan Produk POS ke Item Persediaan"

    produk_sumber_id = fields.Many2one(
        "bakeslane.produk.sumber.pos",
        string="Produk Sumber POS",
        required=True,
        readonly=True,
        ondelete="cascade",
    )
    sumber_id = fields.Many2one(
        related="produk_sumber_id.sumber_id",
        string="Sumber Integrasi",
        readonly=True,
    )
    id_produk_eksternal = fields.Char(
        related="produk_sumber_id.id_produk_eksternal",
        string="ID Produk Eksternal",
        readonly=True,
    )
    nama_sumber = fields.Char(
        related="produk_sumber_id.nama_sumber",
        string="Nama Produk Sumber",
        readonly=True,
    )
    item_id = fields.Many2one(
        "bakeslane.item.persediaan",
        string="Item Persediaan",
        required=True,
        domain="[('aktif', '=', True)]",
    )

    def action_simpan(self):
        self.ensure_one()
        authorize_admin(
            self.env,
            action="pos_map_product",
            object_model="bakeslane.pos.mapping.wizard",
        )
        prod = self.produk_sumber_id
        if prod.berlaku_sampai:
            raise UserError("Versi pemetaan produk POS yang sudah historis tidak dapat dipetakan ulang.")
        mapped = self.env["bakeslane.service.pos"].petakan_produk(
            {
                "sumber_id": prod.sumber_id.id,
                "id_produk_eksternal": prod.id_produk_eksternal,
                "nama_sumber": prod.nama_sumber,
                "item_id": self.item_id.id,
                "data_sumber": prod.data_sumber or {},
                "catatan_sistem_id": prod.catatan_sistem_id.id if prod.catatan_sistem_id else False,
            }
        )
        if mapped and getattr(mapped, "_name", None) == "bakeslane.produk.sumber.pos" and len(mapped) == 1:
            return {
                "type": "ir.actions.act_window",
                "name": "Pemetaan Produk POS",
                "res_model": "bakeslane.produk.sumber.pos",
                "res_id": mapped.id,
                "view_mode": "form",
                "target": "current",
            }
        return {"type": "ir.actions.client", "tag": "reload"}
