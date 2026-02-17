# -*- coding: utf-8 -*-
# from odoo import http


# class ReferralReport(http.Controller):
#     @http.route('/referral_report/referral_report', auth='public')
#     def index(self, **kw):
#         return "Hello, world"

#     @http.route('/referral_report/referral_report/objects', auth='public')
#     def list(self, **kw):
#         return http.request.render('referral_report.listing', {
#             'root': '/referral_report/referral_report',
#             'objects': http.request.env['referral_report.referral_report'].search([]),
#         })

#     @http.route('/referral_report/referral_report/objects/<model("referral_report.referral_report"):obj>', auth='public')
#     def object(self, obj, **kw):
#         return http.request.render('referral_report.object', {
#             'object': obj
#         })

