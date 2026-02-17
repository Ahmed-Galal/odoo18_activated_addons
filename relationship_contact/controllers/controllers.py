# -*- coding: utf-8 -*-
# from odoo import http


# class RelationshipContact(http.Controller):
#     @http.route('/relationship_contact/relationship_contact', auth='public')
#     def index(self, **kw):
#         return "Hello, world"

#     @http.route('/relationship_contact/relationship_contact/objects', auth='public')
#     def list(self, **kw):
#         return http.request.render('relationship_contact.listing', {
#             'root': '/relationship_contact/relationship_contact',
#             'objects': http.request.env['relationship_contact.relationship_contact'].search([]),
#         })

#     @http.route('/relationship_contact/relationship_contact/objects/<model("relationship_contact.relationship_contact"):obj>', auth='public')
#     def object(self, obj, **kw):
#         return http.request.render('relationship_contact.object', {
#             'object': obj
#         })

