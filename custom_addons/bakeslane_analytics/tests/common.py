from datetime import timedelta

from odoo import fields
from odoo.tests.common import TransactionCase


class AnalyticsCase(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.owner = cls._user('owner')
        cls.admin = cls._user('admin')
        cls.staff = cls._user('staff')
        Satuan = cls.env['bakeslane.satuan']
        cls.pcs = Satuan.create({'kode': 'T-PCS', 'nama': 'pcs', 'dimensi': 'unit'})
        cls.g = Satuan.create({'kode': 'T-G', 'nama': 'g', 'dimensi': 'massa'})
        cls.kg = Satuan.create({'kode': 'T-KG', 'nama': 'kg', 'dimensi': 'massa'})
        cls.kelompok = cls.env['bakeslane.kelompok.produk'].create({'kode': 'T-ROTI', 'nama': 'Roti Uji'})
        Item = cls.env['bakeslane.item.persediaan']
        cls.tepung = Item.create({'kode': 'T-TPG', 'nama': 'Tepung Uji', 'jenis': 'bahan_baku',
                                  'satuan_id': cls.g.id, 'batas_minimum': 100})
        cls.roti = Item.create({'kode': 'T-ROTI1', 'nama': 'Roti Uji', 'jenis': 'produk_jadi',
                                'satuan_id': cls.pcs.id, 'kelompok_id': cls.kelompok.id,
                                'layak_ramalan': True, 'kelipatan_produksi': 1})
        cls.lokasi = cls.env['bakeslane.lokasi'].create({'kode': 'T-GDG', 'nama': 'Gudang Uji'})

    @classmethod
    def _user(cls, peran):
        group = cls.env.ref(f'bakeslane_contracts.group_{peran}')
        user = cls.env['res.users'].with_context(no_reset_password=True).create({
            'name': f'Uji {peran}', 'login': f'bakeslane-analytics-{peran}', 'tz': 'Asia/Jakarta',
            'groups_id': [(6, 0, [cls.env.ref('base.group_user').id, group.id])]})
        cls.env['bakeslane.pengguna.peran'].create({
            'user_id': user.id, 'group_id': group.id, 'pemberi_id': cls.env.uid,
            'mulai': fields.Datetime.now() - timedelta(days=1)})
        return user

    def _mutasi(self, item, jumlah, waktu=None):
        posting = self.env['bakeslane.posting.stok'].create({
            'waktu_pembukuan': fields.Datetime.now(), 'pengguna_id': self.env.uid})
        return self.env['bakeslane.baris.mutasi'].create({
            'posting_id': posting.id, 'nomor_baris': 1, 'item_id': item.id, 'lokasi_id': self.lokasi.id,
            'jumlah_bertanda': jumlah, 'waktu_kejadian': waktu or fields.Datetime.now()})
