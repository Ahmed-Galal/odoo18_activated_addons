# -*- coding: utf-8 -*-
# from odoo import http


# class CustomWashingModule(http.Controller):
#     @http.route('/custom_washing_module/custom_washing_module', auth='public')
#     def index(self, **kw):
#         return "Hello, world"

#     @http.route('/custom_washing_module/custom_washing_module/objects', auth='public')
#     def list(self, **kw):
#         return http.request.render('custom_washing_module.listing', {
#             'root': '/custom_washing_module/custom_washing_module',
#             'objects': http.request.env['custom_washing_module.custom_washing_module'].search([]),
#         })

#     @http.route('/custom_washing_module/custom_washing_module/objects/<model("custom_washing_module.custom_washing_module"):obj>', auth='public')
#     def object(self, obj, **kw):
#         return http.request.render('custom_washing_module.object', {
#             'object': obj
#         })

