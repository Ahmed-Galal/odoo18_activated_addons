# -*- coding: utf-8 -*-
# from odoo import http


# class DailyOrdersTracker(http.Controller):
#     @http.route('/daily_orders_tracker/daily_orders_tracker', auth='public')
#     def index(self, **kw):
#         return "Hello, world"

#     @http.route('/daily_orders_tracker/daily_orders_tracker/objects', auth='public')
#     def list(self, **kw):
#         return http.request.render('daily_orders_tracker.listing', {
#             'root': '/daily_orders_tracker/daily_orders_tracker',
#             'objects': http.request.env['daily_orders_tracker.daily_orders_tracker'].search([]),
#         })

#     @http.route('/daily_orders_tracker/daily_orders_tracker/objects/<model("daily_orders_tracker.daily_orders_tracker"):obj>', auth='public')
#     def object(self, obj, **kw):
#         return http.request.render('daily_orders_tracker.object', {
#             'object': obj
#         })

