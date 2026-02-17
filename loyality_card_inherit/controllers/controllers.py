# -*- coding: utf-8 -*-
# from odoo import http


# class LoyalityCardInherit(http.Controller):
#     @http.route('/loyality_card_inherit/loyality_card_inherit', auth='public')
#     def index(self, **kw):
#         return "Hello, world"

#     @http.route('/loyality_card_inherit/loyality_card_inherit/objects', auth='public')
#     def list(self, **kw):
#         return http.request.render('loyality_card_inherit.listing', {
#             'root': '/loyality_card_inherit/loyality_card_inherit',
#             'objects': http.request.env['loyality_card_inherit.loyality_card_inherit'].search([]),
#         })

#     @http.route('/loyality_card_inherit/loyality_card_inherit/objects/<model("loyality_card_inherit.loyality_card_inherit"):obj>', auth='public')
#     def object(self, obj, **kw):
#         return http.request.render('loyality_card_inherit.object', {
#             'object': obj
#         })

