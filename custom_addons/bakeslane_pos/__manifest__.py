{
    "name": "Bakeslane Pos",
    "version": "17.0.2.0.0",
    "license": "LGPL-3",
    "author": "IF3141 K01 G09",
    "depends": [
        "bakeslane_contracts",
        "bakeslane_access",
        "bakeslane_audit",
        "bakeslane_notifications",
    ],
    "data": [
        "security/ir.model.access.csv",
        "security/rules.xml",
        "data/sequence.xml",
        "data/cron.xml",
        "views/pos_sync_views.xml",
        "views/reconciliation_views.xml",
        "views/menu.xml",
    ],
    "installable": True,
    "auto_install": False,
    "application": False,
}
