# -*- coding: utf-8 -*-
# from odoo import http


# class CustomPnlReport(http.Controller):
#     @http.route('/custom_pnl_report/custom_pnl_report', auth='public')
#     def index(self, **kw):
#         return "Hello, world"

#     @http.route('/custom_pnl_report/custom_pnl_report/objects', auth='public')
#     def list(self, **kw):
#         return http.request.render('custom_pnl_report.listing', {
#             'root': '/custom_pnl_report/custom_pnl_report',
#             'objects': http.request.env['custom_pnl_report.custom_pnl_report'].search([]),
#         })

#     @http.route('/custom_pnl_report/custom_pnl_report/objects/<model("custom_pnl_report.custom_pnl_report"):obj>', auth='public')
#     def object(self, obj, **kw):
#         return http.request.render('custom_pnl_report.object', {
#             'object': obj
#         })

