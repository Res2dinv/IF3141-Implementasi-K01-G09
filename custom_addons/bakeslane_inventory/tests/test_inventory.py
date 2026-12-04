from datetime import timedelta

from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests.common import TransactionCase


class TestBakeslaneInventory(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.admin_group = cls.env.ref("bakeslane_contracts.group_admin")
        cls.staff_group = cls.env.ref("bakeslane_contracts.group_staff")
        cls.owner_group = cls.env.ref("bakeslane_contracts.group_owner")

        cls.admin_user = cls._make_user("inv_admin_test", cls.admin_group)
        cls.staff_user = cls._make_user("inv_staff_test", cls.staff_group)
        cls.owner_user = cls._make_user("inv_owner_test", cls.owner_group)

        admin_env = cls.env(user=cls.admin_user)
        cls.unit_g = admin_env["bakeslane.satuan"].create({
            "kode": "G_TST", "nama": "Gram Test", "dimensi": "massa",
        })
        cls.unit_kg = admin_env["bakeslane.satuan"].create({
            "kode": "KG_TST", "nama": "Kilogram Test", "dimensi": "massa",
        })
        cls.unit_pcs = admin_env["bakeslane.satuan"].create({
            "kode": "PCS_TST", "nama": "Pcs Test", "dimensi": "unit",
        })
        cls.loc_gudang = admin_env["bakeslane.lokasi"].create({
            "kode": "GDG_TST", "nama": "Gudang Bahan Test",
        })
        cls.loc_dapur = admin_env["bakeslane.lokasi"].create({
            "kode": "DPR_TST", "nama": "Dapur Produksi Test",
        })
        cls.supplier = admin_env["bakeslane.penyuplai"].create({
            "kode": "SUP_TST", "nama": "PT Tepung Jaya", "kontak": "08123456789",
        })
        cls.group_roti = admin_env["bakeslane.kelompok.produk"].create({
            "kode": "ROT_TST", "nama": "Roti Manis",
        })
        cls.flour = admin_env["bakeslane.item.persediaan"].create({
            "kode": "BHN_TPG", "nama": "Tepung Terigu", "jenis": "bahan_baku",
            "satuan_id": cls.unit_g.id, "batas_minimum": 500.0,
        })
        cls.cake = admin_env["bakeslane.item.persediaan"].create({
            "kode": "PRD_CKT", "nama": "Cake Coklat", "jenis": "produk_jadi",
            "satuan_id": cls.unit_pcs.id, "batas_minimum": 0.0,
            "kelipatan_produksi": 6.0,
            "kelompok_id": cls.group_roti.id, "layak_ramalan": True,
        })
        cls.conv_kg_g = admin_env["bakeslane.konversi.satuan"].create({
            "item_id": cls.flour.id,
            "satuan_asal_id": cls.unit_kg.id,
            "satuan_tujuan_id": cls.unit_g.id,
            "faktor": 1000.0,
            "berlaku_mulai": fields.Date.today() - timedelta(days=30),
        })

    @classmethod
    def _make_user(cls, login, group):
        user = cls.env["res.users"].sudo().create({
            "name": login,
            "login": login,
            "email": f"{login}@example.com",
            "groups_id": [(6, 0, [cls.env.ref("base.group_user").id, group.id])],
        })
        cls.env["bakeslane.pengguna.peran"].sudo().create({
            "user_id": user.id,
            "group_id": group.id,
            "mulai": fields.Datetime.now() - timedelta(hours=1),
            "pemberi_id": cls.env.uid,
        })
        return user

    def test_fr01_master_validation_versions_and_roles(self):
        with self.assertRaises(AccessError):
            self.env(user=self.staff_user)["bakeslane.service.master"].kelola_item({
                "kode": "BHN_FAIL", "nama": "Gagal", "jenis": "bahan_baku", "satuan_id": self.unit_g.id,
            })

        master_svc = self.env(user=self.admin_user)["bakeslane.service.master"]
        with self.assertRaises(ValidationError):
            master_svc.kelola_item({
                "kode": "bhn_tpg", "nama": "Duplikat Case", "jenis": "bahan_baku", "satuan_id": self.unit_g.id,
            })

        sugar = master_svc.kelola_item({
            "kode": "BHN_GLA", "nama": "Gula Pasir", "jenis": "bahan_baku", "satuan_id": self.unit_g.id,
        })
        sugar.write({"nama": "Gula Pasir Halus"})
        self.assertEqual(sugar.nama, "Gula Pasir Halus")

        recipe_v1 = master_svc.buat_versi_resep({
            "item_id": self.cake.id,
            "hasil_acuan": 10.0,
            "komponen": [{"item_id": self.flour.id, "jumlah": 500.0, "satuan_id": self.unit_g.id}],
        })
        self.assertEqual(recipe_v1.status, "aktif")
        self.assertEqual(recipe_v1.nomor_versi, 1)

        recipe_v2 = master_svc.buat_versi_resep({
            "item_id": self.cake.id,
            "hasil_acuan": 10.0,
            "komponen": [
                {"item_id": self.flour.id, "jumlah": 450.0, "satuan_id": self.unit_g.id},
                {"item_id": sugar.id, "jumlah": 100.0, "satuan_id": self.unit_g.id},
            ],
        })
        self.assertEqual(recipe_v2.nomor_versi, 2)
        self.assertEqual(recipe_v2.status, "aktif")
        self.assertEqual(recipe_v1.status, "arsip")

    def test_fr02_opening_adjustment_transfer_and_unusable(self):
        admin_env = self.env(user=self.admin_user)
        staff_env = self.env(user=self.staff_user)
        inv_svc = admin_env["bakeslane.service.inventory"]

        with self.assertRaises(AccessError):
            staff_env["bakeslane.dokumen.stok"].create({
                "jenis": "SALDO_AWAL",
                "alasan": "Coba saldo awal oleh staf",
                "detail_ids": [(0, 0, {
                    "item_id": self.flour.id, "lokasi_id": self.loc_gudang.id, "jumlah_dasar": 100.0,
                })],
            })

        doc_open = admin_env["bakeslane.dokumen.stok"].create({
            "jenis": "SALDO_AWAL",
            "alasan": "Saldo awal gudang",
            "detail_ids": [(0, 0, {
                "item_id": self.flour.id,
                "lokasi_id": self.loc_gudang.id,
                "jumlah_dasar": 2000.0,
            })],
        })
        doc_open.action_bukukan()
        self.assertEqual(doc_open.status, "verified")
        self.assertAlmostEqual(inv_svc.hitung_saldo_tersedia(self.flour, self.loc_gudang), 2000.0)
        self.assertAlmostEqual(inv_svc.hitung_saldo_tersedia(self.flour), 2000.0)

        doc_open_dup = admin_env["bakeslane.dokumen.stok"].create({
            "jenis": "SALDO_AWAL",
            "alasan": "Duplikasi saldo awal",
            "detail_ids": [(0, 0, {
                "item_id": self.flour.id, "lokasi_id": self.loc_gudang.id, "jumlah_dasar": 500.0,
            })],
        })
        with self.assertRaises(ValidationError):
            doc_open_dup.action_bukukan()

        doc_move_over = staff_env["bakeslane.dokumen.stok"].create({
            "jenis": "TRANSFER",
            "alasan": "Transfer melebihi saldo",
            "detail_ids": [(0, 0, {
                "item_id": self.flour.id,
                "lokasi_asal_id": self.loc_gudang.id,
                "lokasi_tujuan_id": self.loc_dapur.id,
                "jumlah_dasar": 5000.0,
            })],
        })
        with self.assertRaises(ValidationError):
            doc_move_over.action_bukukan()

        doc_move = staff_env["bakeslane.dokumen.stok"].create({
            "jenis": "TRANSFER",
            "alasan": "Kirim tepung ke dapur",
            "detail_ids": [(0, 0, {
                "item_id": self.flour.id,
                "lokasi_asal_id": self.loc_gudang.id,
                "lokasi_tujuan_id": self.loc_dapur.id,
                "jumlah_dasar": 800.0,
            })],
        })
        doc_move.action_bukukan()
        self.assertAlmostEqual(inv_svc.hitung_saldo_tersedia(self.flour, self.loc_gudang), 1200.0)
        self.assertAlmostEqual(inv_svc.hitung_saldo_tersedia(self.flour, self.loc_dapur), 800.0)
        self.assertAlmostEqual(inv_svc.hitung_saldo_tersedia(self.flour), 2000.0)

        doc_adj = staff_env["bakeslane.dokumen.stok"].create({
            "jenis": "PENYESUAIAN",
            "alasan": "Stock opname mingguan",
            "permintaan_referensi": "SO-2026-W01",
            "detail_ids": [(0, 0, {
                "item_id": self.flour.id,
                "lokasi_id": self.loc_dapur.id,
                "stok_fisik": 750.0,
            })],
        })
        doc_adj.action_ajukan_persetujuan()
        self.assertEqual(doc_adj.status, "submitted")
        self.assertAlmostEqual(inv_svc.hitung_saldo_tersedia(self.flour, self.loc_dapur), 800.0)

        with self.assertRaises(AccessError):
            doc_adj.action_bukukan()

        doc_adj.with_user(self.admin_user).action_bukukan()
        doc_adj.with_user(self.admin_user).action_bukukan()
        line = doc_adj.detail_ids[0]
        self.assertAlmostEqual(line.delta, -50.0)
        self.assertIn(doc_adj.nomor, line.display_name)
        self.assertIn(self.flour.nama, line.display_name)
        self.assertAlmostEqual(inv_svc.hitung_saldo_tersedia(self.flour, self.loc_dapur), 750.0)

        doc_bad = staff_env["bakeslane.dokumen.stok"].create({
            "jenis": "TIDAK_LAYAK",
            "alasan": "Tepung lembab dan menggumpal",
            "detail_ids": [(0, 0, {
                "item_id": self.flour.id,
                "lokasi_id": self.loc_dapur.id,
                "jumlah_dasar": 250.0,
                "kategori": "Terkontaminasi",
            })],
        })
        doc_bad.action_bukukan()
        self.assertAlmostEqual(inv_svc.hitung_saldo_tersedia(self.flour, self.loc_dapur), 500.0)

        with self.assertRaises(UserError):
            doc_bad.with_user(self.admin_user).write({"alasan": "Ubah paksa"})

    def test_fr03_receipt_submit_verify_idempotent_and_reject(self):
        staff_env = self.env(user=self.staff_user)
        admin_env = self.env(user=self.admin_user)
        inv_svc = admin_env["bakeslane.service.inventory"]

        receipt = staff_env["bakeslane.service.production"].catat_penerimaan({
            "penyuplai_id": self.supplier.id,
            "nota_pesanan": "PO-2026-001",
            "details": [
                {
                    "item_id": self.flour.id,
                    "lokasi_id": self.loc_gudang.id,
                    "satuan_id": self.unit_kg.id,
                    "jumlah_dipesan": 6.0,
                    "jumlah_tiba": 5.0,
                    "jumlah_layak": 4.0,
                    "jumlah_ditolak": 1.0,
                    "harga_satuan": 15000.0,
                    "alasan": "1 karung sobek",
                },
                {
                    "item_id": self.flour.id,
                    "lokasi_id": self.loc_dapur.id,
                    "satuan_id": self.unit_g.id,
                    "jumlah_dipesan": 500.0,
                    "jumlah_tiba": 500.0,
                    "jumlah_layak": 500.0,
                    "jumlah_ditolak": 0.0,
                },
            ],
        })
        self.assertEqual(receipt.status, "draft")
        self.assertEqual(receipt.detail_ids.mapped("nomor_baris"), [1, 2])
        self.assertAlmostEqual(receipt.detail_ids[0].selisih_pesanan, 1.0)
        receipt.ajukan_verifikasi()
        self.assertEqual(receipt.status, "submitted")
        self.assertAlmostEqual(inv_svc.hitung_saldo_tersedia(self.flour, self.loc_gudang), 0.0)

        with self.assertRaises(AccessError):
            receipt.action_verifikasi()

        admin_env["bakeslane.service.production"].verifikasi_penerimaan(receipt)
        admin_env["bakeslane.service.production"].verifikasi_penerimaan(receipt)
        self.assertEqual(receipt.status, "verified")
        self.assertAlmostEqual(receipt.detail_ids[0].faktor_dasar_snapshot, 1000.0)
        self.assertAlmostEqual(inv_svc.hitung_saldo_tersedia(self.flour, self.loc_gudang), 4000.0)

        rejected = staff_env["bakeslane.service.production"].catat_penerimaan({
            "penyuplai_id": self.supplier.id,
            "nota_pesanan": "PO-2026-002",
            "details": [{
                "item_id": self.flour.id,
                "lokasi_id": self.loc_gudang.id,
                "satuan_id": self.unit_kg.id,
                "jumlah_dipesan": 2.0,
                "jumlah_tiba": 2.0,
                "jumlah_layak": 2.0,
                "jumlah_ditolak": 0.0,
            }],
        })
        rejected.ajukan_verifikasi()
        rejected.with_user(self.admin_user).write({"alasan_penolakan": "Kemasan basah seluruhnya"})
        rejected.with_user(self.admin_user).action_tolak()
        self.assertEqual(rejected.status, "rejected")
        self.assertAlmostEqual(inv_svc.hitung_saldo_tersedia(self.flour, self.loc_gudang), 4000.0)
