# -*- coding: utf-8 -*-
# from odoo import http


# class RetentionReport(http.Controller):
#     @http.route('/retention_report/retention_report', auth='public')
#     def index(self, **kw):
#         return "Hello, world"

#     @http.route('/retention_report/retention_report/objects', auth='public')
#     def list(self, **kw):
#         return http.request.render('retention_report.listing', {
#             'root': '/retention_report/retention_report',
#             'objects': http.request.env['retention_report.retention_report'].search([]),
#         })

#     @http.route('/retention_report/retention_report/objects/<model("retention_report.retention_report"):obj>', auth='public')
#     def object(self, obj, **kw):
#         return http.request.render('retention_report.object', {
#             'object': obj
#         })

