{
    "name": "Bakeslane Inventory",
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
        "data/sequence.xml",
        "views/master_views.xml",
        "views/stock_document_views.xml",
        "views/receipt_views.xml",
        "views/menu.xml",
    ],
    "installable": True,
    "auto_install": False,
    "application": False,
}
