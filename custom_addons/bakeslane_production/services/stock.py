"""F-08 bridge over the shared posting ledger, never a second balance table.

F-06 is a stub in this checkout. Other stock writers MUST use the same item
locks (or the replacement shared service) before this bridge is used with them.
"""
from collections import defaultdict
import math

from odoo import fields, models
from odoo.exceptions import ValidationError
from ..models.guards import INTERNAL


class ProductionStock(models.AbstractModel):
    _name = 'bakeslane.production.stock'
    _description = 'Adapter pembukuan F-08 pada jurnal stok bersama'

    def _factor(self, item, unit, date):
        if not item.aktif or not unit.aktif or unit.dimensi != item.satuan_id.dimensi:
            raise ValidationError('Satuan tidak kompatibel atau bahan tidak aktif.')
        if unit == item.satuan_id:
            return 1.0
        rows = self.env['bakeslane.konversi.satuan'].search([
            ('item_id', '=', item.id), ('satuan_asal_id', '=', unit.id),
            ('satuan_tujuan_id', '=', item.satuan_id.id), ('berlaku_mulai', '<=', date),
            '|', ('berlaku_sampai', '=', False), ('berlaku_sampai', '>=', date)])
        if len(rows) != 1 or not math.isfinite(rows.faktor) or rows.faktor <= 0:
            raise ValidationError('Diperlukan tepat satu konversi satuan aktif menuju satuan dasar bahan.')
        return rows.faktor

    def _balance(self, item, location, lot=None):
        domain = [('item_id', '=', item.id), ('lokasi_id', '=', location.id)]
        if lot is not None:
            domain.append(('lot_id', '=', lot.id))
        rows = self.env['bakeslane.baris.mutasi']._read_group(domain, [], ['jumlah_bertanda:sum'])
        return rows[0][0] or 0.0

    def _lock_items(self, ids):
        ids = tuple(sorted(set(ids)))
        if ids:
            self.env.flush_all()
            self.env.cr.execute('SELECT id FROM bakeslane_item_persediaan WHERE id IN %s ORDER BY id FOR UPDATE', [ids])
            # A write forces a stale REPEATABLE READ transaction to retry instead
            # of summing an old snapshot after waiting for another stock writer.
            self.env.cr.execute('UPDATE bakeslane_item_persediaan SET write_date = clock_timestamp() WHERE id IN %s', [ids])

    def _post(self, source, lines):
        """Private, called after role, source, stock, and snapshot validation."""
        totals = defaultdict(float)
        lot_totals = defaultdict(float)
        for item, location, lot, quantity in lines:
            if not math.isfinite(quantity) or not location.aktif:
                raise ValidationError('Jumlah atau lokasi mutasi tidak valid.')
            totals[(item, location)] += quantity
            if lot:
                if lot.item_id != item:
                    raise ValidationError('Produk dan lot tidak sesuai.')
                lot_totals[(item, location, lot)] += quantity
        self._lock_items([item.id for item, location in totals])
        for (item, location), delta in totals.items():
            if self._balance(item, location) + delta < -1e-8:
                raise ValidationError(f'Stok bahan/produk tidak mencukupi: {item.nama} di {location.nama}.')
        for (item, location, lot), delta in lot_totals.items():
            if self._balance(item, location, lot) + delta < -1e-8:
                raise ValidationError(f'Saldo lot tidak mencukupi: {lot.kode}. Produk terjual atau sudah direject tidak tersedia.')
        field = {'bakeslane.batch.produksi': 'batch_id', 'bakeslane.catatan.reject': 'catatan_reject_id'}[source._name]
        values = {field: source.id, 'waktu_pembukuan': fields.Datetime.now(), 'pengguna_id': self.env.uid,
                  'baris_ids': [(0, 0, {'nomor_baris': i + 1, 'item_id': item.id,
                      'lokasi_id': location.id, 'lot_id': lot.id if lot else False,
                      'jumlah_bertanda': quantity, 'waktu_kejadian': fields.Datetime.now()})
                      for i, (item, location, lot, quantity) in enumerate(lines)]}
        # Staff cannot create or mutate ledger rows through RPC. Elevation is
        # limited to validated, server-built values and preserves actor uid.
        posting = self.env['bakeslane.posting.stok'].sudo().with_context(_production_capability=INTERNAL).create(values)
        for item in sorted({item for item, location in totals}, key=lambda r: r.id):
            if item.batas_minimum <= 0:
                continue
            balance = self.env['bakeslane.baris.mutasi']._read_group(
                [('item_id', '=', item.id)], [], ['jumlah_bertanda:sum'])[0][0] or 0.0
            self.env['bakeslane.notification.service'].sudo().notify_minimum_stock(
                item.id, balance, item.batas_minimum, fields.Datetime.now(), f'stock:item:{item.id}',
                context={'reference': source.id})
        return posting
