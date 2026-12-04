from collections import defaultdict
import math

from odoo import api, fields, models
from odoo.exceptions import ValidationError
from ..models.guards import INTERNAL


class InventoryService(models.AbstractModel):
    _inherit = "bakeslane.service.inventory"

    def _lock_items(self, ids):
        ids = tuple(sorted(set(int(item_id) for item_id in ids if item_id)))
        if ids:
            self.env.flush_all()
            self.env.cr.execute(
                "SELECT id FROM bakeslane_item_persediaan WHERE id IN %s ORDER BY id FOR UPDATE",
                [ids],
            )
            self.env.cr.execute(
                "UPDATE bakeslane_item_persediaan SET write_date = clock_timestamp() WHERE id IN %s",
                [ids],
            )

    def _resolve_conversion_factor(self, item, unit, ref_date):
        if not item or not item.aktif or not unit or not unit.aktif or unit.dimensi != item.satuan_id.dimensi:
            raise ValidationError("Satuan tidak kompatibel atau item tidak aktif.")
        if unit == item.satuan_id:
            return 1.0
        rows = self.env["bakeslane.konversi.satuan"].sudo().search([
            ("item_id", "=", item.id),
            ("satuan_asal_id", "=", unit.id),
            ("satuan_tujuan_id", "=", item.satuan_id.id),
            ("berlaku_mulai", "<=", ref_date),
            "|",
            ("berlaku_sampai", "=", False),
            ("berlaku_sampai", ">=", ref_date),
        ])
        if len(rows) != 1 or not math.isfinite(rows.faktor) or rows.faktor <= 0:
            raise ValidationError("Diperlukan tepat satu aturan konversi satuan aktif menuju satuan dasar item.")
        return rows.faktor

    def _balance(self, item_id, lokasi_id=None, lot_id=None):
        domain = [("item_id", "=", item_id)]
        if lokasi_id is not None:
            domain.append(("lokasi_id", "=", lokasi_id))
        if lot_id is not None:
            domain.append(("lot_id", "=", lot_id))
        rows = self.env["bakeslane.baris.mutasi"].sudo()._read_group(domain, [], ["jumlah_bertanda:sum"])
        return rows[0][0] or 0.0

    @api.model
    def hitung_saldo_tersedia(self, item_id, lokasi_id=None):
        i_id = item_id.id if hasattr(item_id, "id") else int(item_id)
        l_id = (lokasi_id.id if hasattr(lokasi_id, "id") else int(lokasi_id)) if lokasi_id else None
        return self._balance(i_id, l_id)

    def _create_posting(self, source_field, source_id, lines):
        if not lines:
            raise ValidationError("Baris mutasi stok tidak boleh kosong.")
        totals = defaultdict(float)
        lot_totals = defaultdict(float)
        for item, location, lot, qty in lines:
            if not math.isfinite(qty) or not item or not location or not location.aktif:
                raise ValidationError("Item, lokasi, atau jumlah mutasi tidak valid.")
            if lot and lot.item_id != item:
                raise ValidationError("Lot produk tidak sesuai dengan item persediaan.")
            totals[(item, location)] += float(qty)
            if lot:
                lot_totals[(item, location, lot)] += float(qty)

        self._lock_items([item.id for item, _loc in totals])

        for (item, location), delta in totals.items():
            if delta < -1e-8 and self._balance(item.id, location.id) + delta < -1e-8:
                raise ValidationError(f"Stok tidak mencukupi untuk {item.nama} di {location.nama}.")
        for (item, location, lot), delta in lot_totals.items():
            if delta < -1e-8 and self._balance(item.id, location.id, lot.id) + delta < -1e-8:
                raise ValidationError(f"Saldo lot {lot.kode} tidak mencukupi untuk {item.nama} di {location.nama}.")

        now = fields.Datetime.now()
        values = {
            source_field: source_id,
            "waktu_pembukuan": now,
            "pengguna_id": self.env.uid,
            "baris_ids": [
                (
                    0,
                    0,
                    {
                        "nomor_baris": idx + 1,
                        "item_id": item.id,
                        "lokasi_id": location.id,
                        "lot_id": lot.id if lot else False,
                        "jumlah_bertanda": float(qty),
                        "waktu_kejadian": now,
                    },
                )
                for idx, (item, location, lot, qty) in enumerate(lines)
            ],
        }
        posting = (
            self.env["bakeslane.posting.stok"]
            .sudo()
            .with_context(_inventory_capability=INTERNAL)
            .create(values)
        )

        notif_svc = self.env["bakeslane.notification.service"].sudo()
        notify_at = fields.Datetime.now()
        for item in sorted({item for item, _loc in totals}, key=lambda r: r.id):
            if not item.aktif:
                continue
            total_balance = self._balance(item.id)
            if item.batas_minimum > 0:
                notif_svc.notify_minimum_stock(
                    item.id,
                    total_balance,
                    item.batas_minimum,
                    notify_at,
                    f"stock:item:{item.id}",
                    context={"reference": source_id},
                )
            else:
                notif_svc.notify_minimum_stock(
                    item.id,
                    total_balance,
                    None,
                    notify_at,
                    f"stock:item:{item.id}",
                )
        return posting

    @api.model
    def bukukan_sumber(self, sumber):
        if not sumber or not hasattr(sumber, "_name"):
            raise ValidationError("Sumber pembukuan stok tidak valid.")
        sumber = sumber.with_env(self.env)
        sumber.ensure_one()

        if sumber._name == "bakeslane.detail.penerimaan":
            existing = self.env["bakeslane.posting.stok"].sudo().search(
                [("detail_penerimaan_id", "=", sumber.id)], limit=1
            )
            if existing:
                return existing
            qty_base = (sumber.jumlah_layak or 0.0) * (sumber.faktor_dasar_snapshot or 0.0)
            if not math.isfinite(qty_base) or qty_base <= 0:
                raise ValidationError("Jumlah layak dasar penerimaan harus bernilai positif.")
            return self._create_posting(
                "detail_penerimaan_id",
                sumber.id,
                [(sumber.item_id, sumber.lokasi_id, False, qty_base)],
            )

        if sumber._name == "bakeslane.detail.dokumen.stok":
            existing = self.env["bakeslane.posting.stok"].sudo().search(
                [("detail_dokumen_id", "=", sumber.id)], limit=1
            )
            if existing:
                return existing
            doc = sumber.dokumen_id
            if doc.jenis == "SALDO_AWAL":
                lines = [(sumber.item_id, sumber.lokasi_id, False, sumber.jumlah_dasar)]
            elif doc.jenis == "PENYESUAIAN":
                if abs(sumber.delta or 0.0) <= 1e-8:
                    return self.env["bakeslane.posting.stok"]
                lines = [(sumber.item_id, sumber.lokasi_id, sumber.lot_id or False, sumber.delta)]
            elif doc.jenis == "TRANSFER":
                lines = [
                    (sumber.item_id, sumber.lokasi_asal_id, False, -sumber.jumlah_dasar),
                    (sumber.item_id, sumber.lokasi_tujuan_id, False, sumber.jumlah_dasar),
                ]
            elif doc.jenis == "TIDAK_LAYAK":
                lines = [(sumber.item_id, sumber.lokasi_id, False, -sumber.jumlah_dasar)]
            else:
                raise ValidationError(f"Jenis dokumen stok '{doc.jenis}' tidak didukung oleh layanan inventaris.")
            return self._create_posting("detail_dokumen_id", sumber.id, lines)

        raise ValidationError(f"Model sumber '{sumber._name}' tidak didukung oleh layanan inventaris.")

    @api.model
    def bukukan_dokumen_stok(self, dokumen):
        doc = (
            self.env["bakeslane.dokumen.stok"].browse(dokumen).exists()
            if isinstance(dokumen, int)
            else dokumen.with_env(self.env).exists()
        )
        if not doc:
            raise ValidationError("Dokumen stok tidak ditemukan.")
        doc.ensure_one()

        self._lock_items(doc.detail_ids.mapped("item_id").ids)
        doc.validasi()

        postings = self.env["bakeslane.posting.stok"]
        for line in doc.detail_ids:
            if doc.jenis == "PENYESUAIAN":
                current_bal = self._balance(
                    line.item_id.id, line.lokasi_id.id, line.lot_id.id if line.lot_id else None
                )
                delta = float(line.stok_fisik) - current_bal
                line.with_context(_inventory_capability=INTERNAL).write({
                    "stok_tercatat": current_bal,
                    "delta": delta,
                })
                if abs(delta) <= 1e-8:
                    continue
            posting = self.bukukan_sumber(line)
            if posting:
                postings |= posting
        return postings

    @api.model
    def tahan_stok(self, reject):
        raise NotImplementedError("Penahanan stok tidak digunakan; reject persediaan ditangani modul produksi.")

    @api.model
    def finalisasi_reject(self, reject):
        raise NotImplementedError("Finalisasi reject ditangani langsung melalui konfirmasi reject modul produksi.")
