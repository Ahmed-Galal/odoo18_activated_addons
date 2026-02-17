# -*- coding: utf-8 -*-
# from odoo import http


# class SalesMigration(http.Controller):
#     @http.route('/sales_migration/sales_migration', auth='public')
#     def index(self, **kw):
#         return "Hello, world"

#     @http.route('/sales_migration/sales_migration/objects', auth='public')
#     def list(self, **kw):
#         return http.request.render('sales_migration.listing', {
#             'root': '/sales_migration/sales_migration',
#             'objects': http.request.env['sales_migration.sales_migration'].search([]),
#         })

#     @http.route('/sales_migration/sales_migration/objects/<model("sales_migration.sales_migration"):obj>', auth='public')
#     def object(self, obj, **kw):
#         return http.request.render('sales_migration.object', {
#             'object': obj
#         })

