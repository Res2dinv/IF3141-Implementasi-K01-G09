from odoo import fields, models


class Unit(models.Model):
    _name = "bakeslane.satuan"
    _description = "Satuan"
    kode = fields.Char(required=True, index=True)
    nama = fields.Char(required=True)
    dimensi = fields.Char(required=True)
    aktif = fields.Boolean(default=True)


class ProductGroup(models.Model):
    _name = "bakeslane.kelompok.produk"
    _description = "Kelompok Produk"
    kode = fields.Char(required=True, index=True)
    nama = fields.Char(required=True)
    aktif = fields.Boolean(default=True)


class Supplier(models.Model):
    _name = "bakeslane.penyuplai"
    _description = "Penyuplai"
    kode = fields.Char(required=True, index=True)
    nama = fields.Char(required=True)
    kontak = fields.Char()
    alamat = fields.Text()
    aktif = fields.Boolean(default=True)


class Location(models.Model):
    _name = "bakeslane.lokasi"
    _description = "Lokasi"
    kode = fields.Char(required=True, index=True)
    nama = fields.Char(required=True)
    aktif = fields.Boolean(default=True)


class InventoryItem(models.Model):
    _name = "bakeslane.item.persediaan"
    _description = "Item Persediaan"
    kode = fields.Char(required=True, index=True)
    nama = fields.Char(required=True)
    jenis = fields.Char(required=True)
    satuan_id = fields.Many2one("bakeslane.satuan", required=True, ondelete="restrict")
    aktif = fields.Boolean(default=True)
    batas_minimum = fields.Float()
    kelipatan_produksi = fields.Float()
    catatan = fields.Text()
    kelompok_id = fields.Many2one("bakeslane.kelompok.produk", ondelete="restrict")
    layak_ramalan = fields.Boolean(default=False)


class UnitConversion(models.Model):
    _name = "bakeslane.konversi.satuan"
    _description = "Konversi Satuan"
    item_id = fields.Many2one("bakeslane.item.persediaan", required=True, ondelete="restrict")
    satuan_asal_id = fields.Many2one("bakeslane.satuan", required=True, ondelete="restrict")
    satuan_tujuan_id = fields.Many2one("bakeslane.satuan", required=True, ondelete="restrict")
    faktor = fields.Float(required=True)
    berlaku_mulai = fields.Date(required=True)
    berlaku_sampai = fields.Date()


class Recipe(models.Model):
    _name = "bakeslane.resep"
    _description = "Resep"
    item_id = fields.Many2one("bakeslane.item.persediaan", required=True, ondelete="restrict")
    nomor_versi = fields.Integer(required=True)
    hasil_acuan = fields.Float(required=True)
    satuan_id = fields.Many2one("bakeslane.satuan", required=True, ondelete="restrict")
    berlaku_mulai = fields.Date(required=True)
    berlaku_sampai = fields.Date()
    status = fields.Char(required=True)
    komponen_ids = fields.One2many("bakeslane.komponen.resep", "resep_id")


class RecipeComponent(models.Model):
    _name = "bakeslane.komponen.resep"
    _description = "Komponen Resep"
    resep_id = fields.Many2one("bakeslane.resep", required=True, ondelete="restrict")
    item_id = fields.Many2one("bakeslane.item.persediaan", required=True, ondelete="restrict")
    jumlah = fields.Float(required=True)
    satuan_id = fields.Many2one("bakeslane.satuan", required=True, ondelete="restrict")
