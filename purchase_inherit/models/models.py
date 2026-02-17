# -*- coding: utf-8 -*-

from odoo import models, fields, api


class purchase_inherit(models.Model):
    _inherit = 'purchase.order'

    department_id = fields.Many2one(
        'hr.department',
        string="Department",
        domain=lambda self: [('id', 'child_of', self.env.user.department_ids.ids)],
        required=True,
    )


class ResUsers(models.Model):
    _inherit = 'res.users'

    department_ids = fields.Many2many(
        'hr.department',
        string="Department",
        domain="[('parent_id', '=', False)]"  # Only allow parent departments
    )
