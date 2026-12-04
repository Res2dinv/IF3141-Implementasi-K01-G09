import logging

from odoo import http
from odoo.http import request
from odoo.addons.web.controllers.session import Session


_logger = logging.getLogger(__name__)


class BakeslaneSession(Session):
    def _log_logout(self):
        if request.session.uid:
            try:
                with request.env.cr.savepoint():
                    request.env["bakeslane.audit.service"].with_user(request.session.uid).sudo().log_event(
                        "AUTH_LOGOUT", "logout", "res.users", request.session.uid, "success")
            except Exception:
                _logger.error("Bakeslane logout audit could not be recorded")

    @http.route()
    def logout(self, redirect="/web"):
        if request.session.uid and not request.env["res.users"].sudo().browse(request.session.uid).has_group("base.group_system"):
            redirect = "/web/login"
        self._log_logout()
        return super().logout(redirect=redirect)

    @http.route()
    def destroy(self):
        self._log_logout()
        return super().destroy()
