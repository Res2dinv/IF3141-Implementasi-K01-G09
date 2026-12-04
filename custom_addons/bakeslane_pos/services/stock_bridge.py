from collections import defaultdict
import math

from odoo import fields, models
from odoo.exceptions import ValidationError

from ..models.guards import INTERNAL


class InsufficientPosStockError(Exception):
    def __init__(self, message, item=None, location=None, shortage=0.0):
        super().__init__(message)
        self.item = item
        self.location = location
        self.shortage = shortage


class PosStock(models.AbstractModel):
    _name = "bakeslane.pos.stock"
    _description = "Adapter pembukuan stok F-09 pada jurnal stok bersama"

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

    def _balance(self, item, location, lot=None, unlotted_only=False):
        domain = [("item_id", "=", item.id), ("lokasi_id", "=", location.id)]
        if unlotted_only:
            domain.append(("lot_id", "=", False))
        elif lot is not None:
            domain.append(("lot_id", "=", lot.id))
        rows = self.env["bakeslane.baris.mutasi"].sudo()._read_group(
            domain, [], ["jumlah_bertanda:sum"]
        )
        return rows[0][0] or 0.0

    def _allocate_fifo_lots(self, item, location, qty_needed, offsets=None):
        if (
            not math.isfinite(qty_needed)
            or qty_needed <= 0
            or not location
            or not location.aktif
            or not item
            or not item.aktif
        ):
            raise ValidationError("Jumlah, lokasi, atau item alokasi stok POS tidak valid.")
        self._lock_items([item.id])
        if offsets is None:
            offsets = {}
        remaining = float(qty_needed)
        allocations = []
        lots = self.env["bakeslane.lot.produk"].sudo().search(
            [("item_id", "=", item.id)],
            order="waktu_masuk asc, id asc",
        )
        for lot in lots:
            if remaining <= 1e-8:
                break
            key = (item.id, location.id, lot.id)
            lot_balance = self._balance(item, location, lot=lot) + offsets.get(key, 0.0)
            if lot_balance > 1e-8:
                take = min(remaining, lot_balance)
                allocations.append((lot, take, "FIFO"))
                offsets[key] = offsets.get(key, 0.0) - take
                remaining -= take
        if remaining > 1e-8:
            unlotted_key = (item.id, location.id, 0)
            unlotted_balance = self._balance(item, location, unlotted_only=True) + offsets.get(
                unlotted_key, 0.0
            )
            if unlotted_balance > 1e-8:
                take = min(remaining, unlotted_balance)
                allocations.append((False, take, "FIFO_UNLOTTED"))
                offsets[unlotted_key] = offsets.get(unlotted_key, 0.0) - take
                remaining -= take
        if remaining > 1e-8:
            raise InsufficientPosStockError(
                f"Stok tidak mencukupi untuk {item.nama} di {location.nama}: kurang {remaining:g}.",
                item=item,
                location=location,
                shortage=remaining,
            )
        return allocations

    def _post(
        self,
        source_field,
        source_id,
        lines,
        posting_dikoreksi_id=False,
        basis_perubahan_pos=None,
    ):
        if source_field not in ("revisi_pos_id", "detail_pengembalian_id") or not source_id:
            raise ValidationError("Sumber pembukuan stok POS tidak valid.")
        if not lines:
            raise ValidationError("Baris mutasi stok POS tidak boleh kosong.")

        normalized_lines = []
        totals = defaultdict(float)
        lot_totals = defaultdict(float)
        for entry in lines:
            if len(entry) == 4:
                item, location, lot, quantity = entry
                metode_alokasi = False
            elif len(entry) == 5:
                item, location, lot, quantity, metode_alokasi = entry
            else:
                raise ValidationError("Format baris mutasi stok POS tidak valid.")
            if not math.isfinite(quantity) or not location or not location.aktif or not item:
                raise ValidationError("Jumlah, lokasi, atau item mutasi tidak valid.")
            if lot and lot.item_id != item:
                raise ValidationError("Produk dan lot tidak sesuai.")
            lot_rec = lot if lot else False
            normalized_lines.append((item, location, lot_rec, float(quantity), metode_alokasi))
            totals[(item, location)] += float(quantity)
            lot_totals[(item, location, lot_rec)] += float(quantity)

        self._lock_items([item.id for item, _location in totals])

        for (item, location), delta in totals.items():
            if self._balance(item, location) + delta < -1e-8:
                raise InsufficientPosStockError(
                    f"Stok tidak mencukupi: {item.nama} di {location.nama}.",
                    item=item,
                    location=location,
                    shortage=-(self._balance(item, location) + delta),
                )
        for (item, location, lot_rec), delta in lot_totals.items():
            if lot_rec:
                current_lot_bal = self._balance(item, location, lot=lot_rec)
            else:
                current_lot_bal = self._balance(item, location, unlotted_only=True)
            if current_lot_bal + delta < -1e-8:
                lot_label = lot_rec.kode if lot_rec else "tanpa lot"
                raise InsufficientPosStockError(
                    f"Saldo lot tidak mencukupi ({lot_label}) untuk {item.nama} di {location.nama}.",
                    item=item,
                    location=location,
                    shortage=-(current_lot_bal + delta),
                )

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
                        "lot_id": lot_rec.id if lot_rec else False,
                        "jumlah_bertanda": quantity,
                        "waktu_kejadian": now,
                        "metode_alokasi": metode_alokasi,
                    },
                )
                for idx, (item, location, lot_rec, quantity, metode_alokasi) in enumerate(
                    normalized_lines
                )
            ],
        }
        if posting_dikoreksi_id:
            values["posting_dikoreksi_id"] = posting_dikoreksi_id
        if basis_perubahan_pos is not None:
            values["basis_perubahan_pos"] = basis_perubahan_pos

        posting = (
            self.env["bakeslane.posting.stok"]
            .sudo()
            .with_context(_pos_capability=INTERNAL)
            .create(values)
        )

        notify_at = fields.Datetime.now()
        notif_svc = self.env["bakeslane.notification.service"].sudo()
        mutasi_model = self.env["bakeslane.baris.mutasi"].sudo()
        for item in sorted({item for item, _location in totals}, key=lambda r: r.id):
            if not item.aktif:
                continue
            balance = mutasi_model._read_group(
                [("item_id", "=", item.id)], [], ["jumlah_bertanda:sum"]
            )[0][0] or 0.0
            notif_svc.notify_minimum_stock(
                item.id,
                balance,
                item.batas_minimum,
                notify_at,
                f"stock:item:{item.id}",
                context={"reference": source_id},
            )
        return posting
