# -*- coding: utf-8 -*-
# from odoo import http


# class FlashReport(http.Controller):
#     @http.route('/flash_report/flash_report', auth='public')
#     def index(self, **kw):
#         return "Hello, world"

#     @http.route('/flash_report/flash_report/objects', auth='public')
#     def list(self, **kw):
#         return http.request.render('flash_report.listing', {
#             'root': '/flash_report/flash_report',
#             'objects': http.request.env['flash_report.flash_report'].search([]),
#         })

#     @http.route('/flash_report/flash_report/objects/<model("flash_report.flash_report"):obj>', auth='public')
#     def object(self, obj, **kw):
#         return http.request.render('flash_report.object', {
#             'object': obj
#         })

