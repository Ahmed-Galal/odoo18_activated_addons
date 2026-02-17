# -*- coding: utf-8 -*-
# from odoo import http


# class CustomRfq(http.Controller):
#     @http.route('/custom_rfq/custom_rfq', auth='public')
#     def index(self, **kw):
#         return "Hello, world"

#     @http.route('/custom_rfq/custom_rfq/objects', auth='public')
#     def list(self, **kw):
#         return http.request.render('custom_rfq.listing', {
#             'root': '/custom_rfq/custom_rfq',
#             'objects': http.request.env['custom_rfq.custom_rfq'].search([]),
#         })

#     @http.route('/custom_rfq/custom_rfq/objects/<model("custom_rfq.custom_rfq"):obj>', auth='public')
#     def object(self, obj, **kw):
#         return http.request.render('custom_rfq.object', {
#             'object': obj
#         })

