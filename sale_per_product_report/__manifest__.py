# -*- coding: utf-8 -*-
{
    'name': "Sale Per Product Report",

    'summary': """
    """,

    'description': """
    """,

    'author': "Mahmoud Kousa",
    'company': "",
    'website': "",

    'category': '',
    'version': '18.0.1.0',

    # any module necessary for this one to work correctly
    'depends': ['sale_management', 'report_xlsx'],

    # always loaded
    'data': [
        'security/ir.model.access.csv',
        'views/product_template_views.xml',
        'wizard/wizard.xml',
        'report/report.xml',
    ],

    'license': 'LGPL-3'
}
