# -*- coding: utf-8 -*-
# from odoo import http


# class NewCustomerAnalysis(http.Controller):
#     @http.route('/new_customer_analysis/new_customer_analysis', auth='public')
#     def index(self, **kw):
#         return "Hello, world"

#     @http.route('/new_customer_analysis/new_customer_analysis/objects', auth='public')
#     def list(self, **kw):
#         return http.request.render('new_customer_analysis.listing', {
#             'root': '/new_customer_analysis/new_customer_analysis',
#             'objects': http.request.env['new_customer_analysis.new_customer_analysis'].search([]),
#         })

#     @http.route('/new_customer_analysis/new_customer_analysis/objects/<model("new_customer_analysis.new_customer_analysis"):obj>', auth='public')
#     def object(self, obj, **kw):
#         return http.request.render('new_customer_analysis.object', {
#             'object': obj
#         })

