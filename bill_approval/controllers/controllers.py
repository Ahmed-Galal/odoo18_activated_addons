# -*- coding: utf-8 -*-
# from odoo import http


# class BillApproval(http.Controller):
#     @http.route('/bill_approval/bill_approval', auth='public')
#     def index(self, **kw):
#         return "Hello, world"

#     @http.route('/bill_approval/bill_approval/objects', auth='public')
#     def list(self, **kw):
#         return http.request.render('bill_approval.listing', {
#             'root': '/bill_approval/bill_approval',
#             'objects': http.request.env['bill_approval.bill_approval'].search([]),
#         })

#     @http.route('/bill_approval/bill_approval/objects/<model("bill_approval.bill_approval"):obj>', auth='public')
#     def object(self, obj, **kw):
#         return http.request.render('bill_approval.object', {
#             'object': obj
#         })

