from odoo import models, fields, api, _
from odoo.exceptions import ValidationError
import logging

_logger = logging.getLogger(__name__)


class DiscountRule(models.Model):
    _name = 'discount.rule'
    _description = 'Discount Rule'
    _order = 'id'

    name = fields.Char(string='Rule Name', required=True)
    active = fields.Boolean(default=True)

    # Stock handling configuration
    stock_handling = fields.Selection([
        ('hard_cutoff', 'Hard Cutoff - Hide when any item is unavailable'),
        ('threshold', 'Custom Threshold - Show based on minimum stock'),
    ], string='Stock Handling', default='hard_cutoff', required=True)

    threshold_value = fields.Integer(
        string='Minimum Stock Threshold',
        help="Minimum stock level required to show this promotion (for threshold mode)"
    )

    # Expiration criteria
    expiration_criteria = fields.Selection([
        ('time_only', 'Time Limit Only'),
        ('stock_only', 'Stock Limit Only'),
        ('both', 'Both Time and Stock'),
    ], string='Expiration Criteria', default='both', required=True)

    # Related discount groups
    discount_group_ids = fields.One2many(
        'discount.group',
        'discount_rule_id',
        string='Associated Discount Groups',
        readonly=True
    )

    # Constraints
    @api.constrains('threshold_value')
    def _check_threshold_value(self):
        for rule in self:
            if rule.stock_handling == 'threshold' and rule.threshold_value <= 0:
                raise ValidationError(_("Threshold value must be positive for threshold stock handling"))

    def write(self, vals):
        res = super(DiscountRule, self).write(vals)
        # List of fields that should trigger a webhook
        trigger_fields = {
            'name', 'active', 'stock_handling',
            'threshold_value', 'expiration_criteria','discount_group_ids'
        }
        if any(field in vals for field in trigger_fields):
            self._trigger_discount_group_webhook()
        return res

    def _trigger_discount_group_webhook(self):
        """Send webhook for all related discount groups when rule changes"""
        for rule in self:
            if rule.discount_group_ids:
                payload = self.env['discount.group']._prepare_webhook_payload(rule.discount_group_ids)
                self.env['discount.group']._send_webhook(payload)