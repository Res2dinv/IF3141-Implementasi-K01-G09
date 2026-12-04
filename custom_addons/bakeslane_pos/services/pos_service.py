from collections import defaultdict
import csv
from datetime import datetime, timezone
import hashlib
import io
import json
import math

from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools import json_default

from ..models.guards import INTERNAL, authorize_admin, authorize_config
from ..models.integration_models import contains_raw_secret
from .stock_bridge import InsufficientPosStockError

ALLOWED_ACCESS_TYPES = ("scheduled_import", "api")
ALLOWED_SOURCE_STATUSES = ("paid", "completed", "cancelled", "corrected", "refunded")
FORBIDDEN_SECRET_KEYS = {
    "password",
    "passwd",
    "pwd",
    "secret",
    "client_secret",
    "api_key",
    "api-key",
    "apikey",
    "access_token",
    "refresh_token",
    "auth_token",
    "token",
}


def _json_source(value):
    """Serialize dates in raw source snapshots as Odoo 19 fields.Json did."""
    return json.loads(json.dumps(value, ensure_ascii=False, default=json_default))


class PosService(models.AbstractModel):
    _inherit = "bakeslane.service.pos"

    def _parse_datetime(self, value):
        if not value:
            return None
        if isinstance(value, datetime):
            if value.tzinfo is not None:
                return value.astimezone(timezone.utc).replace(tzinfo=None)
            return value
        if isinstance(value, str):
            text = value.strip()
            if not text:
                return None
            try:
                return fields.Datetime.to_datetime(text)
            except (ValueError, TypeError):
                pass
            try:
                iso = text[:-1] + "+00:00" if text.endswith("Z") else text
                parsed = datetime.fromisoformat(iso)
                if parsed.tzinfo is not None:
                    parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
                return parsed
            except ValueError:
                pass
            for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%d/%m/%Y %H:%M:%S", "%d/%m/%Y"):
                try:
                    return datetime.strptime(text, fmt)
                except ValueError:
                    continue
        return None

    def _parse_float(self, value, default=None):
        if isinstance(value, bool) or value is None or value == "":
            return default
        try:
            num = float(value)
        except (TypeError, ValueError):
            return default
        if not math.isfinite(num):
            return default
        return num

    def _resolve_source(self, data):
        Sumber = self.env["bakeslane.sumber.integrasi"].sudo()
        sumber_val = data.get("sumber_id")
        if hasattr(sumber_val, "id"):
            sumber = sumber_val.sudo().exists()
        elif sumber_val:
            sumber = Sumber.browse(int(sumber_val)).exists()
        elif data.get("sumber_kode"):
            sumber = Sumber.search([("kode", "=", str(data["sumber_kode"]).strip())], limit=1)
        else:
            sumber = Sumber.search([("aktif", "=", True)], order="id asc", limit=1)
        if not sumber:
            raise ValidationError("Sumber integrasi POS tidak ditemukan.")
        if not sumber.aktif:
            raise ValidationError("Sumber integrasi POS tidak aktif.")
        return sumber

    def _next_sync_code(self):
        return self.env["ir.sequence"].sudo().next_by_code("bakeslane.pos.sync") or "IMP-POS/NEW"

    def _parse_input_rows(self, data, sumber):
        if isinstance(data.get("rows"), list):
            return data["rows"]
        for key in ("transaksi", "transactions", "items"):
            if isinstance(data.get(key), list):
                return data[key]
        payload = data.get("payload")
        if isinstance(payload, list):
            return payload
        if isinstance(payload, dict):
            for key in ("rows", "transactions", "transaksi", "items", "data"):
                if isinstance(payload.get(key), list):
                    return payload[key]
            return [payload]
        raw_text = data.get("raw_text") or data.get("json_text") or data.get("csv_text") or ""
        if not isinstance(raw_text, str) or not raw_text.strip():
            return []
        fmt = (data.get("format_berkas") or "").strip().lower()
        stripped = raw_text.strip()
        if fmt == "json" or (not fmt and stripped[0] in ("[", "{")):
            try:
                parsed = json.loads(stripped)
            except json.JSONDecodeError as exc:
                raise ValidationError(f"Format JSON data POS tidak valid: {exc}") from exc
            if isinstance(parsed, list):
                return parsed
            if isinstance(parsed, dict):
                for key in ("rows", "transactions", "transaksi", "items", "data"):
                    if isinstance(parsed.get(key), list):
                        return parsed[key]
                return [parsed]
            raise ValidationError("Data JSON POS harus berupa objek atau daftar transaksi.")
        reader = csv.DictReader(io.StringIO(stripped))
        if not reader.fieldnames:
            raise ValidationError("Berkas CSV POS tidak memiliki header kolom.")
        rows = []
        for raw_row in reader:
            cleaned = {
                k.strip(): (v.strip() if isinstance(v, str) else v)
                for k, v in raw_row.items()
                if k is not None
            }
            if any(v not in (None, "") for v in cleaned.values()):
                rows.append(cleaned)
        return rows

    def _extract_line_dicts(self, raw_row):
        for key in ("lines", "details", "detail_ids", "items", "baris", "line_items", "produk"):
            if isinstance(raw_row.get(key), list):
                return raw_row[key], True
        return [raw_row], False

    def _canonical_hash(self, trx_payload):
        normalized_lines = []
        for line in trx_payload["lines"]:
            qty = self._parse_float(line.get("jumlah"), default=line.get("jumlah"))
            val = self._parse_float(line.get("nilai_baris"), default=0.0)
            normalized_lines.append(
                {
                    "id_baris_sumber": str(line.get("id_baris_sumber") or "").strip(),
                    "id_produk_eksternal": str(
                        line.get("id_produk_eksternal") or line.get("sku") or ""
                    ).strip(),
                    "nama_sumber": str(line.get("nama_sumber") or "").strip(),
                    "jumlah": qty,
                    "nilai_baris": val,
                }
            )
        canonical = {
            "id_transaksi_eksternal": trx_payload["id_transaksi_eksternal"],
            "waktu_transaksi": fields.Datetime.to_string(trx_payload["waktu_transaksi"]),
            "waktu_sumber": (
                fields.Datetime.to_string(trx_payload["waktu_sumber"])
                if trx_payload["waktu_sumber"]
                else None
            ),
            "status_sumber": trx_payload["status_sumber"],
            "kanal": trx_payload["kanal"] or None,
            "versi_sumber": trx_payload["versi_sumber"] or None,
            "nilai_transaksi": trx_payload["nilai_transaksi"],
            "lines": normalized_lines,
        }
        encoded = json.dumps(canonical, sort_keys=True, ensure_ascii=False).encode("utf-8")
        return hashlib.sha256(encoded).hexdigest()

    def _get_or_stub_pos_product(self, sumber, sku, nama_sumber, catatan, now):
        PosProduct = self.env["bakeslane.produk.sumber.pos"].sudo()
        existing = PosProduct.search(
            [
                ("sumber_id", "=", sumber.id),
                ("id_produk_eksternal", "=", sku),
                ("berlaku_sampai", "=", False),
            ],
            order="versi desc, id desc",
            limit=1,
        )
        if existing:
            return existing
        latest = PosProduct.search(
            [("sumber_id", "=", sumber.id), ("id_produk_eksternal", "=", sku)],
            order="versi desc, id desc",
            limit=1,
        )
        next_version = (latest.versi if latest else 0) + 1
        label = nama_sumber or (latest.nama_sumber if latest else sku)
        return PosProduct.with_context(_pos_capability=INTERNAL).create(
            {
                "sumber_id": sumber.id,
                "id_produk_eksternal": sku,
                "nama_sumber": label,
                "data_sumber": {"id_produk_eksternal": sku, "nama_sumber": label},
                "catatan_sistem_id": catatan.id,
                "waktu_sumber": now,
                "versi": next_version,
                "item_id": False,
                "berlaku_mulai": now,
                "berlaku_sampai": False,
                "pengguna_id": self.env.uid,
            }
        )

    def _evaluate_revision(self, revisi, relink_active=False):
        PosProduct = self.env["bakeslane.produk.sumber.pos"].sudo()
        sumber = revisi.transaksi_id.sumber_id
        can_relink = (
            relink_active
            and revisi.status_penerapan_stok in ("pending", "unapplied", "pending_discrepancy")
            and revisi.transaksi_id.revisi_stok_diterapkan_id != revisi
        )
        has_invalid = False
        has_unmapped = False
        unmapped_skus = []

        for detail in revisi.detail_ids.sorted("nomor_baris"):
            raw = detail.data_sumber if isinstance(detail.data_sumber, dict) else {}
            sku = str(
                (detail.produk_sumber_id.id_produk_eksternal if detail.produk_sumber_id else "")
                or raw.get("id_produk_eksternal")
                or raw.get("sku")
                or ""
            ).strip()
            if can_relink and sku:
                current_prod = detail.produk_sumber_id
                if (
                    not current_prod
                    or current_prod.berlaku_sampai
                    or not current_prod.item_id
                    or not current_prod.item_id.aktif
                ):
                    active_prod = PosProduct.search(
                        [
                            ("sumber_id", "=", sumber.id),
                            ("id_produk_eksternal", "=", sku),
                            ("berlaku_sampai", "=", False),
                        ],
                        order="versi desc, id desc",
                        limit=1,
                    )
                    if active_prod and active_prod != current_prod:
                        detail.sudo().with_context(_pos_capability=INTERNAL).write(
                            {"produk_sumber_id": active_prod.id}
                        )

            qty_ok = math.isfinite(detail.jumlah) and detail.jumlah > 0
            if not sku or not qty_ok:
                line_status = "invalid"
                has_invalid = True
            elif (
                not detail.produk_sumber_id
                or not detail.produk_sumber_id.item_id
                or not detail.produk_sumber_id.item_id.aktif
            ):
                line_status = "unmapped"
                has_unmapped = True
                if sku not in unmapped_skus:
                    unmapped_skus.append(sku)
            else:
                line_status = "valid"

            if detail.status_data != line_status:
                detail.sudo().with_context(_pos_capability=INTERNAL).write(
                    {"status_data": line_status}
                )

        if (
            not revisi.detail_ids
            or revisi.status_sumber not in ALLOWED_SOURCE_STATUSES
            or has_invalid
        ):
            rev_status = "invalid"
        elif has_unmapped:
            rev_status = "unmapped"
        else:
            rev_status = "valid"

        if revisi.status_validasi != rev_status:
            revisi.sudo().with_context(_pos_capability=INTERNAL).write(
                {"status_validasi": rev_status}
            )
        return rev_status, unmapped_skus

    def _source_snapshot(self, sumber):
        return {
            "kode": sumber.kode,
            "nama": sumber.nama,
            "identitas_outlet": sumber.identitas_outlet,
            "jenis_akses": sumber.jenis_akses,
            "aktif": sumber.aktif,
            "lokasi_id": sumber.lokasi_id.id if sumber.lokasi_id else False,
            "endpoint": sumber.endpoint or "",
            "jadwal_cron": sumber.jadwal_cron or "",
            "konfigurasi_referensi": sumber.konfigurasi_referensi or "",
            "simulasi_gagal": sumber.simulasi_gagal,
        }

    def atur_konfigurasi(self, data):
        authorize_config(
            self.env, action="pos_config", object_model="bakeslane.sumber.integrasi"
        )
        if not isinstance(data, dict):
            raise ValidationError("Data konfigurasi konektor POS harus berupa objek.")

        for key, val in data.items():
            if str(key).strip().lower() in FORBIDDEN_SECRET_KEYS and val not in (
                None,
                False,
                "",
            ):
                raise ValidationError(
                    "Konfigurasi konektor tidak boleh menyimpan kredensial atau token mentah."
                )
            if isinstance(val, str) and contains_raw_secret(val):
                raise ValidationError(
                    "Konfigurasi konektor tidak boleh menyimpan kredensial atau token mentah."
                )

        Sumber = self.env["bakeslane.sumber.integrasi"].sudo()
        existing = Sumber
        sumber_ref = data.get("sumber_id") or data.get("id")
        if sumber_ref:
            existing = Sumber.browse(
                sumber_ref.id if hasattr(sumber_ref, "id") else int(sumber_ref)
            ).exists()
            if not existing:
                raise ValidationError("Sumber integrasi POS tidak ditemukan.")
        elif data.get("kode"):
            existing = Sumber.search(
                [("kode", "=", str(data["kode"]).strip())], limit=1
            )

        kode = (
            str(data["kode"]).strip()
            if "kode" in data and data["kode"] is not None
            else (existing.kode if existing else "")
        )
        nama = (
            str(data["nama"]).strip()
            if "nama" in data and data["nama"] is not None
            else (existing.nama if existing else "")
        )
        identitas_outlet = (
            str(data["identitas_outlet"]).strip()
            if "identitas_outlet" in data and data["identitas_outlet"] is not None
            else (existing.identitas_outlet if existing else "")
        )
        jenis_akses = (
            str(data["jenis_akses"]).strip()
            if "jenis_akses" in data and data["jenis_akses"] is not None
            else (existing.jenis_akses if existing else "")
        )

        if not all((kode, nama, identitas_outlet, jenis_akses)):
            raise ValidationError(
                "Field kode, nama, identitas_outlet, dan jenis_akses wajib diisi."
            )
        if jenis_akses not in ALLOWED_ACCESS_TYPES:
            raise ValidationError(
                "jenis_akses harus bernilai 'scheduled_import' atau 'api'."
            )

        vals = {
            "kode": kode,
            "nama": nama,
            "identitas_outlet": identitas_outlet,
            "jenis_akses": jenis_akses,
        }
        if "aktif" in data:
            vals["aktif"] = bool(data["aktif"])
        if "konfigurasi_referensi" in data:
            vals["konfigurasi_referensi"] = data["konfigurasi_referensi"] or False
        if "endpoint" in data:
            vals["endpoint"] = data["endpoint"] or False
        if "jadwal_cron" in data:
            vals["jadwal_cron"] = data["jadwal_cron"] or False
        if "simulasi_gagal" in data:
            vals["simulasi_gagal"] = bool(data["simulasi_gagal"])
        if "lokasi_id" in data:
            loc_val = data["lokasi_id"]
            if not loc_val:
                raise ValidationError("Lokasi outlet default harus valid dan aktif.")
            loc_id = loc_val.id if hasattr(loc_val, "id") else int(loc_val)
            loc = self.env["bakeslane.lokasi"].sudo().browse(loc_id).exists()
            if not loc or not loc.aktif:
                raise ValidationError("Lokasi outlet default tidak ditemukan atau tidak aktif.")
            vals["lokasi_id"] = loc.id

        before_snapshot = self._source_snapshot(existing) if existing else {}
        if existing:
            existing.sudo().with_context(
                _skip_pos_config_audit=True,
                _pos_capability=INTERNAL,
            ).write(vals)
            sumber = existing
        else:
            sumber = Sumber.with_context(
                _skip_pos_config_audit=True,
                _pos_capability=INTERNAL,
            ).create(vals)

        self.env["bakeslane.audit.service"].sudo().log_event(
            "TECH_POS_CONFIG_UPDATED",
            "configure",
            "bakeslane.sumber.integrasi",
            sumber.id,
            "success",
            before=before_snapshot,
            after=self._source_snapshot(sumber),
        )
        return sumber

    def petakan_produk(self, data):
        authorize_admin(
            self.env, action="pos_map_product", object_model="bakeslane.produk.sumber.pos"
        )
        if not isinstance(data, dict):
            raise ValidationError("Data pemetaan produk POS harus berupa objek.")

        sumber = self._resolve_source(data)
        sku = str(data.get("id_produk_eksternal") or "").strip()
        if not sku:
            raise ValidationError("id_produk_eksternal wajib diisi untuk pemetaan produk POS.")

        item_val = data.get("item_id")
        if not item_val:
            raise ValidationError("Item persediaan tujuan pemetaan wajib diisi.")
        item_id = item_val.id if hasattr(item_val, "id") else int(item_val)
        item = self.env["bakeslane.item.persediaan"].sudo().browse(item_id).exists()
        if not item or not item.aktif:
            raise ValidationError("Item persediaan tidak ditemukan atau tidak aktif.")

        now = fields.Datetime.now()
        PosProduct = self.env["bakeslane.produk.sumber.pos"].sudo()
        existing_versions = PosProduct.search(
            [("sumber_id", "=", sumber.id), ("id_produk_eksternal", "=", sku)],
            order="versi desc, id desc",
        )
        latest = existing_versions[:1]
        nama_sumber = str(
            data.get("nama_sumber") or (latest.nama_sumber if latest else "") or sku
        ).strip()
        data_sumber = data.get("data_sumber")
        if not isinstance(data_sumber, dict) or not data_sumber:
            data_sumber = {"id_produk_eksternal": sku, "nama_sumber": nama_sumber}

        catatan_id = data.get("catatan_sistem_id")
        catatan = (
            self.env["bakeslane.catatan.sistem"].sudo().browse(int(catatan_id)).exists()
            if catatan_id
            else self.env["bakeslane.catatan.sistem"]
        )
        if not catatan:
            catatan = (
                self.env["bakeslane.catatan.sistem"]
                .sudo()
                .with_context(_pos_capability=INTERNAL)
                .create(
                    {
                        "jenis": "pos_mapping",
                        "status": "success",
                        "scope": "technical",
                        "pengguna_id": self.env.uid,
                        "sumber_integrasi_id": sumber.id,
                        "mulai": now,
                        "selesai": now,
                        "payload": {
                            "id_produk_eksternal": sku,
                            "nama_sumber": nama_sumber,
                            "item_id": item.id,
                        },
                    }
                )
            )

        for prev in existing_versions.filtered(
            lambda r: not r.berlaku_sampai or r.berlaku_sampai > now
        ):
            end_time = now if now >= prev.berlaku_mulai else prev.berlaku_mulai
            prev.with_context(_pos_capability=INTERNAL).write(
                {"berlaku_sampai": end_time}
            )

        next_version = max(existing_versions.mapped("versi") or [0]) + 1
        waktu_sumber = self._parse_datetime(data.get("waktu_sumber")) or now
        mapped = PosProduct.with_context(_pos_capability=INTERNAL).create(
            {
                "sumber_id": sumber.id,
                "id_produk_eksternal": sku,
                "nama_sumber": nama_sumber,
                "data_sumber": _json_source(data_sumber),
                "catatan_sistem_id": catatan.id,
                "waktu_sumber": waktu_sumber,
                "versi": next_version,
                "item_id": item.id,
                "berlaku_mulai": now,
                "berlaku_sampai": False,
                "pengguna_id": self.env.uid,
            }
        )

        DetailLine = self.env["bakeslane.detail.revisi.pos"].sudo()
        candidate_details = DetailLine.search(
            [
                ("revisi_id.transaksi_id.sumber_id", "=", sumber.id),
                (
                    "revisi_id.status_penerapan_stok",
                    "in",
                    ("pending", "unapplied", "pending_discrepancy"),
                ),
            ],
            order="id asc",
        )
        affected_revisions = self.env["bakeslane.revisi.transaksi.pos"]
        for detail in candidate_details:
            if detail.revisi_id.transaksi_id.revisi_stok_diterapkan_id == detail.revisi_id:
                continue
            raw = detail.data_sumber if isinstance(detail.data_sumber, dict) else {}
            det_sku = str(
                (detail.produk_sumber_id.id_produk_eksternal if detail.produk_sumber_id else "")
                or raw.get("id_produk_eksternal")
                or raw.get("sku")
                or ""
            ).strip()
            if det_sku != sku:
                continue
            if (
                not detail.produk_sumber_id
                or not detail.produk_sumber_id.item_id
                or not detail.produk_sumber_id.item_id.aktif
                or detail.produk_sumber_id.berlaku_sampai
            ):
                detail.with_context(_pos_capability=INTERNAL).write(
                    {"produk_sumber_id": mapped.id}
                )
                affected_revisions |= detail.revisi_id

        if affected_revisions:
            self.validasi_revisi(affected_revisions)
        return mapped

    def _record_failed_sync(self, sumber, now, cutoff, kode_sinkron, nama_berkas, error_code, error_message):
        self.env["bakeslane.audit.service"].sudo().record_failure(
            "TECH_POS_SYNC_FAILED",
            "sync",
            "bakeslane.sumber.integrasi",
            error_code,
        )
        sumber.sudo().with_context(_pos_capability=INTERNAL).write(
            {
                "waktu_sinkron_terakhir": now,
                "status_sinkron_terakhir": "failed",
            }
        )
        return (
            self.env["bakeslane.catatan.sistem"]
            .sudo()
            .with_context(_pos_capability=INTERNAL)
            .create(
                {
                    "jenis": "pos_sync",
                    "status": "failed",
                    "scope": "technical",
                    "pengguna_id": self.env.uid,
                    "sumber_integrasi_id": sumber.id,
                    "mulai": now,
                    "selesai": now,
                    "cutoff": cutoff,
                    "payload": {
                        "kode_sinkron": kode_sinkron,
                        "nama_berkas": nama_berkas,
                        "jumlah_sukses": 0,
                        "jumlah_gagal": 0,
                        "jumlah_duplikat": 0,
                        "jumlah_belum_terpetakan": 0,
                        "failed_rows": [],
                        "unmapped_skus": [],
                        "error_code": error_code,
                        "error_message": error_message,
                    },
                }
            )
        )

    def impor_transaksi(self, data):
        authorize_admin(
            self.env, action="pos_import", object_model="bakeslane.revisi.transaksi.pos"
        )
        if not isinstance(data, dict):
            raise ValidationError("Data impor POS harus berupa objek.")

        sumber = self._resolve_source(data)
        now = fields.Datetime.now()
        cutoff = self._parse_datetime(data.get("cutoff")) or now
        nama_berkas = str(data.get("nama_berkas") or "import_pos").strip()
        kode_sinkron = self._next_sync_code()

        if sumber.simulasi_gagal or data.get("simulasi_gagal"):
            self._record_failed_sync(
                sumber,
                now,
                cutoff,
                kode_sinkron,
                nama_berkas,
                "CONNECTION_FAILED",
                "Koneksi ke sumber integrasi POS gagal atau terputus (CONNECTION_FAILED).",
            )
            return self.env["bakeslane.revisi.transaksi.pos"]

        try:
            raw_rows = self._parse_input_rows(data, sumber)
        except (ConnectionError, TimeoutError, OSError) as exc:
            self._record_failed_sync(
                sumber,
                now,
                cutoff,
                kode_sinkron,
                nama_berkas,
                "CONNECTION_FAILED",
                f"Gangguan koneksi sumber POS: {exc}",
            )
            return self.env["bakeslane.revisi.transaksi.pos"]

        failed_rows = []
        grouped_transactions = {}
        grouped_order = []
        invalid_ext_ids = set()
        invalid_reasons = {}
        rows_by_ext = defaultdict(list)
        recorded_failed_indices = set()

        for idx, row in enumerate(raw_rows, start=1):
            if not isinstance(row, dict):
                failed_rows.append(
                    {"row": idx, "id_transaksi_eksternal": "", "reason": "Format baris bukan objek."}
                )
                recorded_failed_indices.add(idx)
                continue

            ext_id = str(row.get("id_transaksi_eksternal") or "").strip()
            if ext_id:
                rows_by_ext[ext_id].append(idx)
            waktu_trx = self._parse_datetime(row.get("waktu_transaksi"))
            status_sumber = str(row.get("status_sumber") or "").strip().lower()

            if not ext_id or not waktu_trx or not status_sumber:
                missing_parts = []
                if not ext_id:
                    missing_parts.append("id_transaksi_eksternal")
                if not waktu_trx:
                    missing_parts.append("waktu_transaksi")
                if not status_sumber:
                    missing_parts.append("status_sumber")
                reason = "Data header tidak lengkap/valid: " + ", ".join(missing_parts)
                if ext_id:
                    invalid_ext_ids.add(ext_id)
                    invalid_reasons.setdefault(ext_id, reason)
                failed_rows.append(
                    {
                        "row": idx,
                        "id_transaksi_eksternal": ext_id or f"BARIS-{idx}",
                        "reason": reason,
                    }
                )
                recorded_failed_indices.add(idx)
                continue

            if status_sumber not in ALLOWED_SOURCE_STATUSES:
                reason = f"status_sumber tidak dikenal: {status_sumber}"
                invalid_ext_ids.add(ext_id)
                invalid_reasons.setdefault(ext_id, reason)
                failed_rows.append(
                    {
                        "row": idx,
                        "id_transaksi_eksternal": ext_id,
                        "reason": reason,
                    }
                )
                recorded_failed_indices.add(idx)
                continue

            line_dicts, has_nested_lines = self._extract_line_dicts(row)
            waktu_sumber = self._parse_datetime(row.get("waktu_sumber"))
            kanal = str(row.get("kanal") or "").strip() or False
            versi_sumber = str(row.get("versi_sumber") or "").strip() or False
            nilai_transaksi = self._parse_float(row.get("nilai_transaksi"))

            if ext_id not in grouped_transactions:
                grouped_order.append(ext_id)
                grouped_transactions[ext_id] = {
                    "row": idx,
                    "id_transaksi_eksternal": ext_id,
                    "waktu_transaksi": waktu_trx,
                    "waktu_sumber": waktu_sumber,
                    "status_sumber": status_sumber,
                    "kanal": kanal,
                    "versi_sumber": versi_sumber,
                    "nilai_transaksi": nilai_transaksi,
                    "lines": [],
                    "raw_rows": [],
                }
            bucket = grouped_transactions[ext_id]
            if bucket["nilai_transaksi"] is None and nilai_transaksi is not None:
                bucket["nilai_transaksi"] = nilai_transaksi
            elif (
                bucket["nilai_transaksi"] is not None
                and nilai_transaksi is not None
                and abs(bucket["nilai_transaksi"] - nilai_transaksi) > 1e-6
            ):
                reason = (
                    f"nilai_transaksi tidak konsisten antar baris: "
                    f"{bucket['nilai_transaksi']:g} != {nilai_transaksi:g}."
                )
                invalid_ext_ids.add(ext_id)
                invalid_reasons.setdefault(ext_id, reason)
                failed_rows.append(
                    {
                        "row": idx,
                        "id_transaksi_eksternal": ext_id,
                        "reason": reason,
                    }
                )
                recorded_failed_indices.add(idx)

            bucket["raw_rows"].append(row)
            if has_nested_lines:
                for line_dict in line_dicts:
                    if isinstance(line_dict, dict):
                        bucket["lines"].append(line_dict)
            else:
                has_line_fields = any(
                    k in row
                    for k in ("id_produk_eksternal", "sku", "nama_sumber", "jumlah", "nilai_baris")
                )
                if has_line_fields:
                    bucket["lines"].append(row)

        if invalid_ext_ids:
            for ext_id in sorted(invalid_ext_ids):
                grouped_transactions.pop(ext_id, None)
                for row_idx in rows_by_ext.get(ext_id, ()):
                    if row_idx not in recorded_failed_indices:
                        failed_rows.append(
                            {
                                "row": row_idx,
                                "id_transaksi_eksternal": ext_id,
                                "reason": invalid_reasons.get(
                                    ext_id,
                                    "Header transaksi multi-baris tidak valid atau tidak konsisten.",
                                ),
                            }
                        )
                        recorded_failed_indices.add(row_idx)
            grouped_order = [ext_id for ext_id in grouped_order if ext_id not in invalid_ext_ids]
            failed_rows.sort(key=lambda item: item.get("row", 0))

        Catatan = self.env["bakeslane.catatan.sistem"].sudo()
        catatan = Catatan.with_context(_pos_capability=INTERNAL).create(
            {
                "jenis": "pos_import",
                "status": "running",
                "scope": "technical",
                "pengguna_id": self.env.uid,
                "sumber_integrasi_id": sumber.id,
                "mulai": now,
                "cutoff": cutoff,
                "payload": {
                    "kode_sinkron": kode_sinkron,
                    "nama_berkas": nama_berkas,
                    "jumlah_sukses": 0,
                    "jumlah_gagal": len(failed_rows),
                    "jumlah_duplikat": 0,
                    "jumlah_belum_terpetakan": 0,
                    "failed_rows": list(failed_rows),
                    "unmapped_skus": [],
                },
            }
        )

        Transaksi = self.env["bakeslane.transaksi.pos"].sudo()
        Revisi = self.env["bakeslane.revisi.transaksi.pos"].sudo()
        Detail = self.env["bakeslane.detail.revisi.pos"].sudo()

        created_revisions = self.env["bakeslane.revisi.transaksi.pos"]
        jumlah_sukses = 0
        jumlah_duplikat = 0
        unmapped_skus = []

        for ext_id in grouped_order:
            trx_data = grouped_transactions[ext_id]
            if trx_data["nilai_transaksi"] is None:
                line_sum = 0.0
                has_line_val = False
                for line in trx_data["lines"]:
                    lv = self._parse_float(line.get("nilai_baris"))
                    if lv is not None:
                        line_sum += lv
                        has_line_val = True
                trx_data["nilai_transaksi"] = line_sum if has_line_val else 0.0

            hash_isi = self._canonical_hash(trx_data)
            trx = Transaksi.search(
                [("sumber_id", "=", sumber.id), ("id_transaksi_eksternal", "=", ext_id)],
                limit=1,
            )
            if (
                trx
                and trx.revisi_sumber_berlaku_id
                and trx.revisi_sumber_berlaku_id.hash_isi == hash_isi
            ):
                jumlah_duplikat += 1
                continue

            if not trx:
                trx = Transaksi.with_context(_pos_capability=INTERNAL).create(
                    {
                        "sumber_id": sumber.id,
                        "id_transaksi_eksternal": ext_id,
                    }
                )

            last_rev = trx.revisi_sumber_berlaku_id or trx.revisi_ids.sorted(
                "nomor_internal", reverse=True
            )[:1]
            next_nomor = (last_rev.nomor_internal if last_rev else 0) + 1
            raw_source_data = (
                trx_data["raw_rows"][0]
                if len(trx_data["raw_rows"]) == 1
                else {"rows": trx_data["raw_rows"]}
            )

            revisi = Revisi.with_context(_pos_capability=INTERNAL).create(
                {
                    "transaksi_id": trx.id,
                    "nomor_internal": next_nomor,
                    "versi_sumber": trx_data["versi_sumber"],
                    "revisi_sebelumnya_id": last_rev.id if last_rev else False,
                    "catatan_sistem_id": catatan.id,
                    "hash_isi": hash_isi,
                    "waktu_transaksi": trx_data["waktu_transaksi"],
                    "waktu_sumber": trx_data["waktu_sumber"] or trx_data["waktu_transaksi"],
                    "kanal": trx_data["kanal"],
                    "nilai_transaksi": trx_data["nilai_transaksi"],
                    "status_sumber": trx_data["status_sumber"],
                    "status_validasi": "invalid",
                    "status_penerapan_stok": "pending",
                    "data_sumber": _json_source(raw_source_data),
                }
            )

            for line_idx, line_dict in enumerate(trx_data["lines"], start=1):
                sku = str(
                    line_dict.get("id_produk_eksternal") or line_dict.get("sku") or ""
                ).strip()
                nama_prod = str(line_dict.get("nama_sumber") or sku or "").strip()
                qty_parsed = self._parse_float(line_dict.get("jumlah"))
                qty_val = qty_parsed if qty_parsed is not None else 0.0
                nilai_baris = self._parse_float(line_dict.get("nilai_baris"), default=0.0)
                id_baris_sumber = str(line_dict.get("id_baris_sumber") or "").strip() or False

                produk_sumber = (
                    self._get_or_stub_pos_product(sumber, sku, nama_prod, catatan, now)
                    if sku
                    else self.env["bakeslane.produk.sumber.pos"]
                )
                line_raw = dict(line_dict)
                if not line_raw:
                    line_raw = {"nomor_baris": line_idx}

                Detail.with_context(_pos_capability=INTERNAL).create(
                    {
                        "revisi_id": revisi.id,
                        "nomor_baris": line_idx,
                        "id_baris_sumber": id_baris_sumber,
                        "produk_sumber_id": produk_sumber.id if produk_sumber else False,
                        "jumlah": qty_val,
                        "nilai_baris": nilai_baris,
                        "status_data": "invalid",
                        "data_sumber": _json_source(line_raw),
                    }
                )

            trx.with_context(_pos_capability=INTERNAL).write(
                {"revisi_sumber_berlaku_id": revisi.id}
            )
            rev_status, rev_unmapped = self._evaluate_revision(revisi, relink_active=False)
            for sku in rev_unmapped:
                if sku not in unmapped_skus:
                    unmapped_skus.append(sku)
            if rev_status == "valid":
                jumlah_sukses += 1
            elif rev_status == "invalid":
                failed_rows.append(
                    {
                        "row": trx_data["row"],
                        "id_transaksi_eksternal": ext_id,
                        "reason": "Baris transaksi tidak valid (SKU kosong, jumlah <= 0, atau tanpa detail).",
                    }
                )
            created_revisions |= revisi

        jumlah_gagal = len(failed_rows)
        jumlah_unmapped = len(unmapped_skus)
        if jumlah_sukses == 0 and jumlah_duplikat == 0 and (jumlah_gagal > 0 or jumlah_unmapped > 0):
            final_status = "failed"
        elif jumlah_gagal > 0 or jumlah_unmapped > 0:
            final_status = "partial"
        else:
            final_status = "success"

        catatan.with_context(_pos_capability=INTERNAL).write(
            {
                "status": final_status,
                "selesai": fields.Datetime.now(),
                "payload": {
                    "kode_sinkron": kode_sinkron,
                    "nama_berkas": nama_berkas,
                    "jumlah_sukses": jumlah_sukses,
                    "jumlah_gagal": jumlah_gagal,
                    "jumlah_duplikat": jumlah_duplikat,
                    "jumlah_belum_terpetakan": jumlah_unmapped,
                    "failed_rows": failed_rows,
                    "unmapped_skus": unmapped_skus,
                },
            }
        )
        return created_revisions

    def validasi_revisi(self, revisi):
        if not revisi:
            return False
        for rev in revisi:
            self._evaluate_revision(rev, relink_active=True)
        return all(rev.siap_diterapkan() for rev in revisi)

    def terapkan_penjualan(self, revisi):
        authorize_admin(
            self.env, action="pos_apply_sale", object_model="bakeslane.revisi.transaksi.pos"
        )
        revisi.ensure_one()
        trx = revisi.transaksi_id

        self.env.flush_all()
        self.env.cr.execute(
            "SELECT id FROM bakeslane_transaksi_pos WHERE id = %s FOR UPDATE",
            [trx.id],
        )

        Posting = self.env["bakeslane.posting.stok"].sudo()
        if trx.revisi_stok_diterapkan_id == revisi or revisi.status_penerapan_stok in (
            "applied",
            "not_applicable",
        ):
            return Posting.search([("revisi_pos_id", "=", revisi.id)], limit=1)

        if not self.validasi_revisi(revisi):
            raise ValidationError(
                "Revisi transaksi POS belum valid atau belum seluruhnya terpetakan ke item persediaan."
            )

        location = trx.sumber_id.lokasi_id
        if not location or not location.aktif:
            raise ValidationError("Sumber integrasi POS belum memiliki lokasi outlet aktif.")

        prior_rev = trx.revisi_stok_diterapkan_id
        prior_posting = (
            Posting.search([("revisi_pos_id", "=", prior_rev.id)], limit=1)
            if prior_rev
            else Posting
        )

        item_ids = set(revisi.detail_ids.mapped("produk_sumber_id.item_id").ids)
        if prior_posting:
            item_ids.update(prior_posting.baris_ids.mapped("item_id").ids)
        stock = self.env["bakeslane.pos.stock"]
        stock._lock_items(item_ids)

        if revisi.status_sumber in ("cancelled", "refunded") and not prior_posting:
            revisi.sudo().with_context(_pos_capability=INTERNAL).write(
                {"status_penerapan_stok": "not_applicable"}
            )
            return Posting

        qty_by_item = {}
        for detail in revisi.detail_ids.sorted("nomor_baris"):
            item = detail.produk_sumber_id.item_id
            qty_by_item[item] = qty_by_item.get(item, 0.0) + detail.jumlah

        try:
            with self.env.cr.savepoint():
                lines = []
                offsets = {}
                basis_perubahan_pos = None
                posting_dikoreksi_id = False

                if prior_posting:
                    posting_dikoreksi_id = prior_posting.id
                    basis_perubahan_pos = {
                        "jenis": revisi.status_sumber,
                        "revisi_sebelumnya_id": prior_rev.id,
                    }
                    for move in prior_posting.baris_ids.sorted("nomor_baris"):
                        rev_qty = -move.jumlah_bertanda
                        lot_rec = move.lot_id or False
                        lines.append(
                            (move.item_id, move.lokasi_id, lot_rec, rev_qty, "REVERSAL")
                        )
                        key = (
                            move.item_id.id,
                            move.lokasi_id.id,
                            lot_rec.id if lot_rec else 0,
                        )
                        offsets[key] = offsets.get(key, 0.0) + rev_qty
                elif revisi.status_sumber == "corrected":
                    basis_perubahan_pos = {"jenis": revisi.status_sumber}

                if revisi.status_sumber in ("paid", "completed", "corrected"):
                    for item, qty_needed in qty_by_item.items():
                        allocs = stock._allocate_fifo_lots(
                            item, location, qty_needed, offsets=offsets
                        )
                        for lot_rec, take_qty, metode in allocs:
                            lines.append((item, location, lot_rec, -take_qty, metode))

                posting = stock._post(
                    "revisi_pos_id",
                    revisi.id,
                    lines,
                    posting_dikoreksi_id=posting_dikoreksi_id,
                    basis_perubahan_pos=basis_perubahan_pos,
                )
                revisi.sudo().with_context(_pos_capability=INTERNAL).write(
                    {"status_penerapan_stok": "applied"}
                )
                trx.sudo().with_context(_pos_capability=INTERNAL).write(
                    {"revisi_stok_diterapkan_id": revisi.id}
                )
                return posting
        except InsufficientPosStockError:
            revisi.sudo().with_context(_pos_capability=INTERNAL).write(
                {"status_penerapan_stok": "pending_discrepancy"}
            )
            return Posting

    def verifikasi_retur(self, retur):
        authorize_admin(
            self.env, action="pos_verify_return", object_model="bakeslane.dokumen.stok"
        )
        retur.ensure_one()
        if not retur.exists() or retur.jenis != "RETUR_PENJUALAN" or not retur.transaksi_pos_id:
            raise ValidationError(
                "Dokumen retur harus berjenis 'RETUR_PENJUALAN' dan terhubung ke transaksi POS."
            )
        if retur.status not in ("draft", "verified"):
            raise ValidationError(
                f"Dokumen retur berstatus '{retur.status}' tidak dapat diverifikasi."
            )

        DetailReturn = self.env["bakeslane.detail.pengembalian.pos"].sudo()
        details = DetailReturn.search(
            [("dokumen_id", "=", retur.id)], order="nomor_baris asc, id asc"
        )
        if not details:
            raise ValidationError("Dokumen retur POS tidak memiliki baris detail pengembalian.")

        Posting = self.env["bakeslane.posting.stok"].sudo()
        if retur.status == "verified":
            return Posting.search([("detail_pengembalian_id", "in", details.ids)])

        trx = retur.transaksi_pos_id
        self.env.flush_all()
        self.env.cr.execute(
            "SELECT id FROM bakeslane_transaksi_pos WHERE id = %s FOR UPDATE",
            [trx.id],
        )

        applied_rev = trx.revisi_stok_diterapkan_id
        if not applied_rev:
            raise ValidationError(
                "Transaksi POS asal belum memiliki pembukuan stok penjualan yang diterapkan."
            )
        sales_posting = Posting.search([("revisi_pos_id", "=", applied_rev.id)], limit=1)
        if not sales_posting:
            raise ValidationError("Posting stok penjualan asal tidak ditemukan.")

        stock = self.env["bakeslane.pos.stock"]
        stock._lock_items(details.mapped("item_id").ids)

        Allocation = self.env["bakeslane.alokasi.pengembalian"].sudo()
        all_sales_postings = Posting.search([("revisi_pos_id", "in", trx.revisi_ids.ids)])
        all_sales_moves = all_sales_postings.mapped("baris_ids")
        all_prior_allocs = Allocation.search([("baris_mutasi_id", "in", all_sales_moves.ids)])

        net_sold_by_item_loc = defaultdict(float)
        net_sold_by_item = defaultdict(float)
        for move in all_sales_moves:
            net_sold_by_item_loc[(move.item_id.id, move.lokasi_id.id)] += -move.jumlah_bertanda
            net_sold_by_item[move.item_id.id] += -move.jumlah_bertanda

        prior_returned_by_item_loc = defaultdict(float)
        prior_returned_by_item = defaultdict(float)
        for alloc in all_prior_allocs:
            m = alloc.baris_mutasi_id
            prior_returned_by_item_loc[(m.item_id.id, m.lokasi_id.id)] += alloc.jumlah_diterima
            prior_returned_by_item[m.item_id.id] += alloc.jumlah_diterima

        sales_moves = sales_posting.baris_ids.filtered(lambda m: m.jumlah_bertanda < 0).sorted(
            "nomor_baris"
        )
        used_by_move = defaultdict(float)
        for alloc in all_prior_allocs:
            if alloc.baris_mutasi_id in sales_moves:
                used_by_move[alloc.baris_mutasi_id.id] += alloc.jumlah_diterima

        created_postings = Posting
        with self.env.cr.savepoint():
            for detail in details:
                if not detail.lokasi_id or not detail.lokasi_id.aktif:
                    raise ValidationError(
                        "Lokasi pengembalian POS tidak ditemukan atau tidak aktif."
                    )
                if (
                    not math.isfinite(detail.jumlah_diterima)
                    or not math.isfinite(detail.jumlah_layak)
                    or not math.isfinite(detail.jumlah_tidak_layak)
                    or detail.jumlah_diterima <= 0
                    or detail.jumlah_layak < 0
                    or detail.jumlah_tidak_layak < 0
                    or abs((detail.jumlah_layak + detail.jumlah_tidak_layak) - detail.jumlah_diterima)
                    > 1e-6
                ):
                    raise ValidationError(
                        "Jumlah diterima, layak, dan tidak layak pada detail pengembalian POS tidak valid."
                    )

                if Posting.search([("detail_pengembalian_id", "=", detail.id)], limit=1):
                    continue

                matching_moves = sales_moves.filtered(
                    lambda m: m.item_id == detail.item_id and m.lokasi_id == detail.lokasi_id
                )
                if matching_moves:
                    net_sold_total = net_sold_by_item_loc[(detail.item_id.id, detail.lokasi_id.id)]
                    already_returned = prior_returned_by_item_loc[
                        (detail.item_id.id, detail.lokasi_id.id)
                    ]
                else:
                    matching_moves = sales_moves.filtered(lambda m: m.item_id == detail.item_id)
                    net_sold_total = net_sold_by_item[detail.item_id.id]
                    already_returned = prior_returned_by_item[detail.item_id.id]

                net_remaining = max(0.0, net_sold_total - already_returned)
                available_total = min(
                    net_remaining,
                    sum(max(0.0, (-m.jumlah_bertanda) - used_by_move[m.id]) for m in matching_moves),
                )
                if available_total + 1e-6 < detail.jumlah_diterima:
                    raise ValidationError(
                        f"Jumlah retur melebihi saldo penjualan tersisa untuk {detail.item_id.nama}."
                    )

                rem_received = detail.jumlah_diterima
                rem_layak = detail.jumlah_layak
                layak_lines = []

                for sales_move in matching_moves:
                    if rem_received <= 1e-8:
                        break
                    avail = max(0.0, (-sales_move.jumlah_bertanda) - used_by_move[sales_move.id])
                    if avail <= 1e-8:
                        continue
                    take_received = min(rem_received, avail)
                    take_layak = min(rem_layak, take_received)
                    Allocation.with_context(_pos_capability=INTERNAL).create(
                        {
                            "detail_pengembalian_id": detail.id,
                            "baris_mutasi_id": sales_move.id,
                            "jumlah_diterima": take_received,
                            "jumlah_layak": take_layak,
                        }
                    )
                    used_by_move[sales_move.id] += take_received
                    prior_returned_by_item_loc[
                        (sales_move.item_id.id, sales_move.lokasi_id.id)
                    ] += take_received
                    prior_returned_by_item[sales_move.item_id.id] += take_received
                    if take_layak > 1e-8:
                        layak_lines.append(
                            (
                                detail.item_id,
                                detail.lokasi_id,
                                sales_move.lot_id or False,
                                take_layak,
                                "RETURN_ALLOCATION",
                            )
                        )
                    rem_received -= take_received
                    rem_layak -= take_layak

                if detail.jumlah_layak > 1e-8 and layak_lines:
                    created_postings |= stock._post(
                        "detail_pengembalian_id", detail.id, layak_lines
                    )

            retur.sudo().write(
                {
                    "status": "verified",
                    "verifikator_id": self.env.uid,
                    "waktu_verifikasi": fields.Datetime.now(),
                }
            )
        return created_postings

    def _upsert_discrepancy(
        self,
        trx,
        item,
        location,
        cutoff,
        nilai_sumber,
        nilai_pembanding,
        selisih,
        jenis,
        uraian,
        catatan_sistem_id=False,
    ):
        Temuan = self.env["bakeslane.temuan.selisih"].sudo().with_context(_pos_capability=INTERNAL)
        existing = Temuan.search(
            [
                ("transaksi_pos_id", "=", trx.id),
                ("item_id", "=", item.id if item else False),
                ("lokasi_id", "=", location.id if location else False),
                ("status", "in", ("open", "in_progress", "unresolved")),
            ],
            order="id desc",
            limit=1,
        )
        vals = {
            "waktu_acuan": cutoff,
            "nilai_sumber": nilai_sumber,
            "nilai_pembanding": nilai_pembanding,
            "selisih": selisih,
            "jenis": jenis,
            "uraian": uraian,
        }
        if catatan_sistem_id:
            vals["catatan_sistem_id"] = catatan_sistem_id
        if existing:
            existing.sudo().with_context(_pos_capability=INTERNAL).write(vals)
            temuan = existing
        else:
            existing_resolved = Temuan.search(
                [
                    ("transaksi_pos_id", "=", trx.id),
                    ("item_id", "=", item.id if item else False),
                    ("lokasi_id", "=", location.id if location else False),
                    ("jenis", "=", jenis),
                    ("status", "=", "resolved"),
                ],
                order="id desc",
                limit=1,
            )
            if existing_resolved and abs((existing_resolved.selisih or 0.0) - selisih) <= 1e-6:
                latest_followup = (
                    self.env["bakeslane.tindak.lanjut"]
                    .sudo()
                    .search(
                        [("temuan_id", "=", existing_resolved.id)],
                        order="waktu desc, id desc",
                        limit=1,
                    )
                )
                resolved_at = (
                    latest_followup.waktu if latest_followup else existing_resolved.write_date
                )
                resolved_sec = resolved_at.replace(microsecond=0) if resolved_at else None
                latest_rev = trx.revisi_ids.sorted("id", reverse=True)[:1]
                latest_posting = (
                    self.env["bakeslane.posting.stok"]
                    .sudo()
                    .search(
                        [("revisi_pos_id", "in", trx.revisi_ids.ids)],
                        order="id desc",
                        limit=1,
                    )
                )
                rev_ts = (
                    latest_rev.create_date.replace(microsecond=0)
                    if latest_rev and latest_rev.create_date
                    else None
                )
                post_raw_ts = (
                    (latest_posting.waktu_pembukuan or latest_posting.create_date)
                    if latest_posting
                    else None
                )
                post_ts = post_raw_ts.replace(microsecond=0) if post_raw_ts else None
                rev_after = bool(resolved_sec and rev_ts and rev_ts > resolved_sec)
                post_after = bool(resolved_sec and post_ts and post_ts > resolved_sec)
                if not rev_after and not post_after:
                    return existing_resolved

            vals.update(
                {
                    "transaksi_pos_id": trx.id,
                    "item_id": item.id if item else False,
                    "lokasi_id": location.id if location else False,
                    "status": "open",
                }
            )
            temuan = Temuan.create(vals)

        if temuan.status in ("open", "unresolved"):
            self.env["bakeslane.notification.service"].sudo().notify_discrepancy(
                temuan.id,
                cutoff,
                f"discrepancy:{temuan.id}",
                context={"reference": temuan.kode or str(temuan.id)},
            )
        return temuan

    def rekonsiliasi(self, cutoff):
        authorize_admin(
            self.env, action="pos_reconcile", object_model="bakeslane.temuan.selisih"
        )
        cutoff_dt = self._parse_datetime(cutoff) or fields.Datetime.now()
        Revisi = self.env["bakeslane.revisi.transaksi.pos"].sudo()
        Posting = self.env["bakeslane.posting.stok"].sudo()

        revisions = Revisi.search(
            [("waktu_transaksi", "<=", cutoff_dt)],
            order="transaksi_id asc, nomor_internal asc, id asc",
        )
        active_by_trx = {}
        revs_by_trx = defaultdict(lambda: self.env["bakeslane.revisi.transaksi.pos"])
        for rev in revisions:
            trx = rev.transaksi_id
            revs_by_trx[trx.id] |= rev
            active_by_trx[trx.id] = rev

        all_postings = Posting.search([("revisi_pos_id", "in", revisions.ids)])
        postings_by_rev = {p.revisi_pos_id.id: p for p in all_postings}

        findings = self.env["bakeslane.temuan.selisih"]
        for trx_id in sorted(active_by_trx):
            rev = active_by_trx[trx_id]
            trx = rev.transaksi_id
            default_loc = trx.sumber_id.lokasi_id

            source_qty = defaultdict(float)
            invalid_keys = set()
            if rev.status_sumber in ("paid", "completed", "corrected"):
                for detail in rev.detail_ids:
                    item = detail.produk_sumber_id.item_id if detail.produk_sumber_id else False
                    key_item = item if item else False
                    if (
                        detail.status_data in ("invalid", "unmapped")
                        or not item
                        or not item.aktif
                    ):
                        invalid_keys.add((key_item, default_loc))
                    source_qty[(key_item, default_loc)] += max(0.0, detail.jumlah)

            posted_qty = defaultdict(float)
            for trx_rev in revs_by_trx[trx_id]:
                post = postings_by_rev.get(trx_rev.id)
                if not post:
                    continue
                for move in post.baris_ids:
                    posted_qty[(move.item_id, move.lokasi_id)] += -move.jumlah_bertanda

            all_keys = set(source_qty.keys()) | set(posted_qty.keys())
            if not all_keys and (
                rev.status_validasi in ("invalid", "unmapped")
                or rev.status_penerapan_stok == "pending_discrepancy"
            ):
                all_keys = {(False, default_loc)}
                if rev.status_validasi in ("invalid", "unmapped"):
                    invalid_keys.add((False, default_loc))

            for item, location in sorted(
                all_keys,
                key=lambda k: (k[0].id if k[0] else 0, k[1].id if k[1] else 0),
            ):
                nilai_sumber = source_qty.get((item, location), 0.0)
                nilai_pembanding = posted_qty.get((item, location), 0.0)
                selisih = nilai_sumber - nilai_pembanding
                is_shortage = rev.status_penerapan_stok == "pending_discrepancy"
                is_invalid_line = (item, location) in invalid_keys

                if abs(selisih) > 1e-6 or is_shortage or is_invalid_line:
                    if rev.status_validasi in ("invalid", "unmapped"):
                        jenis = "POS_UNMAPPED_OR_INVALID"
                    elif is_shortage:
                        jenis = "POS_STOCK_SHORTAGE"
                    else:
                        jenis = "POS_STOCK_MISMATCH"
                    item_name = item.nama if item else "Belum Terpetakan"
                    loc_name = location.nama if location else "-"
                    uraian = (
                        f"Transaksi {trx.id_transaksi_eksternal} ({rev.status_sumber}/{rev.status_validasi}/"
                        f"{rev.status_penerapan_stok}) untuk {item_name} @ {loc_name}: "
                        f"POS={nilai_sumber:g}, Sistem={nilai_pembanding:g}, Selisih={selisih:g}."
                    )
                    findings |= self._upsert_discrepancy(
                        trx,
                        item,
                        location,
                        cutoff_dt,
                        nilai_sumber,
                        nilai_pembanding,
                        selisih,
                        jenis,
                        uraian,
                        catatan_sistem_id=rev.catatan_sistem_id.id,
                    )

        return findings

    def tindak_lanjuti_selisih(self, temuan, data):
        authorize_admin(
            self.env,
            action="pos_discrepancy_followup",
            object_model="bakeslane.temuan.selisih",
        )
        temuan.ensure_one()
        if not temuan.exists():
            raise ValidationError("Temuan selisih rekonsiliasi tidak ditemukan.")
        if not isinstance(data, dict):
            raise ValidationError("Data tindak lanjut selisih harus berupa objek.")

        penyebab = str(data.get("penyebab") or "").strip()
        tindakan = str(data.get("tindakan") or "").strip()
        if not penyebab or not tindakan:
            raise ValidationError("Penyebab selisih dan tindakan korektif wajib diisi.")

        status_sesudah = str(data.get("status_sesudah") or "").strip()
        if status_sesudah not in ("in_progress", "resolved"):
            raise ValidationError("status_sesudah harus bernilai 'in_progress' atau 'resolved'.")

        detail_doc_val = data.get("detail_dokumen_id")
        detail_doc = self.env["bakeslane.detail.dokumen.stok"]
        if detail_doc_val:
            doc_id = (
                detail_doc_val.id
                if hasattr(detail_doc_val, "id")
                else int(detail_doc_val)
            )
            detail_doc = self.env["bakeslane.detail.dokumen.stok"].sudo().browse(doc_id).exists()
            if not detail_doc:
                raise ValidationError("Referensi detail dokumen stok tidak ditemukan.")
            if (detail_doc.dokumen_id.jenis or "").upper() != "PENYESUAIAN":
                raise ValidationError(
                    "Referensi detail dokumen stok harus berasal dari dokumen berjenis 'PENYESUAIAN'."
                )

        now = fields.Datetime.now()
        status_sebelum = temuan.status
        followup = (
            self.env["bakeslane.tindak.lanjut"]
            .sudo()
            .with_context(_pos_capability=INTERNAL)
            .create(
                {
                    "temuan_id": temuan.id,
                    "pengguna_id": self.env.uid,
                    "waktu": now,
                    "penyebab": penyebab,
                    "tindakan": tindakan,
                    "detail_dokumen_id": detail_doc.id if detail_doc else False,
                    "status_sesudah": status_sesudah,
                }
            )
        )
        temuan.sudo().with_context(_pos_capability=INTERNAL).write({"status": status_sesudah})
        if status_sesudah == "resolved":
            self.env["bakeslane.notification.service"].sudo().resolve_condition(
                f"discrepancy:{temuan.id}", now
            )

        self.env["bakeslane.audit.service"].sudo().log_event(
            "POS_DISCREPANCY_FOLLOWUP",
            "followup",
            "bakeslane.temuan.selisih",
            temuan.id,
            "success",
            before={"status": status_sebelum},
            after={
                "status": status_sesudah,
                "tindak_lanjut_id": followup.id,
                "detail_dokumen_id": detail_doc.id if detail_doc else False,
            },
        )
        return followup

    def sinkronkan_penjualan(self, data, cutoff=None):
        authorize_admin(
            self.env, action="pos_sync", object_model="bakeslane.sumber.integrasi"
        )
        payload_data = dict(data or {})
        sumber = self._resolve_source(payload_data)
        now = fields.Datetime.now()
        cutoff_dt = self._parse_datetime(cutoff or payload_data.get("cutoff")) or now
        payload_data["cutoff"] = cutoff_dt

        Catatan = self.env["bakeslane.catatan.sistem"].sudo()
        prev_catatan = Catatan.search(
            [("sumber_integrasi_id", "=", sumber.id)],
            order="id desc",
            limit=1,
        )
        revisions = self.impor_transaksi(payload_data)

        failed_sync = Catatan.search(
            [
                ("id", ">", prev_catatan.id if prev_catatan else 0),
                ("sumber_integrasi_id", "=", sumber.id),
                ("jenis", "=", "pos_sync"),
                ("status", "=", "failed"),
                ("mulai", ">=", now),
            ],
            order="id desc",
            limit=1,
        )
        if failed_sync:
            return failed_sync

        latest_import_catatan = (
            revisions[:1].catatan_sistem_id
            if revisions
            else Catatan.search(
                [
                    ("sumber_integrasi_id", "=", sumber.id),
                    ("jenis", "in", ("pos_import", "pos_sync")),
                ],
                order="id desc",
                limit=1,
            )
        )

        pending_ready = self.env["bakeslane.revisi.transaksi.pos"].sudo().search(
            [
                ("transaksi_id.sumber_id", "=", sumber.id),
                (
                    "status_penerapan_stok",
                    "in",
                    ("pending", "unapplied", "pending_discrepancy"),
                ),
            ],
            order="waktu_transaksi asc, id asc",
        )
        to_process = revisions | pending_ready.filtered(
            lambda r: r.transaksi_id.revisi_sumber_berlaku_id == r
        )
        applied_count = 0
        for rev in to_process:
            if self.validasi_revisi(rev) and rev.siap_diterapkan():
                self.terapkan_penjualan(rev)
                if rev.status_penerapan_stok in ("applied", "not_applicable"):
                    applied_count += 1

        findings = self.rekonsiliasi(cutoff_dt)
        sync_status = "success"
        if latest_import_catatan and latest_import_catatan.status in ("failed", "partial"):
            sync_status = latest_import_catatan.status
        elif findings and sync_status == "success":
            sync_status = "partial"

        sumber.sudo().with_context(_pos_capability=INTERNAL).write(
            {
                "waktu_sinkron_terakhir": fields.Datetime.now(),
                "status_sinkron_terakhir": sync_status,
            }
        )

        if latest_import_catatan:
            summary = (
                dict(latest_import_catatan.payload)
                if isinstance(latest_import_catatan.payload, dict)
                else {}
            )
            summary["jumlah_diterapkan"] = applied_count
            summary["jumlah_temuan"] = len(findings)
            latest_import_catatan.sudo().with_context(_pos_capability=INTERNAL).write(
                {
                    "jenis": "pos_sync",
                    "status": sync_status,
                    "selesai": fields.Datetime.now(),
                    "cutoff": cutoff_dt,
                    "payload": summary,
                }
            )
            return latest_import_catatan

        return Catatan.with_context(_pos_capability=INTERNAL).create(
            {
                "jenis": "pos_sync",
                "status": sync_status,
                "scope": "technical",
                "pengguna_id": self.env.uid,
                "sumber_integrasi_id": sumber.id,
                "mulai": now,
                "selesai": fields.Datetime.now(),
                "cutoff": cutoff_dt,
                "payload": {
                    "kode_sinkron": self._next_sync_code(),
                    "nama_berkas": str(payload_data.get("nama_berkas") or "sync_pos"),
                    "jumlah_sukses": 0,
                    "jumlah_gagal": 0,
                    "jumlah_duplikat": 0,
                    "jumlah_belum_terpetakan": 0,
                    "failed_rows": [],
                    "unmapped_skus": [],
                    "jumlah_diterapkan": applied_count,
                    "jumlah_temuan": len(findings),
                },
            }
        )

    @api.model
    def jalankan_sinkronisasi_terjadwal(self):
        sources = (
            self.env["bakeslane.sumber.integrasi"]
            .sudo()
            .search([("aktif", "=", True)], order="id asc")
        )
        results = self.env["bakeslane.catatan.sistem"]
        for sumber in sources:
            try:
                with self.env.cr.savepoint():
                    results |= self.sudo().sinkronkan_penjualan(
                        {
                            "sumber_id": sumber.id,
                            "nama_berkas": f"scheduled_{sumber.kode}",
                        }
                    )
            except Exception as exc:
                now = fields.Datetime.now()
                results |= self.sudo()._record_failed_sync(
                    sumber,
                    now,
                    now,
                    self._next_sync_code(),
                    f"scheduled_{sumber.kode}",
                    "SCHEDULED_SYNC_ERROR",
                    str(exc),
                )
        return results
