# -*- coding: utf-8 -*-
# from odoo import http


# class DeliveryExtension(http.Controller):
#     @http.route('/delivery_extension/delivery_extension', auth='public')
#     def index(self, **kw):
#         return "Hello, world"

#     @http.route('/delivery_extension/delivery_extension/objects', auth='public')
#     def list(self, **kw):
#         return http.request.render('delivery_extension.listing', {
#             'root': '/delivery_extension/delivery_extension',
#             'objects': http.request.env['delivery_extension.delivery_extension'].search([]),
#         })

#     @http.route('/delivery_extension/delivery_extension/objects/<model("delivery_extension.delivery_extension"):obj>', auth='public')
#     def object(self, obj, **kw):
#         return http.request.render('delivery_extension.object', {
#             'object': obj
#         })

