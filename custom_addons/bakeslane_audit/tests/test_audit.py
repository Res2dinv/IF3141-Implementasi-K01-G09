from odoo.exceptions import AccessError
from odoo.tests.common import TransactionCase


class TestAudit(TransactionCase):
    def test_payload_redaction_and_append_only(self):
        identifier = self.env["bakeslane.audit.service"].sudo().log_event(
            "ACCOUNT_UPDATED", "write", "res.users", self.env.uid, "success",
            before={"password": "example-secret"}, after={"active": True})
        record = self.env["bakeslane.catatan.sistem"].sudo().browse(identifier)
        self.assertEqual(record.payload["before"]["password"], "[REDACTED]")
        with self.assertRaises(AccessError):
            record.write({"status": "failure"})
        with self.assertRaises(AccessError):
            record.unlink()
