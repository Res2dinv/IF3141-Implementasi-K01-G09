from odoo import fields
from odoo.tests.common import TransactionCase


class TestNotifications(TransactionCase):
    def test_threshold_deduplication_and_recurrence(self):
        unit = self.env["bakeslane.satuan"].create({"kode": "TEST", "nama": "Unit", "dimensi": "unit"})
        item = self.env["bakeslane.item.persediaan"].create({"kode": "TEST", "nama": "Contoh", "jenis": "bahan_baku", "satuan_id": unit.id, "batas_minimum": 10})
        service = self.env["bakeslane.notification.service"].sudo()
        now = fields.Datetime.now()
        self.assertIsNone(service.notify_minimum_stock(item.id, 11, 10, now, "test:item"))
        first = service.notify_minimum_stock(item.id, 10, 10, now, "test:item")
        self.assertEqual(first, service.notify_minimum_stock(item.id, 9, 10, now, "test:item"))
        self.assertTrue(service.resolve_condition("test:item", now))
        second = service.notify_minimum_stock(item.id, 9, 10, now, "test:item")
        self.assertNotEqual(first, second)
        self.assertEqual(self.env["bakeslane.notifikasi"].browse(second).nomor_episode, 2)
