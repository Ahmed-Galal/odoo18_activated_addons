# -*- coding: utf-8 -*-
# from odoo import http


# class TriggerStock(http.Controller):
#     @http.route('/trigger_stock/trigger_stock', auth='public')
#     def index(self, **kw):
#         return "Hello, world"

#     @http.route('/trigger_stock/trigger_stock/objects', auth='public')
#     def list(self, **kw):
#         return http.request.render('trigger_stock.listing', {
#             'root': '/trigger_stock/trigger_stock',
#             'objects': http.request.env['trigger_stock.trigger_stock'].search([]),
#         })

#     @http.route('/trigger_stock/trigger_stock/objects/<model("trigger_stock.trigger_stock"):obj>', auth='public')
#     def object(self, obj, **kw):
#         return http.request.render('trigger_stock.object', {
#             'object': obj
#         })

