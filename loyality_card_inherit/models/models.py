import random
import string

from odoo import api, fields, models


class LoyaltyCard(models.Model):
    _inherit = 'loyalty.card'

    partner_mobile = fields.Char(string='Partner Mobile')

    @api.onchange('partner_mobile')
    def onchange_partner_mobile(self):
        self._update_partner_id()

    def _update_partner_id(self):
        if self.partner_mobile:
            cleaned_mobile = self.partner_mobile.lstrip('+')
            domain = ['|', ('mobile', '=', cleaned_mobile), ('mobile', '=', f'+{cleaned_mobile}')]
            partner = self.env['res.partner'].search(domain, limit=1)
            self.partner_id = partner.id if partner else False
        else:
            self.partner_id = False

    @api.model
    def create(self, vals):
        record = super(LoyaltyCard, self).create(vals)
        if 'partner_mobile' in vals:
            record._update_partner_id()
        return record

    def write(self, vals):
        res = super(LoyaltyCard, self).write(vals)
        if 'partner_mobile' in vals:
            self._update_partner_id()
        return res

    @api.model
    def update_partner_ids_from_mobile(self):
        records = self.search([])
        for record in records:
            record._update_partner_id()

    def _generate_code(self):
        """
        Generates a unique coupon code:
        - 10 characters long
        - Uppercase letters and numbers only
        - No spaces or special characters
        """
        # Define the character set: uppercase letters and digits
        char_set = string.ascii_uppercase + string.digits

        # Randomly generate a 10-character code
        code = ''.join(random.choices(char_set, k=12))

        return code


class LoyaltyRule(models.Model):
    _inherit = 'loyalty.rule'

    required_one_of = fields.Many2many(
        'product.product',
        'loyalty_rule_required_product_rel',  # Unique table for required_one_of
        'rule_id',
        'product_id',
        string="required(one of)Products"
    )
    products_to_replace = fields.Many2many(
        'product.product',
        'loyalty_rule_replace_product_rel',  # Unique table for products_to_replace
        'rule_id',
        'product_id',
        string="Products to Replace"
    )