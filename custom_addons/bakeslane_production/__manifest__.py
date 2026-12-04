{
    'name': 'Bakeslane Production', 'version': '17.0.2.1.0', 'license': 'LGPL-3', 'author': 'IF3141 K01 G09',
    'depends': ['bakeslane_contracts', 'bakeslane_access', 'bakeslane_audit', 'bakeslane_notifications'],
    'data': ['security/ir.model.access.csv', 'data/sequence.xml',
             'views/batch.xml', 'views/reject.xml', 'views/trace.xml', 'views/menu.xml'],
    'installable': True, 'auto_install': False, 'application': False,
}
