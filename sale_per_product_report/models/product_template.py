from odoo import fields, models


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    is_primary = fields.Boolean('Is Primary ?', default=True)
