from datetime import timedelta

from odoo import fields
from odoo.exceptions import AccessError, ValidationError
from odoo.tests.common import TransactionCase


class TestAccess(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.group = cls.env.ref("bakeslane_contracts.group_admin")
        cls.admin = cls.env["res.users"].with_context(no_reset_password=True).create({
            "name": "Admin Test", "login": "bakeslane-test-admin", "email": "admin@example.invalid",
            "groups_id": [(6, 0, [cls.env.ref("base.group_user").id, cls.group.id])],
        })
        cls.env["bakeslane.pengguna.peran"].create({"user_id": cls.admin.id, "group_id": cls.group.id,
            "mulai": fields.Datetime.now() - timedelta(days=1), "pemberi_id": cls.env.uid})

    def test_duplicate_login_and_self_assignment_are_denied(self):
        service = self.env["bakeslane.access.service"].with_user(self.admin)
        with self.assertRaises(ValidationError):
            service.create_account("Same", self.admin.login, "same@example.invalid", "staff", fields.Datetime.now())
        with self.assertRaises(AccessError):
            service.assign_role(self.admin.id, "owner", fields.Datetime.now())

    def test_expired_admin_assignment_cannot_manage_accounts(self):
        self.env["bakeslane.pengguna.peran"].search([("user_id", "=", self.admin.id)]).write(
            {"selesai": fields.Datetime.now() - timedelta(seconds=1)})
        with self.assertRaises(AccessError):
            self.env["bakeslane.access.service"].with_user(self.admin).create_account(
                "Example", "new-example", "new@example.invalid", "staff", fields.Datetime.now())
