import base64
from datetime import timedelta
import json
from unittest.mock import patch

from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests.common import TransactionCase


class TestPosIntegration(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.group_admin = cls.env.ref("bakeslane_contracts.group_admin")
        cls.group_staff = cls.env.ref("bakeslane_contracts.group_staff")
        cls.group_owner = cls.env.ref("bakeslane_contracts.group_owner")
        cls.group_developer = cls.env.ref("bakeslane_contracts.group_developer")

        cls.admin = cls.env["res.users"].with_context(no_reset_password=True).create({
            "name": "Admin POS Test",
            "login": "pos-test-admin",
            "email": "pos-admin@example.invalid",
            "groups_id": [(6, 0, [cls.env.ref("base.group_user").id, cls.group_admin.id])],
        })
        start = fields.Datetime.now() - timedelta(days=1)
        cls.env["bakeslane.pengguna.peran"].create({
            "user_id": cls.admin.id,
            "group_id": cls.group_admin.id,
            "mulai": start,
            "pemberi_id": cls.env.uid,
        })

        access_svc = cls.env["bakeslane.access.service"].with_user(cls.admin)
        staff_id = access_svc.create_account(
            "Staf Dapur POS Test",
            "pos-test-staff",
            "pos-staff@example.invalid",
            "staff",
            start,
        )
        owner_id = access_svc.create_account(
            "Owner POS Test",
            "pos-test-owner",
            "pos-owner@example.invalid",
            "owner",
            start,
        )
        dev_id = access_svc.create_account(
            "Developer POS Test",
            "pos-test-dev",
            "pos-dev@example.invalid",
            "developer",
            start,
        )
        cls.staff = cls.env["res.users"].browse(staff_id)
        cls.owner = cls.env["res.users"].browse(owner_id)
        cls.developer = cls.env["res.users"].browse(dev_id)

        cls.unit_pcs = cls.env["bakeslane.satuan"].create({
            "kode": "POS-PCS",
            "nama": "Pcs POS",
            "dimensi": "unit",
        })
        cls.unit_gr = cls.env["bakeslane.satuan"].create({
            "kode": "POS-GR",
            "nama": "Gram POS",
            "dimensi": "massa",
        })

        cls.outlet = cls.env["bakeslane.lokasi"].create({
            "kode": "POS-OUTLET",
            "nama": "Outlet Utama POS",
            "aktif": True,
        })
        cls.kitchen = cls.env["bakeslane.lokasi"].create({
            "kode": "POS-KITCHEN",
            "nama": "Dapur Produksi POS",
            "aktif": True,
        })

        cls.material = cls.env["bakeslane.item.persediaan"].create({
            "kode": "POS-MAT-01",
            "nama": "Tepung POS",
            "jenis": "bahan_baku",
            "satuan_id": cls.unit_gr.id,
            "aktif": True,
            "batas_minimum": 100.0,
        })
        cls.product = cls.env["bakeslane.item.persediaan"].create({
            "kode": "POS-PRD-01",
            "nama": "Croissant POS",
            "jenis": "produk_jadi",
            "satuan_id": cls.unit_pcs.id,
            "aktif": True,
            "batas_minimum": 5.0,
        })
        cls.product_b = cls.env["bakeslane.item.persediaan"].create({
            "kode": "POS-PRD-02",
            "nama": "Brioche POS",
            "jenis": "produk_jadi",
            "satuan_id": cls.unit_pcs.id,
            "aktif": True,
            "batas_minimum": 2.0,
        })

        recipe_start = fields.Date.context_today(
            cls.env["bakeslane.resep"].with_context(tz="Asia/Jakarta")
        ) - timedelta(days=30)
        cls.recipe = cls.env["bakeslane.resep"].create({
            "item_id": cls.product.id,
            "nomor_versi": 1,
            "hasil_acuan": 10.0,
            "satuan_id": cls.unit_pcs.id,
            "berlaku_mulai": recipe_start,
            "status": "draft",
            "komponen_ids": [
                (0, 0, {
                    "item_id": cls.material.id,
                    "jumlah": 500.0,
                    "satuan_id": cls.unit_gr.id,
                }),
            ],
        })
        cls.recipe.status = "aktif"
        cls.recipe_b = cls.env["bakeslane.resep"].create({
            "item_id": cls.product_b.id,
            "nomor_versi": 1,
            "hasil_acuan": 10.0,
            "satuan_id": cls.unit_pcs.id,
            "berlaku_mulai": recipe_start,
            "status": "draft",
            "komponen_ids": [
                (0, 0, {
                    "item_id": cls.material.id,
                    "jumlah": 500.0,
                    "satuan_id": cls.unit_gr.id,
                }),
            ],
        })
        cls.recipe_b.status = "aktif"

        cls.sumber = cls.env["bakeslane.service.pos"].with_user(cls.developer).atur_konfigurasi({
            "kode": "MAJOO-POS-OUTLET",
            "nama": "Majoo POS Outlet Utama",
            "identitas_outlet": "OUTLET-POS-01",
            "jenis_akses": "scheduled_import",
            "lokasi_id": cls.outlet.id,
            "endpoint": "https://pos.example.invalid/majoo/sales",
            "konfigurasi_referensi": "ENV:MAJOO_POS_ENDPOINT_REF",
            "jadwal_cron": "Setiap 15 menit",
            "aktif": True,
            "simulasi_gagal": False,
        })

    def _seed_material_stock(self, item, location, qty):
        now = fields.Datetime.now()
        self.env["bakeslane.posting.stok"].sudo().create({
            "waktu_pembukuan": now,
            "pengguna_id": self.env.uid,
            "baris_ids": [
                (0, 0, {
                    "nomor_baris": 1,
                    "item_id": item.id,
                    "lokasi_id": location.id,
                    "jumlah_bertanda": qty,
                    "waktu_kejadian": now,
                }),
            ],
        })

    def _post_production_batch(self, kode, item, recipe, qty, location):
        start = fields.Datetime.now() - timedelta(hours=2)
        end = start + timedelta(hours=1)
        Batch = self.env["bakeslane.batch.produksi"].sudo()
        Lot = self.env["bakeslane.lot.produk"].sudo()
        Posting = self.env["bakeslane.posting.stok"].sudo()
        if "bakeslane.production.draft.guard" in self.env:
            from odoo.addons.bakeslane_production.models.guards import INTERNAL as PROD_INTERNAL

            ctx = {"_production_capability": PROD_INTERNAL}
            Batch = Batch.with_context(**ctx)
            Lot = Lot.with_context(**ctx)
            Posting = Posting.with_context(**ctx)
        batch_vals = {
            "kode": kode,
            "item_id": item.id,
            "resep_id": recipe.id,
            "waktu_mulai": start,
            "waktu_selesai": end,
            "total_hasil": qty,
            "lolos_awal": qty,
            "gagal_awal": 0.0,
            "pengguna_id": self.staff.id,
            "status": "posted" if Batch._fields["status"].type == "selection" else "dibukukan",
        }
        if "lokasi_id" in Batch._fields:
            batch_vals["lokasi_id"] = location.id
        batch = Batch.create(batch_vals)
        lot = Lot.create({
            "kode": f"LOT-{kode}",
            "item_id": item.id,
            "asal": "produksi",
            "batch_id": batch.id,
            "waktu_masuk": end,
            "asal_terverifikasi": True,
        })
        Posting.create({
            "batch_id": batch.id,
            "waktu_pembukuan": end,
            "pengguna_id": self.staff.id,
            "baris_ids": [
                (0, 0, {
                    "nomor_baris": 1,
                    "item_id": item.id,
                    "lokasi_id": location.id,
                    "lot_id": lot.id,
                    "jumlah_bertanda": qty,
                    "waktu_kejadian": end,
                }),
            ],
        })
        return lot

    def _balance(self, item, location, lot=None):
        return self.env["bakeslane.pos.stock"]._balance(item, location, lot=lot)

    def _map_sku(self, sku, item, nama_sumber=None):
        return self.env["bakeslane.service.pos"].with_user(self.admin).petakan_produk({
            "sumber_id": self.sumber.id,
            "id_produk_eksternal": sku,
            "nama_sumber": nama_sumber or item.nama,
            "item_id": item.id,
        })

    def test_01_fifo_lots_posting_values_kanal_and_sync_record(self):
        lot_a = self._post_production_batch("BATCH-POS-1A", self.product, self.recipe, 10.0, self.outlet)
        lot_b = self._post_production_batch("BATCH-POS-1B", self.product, self.recipe, 10.0, self.outlet)
        self.assertEqual(self._balance(self.product, self.outlet, lot=lot_a), 10.0)
        self.assertEqual(self._balance(self.product, self.outlet, lot=lot_b), 10.0)
        self.assertEqual(self._balance(self.product, self.outlet), 20.0)

        mapping = self._map_sku("SKU-CROI-01", self.product, "Croissant Butter")
        self.assertEqual(mapping.versi, 1)
        self.assertEqual(mapping.item_id, self.product)
        self.assertFalse(mapping.berlaku_sampai)

        now = fields.Datetime.now()
        tx_time = fields.Datetime.to_string(now - timedelta(minutes=20))
        cutoff = now - timedelta(minutes=5)
        rows = [
            {
                "id_transaksi_eksternal": "TRX-01-A",
                "waktu_transaksi": tx_time,
                "status_sumber": "paid",
                "kanal": "Dine In",
                "nilai_transaksi": 160000.0,
                "id_baris_sumber": "LINE-1",
                "id_produk_eksternal": "SKU-CROI-01",
                "nama_sumber": "Croissant Butter",
                "jumlah": 8,
                "nilai_baris": 160000.0,
            },
            {
                "id_transaksi_eksternal": "TRX-01-B",
                "waktu_transaksi": tx_time,
                "status_sumber": "completed",
                "kanal": None,
                "nilai_transaksi": 80000.0,
                "id_baris_sumber": "LINE-1",
                "id_produk_eksternal": "SKU-CROI-01",
                "nama_sumber": "Croissant Butter",
                "jumlah": 4,
                "nilai_baris": 80000.0,
            },
        ]
        service = self.env["bakeslane.service.pos"].with_user(self.admin)
        catatan = service.sinkronkan_penjualan(
            {
                "sumber_id": self.sumber.id,
                "nama_berkas": "sales_test_01.json",
                "rows": rows,
            },
            cutoff=cutoff,
        )

        self.assertEqual(self._balance(self.product, self.outlet, lot=lot_a), 0.0)
        self.assertEqual(self._balance(self.product, self.outlet, lot=lot_b), 8.0)
        self.assertEqual(self._balance(self.product, self.outlet), 8.0)

        trx_a = self.env["bakeslane.transaksi.pos"].sudo().search(
            [("sumber_id", "=", self.sumber.id), ("id_transaksi_eksternal", "=", "TRX-01-A")],
            limit=1,
        )
        trx_b = self.env["bakeslane.transaksi.pos"].sudo().search(
            [("sumber_id", "=", self.sumber.id), ("id_transaksi_eksternal", "=", "TRX-01-B")],
            limit=1,
        )
        self.assertTrue(trx_a and trx_b)
        rev_a = trx_a.revisi_stok_diterapkan_id
        rev_b = trx_b.revisi_stok_diterapkan_id
        self.assertEqual(rev_a.status_penerapan_stok, "applied")
        self.assertEqual(rev_b.status_penerapan_stok, "applied")
        self.assertEqual(rev_a.kanal, "Dine In")
        self.assertFalse(rev_b.kanal)
        self.assertEqual(rev_a.nilai_transaksi, 160000.0)
        self.assertEqual(rev_a.detail_ids.nilai_baris, 160000.0)
        self.assertEqual(rev_b.nilai_transaksi, 80000.0)
        self.assertEqual(rev_b.detail_ids.nilai_baris, 80000.0)

        Posting = self.env["bakeslane.posting.stok"].sudo()
        self.assertEqual(Posting.search_count([("revisi_pos_id", "=", rev_a.id)]), 1)
        self.assertEqual(Posting.search_count([("revisi_pos_id", "=", rev_b.id)]), 1)
        post_a = Posting.search([("revisi_pos_id", "=", rev_a.id)], limit=1)
        self.assertEqual(service.terapkan_penjualan(rev_a), post_a)
        self.assertEqual(Posting.search_count([("revisi_pos_id", "=", rev_a.id)]), 1)

        self.assertEqual(catatan.jenis, "pos_sync")
        self.assertEqual(catatan.status, "success")
        self.assertEqual(catatan.scope, "technical")
        self.assertEqual(catatan.payload.get("jumlah_sukses"), 2)
        self.assertEqual(catatan.payload.get("jumlah_diterapkan"), 2)
        self.assertEqual(catatan.payload.get("jumlah_temuan"), 0)
        self.assertEqual(self.sumber.status_sinkron_terakhir, "success")
        self.assertTrue(self.sumber.waktu_sinkron_terakhir)

    def test_02_idempotent_reimport_csv_and_json(self):
        self._post_production_batch("BATCH-POS-2A", self.product, self.recipe, 10.0, self.outlet)
        self._post_production_batch("BATCH-POS-2B", self.product, self.recipe, 10.0, self.outlet)
        self._map_sku("SKU-CROI-02", self.product)

        now = fields.Datetime.now()
        tx_str = fields.Datetime.to_string(now - timedelta(minutes=15))
        cutoff = now - timedelta(minutes=5)
        csv_text = (
            "id_transaksi_eksternal,waktu_transaksi,status_sumber,kanal,nilai_transaksi,"
            "id_baris_sumber,id_produk_eksternal,nama_sumber,jumlah,nilai_baris\n"
            f"TRX-02-CSV,{tx_str},paid,Take Away,240000,L1,SKU-CROI-02,Croissant POS,12,240000\n"
        )
        encoded_csv = base64.b64encode(csv_text.encode("utf-8"))

        Wizard = self.env["bakeslane.pos.import.wizard"].with_user(self.admin)
        wiz1 = Wizard.create({
            "sumber_id": self.sumber.id,
            "format_berkas": "csv",
            "berkas": encoded_csv,
            "nama_berkas": "import_02.csv",
            "cutoff": cutoff,
            "terapkan_dan_rekonsiliasi": True,
        })
        wiz1.action_proses()
        self.assertEqual(self._balance(self.product, self.outlet), 8.0)

        wiz2 = Wizard.create({
            "sumber_id": self.sumber.id,
            "format_berkas": "csv",
            "berkas": encoded_csv,
            "nama_berkas": "import_02_repeat.csv",
            "cutoff": cutoff,
            "terapkan_dan_rekonsiliasi": True,
        })
        action2 = wiz2.action_proses()
        catatan2 = self.env["bakeslane.catatan.sistem"].sudo().browse(action2["res_id"])

        Trx = self.env["bakeslane.transaksi.pos"].sudo()
        Revisi = self.env["bakeslane.revisi.transaksi.pos"].sudo()
        Posting = self.env["bakeslane.posting.stok"].sudo()
        trx = Trx.search(
            [("sumber_id", "=", self.sumber.id), ("id_transaksi_eksternal", "=", "TRX-02-CSV")]
        )
        self.assertEqual(len(trx), 1)
        self.assertEqual(Revisi.search_count([("transaksi_id", "=", trx.id)]), 1)
        self.assertEqual(Posting.search_count([("revisi_pos_id", "in", trx.revisi_ids.ids)]), 1)
        self.assertEqual(self._balance(self.product, self.outlet), 8.0)
        self.assertEqual(catatan2.payload.get("jumlah_duplikat"), 1)
        self.assertEqual(catatan2.payload.get("jumlah_sukses"), 0)

        json_rows = [
            {
                "id_transaksi_eksternal": "TRX-02-CSV",
                "waktu_transaksi": tx_str,
                "status_sumber": "paid",
                "kanal": "Take Away",
                "nilai_transaksi": 240000.0,
                "id_baris_sumber": "L1",
                "id_produk_eksternal": "SKU-CROI-02",
                "nama_sumber": "Croissant POS",
                "jumlah": 12.0,
                "nilai_baris": 240000.0,
            },
        ]
        wiz3 = Wizard.create({
            "sumber_id": self.sumber.id,
            "format_berkas": "json",
            "json_teks": json.dumps(json_rows),
            "nama_berkas": "import_02_repeat.json",
            "cutoff": cutoff,
            "terapkan_dan_rekonsiliasi": True,
        })
        wiz3.action_proses()
        self.assertEqual(Revisi.search_count([("transaksi_id", "=", trx.id)]), 1)
        self.assertEqual(self._balance(self.product, self.outlet), 8.0)

    def test_03_invalid_unmapped_incomplete_and_relink_on_mapping(self):
        self._post_production_batch("BATCH-POS-3A", self.product, self.recipe, 10.0, self.outlet)
        self._post_production_batch("BATCH-POS-3B", self.product_b, self.recipe_b, 10.0, self.outlet)
        self._map_sku("SKU-CROI-03", self.product)

        now = fields.Datetime.now()
        tx_str = fields.Datetime.to_string(now - timedelta(minutes=15))
        cutoff = now - timedelta(minutes=5)
        csv_text = (
            "id_transaksi_eksternal,waktu_transaksi,status_sumber,id_produk_eksternal,"
            "nama_sumber,jumlah,nilai_baris,nilai_transaksi\n"
            f"TRX-03-UNMAP,{tx_str},paid,SKU-BRIO-UNMAPPED,Brioche POS,3,45000,45000\n"
            f"TRX-03-ZERO,{tx_str},paid,SKU-CROI-03,Croissant POS,0,0,0\n"
            "TRX-03-INCOMPLETE,,paid,SKU-CROI-03,Croissant POS,2,40000,40000\n"
        )

        service = self.env["bakeslane.service.pos"].with_user(self.admin)
        revs = service.impor_transaksi({
            "sumber_id": self.sumber.id,
            "format_berkas": "csv",
            "nama_berkas": "mixed_03.csv",
            "raw_text": csv_text,
            "cutoff": cutoff,
        })

        self.assertEqual(self._balance(self.product, self.outlet), 10.0)
        self.assertEqual(self._balance(self.product_b, self.outlet), 10.0)
        self.assertEqual(len(revs), 2)

        unmap_rev = revs.filtered(lambda r: r.transaksi_id.id_transaksi_eksternal == "TRX-03-UNMAP")
        zero_rev = revs.filtered(lambda r: r.transaksi_id.id_transaksi_eksternal == "TRX-03-ZERO")
        self.assertEqual(unmap_rev.status_validasi, "unmapped")
        self.assertEqual(unmap_rev.detail_ids.status_data, "unmapped")
        self.assertEqual(zero_rev.status_validasi, "invalid")
        self.assertEqual(zero_rev.detail_ids.status_data, "invalid")

        catatan = unmap_rev.catatan_sistem_id
        self.assertEqual(catatan.status, "failed")
        failed_ids = [row.get("id_transaksi_eksternal") for row in catatan.payload.get("failed_rows", [])]
        self.assertIn("TRX-03-INCOMPLETE", failed_ids)
        self.assertIn("TRX-03-ZERO", failed_ids)
        self.assertIn("SKU-BRIO-UNMAPPED", catatan.payload.get("unmapped_skus", []))

        with self.assertRaises(ValidationError):
            service.terapkan_penjualan(unmap_rev)

        stub_v1 = unmap_rev.detail_ids.produk_sumber_id
        self.assertEqual(stub_v1.versi, 1)
        self.assertFalse(stub_v1.item_id)

        mapped_v2 = service.petakan_produk({
            "sumber_id": self.sumber.id,
            "id_produk_eksternal": "SKU-BRIO-UNMAPPED",
            "item_id": self.product_b.id,
        })
        self.assertEqual(mapped_v2.versi, 2)
        self.assertEqual(unmap_rev.detail_ids.produk_sumber_id, mapped_v2)
        self.assertEqual(unmap_rev.status_validasi, "valid")
        self.assertTrue(stub_v1.berlaku_sampai)

        service.sinkronkan_penjualan(
            {
                "sumber_id": self.sumber.id,
                "nama_berkas": "resync_03.json",
                "rows": [],
            },
            cutoff=cutoff,
        )
        self.assertEqual(unmap_rev.status_penerapan_stok, "applied")
        self.assertEqual(self._balance(self.product_b, self.outlet), 7.0)

    def test_04_cancellations_and_corrected_revisions(self):
        lot_a = self._post_production_batch("BATCH-POS-4A", self.product, self.recipe, 10.0, self.outlet)
        lot_b = self._post_production_batch("BATCH-POS-4B", self.product, self.recipe, 10.0, self.outlet)
        self._map_sku("SKU-CROI-04", self.product)

        now = fields.Datetime.now()
        tx_str = fields.Datetime.to_string(now - timedelta(minutes=30))
        cutoff = now - timedelta(minutes=5)
        service = self.env["bakeslane.service.pos"].with_user(self.admin)

        service.sinkronkan_penjualan(
            {
                "sumber_id": self.sumber.id,
                "rows": [{
                    "id_transaksi_eksternal": "TRX-04-CANCEL-APP",
                    "waktu_transaksi": tx_str,
                    "status_sumber": "paid",
                    "versi_sumber": "v1",
                    "id_produk_eksternal": "SKU-CROI-04",
                    "jumlah": 12,
                    "nilai_baris": 240000,
                }],
            },
            cutoff=cutoff,
        )
        self.assertEqual(self._balance(self.product, self.outlet, lot=lot_a), 0.0)
        self.assertEqual(self._balance(self.product, self.outlet, lot=lot_b), 8.0)

        trx_app = self.env["bakeslane.transaksi.pos"].sudo().search(
            [("sumber_id", "=", self.sumber.id), ("id_transaksi_eksternal", "=", "TRX-04-CANCEL-APP")],
            limit=1,
        )
        rev_app_1 = trx_app.revisi_stok_diterapkan_id
        Posting = self.env["bakeslane.posting.stok"].sudo()
        post_app_1 = Posting.search([("revisi_pos_id", "=", rev_app_1.id)], limit=1)

        service.sinkronkan_penjualan(
            {
                "sumber_id": self.sumber.id,
                "rows": [{
                    "id_transaksi_eksternal": "TRX-04-CANCEL-APP",
                    "waktu_transaksi": tx_str,
                    "status_sumber": "cancelled",
                    "versi_sumber": "v2",
                    "id_produk_eksternal": "SKU-CROI-04",
                    "jumlah": 12,
                    "nilai_baris": 240000,
                }],
            },
            cutoff=cutoff,
        )
        rev_app_2 = trx_app.revisi_stok_diterapkan_id
        self.assertEqual(rev_app_2.status_sumber, "cancelled")
        self.assertEqual(rev_app_2.status_penerapan_stok, "applied")
        post_app_2 = Posting.search([("revisi_pos_id", "=", rev_app_2.id)], limit=1)
        self.assertEqual(post_app_2.posting_dikoreksi_id, post_app_1)
        self.assertEqual(
            post_app_2.basis_perubahan_pos,
            {"jenis": "cancelled", "revisi_sebelumnya_id": rev_app_1.id},
        )
        self.assertEqual(self._balance(self.product, self.outlet, lot=lot_a), 10.0)
        self.assertEqual(self._balance(self.product, self.outlet, lot=lot_b), 10.0)

        service.impor_transaksi({
            "sumber_id": self.sumber.id,
            "rows": [{
                "id_transaksi_eksternal": "TRX-04-CANCEL-UNAPP",
                "waktu_transaksi": tx_str,
                "status_sumber": "paid",
                "versi_sumber": "v1",
                "id_produk_eksternal": "SKU-CROI-04",
                "jumlah": 5,
                "nilai_baris": 100000,
            }],
        })
        posting_count_before = Posting.search_count([])
        service.sinkronkan_penjualan(
            {
                "sumber_id": self.sumber.id,
                "rows": [{
                    "id_transaksi_eksternal": "TRX-04-CANCEL-UNAPP",
                    "waktu_transaksi": tx_str,
                    "status_sumber": "cancelled",
                    "versi_sumber": "v2",
                    "id_produk_eksternal": "SKU-CROI-04",
                    "jumlah": 5,
                    "nilai_baris": 100000,
                }],
            },
            cutoff=cutoff,
        )
        trx_unapp = self.env["bakeslane.transaksi.pos"].sudo().search(
            [("sumber_id", "=", self.sumber.id), ("id_transaksi_eksternal", "=", "TRX-04-CANCEL-UNAPP")],
            limit=1,
        )
        self.assertEqual(trx_unapp.revisi_sumber_berlaku_id.status_penerapan_stok, "not_applicable")
        self.assertFalse(trx_unapp.revisi_stok_diterapkan_id)
        self.assertEqual(Posting.search_count([]), posting_count_before)

        service.sinkronkan_penjualan(
            {
                "sumber_id": self.sumber.id,
                "rows": [{
                    "id_transaksi_eksternal": "TRX-04-CORR",
                    "waktu_transaksi": tx_str,
                    "status_sumber": "paid",
                    "versi_sumber": "v1",
                    "id_produk_eksternal": "SKU-CROI-04",
                    "jumlah": 5,
                    "nilai_baris": 100000,
                }],
            },
            cutoff=cutoff,
        )
        self.assertEqual(self._balance(self.product, self.outlet, lot=lot_a), 5.0)
        trx_corr = self.env["bakeslane.transaksi.pos"].sudo().search(
            [("sumber_id", "=", self.sumber.id), ("id_transaksi_eksternal", "=", "TRX-04-CORR")],
            limit=1,
        )
        rev_corr_1 = trx_corr.revisi_stok_diterapkan_id
        post_corr_1 = Posting.search([("revisi_pos_id", "=", rev_corr_1.id)], limit=1)

        service.sinkronkan_penjualan(
            {
                "sumber_id": self.sumber.id,
                "rows": [{
                    "id_transaksi_eksternal": "TRX-04-CORR",
                    "waktu_transaksi": tx_str,
                    "status_sumber": "corrected",
                    "versi_sumber": "v2",
                    "id_produk_eksternal": "SKU-CROI-04",
                    "jumlah": 8,
                    "nilai_baris": 160000,
                }],
            },
            cutoff=cutoff,
        )
        rev_corr_2 = trx_corr.revisi_stok_diterapkan_id
        post_corr_2 = Posting.search([("revisi_pos_id", "=", rev_corr_2.id)], limit=1)
        self.assertEqual(rev_corr_2.status_penerapan_stok, "applied")
        self.assertEqual(post_corr_2.posting_dikoreksi_id, post_corr_1)
        self.assertEqual(
            post_corr_2.basis_perubahan_pos,
            {"jenis": "corrected", "revisi_sebelumnya_id": rev_corr_1.id},
        )
        self.assertEqual(self._balance(self.product, self.outlet, lot=lot_a), 2.0)
        self.assertEqual(self._balance(self.product, self.outlet), 12.0)

    def test_05_backdated_reconciliation_and_notifications(self):
        self._post_production_batch("BATCH-POS-5A", self.product, self.recipe, 10.0, self.outlet)
        self._map_sku("SKU-CROI-05", self.product)

        now = fields.Datetime.now()
        cutoff = now - timedelta(hours=1)
        tx_before = fields.Datetime.to_string(cutoff - timedelta(minutes=30))
        tx_after = fields.Datetime.to_string(now - timedelta(minutes=10))
        service = self.env["bakeslane.service.pos"].with_user(self.admin)

        service.impor_transaksi({
            "sumber_id": self.sumber.id,
            "rows": [{
                "id_transaksi_eksternal": "TRX-05-FUTURE",
                "waktu_transaksi": tx_after,
                "status_sumber": "paid",
                "id_produk_eksternal": "SKU-CROI-05",
                "jumlah": 99,
                "nilai_baris": 1980000,
            }],
        })
        service.sinkronkan_penjualan(
            {
                "sumber_id": self.sumber.id,
                "rows": [{
                    "id_transaksi_eksternal": "TRX-05-CLEAN",
                    "waktu_transaksi": tx_before,
                    "status_sumber": "paid",
                    "id_produk_eksternal": "SKU-CROI-05",
                    "jumlah": 4,
                    "nilai_baris": 80000,
                }],
            },
            cutoff=cutoff,
        )

        Temuan = self.env["bakeslane.temuan.selisih"].sudo()
        Notif = self.env["bakeslane.notifikasi"].sudo()
        self.assertEqual(Temuan.search_count([]), 0)
        self.assertEqual(Notif.search_count([("jenis", "=", "RECONCILIATION_DISCREPANCY")]), 0)

        service.sinkronkan_penjualan(
            {
                "sumber_id": self.sumber.id,
                "rows": [{
                    "id_transaksi_eksternal": "TRX-05-SHORT",
                    "waktu_transaksi": tx_before,
                    "status_sumber": "paid",
                    "id_produk_eksternal": "SKU-CROI-05",
                    "jumlah": 20,
                    "nilai_baris": 400000,
                }],
            },
            cutoff=cutoff,
        )
        temuan = Temuan.search([], limit=1)
        self.assertTrue(temuan)
        self.assertEqual(temuan.status, "open")
        self.assertEqual(temuan.jenis, "POS_STOCK_SHORTAGE")
        self.assertEqual(temuan.nilai_sumber, 20.0)
        self.assertEqual(temuan.nilai_pembanding, 0.0)
        self.assertEqual(temuan.selisih, 20.0)

        discrepancy_notifs = Notif.search([
            ("jenis", "=", "RECONCILIATION_DISCREPANCY"),
            ("temuan_id", "=", temuan.id),
        ])
        self.assertEqual(len(discrepancy_notifs), 1)
        self.assertTrue(discrepancy_notifs.aktif)
        recipient = discrepancy_notifs.penerima_ids.filtered(lambda r: r.pengguna_id == self.admin)
        action = recipient.with_user(self.admin).action_open_source()
        self.assertEqual((action["res_model"], action["res_id"]), ("bakeslane.temuan.selisih", temuan.id))
        self.assertEqual(action["views"], [(self.env.ref("bakeslane_pos.view_temuan_selisih_form").id, "form")])

        service.tindak_lanjuti_selisih(
            temuan,
            {
                "penyebab": "Stok produksi belum dibukukan seluruhnya",
                "tindakan": "Pemeriksaan stok fisik di outlet",
                "status_sesudah": "in_progress",
            },
        )
        self.assertEqual(temuan.status, "in_progress")

        rerun_findings = service.rekonsiliasi(cutoff)
        self.assertEqual(rerun_findings, temuan)
        self.assertEqual(temuan.status, "in_progress")
        self.assertEqual(
            Notif.search_count([
                ("jenis", "=", "RECONCILIATION_DISCREPANCY"),
                ("temuan_id", "=", temuan.id),
            ]),
            1,
        )

    def test_06_followup_return_verification_and_rbac_denials(self):
        lot_a = self._post_production_batch("BATCH-POS-6A", self.product, self.recipe, 10.0, self.outlet)
        lot_b = self._post_production_batch("BATCH-POS-6B", self.product, self.recipe, 10.0, self.outlet)
        self._map_sku("SKU-CROI-06", self.product)

        now = fields.Datetime.now()
        cutoff = now - timedelta(minutes=5)
        tx_str = fields.Datetime.to_string(cutoff - timedelta(minutes=10))
        service = self.env["bakeslane.service.pos"].with_user(self.admin)

        service.sinkronkan_penjualan(
            {
                "sumber_id": self.sumber.id,
                "rows": [{
                    "id_transaksi_eksternal": "TRX-06-SALE",
                    "waktu_transaksi": tx_str,
                    "status_sumber": "paid",
                    "id_produk_eksternal": "SKU-CROI-06",
                    "jumlah": 12,
                    "nilai_baris": 240000,
                }],
            },
            cutoff=cutoff,
        )
        self.assertEqual(self._balance(self.product, self.outlet, lot=lot_a), 0.0)
        self.assertEqual(self._balance(self.product, self.outlet, lot=lot_b), 8.0)

        service.sinkronkan_penjualan(
            {
                "sumber_id": self.sumber.id,
                "rows": [{
                    "id_transaksi_eksternal": "TRX-06-SHORT",
                    "waktu_transaksi": tx_str,
                    "status_sumber": "paid",
                    "id_produk_eksternal": "SKU-CROI-06",
                    "jumlah": 15,
                    "nilai_baris": 300000,
                }],
            },
            cutoff=cutoff,
        )

        temuan = self.env["bakeslane.temuan.selisih"].sudo().search([], limit=1)
        notif = self.env["bakeslane.notifikasi"].sudo().search(
            [("jenis", "=", "RECONCILIATION_DISCREPANCY"), ("temuan_id", "=", temuan.id)],
            limit=1,
        )
        self.assertTrue(notif.aktif)

        adj_doc = self.env["bakeslane.dokumen.stok"].with_user(self.admin).sudo().with_context(
            default_pencatat_id=self.admin.id,
        ).create({
            "nomor": "ADJ-POS-006",
            "jenis": "PENYESUAIAN",
            "waktu_acuan": now,
            "status": "draft",
            "alasan": "Penyesuaian stok selisih rekonsiliasi POS",
        })
        adj_detail = self.env["bakeslane.detail.dokumen.stok"].sudo().create({
            "dokumen_id": adj_doc.id,
            "item_id": self.product.id,
            "lokasi_id": self.outlet.id,
            "stok_tercatat": 8.0,
            "stok_fisik": 23.0,
            "delta": 15.0,
            "temuan_id": temuan.id,
        })

        wiz = self.env["bakeslane.pos.followup.wizard"].with_user(self.admin).create({
            "temuan_id": temuan.id,
            "penyebab": "Selisih stok perlu penyesuaian FR-02",
            "tindakan": "Diterbitkan dokumen penyesuaian ADJ-POS-006",
            "detail_dokumen_id": adj_detail.id,
            "status_sesudah": "resolved",
        })
        wiz.action_simpan()

        self.assertEqual(temuan.status, "resolved")
        self.assertFalse(notif.aktif)
        followup = self.env["bakeslane.tindak.lanjut"].sudo().search(
            [("temuan_id", "=", temuan.id)], limit=1
        )
        self.assertEqual(followup.detail_dokumen_id, adj_detail)
        self.assertEqual(followup.pengguna_id, self.admin)
        audit_followup = self.env["bakeslane.catatan.sistem"].sudo().search([
            ("jenis", "=", "audit"),
            ("event_code", "=", "POS_DISCREPANCY_FOLLOWUP"),
            ("object_id", "=", temuan.id),
        ])
        self.assertEqual(len(audit_followup), 1)
        self.assertEqual(audit_followup.status, "success")

        trx_sale = self.env["bakeslane.transaksi.pos"].sudo().search(
            [("sumber_id", "=", self.sumber.id), ("id_transaksi_eksternal", "=", "TRX-06-SALE")],
            limit=1,
        )
        retur_doc = self.env["bakeslane.dokumen.stok"].sudo().create({
            "nomor": "RET-POS-006",
            "jenis": "RETUR_PENJUALAN",
            "waktu_acuan": now,
            "pencatat_id": self.admin.id,
            "status": "draft",
            "alasan": "Retur penjualan pelanggan",
            "transaksi_pos_id": trx_sale.id,
        })
        retur_line = (
            self.env["bakeslane.detail.pengembalian.pos"]
            .with_user(self.admin)
            .create({
                "dokumen_id": retur_doc.id,
                "nomor_baris": 1,
                "item_id": self.product.id,
                "lokasi_id": self.outlet.id,
                "jumlah_diterima": 5.0,
                "jumlah_layak": 3.0,
                "jumlah_tidak_layak": 2.0,
                "alasan": "3 unit layak jual kembali, 2 unit rusak",
            })
        )

        ret_postings = service.verifikasi_retur(retur_doc)
        self.assertEqual(retur_doc.status, "verified")
        self.assertEqual(retur_doc.verifikator_id, self.admin)
        self.assertTrue(retur_doc.waktu_verifikasi)
        self.assertEqual(len(ret_postings), 1)

        with self.assertRaises(AccessError):
            retur_line.with_user(self.admin).write({"jumlah_diterima": 4.0})
        with self.assertRaises(AccessError):
            retur_line.with_user(self.admin).unlink()
        with self.assertRaises(AccessError):
            self.env["bakeslane.detail.pengembalian.pos"].with_user(self.admin).create({
                "dokumen_id": retur_doc.id,
                "nomor_baris": 2,
                "item_id": self.product.id,
                "lokasi_id": self.outlet.id,
                "jumlah_diterima": 1.0,
                "jumlah_layak": 1.0,
                "jumlah_tidak_layak": 0.0,
            })

        alloc = self.env["bakeslane.alokasi.pengembalian"].sudo().search(
            [("detail_pengembalian_id", "=", retur_line.id)], limit=1
        )
        self.assertTrue(alloc)
        self.assertEqual(alloc.jumlah_diterima, 5.0)
        self.assertEqual(alloc.jumlah_layak, 3.0)
        self.assertEqual(alloc.baris_mutasi_id.lot_id, lot_a)

        self.assertEqual(self._balance(self.product, self.outlet, lot=lot_a), 3.0)
        self.assertEqual(self._balance(self.product, self.outlet, lot=lot_b), 8.0)
        self.assertEqual(self._balance(self.product, self.outlet), 11.0)
        self.assertEqual(service.verifikasi_retur(retur_doc), ret_postings)

        denial_calls = []
        audit_cls = type(self.env["bakeslane.audit.service"])
        orig_denial = audit_cls.record_denial

        def spy_denial(svc, action, object_model):
            denial_calls.append((svc.env.uid, action, object_model))
            return orig_denial(svc, action, object_model)

        with patch.object(audit_cls, "record_denial", spy_denial):
            for actor in (self.staff, self.owner):
                actor_svc = self.env["bakeslane.service.pos"].with_user(actor)
                with self.assertRaises(AccessError):
                    actor_svc.impor_transaksi({"sumber_id": self.sumber.id, "rows": []})
                with self.assertRaises(AccessError):
                    actor_svc.sinkronkan_penjualan({"sumber_id": self.sumber.id, "rows": []})
                with self.assertRaises(AccessError):
                    actor_svc.rekonsiliasi(cutoff)
                with self.assertRaises(AccessError):
                    actor_svc.tindak_lanjuti_selisih(
                        temuan,
                        {"penyebab": "x", "tindakan": "y", "status_sesudah": "in_progress"},
                    )
                with self.assertRaises(AccessError):
                    actor_svc.verifikasi_retur(retur_doc)
                with self.assertRaises(AccessError):
                    actor_svc.atur_konfigurasi({
                        "sumber_id": self.sumber.id,
                        "jadwal_cron": "Setiap 5 menit",
                    })

        self.assertEqual(len(denial_calls), 12)
        self.assertEqual(sum(1 for uid, _, _ in denial_calls if uid == self.staff.id), 6)
        self.assertEqual(sum(1 for uid, _, _ in denial_calls if uid == self.owner.id), 6)

    def test_07_developer_config_disconnect_failure_and_cr04_immutability(self):
        dev_svc = self.env["bakeslane.service.pos"].with_user(self.developer)
        updated = dev_svc.atur_konfigurasi({
            "sumber_id": self.sumber.id,
            "jadwal_cron": "Setiap 10 menit",
            "konfigurasi_referensi": "ENV:MAJOO_POS_V2",
        })
        self.assertEqual(updated.jadwal_cron, "Setiap 10 menit")
        self.assertEqual(updated.konfigurasi_referensi, "ENV:MAJOO_POS_V2")

        with self.assertRaises(ValidationError):
            dev_svc.atur_konfigurasi({
                "sumber_id": self.sumber.id,
                "konfigurasi_referensi": "api_key=rawsecretvalue123",
            })
        with self.assertRaises(ValidationError):
            dev_svc.atur_konfigurasi({
                "sumber_id": self.sumber.id,
                "endpoint": "https://user:secretpass@pos.example.invalid/api",
            })
        with self.assertRaises(ValidationError):
            dev_svc.atur_konfigurasi({
                "sumber_id": self.sumber.id,
                "endpoint": "Bearer raw-jwt-token-xyz",
            })
        with self.assertRaises(ValidationError):
            dev_svc.atur_konfigurasi({
                "sumber_id": self.sumber.id,
                "api_key": "forbidden-direct-key",
            })

        self._post_production_batch("BATCH-POS-7A", self.product, self.recipe, 10.0, self.outlet)
        self._map_sku("SKU-CROI-07", self.product)

        now = fields.Datetime.now()
        cutoff = now - timedelta(minutes=5)
        tx_str = fields.Datetime.to_string(cutoff - timedelta(minutes=10))
        admin_svc = self.env["bakeslane.service.pos"].with_user(self.admin)

        sync_ok = admin_svc.sinkronkan_penjualan(
            {
                "sumber_id": self.sumber.id,
                "rows": [{
                    "id_transaksi_eksternal": "TRX-07-OK",
                    "waktu_transaksi": tx_str,
                    "status_sumber": "paid",
                    "id_produk_eksternal": "SKU-CROI-07",
                    "jumlah": 4,
                    "nilai_baris": 80000,
                }],
            },
            cutoff=cutoff,
        )
        admin_svc.sinkronkan_penjualan(
            {
                "sumber_id": self.sumber.id,
                "rows": [{
                    "id_transaksi_eksternal": "TRX-07-SHORT",
                    "waktu_transaksi": tx_str,
                    "status_sumber": "paid",
                    "id_produk_eksternal": "SKU-CROI-07",
                    "jumlah": 20,
                    "nilai_baris": 400000,
                }],
            },
            cutoff=cutoff,
        )
        temuan = self.env["bakeslane.temuan.selisih"].sudo().search([], limit=1)
        followup = admin_svc.tindak_lanjuti_selisih(
            temuan,
            {
                "penyebab": "Selisih uji CR-04",
                "tindakan": "Catat tindak lanjut uji",
                "status_sesudah": "in_progress",
            },
        )

        with self.assertRaises(AccessError):
            dev_svc.impor_transaksi({"sumber_id": self.sumber.id, "rows": []})
        with self.assertRaises(AccessError):
            dev_svc.tindak_lanjuti_selisih(
                temuan,
                {"penyebab": "x", "tindakan": "y", "status_sesudah": "resolved"},
            )

        dev_svc.atur_konfigurasi({"sumber_id": self.sumber.id, "simulasi_gagal": True})
        failure_calls = []
        audit_cls = type(self.env["bakeslane.audit.service"])
        orig_failure = audit_cls.record_failure

        def spy_failure(svc, event_code, action, object_model, error_code):
            failure_calls.append((event_code, action, object_model, error_code))
            return orig_failure(svc, event_code, action, object_model, error_code)

        with patch.object(audit_cls, "record_failure", spy_failure):
            failed_sync = admin_svc.sinkronkan_penjualan({"sumber_id": self.sumber.id})

        self.assertEqual(
            failure_calls,
            [("TECH_POS_SYNC_FAILED", "sync", "bakeslane.sumber.integrasi", "CONNECTION_FAILED")],
        )
        self.assertEqual(failed_sync.jenis, "pos_sync")
        self.assertEqual(failed_sync.status, "failed")
        self.assertEqual(failed_sync.scope, "technical")
        self.assertEqual(failed_sync.payload.get("error_code"), "CONNECTION_FAILED")
        self.assertNotIn("secret", json.dumps(failed_sync.payload).lower())

        dev_visible = self.env["bakeslane.catatan.sistem"].with_user(self.developer).search(
            [("id", "=", failed_sync.id)]
        )
        self.assertEqual(dev_visible, failed_sync)

        trx = self.env["bakeslane.transaksi.pos"].sudo().search(
            [("sumber_id", "=", self.sumber.id), ("id_transaksi_eksternal", "=", "TRX-07-OK")],
            limit=1,
        )
        rev = trx.revisi_stok_diterapkan_id
        Posting = self.env["bakeslane.posting.stok"]
        pos_posting = Posting.sudo().search([("revisi_pos_id", "=", rev.id)], limit=1)
        pos_move = pos_posting.baris_ids[:1]

        with self.assertRaises(AccessError):
            Posting.with_user(self.admin).create({
                "revisi_pos_id": rev.id,
                "waktu_pembukuan": now,
                "pengguna_id": self.admin.id,
            })
        with self.assertRaises(AccessError):
            Posting.with_user(self.admin).browse(pos_posting.id).write({"waktu_pembukuan": now})
        with self.assertRaises(AccessError):
            Posting.with_user(self.admin).browse(pos_posting.id).unlink()

        Move = self.env["bakeslane.baris.mutasi"]
        with self.assertRaises(AccessError):
            Move.with_user(self.admin).create({
                "posting_id": pos_posting.id,
                "nomor_baris": 99,
                "item_id": self.product.id,
                "lokasi_id": self.outlet.id,
                "jumlah_bertanda": -1.0,
                "waktu_kejadian": now,
            })
        with self.assertRaises(AccessError):
            Move.with_user(self.admin).browse(pos_move.id).write({"jumlah_bertanda": -1.0})
        with self.assertRaises(AccessError):
            Move.with_user(self.admin).browse(pos_move.id).unlink()

        Revisi = self.env["bakeslane.revisi.transaksi.pos"]
        with self.assertRaises(AccessError):
            Revisi.with_user(self.admin).create({
                "transaksi_id": trx.id,
                "nomor_internal": 99,
                "catatan_sistem_id": sync_ok.id,
                "hash_isi": "abc",
                "waktu_transaksi": now,
                "status_sumber": "paid",
                "status_validasi": "valid",
                "status_penerapan_stok": "pending",
                "data_sumber": {},
            })
        with self.assertRaises(AccessError):
            Revisi.with_user(self.admin).browse(rev.id).write({"nilai_transaksi": 0.0})
        with self.assertRaises(AccessError):
            Revisi.with_user(self.admin).browse(rev.id).unlink()

        Trx = self.env["bakeslane.transaksi.pos"]
        with self.assertRaises(AccessError):
            Trx.with_user(self.admin).create({
                "sumber_id": self.sumber.id,
                "id_transaksi_eksternal": "DIRECT-TRX-07",
            })
        with self.assertRaises(AccessError):
            Trx.with_user(self.admin).browse(trx.id).write({"id_transaksi_eksternal": "HACKED"})
        with self.assertRaises(AccessError):
            Trx.with_user(self.admin).browse(trx.id).unlink()

        FollowUp = self.env["bakeslane.tindak.lanjut"]
        with self.assertRaises(AccessError):
            FollowUp.with_user(self.admin).create({
                "temuan_id": temuan.id,
                "pengguna_id": self.admin.id,
                "waktu": now,
                "penyebab": "Direct",
                "tindakan": "Direct",
                "status_sesudah": "resolved",
            })
        with self.assertRaises(AccessError):
            FollowUp.with_user(self.admin).browse(followup.id).write({"penyebab": "Changed"})
        with self.assertRaises(AccessError):
            FollowUp.with_user(self.admin).browse(followup.id).unlink()

        Catatan = self.env["bakeslane.catatan.sistem"]
        with self.assertRaises(AccessError):
            Catatan.with_user(self.admin).create({
                "jenis": "pos_sync",
                "status": "success",
                "mulai": now,
                "payload": {},
            })
        with self.assertRaises(AccessError):
            Catatan.with_user(self.admin).browse(sync_ok.id).write({"status": "failed"})
        with self.assertRaises(AccessError):
            Catatan.with_user(self.admin).browse(sync_ok.id).unlink()

    def test_08_reconciliation_invalid_resolved_rerun_and_minimum_stock(self):
        self._post_production_batch("BATCH-POS-8A", self.product, self.recipe, 10.0, self.outlet)
        self._map_sku("SKU-CROI-08", self.product)

        now = fields.Datetime.now()
        cutoff = now - timedelta(minutes=5)
        tx_str = fields.Datetime.to_string(cutoff - timedelta(minutes=10))
        service = self.env["bakeslane.service.pos"].with_user(self.admin)
        Notif = self.env["bakeslane.notifikasi"].sudo()
        Temuan = self.env["bakeslane.temuan.selisih"].sudo()

        service.sinkronkan_penjualan(
            {
                "sumber_id": self.sumber.id,
                "rows": [{
                    "id_transaksi_eksternal": "TRX-08-MIN",
                    "waktu_transaksi": tx_str,
                    "status_sumber": "paid",
                    "id_produk_eksternal": "SKU-CROI-08",
                    "jumlah": 7,
                    "nilai_baris": 140000,
                }],
            },
            cutoff=cutoff,
        )
        self.assertEqual(self._balance(self.product, self.outlet), 3.0)
        min_notif = Notif.search([
            ("jenis", "=", "MINIMUM_STOCK"),
            ("item_id", "=", self.product.id),
            ("aktif", "=", True),
        ])
        self.assertEqual(len(min_notif), 1)

        revs = service.impor_transaksi({
            "sumber_id": self.sumber.id,
            "rows": [
                {
                    "id_transaksi_eksternal": "TRX-08-ZERO",
                    "waktu_transaksi": tx_str,
                    "status_sumber": "paid",
                    "id_produk_eksternal": "SKU-CROI-08",
                    "jumlah": 0,
                    "nilai_baris": 0,
                },
                {
                    "id_transaksi_eksternal": "TRX-08-EMPTY",
                    "waktu_transaksi": tx_str,
                    "status_sumber": "paid",
                },
            ],
        })
        zero_rev = revs.filtered(lambda r: r.transaksi_id.id_transaksi_eksternal == "TRX-08-ZERO")
        empty_rev = revs.filtered(lambda r: r.transaksi_id.id_transaksi_eksternal == "TRX-08-EMPTY")
        self.assertEqual(zero_rev.status_validasi, "invalid")
        self.assertEqual(empty_rev.status_validasi, "invalid")

        findings = service.rekonsiliasi(cutoff)
        finding_zero = Temuan.search([("transaksi_pos_id", "=", zero_rev.transaksi_id.id)])
        finding_empty = Temuan.search([("transaksi_pos_id", "=", empty_rev.transaksi_id.id)])
        self.assertEqual(len(finding_zero), 1)
        self.assertEqual(len(finding_empty), 1)
        self.assertEqual(finding_zero.item_id, self.product)
        self.assertEqual(finding_zero.jenis, "POS_UNMAPPED_OR_INVALID")
        self.assertEqual(finding_zero.status, "open")
        self.assertEqual(finding_zero.catatan_sistem_id, zero_rev.catatan_sistem_id)
        self.assertFalse(finding_empty.item_id)
        self.assertEqual(finding_empty.jenis, "POS_UNMAPPED_OR_INVALID")
        self.assertEqual(finding_empty.status, "open")
        self.assertEqual(
            Notif.search_count([
                ("jenis", "=", "RECONCILIATION_DISCREPANCY"),
                ("temuan_id", "in", (finding_zero | finding_empty).ids),
                ("aktif", "=", True),
            ]),
            2,
        )
        self.assertEqual(service.rekonsiliasi(cutoff), findings)
        self.assertEqual(Temuan.search_count([]), 2)

        service.tindak_lanjuti_selisih(
            finding_zero,
            {
                "penyebab": "Baris jumlah nol pada POS",
                "tindakan": "Diverifikasi tidak ada pengiriman stok",
                "status_sesudah": "resolved",
            },
        )
        self.assertEqual(finding_zero.status, "resolved")
        rerun = service.rekonsiliasi(cutoff)
        self.assertIn(finding_zero, rerun)
        self.assertEqual(Temuan.search_count([("transaksi_pos_id", "=", zero_rev.transaksi_id.id)]), 1)
        self.assertEqual(finding_zero.status, "resolved")
        self.assertEqual(
            Notif.search_count([
                ("jenis", "=", "RECONCILIATION_DISCREPANCY"),
                ("temuan_id", "=", finding_zero.id),
            ]),
            1,
        )
        self.assertFalse(
            Notif.search(
                [("jenis", "=", "RECONCILIATION_DISCREPANCY"), ("temuan_id", "=", finding_zero.id)],
                limit=1,
            ).aktif
        )

    def test_09_mapping_wizard_immutability_and_return_edge_cases(self):
        service = self.env["bakeslane.service.pos"].with_user(self.admin)
        now = fields.Datetime.now()
        cutoff = now - timedelta(minutes=5)
        tx_str = fields.Datetime.to_string(cutoff - timedelta(minutes=10))

        revs = service.impor_transaksi({
            "sumber_id": self.sumber.id,
            "rows": [{
                "id_transaksi_eksternal": "TRX-09-MAP",
                "waktu_transaksi": tx_str,
                "status_sumber": "paid",
                "id_produk_eksternal": "SKU-WIZ-09",
                "nama_sumber": "Produk Wizard 09",
                "jumlah": 2,
                "nilai_baris": 40000,
            }],
        })
        rev_map = revs[:1]
        stub_v1 = rev_map.detail_ids.produk_sumber_id
        action_open = stub_v1.with_user(self.admin).action_petakan_item()
        self.assertEqual(action_open["res_model"], "bakeslane.pos.mapping.wizard")
        self.assertEqual(action_open["context"]["default_produk_sumber_id"], stub_v1.id)

        MapWizard = self.env["bakeslane.pos.mapping.wizard"].with_user(self.admin)
        wiz_1 = MapWizard.create({"produk_sumber_id": stub_v1.id, "item_id": self.product.id})
        self.assertEqual(wiz_1.sumber_id, self.sumber)
        self.assertEqual(wiz_1.id_produk_eksternal, "SKU-WIZ-09")
        self.assertEqual(wiz_1.nama_sumber, "Produk Wizard 09")
        res_1 = wiz_1.action_simpan()
        mapped_v2 = self.env["bakeslane.produk.sumber.pos"].sudo().browse(res_1["res_id"])
        self.assertEqual(mapped_v2.versi, 2)
        self.assertEqual(mapped_v2.item_id, self.product)
        self.assertTrue(stub_v1.berlaku_sampai)
        self.assertFalse(mapped_v2.berlaku_sampai)
        self.assertEqual(rev_map.status_validasi, "valid")

        wiz_2 = MapWizard.create({"produk_sumber_id": mapped_v2.id, "item_id": self.product_b.id})
        res_2 = wiz_2.action_simpan()
        mapped_v3 = self.env["bakeslane.produk.sumber.pos"].sudo().browse(res_2["res_id"])
        self.assertEqual(mapped_v3.versi, 3)
        self.assertEqual(mapped_v3.item_id, self.product_b)
        self.assertTrue(mapped_v2.berlaku_sampai)
        self.assertFalse(mapped_v3.berlaku_sampai)

        with self.assertRaises(UserError):
            stub_v1.with_user(self.admin).action_petakan_item()
        with self.assertRaises(UserError):
            MapWizard.create({"produk_sumber_id": stub_v1.id, "item_id": self.product.id}).action_simpan()

        PosProduct = self.env["bakeslane.produk.sumber.pos"].with_user(self.admin)
        with self.assertRaises(AccessError):
            PosProduct.create({
                "sumber_id": self.sumber.id,
                "id_produk_eksternal": "DIRECT-SKU-09",
                "nama_sumber": "Direct",
                "catatan_sistem_id": rev_map.catatan_sistem_id.id,
                "versi": 1,
                "berlaku_mulai": now,
                "data_sumber": {},
            })
        with self.assertRaises(AccessError):
            PosProduct.browse(mapped_v3.id).write({"nama_sumber": "Changed"})
        with self.assertRaises(AccessError):
            PosProduct.browse(mapped_v3.id).unlink()

        findings = service.rekonsiliasi(cutoff)
        temuan = findings[:1]
        self.assertTrue(temuan)
        Temuan = self.env["bakeslane.temuan.selisih"].with_user(self.admin)
        with self.assertRaises(AccessError):
            Temuan.create({
                "transaksi_pos_id": rev_map.transaksi_id.id,
                "waktu_acuan": cutoff,
                "nilai_sumber": 2.0,
                "nilai_pembanding": 0.0,
                "selisih": 2.0,
                "jenis": "POS_STOCK_MISMATCH",
                "status": "open",
            })
        with self.assertRaises(AccessError):
            Temuan.browse(temuan.id).write({"status": "resolved"})
        with self.assertRaises(AccessError):
            Temuan.browse(temuan.id).unlink()

        self._post_production_batch("BATCH-POS-9A", self.product, self.recipe, 10.0, self.outlet)
        self._map_sku("SKU-RET-09", self.product)
        service.sinkronkan_penjualan(
            {
                "sumber_id": self.sumber.id,
                "rows": [{
                    "id_transaksi_eksternal": "TRX-09-RET",
                    "waktu_transaksi": tx_str,
                    "status_sumber": "paid",
                    "versi_sumber": "v1",
                    "id_produk_eksternal": "SKU-RET-09",
                    "jumlah": 8,
                    "nilai_baris": 160000,
                }],
            },
            cutoff=cutoff,
        )
        service.sinkronkan_penjualan(
            {
                "sumber_id": self.sumber.id,
                "rows": [{
                    "id_transaksi_eksternal": "TRX-09-RET",
                    "waktu_transaksi": tx_str,
                    "status_sumber": "corrected",
                    "versi_sumber": "v2",
                    "id_produk_eksternal": "SKU-RET-09",
                    "jumlah": 5,
                    "nilai_baris": 100000,
                }],
            },
            cutoff=cutoff,
        )
        self.assertEqual(self._balance(self.product, self.outlet), 5.0)
        trx_ret = self.env["bakeslane.transaksi.pos"].sudo().search(
            [("sumber_id", "=", self.sumber.id), ("id_transaksi_eksternal", "=", "TRX-09-RET")],
            limit=1,
        )

        Doc = self.env["bakeslane.dokumen.stok"].sudo()
        RetLine = self.env["bakeslane.detail.pengembalian.pos"].with_user(self.admin)
        bad_ret_doc = Doc.create({
            "nomor": "RET-POS-09-BAD",
            "jenis": "RETUR_PENJUALAN",
            "waktu_acuan": now,
            "pencatat_id": self.admin.id,
            "status": "draft",
            "alasan": "Uji over-return dan rollback savepoint",
            "transaksi_pos_id": trx_ret.id,
        })
        bad_line_1 = RetLine.create({
            "dokumen_id": bad_ret_doc.id,
            "nomor_baris": 1,
            "item_id": self.product.id,
            "lokasi_id": self.outlet.id,
            "jumlah_diterima": 2.0,
            "jumlah_layak": 2.0,
            "jumlah_tidak_layak": 0.0,
        })
        bad_line_2 = RetLine.create({
            "dokumen_id": bad_ret_doc.id,
            "nomor_baris": 2,
            "item_id": self.product.id,
            "lokasi_id": self.outlet.id,
            "jumlah_diterima": 4.0,
            "jumlah_layak": 4.0,
            "jumlah_tidak_layak": 0.0,
        })
        with self.assertRaises(ValidationError):
            service.verifikasi_retur(bad_ret_doc)

        Allocation = self.env["bakeslane.alokasi.pengembalian"].sudo()
        Posting = self.env["bakeslane.posting.stok"].sudo()
        self.assertEqual(bad_ret_doc.status, "draft")
        self.assertEqual(
            Allocation.search_count([("detail_pengembalian_id", "in", (bad_line_1 | bad_line_2).ids)]),
            0,
        )
        self.assertEqual(
            Posting.search_count([("detail_pengembalian_id", "in", (bad_line_1 | bad_line_2).ids)]),
            0,
        )
        self.assertEqual(self._balance(self.product, self.outlet), 5.0)

        ok_ret_doc = Doc.create({
            "nomor": "RET-POS-09-OK",
            "jenis": "RETUR_PENJUALAN",
            "waktu_acuan": now,
            "pencatat_id": self.admin.id,
            "status": "draft",
            "alasan": "Retur valid atas revisi corrected",
            "transaksi_pos_id": trx_ret.id,
        })
        RetLine.create({
            "dokumen_id": ok_ret_doc.id,
            "nomor_baris": 1,
            "item_id": self.product.id,
            "lokasi_id": self.outlet.id,
            "jumlah_diterima": 3.0,
            "jumlah_layak": 2.0,
            "jumlah_tidak_layak": 1.0,
        })
        ret_posts = service.verifikasi_retur(ok_ret_doc)
        self.assertEqual(len(ret_posts), 1)
        self.assertEqual(ok_ret_doc.status, "verified")
        self.assertEqual(self._balance(self.product, self.outlet), 7.0)

        over_ret_doc = Doc.create({
            "nomor": "RET-POS-09-OVER",
            "jenis": "RETUR_PENJUALAN",
            "waktu_acuan": now,
            "pencatat_id": self.admin.id,
            "status": "draft",
            "alasan": "Sisa retur melebihi 2 unit",
            "transaksi_pos_id": trx_ret.id,
        })
        RetLine.create({
            "dokumen_id": over_ret_doc.id,
            "nomor_baris": 1,
            "item_id": self.product.id,
            "lokasi_id": self.outlet.id,
            "jumlah_diterima": 3.0,
            "jumlah_layak": 3.0,
            "jumlah_tidak_layak": 0.0,
        })
        with self.assertRaises(ValidationError):
            service.verifikasi_retur(over_ret_doc)
        self.assertEqual(over_ret_doc.status, "draft")
        self.assertEqual(self._balance(self.product, self.outlet), 7.0)

    def test_10_import_wizard_without_apply_and_atomic_batch_rejection(self):
        self._post_production_batch("BATCH-POS-10A", self.product, self.recipe, 10.0, self.outlet)
        self._map_sku("SKU-CROI-10", self.product)

        now = fields.Datetime.now()
        cutoff = now - timedelta(minutes=5)
        tx_str = fields.Datetime.to_string(cutoff - timedelta(minutes=10))
        service = self.env["bakeslane.service.pos"].with_user(self.admin)

        ImportWizard = self.env["bakeslane.pos.import.wizard"].with_user(self.admin)
        wiz = ImportWizard.create({
            "sumber_id": self.sumber.id,
            "format_berkas": "json",
            "json_teks": json.dumps([{
                "id_transaksi_eksternal": "TRX-10-WIZ",
                "waktu_transaksi": tx_str,
                "status_sumber": "paid",
                "id_produk_eksternal": "SKU-CROI-10",
                "jumlah": 4,
                "nilai_baris": 80000,
            }]),
            "nama_berkas": "wizard_no_apply.json",
            "cutoff": cutoff,
            "terapkan_dan_rekonsiliasi": False,
        })
        action = wiz.action_proses()
        catatan_wiz = self.env["bakeslane.catatan.sistem"].sudo().browse(action["res_id"])
        self.assertEqual(catatan_wiz.jenis, "pos_import")
        self.assertEqual(catatan_wiz.status, "success")
        trx_wiz = self.env["bakeslane.transaksi.pos"].sudo().search(
            [("sumber_id", "=", self.sumber.id), ("id_transaksi_eksternal", "=", "TRX-10-WIZ")],
            limit=1,
        )
        self.assertEqual(trx_wiz.revisi_sumber_berlaku_id.status_validasi, "valid")
        self.assertEqual(trx_wiz.revisi_sumber_berlaku_id.status_penerapan_stok, "pending")
        self.assertFalse(trx_wiz.revisi_stok_diterapkan_id)
        self.assertEqual(self._balance(self.product, self.outlet), 10.0)
        self.assertEqual(self.env["bakeslane.temuan.selisih"].sudo().search_count([]), 0)

        batch_revs = service.impor_transaksi({
            "sumber_id": self.sumber.id,
            "nama_berkas": "atomic_batch.json",
            "rows": [
                {
                    "id_transaksi_eksternal": "TRX-10-GOOD",
                    "waktu_transaksi": tx_str,
                    "status_sumber": "paid",
                    "nilai_transaksi": 40000,
                    "id_produk_eksternal": "SKU-CROI-10",
                    "jumlah": 2,
                    "nilai_baris": 40000,
                },
                {
                    "id_transaksi_eksternal": "TRX-10-BAD-MULTI",
                    "waktu_transaksi": tx_str,
                    "status_sumber": "paid",
                    "nilai_transaksi": 100000,
                    "id_baris_sumber": "L1",
                    "id_produk_eksternal": "SKU-CROI-10",
                    "jumlah": 2,
                    "nilai_baris": 40000,
                },
                {
                    "id_transaksi_eksternal": "TRX-10-BAD-MULTI",
                    "waktu_transaksi": tx_str,
                    "status_sumber": "paid",
                    "nilai_transaksi": 50000,
                    "id_baris_sumber": "L2",
                    "id_produk_eksternal": "SKU-CROI-10",
                    "jumlah": 1,
                    "nilai_baris": 20000,
                },
                {
                    "id_transaksi_eksternal": "TRX-10-BAD-LINE",
                    "waktu_transaksi": tx_str,
                    "status_sumber": "paid",
                    "nilai_transaksi": 40000,
                    "id_baris_sumber": "L1",
                    "id_produk_eksternal": "SKU-CROI-10",
                    "jumlah": 2,
                    "nilai_baris": 40000,
                },
                {
                    "id_transaksi_eksternal": "TRX-10-BAD-LINE",
                    "waktu_transaksi": tx_str,
                    "status_sumber": "paid",
                    "nilai_transaksi": 40000,
                    "id_baris_sumber": "L2",
                    "id_produk_eksternal": "SKU-CROI-10",
                    "jumlah": 0,
                    "nilai_baris": 0,
                },
            ],
        })
        self.assertFalse(
            self.env["bakeslane.transaksi.pos"].sudo().search([
                ("sumber_id", "=", self.sumber.id),
                ("id_transaksi_eksternal", "=", "TRX-10-BAD-MULTI"),
            ])
        )
        bad_line_rev = batch_revs.filtered(
            lambda r: r.transaksi_id.id_transaksi_eksternal == "TRX-10-BAD-LINE"
        )
        self.assertEqual(bad_line_rev.status_validasi, "invalid")
        with self.assertRaises(ValidationError):
            service.terapkan_penjualan(bad_line_rev)
        self.assertEqual(self._balance(self.product, self.outlet), 10.0)
        batch_catatan = batch_revs[:1].catatan_sistem_id
        self.assertEqual(batch_catatan.status, "partial")
        failed_ext_ids = [
            row.get("id_transaksi_eksternal")
            for row in batch_catatan.payload.get("failed_rows", [])
        ]
        self.assertEqual(failed_ext_ids.count("TRX-10-BAD-MULTI"), 2)
        self.assertIn("TRX-10-BAD-LINE", failed_ext_ids)

    def test_11_connection_failure_and_scheduled_sync_isolation(self):
        self._post_production_batch("BATCH-POS-11A", self.product, self.recipe, 10.0, self.outlet)
        now = fields.Datetime.now()
        tx_str = fields.Datetime.to_string(now - timedelta(minutes=10))
        service = self.env["bakeslane.service.pos"].with_user(self.admin)
        pos_svc_cls = type(self.env["bakeslane.service.pos"])

        with patch.object(pos_svc_cls, "_parse_input_rows", side_effect=ConnectionError("Socket timeout")):
            conn_cat = service.sinkronkan_penjualan({"sumber_id": self.sumber.id, "rows": []})
        self.assertEqual(conn_cat.jenis, "pos_sync")
        self.assertEqual(conn_cat.status, "failed")
        self.assertEqual(conn_cat.payload.get("error_code"), "CONNECTION_FAILED")
        self.assertEqual(self.sumber.status_sinkron_terakhir, "failed")
        self.assertTrue(self.sumber.waktu_sinkron_terakhir)

        dev_svc = self.env["bakeslane.service.pos"].with_user(self.developer)
        dev_svc.atur_konfigurasi({"sumber_id": self.sumber.id, "simulasi_gagal": True})
        sim_cat = service.sinkronkan_penjualan({"sumber_id": self.sumber.id})
        self.assertEqual(sim_cat.jenis, "pos_sync")
        self.assertEqual(sim_cat.status, "failed")
        self.assertEqual(sim_cat.payload.get("error_code"), "CONNECTION_FAILED")
        self.assertEqual(self.sumber.status_sinkron_terakhir, "failed")
        dev_svc.atur_konfigurasi({"sumber_id": self.sumber.id, "simulasi_gagal": False})

        sumber_2 = dev_svc.atur_konfigurasi({
            "kode": "MAJOO-POS-OUTLET-2",
            "nama": "Majoo POS Outlet Kedua",
            "identitas_outlet": "OUTLET-POS-02",
            "jenis_akses": "scheduled_import",
            "lokasi_id": self.outlet.id,
            "aktif": True,
        })
        service.petakan_produk({
            "sumber_id": sumber_2.id,
            "id_produk_eksternal": "SKU-CROI-11",
            "item_id": self.product.id,
        })
        sched_revs = service.impor_transaksi({
            "sumber_id": sumber_2.id,
            "rows": [{
                "id_transaksi_eksternal": "TRX-11-SCHED-2",
                "waktu_transaksi": tx_str,
                "status_sumber": "paid",
                "id_produk_eksternal": "SKU-CROI-11",
                "jumlah": 3,
                "nilai_baris": 60000,
            }],
        })
        orig_sync = pos_svc_cls.sinkronkan_penjualan

        def flaky_sync(svc, data, cutoff=None):
            if (data or {}).get("sumber_id") == self.sumber.id:
                raise RuntimeError("Simulated source crash")
            return orig_sync(svc, data, cutoff=cutoff)

        with patch.object(pos_svc_cls, "sinkronkan_penjualan", flaky_sync):
            sched_results = self.env["bakeslane.service.pos"].jalankan_sinkronisasi_terjadwal()

        res_1 = sched_results.filtered(lambda r: r.sumber_integrasi_id == self.sumber)
        res_2 = sched_results.filtered(lambda r: r.sumber_integrasi_id == sumber_2)
        self.assertEqual(len(res_1), 1)
        self.assertEqual(len(res_2), 1)
        self.assertEqual(res_1.status, "failed")
        self.assertEqual(res_1.payload.get("error_code"), "SCHEDULED_SYNC_ERROR")
        self.assertEqual(self.sumber.status_sinkron_terakhir, "failed")
        self.assertEqual(res_2.status, "success")
        self.assertEqual(sumber_2.status_sinkron_terakhir, "success")
        self.assertEqual(sched_revs.status_penerapan_stok, "applied")
        self.assertEqual(self._balance(self.product, self.outlet), 7.0)
