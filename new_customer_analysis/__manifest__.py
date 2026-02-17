# -*- coding: utf-8 -*-
{
    'name': "new_customer_analysis",

    'summary': "Short (1 phrase/line) summary of the module's purpose",

    'description': """
Long description of module's purpose
    """,

    'author': "My Company",
    'website': "https://www.yourcompany.com",

    # Categories can be used to filter modules in modules listing
    # Check https://github.com/odoo/odoo/blob/15.0/odoo/addons/base/data/ir_module_category_data.xml
    # for the full list
    'category': 'Uncategorized',
    'version': '0.1',

    # any module necessary for this one to work correctly
    'depends': ['base','sale', 'web'],

    # always loaded
    # Data files to load (adjust file names based on your structure)
    'data': [
        'security/ir.model.access.csv',
        # 'views/assets.xml',
        'views/new_customer_summary.xml',
        # 'views/templates.xml',
        'wizards/wizard.xml',
        'reports/report.xml',
    ],
    # only loaded in demonstration mode
    'demo': [
        'demo/demo.xml',
    ],
    'installable': True,
    'application': True,
    'license': 'LGPL-3',
    # 'assets': {
    #     'web.assets_backend': [
    #         'new_customer_analysis/static/src/js/new_customes_summary.js',
    #     ],
    # },
}
