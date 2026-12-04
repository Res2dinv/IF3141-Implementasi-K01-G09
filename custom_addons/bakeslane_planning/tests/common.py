from datetime import date, timedelta

from odoo import fields
from odoo.tests.common import TransactionCase
from odoo.addons.bakeslane_production.models.guards import INTERNAL as PRODUCTION_INTERNAL


class PlanningCase(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.owner = cls._user('owner')
        cls.admin = cls._user('admin')
        cls.staff = cls._user('staff')
        Satuan = cls.env['bakeslane.satuan']
        cls.pcs = Satuan.create({'kode': 'P-PCS', 'nama': 'pcs', 'dimensi': 'unit'})
        cls.g = Satuan.create({'kode': 'P-G', 'nama': 'g', 'dimensi': 'massa'})
        cls.kg = Satuan.create({'kode': 'P-KG', 'nama': 'kg', 'dimensi': 'massa'})
        cls.kelompok = cls.env['bakeslane.kelompok.produk'].create({'kode': 'P-ROTI', 'nama': 'Roti Uji'})
        Item = cls.env['bakeslane.item.persediaan']
        cls.tepung = Item.create({'kode': 'P-TPG', 'nama': 'Tepung Uji', 'jenis': 'bahan_baku',
                                  'satuan_id': cls.g.id, 'batas_minimum': 100})
        cls.roti = Item.create({'kode': 'P-ROTI1', 'nama': 'Roti Tawar Uji', 'jenis': 'produk_jadi',
                                'satuan_id': cls.pcs.id, 'kelompok_id': cls.kelompok.id,
                                'layak_ramalan': True, 'kelipatan_produksi': 1})
        cls.lokasi = cls.env['bakeslane.lokasi'].create({'kode': 'P-GDG', 'nama': 'Gudang Uji'})
        cls.env['bakeslane.konversi.satuan'].create({
            'item_id': cls.tepung.id, 'satuan_asal_id': cls.kg.id, 'satuan_tujuan_id': cls.g.id,
            'faktor': 1000, 'berlaku_mulai': date(2026, 1, 1)})
        cls.resep = cls._resep_aktif(cls.roti, hasil=10, komponen=[(cls.tepung, 1, cls.kg)])

    @classmethod
    def _user(cls, peran):
        group = cls.env.ref(f'bakeslane_contracts.group_{peran}')
        user = cls.env['res.users'].with_context(no_reset_password=True).create({
            'name': f'Uji Planning {peran}', 'login': f'bakeslane-planning-{peran}', 'tz': 'Asia/Jakarta',
            'groups_id': [(6, 0, [cls.env.ref('base.group_user').id, group.id])]})
        cls.env['bakeslane.pengguna.peran'].create({
            'user_id': user.id, 'group_id': group.id, 'pemberi_id': cls.env.uid,
            'mulai': fields.Datetime.now() - timedelta(days=1)})
        return user

    @classmethod
    def _resep_aktif(cls, produk, hasil, komponen, mulai=date(2026, 1, 1)):
        resep = cls.env['bakeslane.resep'].create({
            'item_id': produk.id, 'nomor_versi': 1, 'hasil_acuan': hasil, 'satuan_id': produk.satuan_id.id,
            'berlaku_mulai': mulai, 'status': 'draft',
            'komponen_ids': [(0, 0, {'item_id': i.id, 'jumlah': j, 'satuan_id': s.id}) for i, j, s in komponen]})
        resep.action_aktifkan()
        return resep

    def _mutasi(self, item, jumlah, waktu=None):
        posting = self.env['bakeslane.posting.stok'].create({
            'waktu_pembukuan': fields.Datetime.now(), 'pengguna_id': self.env.uid})
        return self.env['bakeslane.baris.mutasi'].create({
            'posting_id': posting.id, 'nomor_baris': 1, 'item_id': item.id, 'lokasi_id': self.lokasi.id,
            'jumlah_bertanda': jumlah, 'waktu_kejadian': waktu or fields.Datetime.now()})

    def _batch(self, produk, resep, total, gagal, waktu):
        return self.env['bakeslane.batch.produksi'].with_context(_production_capability=PRODUCTION_INTERNAL).create({
            'item_id': produk.id, 'resep_id': resep.id, 'lokasi_id': self.lokasi.id,
            'waktu_mulai': waktu, 'total_hasil': total, 'lolos_awal': total - gagal, 'gagal_awal': gagal,
            'status': 'posted', 'resep_snapshot': {'komponen': []}, 'pengguna_id': self.env.uid})
